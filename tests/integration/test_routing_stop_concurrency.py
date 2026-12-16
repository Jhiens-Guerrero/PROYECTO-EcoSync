"""P-11: dos peticiones simultáneas para completar la misma parada (doble toque).

Exactamente una debe ganar; la otra debe recibir 409 y el contador de la ruta
debe reflejar una sola parada completada.
"""
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

from fastapi.testclient import TestClient

from app.core.exceptions import ConflictError
from app.main import app
from app.modules.auth.dependencies import CurrentUser
from app.modules.auth.models import UserRole
from app.modules.containers.models import Container
from app.modules.routing.models import CollectionRoute
from app.modules.routing.service import RoutingService
from tests.integration.conftest import TestingSessionLocal
from tests.integration.test_routing import RIMAC_POINTS, _create_containers, _mark_full

R = "/api/v1/routing"


def test_double_tap_on_the_same_stop_counts_once(make_user, client):
    driver_id, _, headers = make_user(UserRole.CONDUCTOR, email="doble@eco.pe")
    ids = _create_containers(client, RIMAC_POINTS[:2])
    _mark_full(ids)
    api = TestClient(app, headers=headers)
    route = api.post(f"{R}/routes/daily").json()
    stop_id = route["stops"][0]["id"]

    barrier = Barrier(2)
    driver = CurrentUser(driver_id, UserRole.CONDUCTOR)

    def tap(_):
        with TestingSessionLocal() as db:
            barrier.wait(timeout=10)
            try:
                return RoutingService(db).complete_stop(route["id"], stop_id, driver)
            except ConflictError as error:
                return error

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(tap, range(2)))

    successes = [r for r in results if isinstance(r, dict)]
    conflicts = [r for r in results if isinstance(r, ConflictError)]
    assert len(successes) == 1
    assert len(conflicts) == 1

    emptied_code = route["stops"][0]["container_code"]
    other_code = route["stops"][1]["container_code"]
    with TestingSessionLocal() as db:
        assert db.get(CollectionRoute, route["id"]).completed_stops == 1
        statuses = {c.code: c.status for c in db.query(Container).all()}
    # Solo el contenedor de la parada vaciada cambia; el otro sigue lleno.
    assert statuses[emptied_code] == "DISPONIBLE"
    assert statuses[other_code] == "LLENO"
