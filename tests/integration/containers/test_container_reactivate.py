"""RF-021: reactivación de contenedores y longitudes validadas (P-10)."""
from app.modules.containers.models import Container
from tests.integration.conftest import TestingSessionLocal

BASE = "/api/v1/containers"
PAYLOAD = {
    "code": "REACT-01",
    "name": "Acopio de prueba",
    "address": "Jr. Prueba 1, Rímac",
    "latitude": -12.0365,
    "longitude": -77.0241,
}


def _create(client, **overrides) -> int:
    response = client.post(f"{BASE}/", json={**PAYLOAD, **overrides})
    assert response.status_code == 201, response.text
    return response.json()["id"]


def _deactivate(client, container_id: int) -> None:
    assert client.delete(f"{BASE}/{container_id}").status_code == 204


def test_inactive_container_can_be_reactivated(client):
    container_id = _create(client)
    _deactivate(client, container_id)

    response = client.post(f"{BASE}/{container_id}/reactivate")

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["status"] == "DISPONIBLE"
    assert body["current_reports_count"] == 0


def test_reactivating_an_active_container_is_a_conflict(client):
    container_id = _create(client)
    response = client.post(f"{BASE}/{container_id}/reactivate")
    assert response.status_code == 409


def test_reactivating_an_unknown_container_is_404(client):
    assert client.post(f"{BASE}/999999/reactivate").status_code == 404


def test_reactivated_container_is_visible_on_the_map_again(client, anon):
    container_id = _create(client)
    _deactivate(client, container_id)
    assert all(c["id"] != container_id for c in anon.get(f"{BASE}/nearby").json())

    client.post(f"{BASE}/{container_id}/reactivate")

    assert any(c["id"] == container_id for c in anon.get(f"{BASE}/nearby").json())


def test_old_citizen_votes_are_kept_after_reactivation(client):
    from app.modules.containers.models import ContainerCitizenReport

    container_id = _create(client)
    with TestingSessionLocal() as db:
        db.add(ContainerCitizenReport(container_id=container_id, citizen_id=5))
        db.commit()
    _deactivate(client, container_id)
    client.post(f"{BASE}/{container_id}/reactivate")

    with TestingSessionLocal() as db:
        assert db.query(ContainerCitizenReport).filter_by(container_id=container_id).count() == 1
        assert db.get(Container, container_id).status == "DISPONIBLE"


def test_code_longer_than_the_column_is_422_not_500(client):
    response = client.post(f"{BASE}/", json={**PAYLOAD, "code": "X" * 31})
    assert response.status_code == 422


def test_name_and_address_limits_are_enforced(client):
    assert client.post(f"{BASE}/", json={**PAYLOAD, "name": "N" * 121}).status_code == 422
    assert client.post(f"{BASE}/", json={**PAYLOAD, "address": "A" * 201}).status_code == 422
    assert client.post(f"{BASE}/", json={**PAYLOAD, "code": ""}).status_code == 422
