"""Pruebas unitarias de ``RoutingService`` con repositorio, bus y sesión simulados.

Siguen la convención de ``tests/unit/test_services_misc.py``: ninguna toca la
base de datos; todo el estado se inyecta con ``unittest.mock``.
"""
from datetime import date
from unittest.mock import MagicMock

import pytest

from app.core.exceptions import ConflictError, ForbiddenError, NotFoundError
from app.modules.auth.dependencies import CurrentUser
from app.modules.auth.models import UserRole
from app.modules.routing.models import (
    ROUTE_COMPLETED,
    ROUTE_IN_PROGRESS,
    STOP_DONE,
    STOP_PENDING,
)
from app.modules.routing.service import (
    DEFAULT_AVERAGE_SPEED_KMH,
    DEFAULT_SERVICE_MINUTES_PER_STOP,
    SERVICE_KEY,
    SPEED_KEY,
    NoFullContainersError,
    RoutingService,
)
from app.modules.routing.tsp import HaversineDistanceProvider

DRIVER = CurrentUser(7, UserRole.CONDUCTOR)
OTHER_DRIVER = CurrentUser(8, UserRole.CONDUCTOR)
SUPERVISOR = CurrentUser(99, UserRole.SUPERVISOR)
CITIZEN = CurrentUser(5, UserRole.CIUDADANO)


def fake_container(container_id: int, code: str, lat: float, lon: float):
    container = MagicMock()
    container.id = container_id
    container.code = code
    container.latitude = lat
    container.longitude = lon
    container.name = f"Acopio {code}"
    container.address = f"Dirección {code}"
    return container


@pytest.fixture
def svc():
    db, repo, collections, policies = MagicMock(), MagicMock(), MagicMock(), MagicMock()
    policies.get_value.return_value = None  # sin políticas: se usan los valores por defecto
    service = RoutingService(
        db,
        repo=repo,
        provider=HaversineDistanceProvider(),
        collections=collections,
        policies=policies,
    )
    return service, db, repo, collections, policies


# ------------------------------------------------------------------- RF-009
def test_generate_route_fails_when_no_container_is_full(svc):
    service, _, repo, *_ = svc
    repo.route_for.return_value = None
    repo.full_containers.return_value = []

    with pytest.raises(NoFullContainersError):
        service.generate_daily_route(DRIVER)
    repo.create_route.assert_not_called()


def test_generate_route_returns_the_existing_one_instead_of_regenerating(svc):
    service, _, repo, *_ = svc
    existing = MagicMock()
    repo.route_for.return_value = existing

    assert service.generate_daily_route(DRIVER) is existing
    repo.full_containers.assert_not_called()
    repo.create_route.assert_not_called()


def test_generate_route_creates_one_stop_per_full_container(svc):
    service, _, repo, *_ = svc
    repo.route_for.return_value = None
    repo.full_containers.return_value = [
        fake_container(1, "C-1", -12.0365, -77.0241),
        fake_container(2, "C-2", -12.0392, -77.0289),
        fake_container(3, "C-3", -12.0271, -77.0315),
    ]
    repo.create_route.side_effect = lambda route, stops: route

    route = service.generate_daily_route(DRIVER, service_date=date(2026, 11, 10))

    created_route, created_stops = repo.create_route.call_args.args
    assert created_route is route
    assert route.driver_id == 7
    assert route.service_date == date(2026, 11, 10)
    assert route.stops_count == 3
    assert len(created_stops) == 3
    assert [s.sequence for s in created_stops] == [1, 2, 3]
    assert {s.container_code for s in created_stops} == {"C-1", "C-2", "C-3"}
    assert all(s.status == STOP_PENDING for s in created_stops)


def test_generated_stops_carry_increasing_eta(svc):
    service, _, repo, *_ = svc
    repo.route_for.return_value = None
    repo.full_containers.return_value = [
        fake_container(1, "C-1", -12.0365, -77.0241),
        fake_container(2, "C-2", -12.0392, -77.0289),
        fake_container(3, "C-3", -12.0271, -77.0315),
    ]
    repo.create_route.side_effect = lambda route, stops: route

    service.generate_daily_route(DRIVER)
    _, stops = repo.create_route.call_args.args

    etas = [s.eta_minutes for s in stops]
    assert etas == sorted(etas)
    assert all(e > 0 for e in etas)


def test_route_totals_are_positive_and_consistent(svc):
    service, _, repo, *_ = svc
    repo.route_for.return_value = None
    repo.full_containers.return_value = [
        fake_container(1, "C-1", -12.0365, -77.0241),
        fake_container(2, "C-2", -12.0392, -77.0289),
    ]
    repo.create_route.side_effect = lambda route, stops: route

    route = service.generate_daily_route(DRIVER)
    assert route.total_distance_m > 0
    assert route.estimated_duration_min > 0
    assert route.completed_stops == 0


def test_single_full_container_produces_a_one_stop_route(svc):
    service, _, repo, *_ = svc
    repo.route_for.return_value = None
    repo.full_containers.return_value = [fake_container(1, "C-1", -12.0365, -77.0241)]
    repo.create_route.side_effect = lambda route, stops: route

    route = service.generate_daily_route(DRIVER)
    _, stops = repo.create_route.call_args.args
    assert route.stops_count == 1 and len(stops) == 1
    assert stops[0].sequence == 1


# ------------------------------------------------------------- parámetros
def test_route_parameters_fall_back_to_defaults_without_policy(svc):
    service, *_ = svc
    assert service.average_speed_kmh == DEFAULT_AVERAGE_SPEED_KMH
    assert service.service_minutes_per_stop == DEFAULT_SERVICE_MINUTES_PER_STOP


def test_route_parameters_read_the_persisted_policy(svc):
    """RF-018: el ADMIN puede ajustar las variables del algoritmo en caliente."""
    service, _, _, _, policies = svc
    policies.get_value.side_effect = lambda key: {SPEED_KEY: 35.0, SERVICE_KEY: 2.0}.get(key)
    assert service.average_speed_kmh == 35.0
    assert service.service_minutes_per_stop == 2.0


def test_non_positive_policy_values_are_ignored(svc):
    service, _, _, _, policies = svc
    policies.get_value.return_value = 0.0
    assert service.average_speed_kmh == DEFAULT_AVERAGE_SPEED_KMH


# ------------------------------------------------------------------- RF-010
def test_get_route_rejects_an_unknown_route(svc):
    service, _, repo, *_ = svc
    repo.get.return_value = None
    with pytest.raises(NotFoundError):
        service.get_route(1, DRIVER)


def test_driver_cannot_read_another_drivers_route(svc):
    service, _, repo, *_ = svc
    repo.get.return_value = MagicMock(driver_id=7)
    with pytest.raises(ForbiddenError):
        service.get_route(1, OTHER_DRIVER)


def test_supervisor_can_read_any_route(svc):
    service, _, repo, *_ = svc
    route = MagicMock(driver_id=7)
    repo.get.return_value = route
    assert service.get_route(1, SUPERVISOR) is route


def test_citizen_cannot_read_a_route(svc):
    service, _, repo, *_ = svc
    repo.get.return_value = MagicMock(driver_id=7)
    with pytest.raises(ForbiddenError):
        service.get_route(1, CITIZEN)


def test_today_route_raises_when_not_generated_yet(svc):
    service, _, repo, *_ = svc
    repo.route_for.return_value = None
    with pytest.raises(NotFoundError):
        service.today_route(DRIVER)


# ------------------------------------------------------------------- RF-011
def _route_with_stop(repo, *, stops_count=2, completed=0, stop_status=STOP_PENDING):
    route = MagicMock(driver_id=7, stops_count=stops_count, completed_stops=completed)
    stop = MagicMock(status=stop_status, container_code="C-1")
    repo.get.return_value = route
    repo.get_stop.return_value = stop
    return route, stop


def test_complete_stop_marks_it_and_empties_the_container(svc):
    service, _, repo, collections, _ = svc
    route, stop = _route_with_stop(repo)

    result = service.complete_stop(1, 10, DRIVER)

    assert stop.status == STOP_DONE
    assert stop.completed_at is not None
    assert route.completed_stops == 1
    assert route.status == ROUTE_IN_PROGRESS
    # RF-011 se delega en el servicio ya probado, no se reimplementa.
    collections.empty_container.assert_called_once_with("C-1")
    assert result["pending_stops"] == 1


def test_last_stop_closes_the_route(svc):
    service, _, repo, collections, _ = svc
    route, _ = _route_with_stop(repo, stops_count=2, completed=1)

    result = service.complete_stop(1, 10, DRIVER)

    assert route.status == ROUTE_COMPLETED
    assert route.finished_at is not None
    assert result["pending_stops"] == 0
    collections.empty_container.assert_called_once()


def test_completing_a_stop_twice_is_rejected(svc):
    service, _, repo, collections, _ = svc
    _route_with_stop(repo, stop_status=STOP_DONE)

    with pytest.raises(ConflictError):
        service.complete_stop(1, 10, DRIVER)
    collections.empty_container.assert_not_called()


def test_complete_stop_rejects_another_drivers_route(svc):
    service, _, repo, collections, _ = svc
    repo.get.return_value = MagicMock(driver_id=7)

    with pytest.raises(ForbiddenError):
        service.complete_stop(1, 10, OTHER_DRIVER)
    collections.empty_container.assert_not_called()


def test_complete_stop_rejects_unknown_route_or_stop(svc):
    service, _, repo, collections, _ = svc
    repo.get.return_value = None
    with pytest.raises(NotFoundError):
        service.complete_stop(1, 10, DRIVER)

    repo.get.return_value = MagicMock(driver_id=7)
    repo.get_stop.return_value = None
    with pytest.raises(NotFoundError):
        service.complete_stop(1, 10, DRIVER)
    collections.empty_container.assert_not_called()


# ------------------------------------------------------------------- RF-023
def test_active_routes_report_progress(svc):
    service, _, repo, *_ = svc
    repo.active_routes.return_value = [
        MagicMock(id=1, driver_id=7, service_date=date(2026, 11, 10),
                  status=ROUTE_IN_PROGRESS, stops_count=4, completed_stops=1,
                  total_distance_m=5000.0),
    ]
    repo.driver_names.return_value = {7: "Luis Conductor"}

    summary = service.active_routes()[0]
    assert summary["driver_name"] == "Luis Conductor"
    assert summary["pending_stops"] == 3
    assert summary["progress_percent"] == 25.0


def test_active_routes_handle_a_route_without_stops(svc):
    service, _, repo, *_ = svc
    repo.active_routes.return_value = [
        MagicMock(id=1, driver_id=7, service_date=date(2026, 11, 10),
                  status=ROUTE_IN_PROGRESS, stops_count=0, completed_stops=0,
                  total_distance_m=0.0),
    ]
    repo.driver_names.return_value = {}
    summary = service.active_routes()[0]
    assert summary["progress_percent"] == 0.0
    assert summary["driver_name"] is None


# ------------------------------------------------------------------ GeoJSON
def test_geojson_opens_and_closes_at_the_depot(svc):
    service, *_ = svc
    route = MagicMock(id=1, total_distance_m=1234.0, estimated_duration_min=45.0)
    stops = [
        MagicMock(id=10, sequence=1, latitude=-12.0365, longitude=-77.0241,
                  container_code="C-1", container_name="A", address="X",
                  eta_minutes=5.0, status=STOP_PENDING),
        MagicMock(id=11, sequence=2, latitude=-12.0392, longitude=-77.0289,
                  container_code="C-2", container_name="B", address="Y",
                  eta_minutes=12.0, status=STOP_PENDING),
    ]

    geojson = service.to_geojson(route, stops)
    line = geojson["features"][0]

    assert geojson["type"] == "FeatureCollection"
    assert line["geometry"]["type"] == "LineString"
    assert line["geometry"]["coordinates"][0] == line["geometry"]["coordinates"][-1]
    assert len(line["geometry"]["coordinates"]) == 4  # depósito + 2 paradas + regreso
    kinds = [f["properties"]["kind"] for f in geojson["features"]]
    assert kinds == ["route", "depot", "stop", "stop"]


def test_geojson_of_a_route_without_stops_is_just_the_depot(svc):
    service, *_ = svc
    route = MagicMock(id=1, total_distance_m=0.0, estimated_duration_min=0.0)
    geojson = service.to_geojson(route, [])
    assert len(geojson["features"][0]["geometry"]["coordinates"]) == 2
