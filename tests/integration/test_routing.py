"""Pruebas de integración del motor de enrutamiento: API real + PostGIS.

Cubren el recorrido completo de RF-009 → RF-010 → RF-011 → RF-023 y la matriz
de autorización del módulo.
"""
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.modules.auth.models import UserRole
from app.modules.containers.models import Container
from app.modules.routing.models import ROUTE_COMPLETED, ROUTE_IN_PROGRESS, STOP_DONE
from tests.integration.conftest import TestingSessionLocal, token_for

R = "/api/v1/routing"
C = "/api/v1/containers"

# Coordenadas reales dentro del polígono del Rímac.
RIMAC_POINTS = [
    ("RUT-01", -12.0365, -77.0241),
    ("RUT-02", -12.0392, -77.0289),
    ("RUT-03", -12.0271, -77.0315),
    ("RUT-04", -12.0322, -77.0381),
]


def _create_containers(admin: TestClient, points=RIMAC_POINTS) -> list[int]:
    ids = []
    for code, lat, lon in points:
        response = admin.post(
            f"{C}/",
            json={
                "code": code,
                "name": f"Acopio {code}",
                "address": f"Jr. Prueba {code}",
                "latitude": lat,
                "longitude": lon,
            },
        )
        assert response.status_code == 201, response.text
        ids.append(response.json()["id"])
    return ids


def _mark_full(container_ids: list[int]) -> None:
    """Fuerza el estado LLENO sin depender del umbral de reportes ciudadanos."""
    with TestingSessionLocal() as db:
        for container_id in container_ids:
            container = db.get(Container, container_id)
            container.status = "LLENO"
            container.current_reports_count = 99
        db.commit()


@pytest.fixture
def driver(make_user):
    user_id, _, headers = make_user(UserRole.CONDUCTOR, email="conductor@eco.pe")
    return user_id, TestClient(app, headers=headers)


@pytest.fixture
def full_containers(client):
    ids = _create_containers(client)
    _mark_full(ids)
    return ids


# ------------------------------------------------------------------- RF-009
def test_daily_route_includes_only_full_containers(driver, client):
    ids = _create_containers(client)
    _mark_full(ids[:2])  # solo dos de los cuatro quedan llenos

    _, api = driver
    response = api.post(f"{R}/routes/daily")

    assert response.status_code == 201, response.text
    body = response.json()
    assert body["stops_count"] == 2
    assert {s["container_code"] for s in body["stops"]} == {"RUT-01", "RUT-02"}


def test_daily_route_is_sequenced_and_measured(driver, full_containers):
    _, api = driver
    body = api.post(f"{R}/routes/daily").json()

    assert [s["sequence"] for s in body["stops"]] == [1, 2, 3, 4]
    assert body["total_distance_m"] > 0
    assert body["estimated_duration_min"] > 0
    assert body["completed_stops"] == 0
    etas = [s["eta_minutes"] for s in body["stops"]]
    assert etas == sorted(etas)


def test_requesting_the_route_twice_returns_the_same_one(driver, full_containers):
    _, api = driver
    first = api.post(f"{R}/routes/daily").json()
    second = api.post(f"{R}/routes/daily").json()
    assert first["id"] == second["id"]


def test_route_without_full_containers_returns_409(driver, client):
    _create_containers(client)  # ninguno marcado como lleno
    _, api = driver
    assert api.post(f"{R}/routes/daily").status_code == 409


def test_my_route_today_requires_a_generated_route(driver, full_containers):
    _, api = driver
    assert api.get(f"{R}/routes/me/today").status_code == 404
    api.post(f"{R}/routes/daily")
    assert api.get(f"{R}/routes/me/today").status_code == 200


# ------------------------------------------------------------------- RF-010
def test_route_geojson_is_drawable(driver, full_containers):
    _, api = driver
    route_id = api.post(f"{R}/routes/daily").json()["id"]

    geojson = api.get(f"{R}/routes/{route_id}/geojson").json()
    line = geojson["features"][0]["geometry"]

    assert geojson["type"] == "FeatureCollection"
    assert line["type"] == "LineString"
    assert line["coordinates"][0] == line["coordinates"][-1]  # circuito cerrado
    assert sum(1 for f in geojson["features"] if f["properties"]["kind"] == "stop") == 4


def test_driver_cannot_read_another_drivers_route(driver, full_containers, make_user):
    _, api = driver
    route_id = api.post(f"{R}/routes/daily").json()["id"]

    _, _, other = make_user(UserRole.CONDUCTOR, email="otro.conductor@eco.pe")
    assert TestClient(app, headers=other).get(f"{R}/routes/{route_id}").status_code == 403


def test_supervisor_can_read_any_route(driver, full_containers, make_user):
    _, api = driver
    route_id = api.post(f"{R}/routes/daily").json()["id"]

    _, _, sup = make_user(UserRole.SUPERVISOR, email="supervisor@eco.pe")
    assert TestClient(app, headers=sup).get(f"{R}/routes/{route_id}").status_code == 200


# ------------------------------------------------------------------- RF-011
def test_completing_a_stop_empties_the_container_and_resets_its_counter(
    driver, full_containers
):
    _, api = driver
    route = api.post(f"{R}/routes/daily").json()
    stop = route["stops"][0]

    response = api.post(f"{R}/routes/{route['id']}/stops/{stop['id']}/complete")

    assert response.status_code == 200, response.text
    assert response.json()["route_status"] == ROUTE_IN_PROGRESS
    assert response.json()["pending_stops"] == 3

    # El observador CONTAINER_EMPTIED debe haber reiniciado el contenedor.
    container = next(
        c for c in api.get(f"{C}/").json() if c["code"] == stop["container_code"]
    )
    assert container["status"] == "DISPONIBLE"
    assert container["current_reports_count"] == 0


def test_completing_every_stop_closes_the_route(driver, full_containers):
    _, api = driver
    route = api.post(f"{R}/routes/daily").json()

    for stop in route["stops"]:
        response = api.post(f"{R}/routes/{route['id']}/stops/{stop['id']}/complete")
        assert response.status_code == 200

    final = api.get(f"{R}/routes/{route['id']}").json()
    assert final["status"] == ROUTE_COMPLETED
    assert final["completed_stops"] == 4
    assert all(s["status"] == STOP_DONE for s in final["stops"])
    assert final["finished_at"] is not None


def test_completing_the_same_stop_twice_returns_409(driver, full_containers):
    _, api = driver
    route = api.post(f"{R}/routes/daily").json()
    stop = route["stops"][0]
    path = f"{R}/routes/{route['id']}/stops/{stop['id']}/complete"

    assert api.post(path).status_code == 200
    assert api.post(path).status_code == 409


def test_completing_a_stop_of_another_route_is_404(driver, full_containers):
    _, api = driver
    route = api.post(f"{R}/routes/daily").json()
    assert api.post(f"{R}/routes/{route['id']}/stops/999999/complete").status_code == 404


# ------------------------------------------------------------------- RF-023
def test_active_routes_show_progress_to_the_supervisor(
    driver, full_containers, make_user
):
    driver_id, api = driver
    route = api.post(f"{R}/routes/daily").json()
    api.post(f"{R}/routes/{route['id']}/stops/{route['stops'][0]['id']}/complete")

    _, _, sup = make_user(UserRole.SUPERVISOR, email="supervisor@eco.pe")
    active = TestClient(app, headers=sup).get(f"{R}/routes/active").json()

    assert len(active) == 1
    assert active[0]["driver_id"] == driver_id
    assert active[0]["driver_name"] == "Usuario CONDUCTOR"
    assert active[0]["completed_stops"] == 1
    assert active[0]["pending_stops"] == 3
    assert active[0]["progress_percent"] == 25.0


def test_a_finished_route_disappears_from_the_active_list(
    driver, full_containers, make_user
):
    _, api = driver
    route = api.post(f"{R}/routes/daily").json()
    for stop in route["stops"]:
        api.post(f"{R}/routes/{route['id']}/stops/{stop['id']}/complete")

    _, _, sup = make_user(UserRole.SUPERVISOR, email="supervisor@eco.pe")
    assert TestClient(app, headers=sup).get(f"{R}/routes/active").json() == []


# ----------------------------------------------------------- autorización
ROUTING_ENDPOINTS = [
    ("post", f"{R}/routes/daily", {"CONDUCTOR"}),
    ("get", f"{R}/routes/me/today", {"CONDUCTOR"}),
    ("get", f"{R}/routes/active", {"ADMIN", "COORDINADOR", "SUPERVISOR"}),
    ("get", f"{R}/routes/1", {"CONDUCTOR", "ADMIN", "COORDINADOR", "SUPERVISOR"}),
    ("get", f"{R}/routes/1/geojson", {"CONDUCTOR", "ADMIN", "COORDINADOR", "SUPERVISOR"}),
    ("post", f"{R}/routes/1/stops/1/complete", {"CONDUCTOR"}),
]
ALL_ROLES = ["CIUDADANO", "ADMIN", "COORDINADOR", "SUPERVISOR", "OPERARIO", "CONDUCTOR"]


@pytest.mark.parametrize("method,url,_", ROUTING_ENDPOINTS)
def test_routing_without_token_is_401(anon, method, url, _):
    assert anon.request(method.upper(), url).status_code == 401


@pytest.mark.parametrize("method,url,allowed", ROUTING_ENDPOINTS)
def test_routing_forbidden_roles_get_403(anon, method, url, allowed):
    for role in ALL_ROLES:
        if role in allowed:
            continue
        response = anon.request(method.upper(), url, headers=token_for(1, role))
        assert response.status_code == 403, f"{role} en {method.upper()} {url}"
