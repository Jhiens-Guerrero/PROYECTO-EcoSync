from app.modules.drop_and_go.models import CitizenAlertNotification, DropAndGoRequest
from app.modules.drop_and_go.observers import CollectionEventBus, ICollectionObserver
from app.modules.auth.models import UserRole
from tests.integration.conftest import TestingSessionLocal, token_for

D = "/api/v1/drop-and-go"
C = "/api/v1/containers"


def _container(client, code="CONT-RIMAC-01"):
    r = client.post(f"{C}/", json={"code": code, "name": "n", "address": "a",
                                    "latitude": -12.0365, "longitude": -77.0241})
    assert r.status_code == 201
    return r.json()


def _request(anon, headers, code="CONT-RIMAC-01", sector="Rímac Centro"):
    return anon.post(f"{D}/requests", headers=headers, json={
        "container_code": code, "material_type": "plastico",
        "weight_range_declared": "5-10kg", "zone_sector": sector})


def test_create_request_uses_token_identity(client, anon, make_user):
    _container(client)
    uid, _, headers = make_user(UserRole.CIUDADANO)
    r = _request(anon, headers)
    assert r.status_code == 201
    body = r.json()
    assert body["citizen_id"] == uid and body["material_type"] == "PLASTICO"
    assert body["status"] == "REGISTRADA" and body["package_code"].startswith("ECO-")


def test_cannot_spoof_citizen_id_in_body(client, anon, make_user):
    _container(client)
    uid, _, headers = make_user(UserRole.CIUDADANO)
    r = anon.post(f"{D}/requests", headers=headers, json={
        "citizen_id": 12345, "container_code": "CONT-RIMAC-01", "material_type": "VIDRIO",
        "weight_range_declared": "1-5kg"})
    assert r.status_code == 201 and r.json()["citizen_id"] == uid


def test_request_for_unknown_or_inactive_container(client, anon, make_user):
    _, _, headers = make_user(UserRole.CIUDADANO)
    assert _request(anon, headers, code="NO-EXISTE").status_code == 404
    cid = _container(client)["id"]
    client.delete(f"{C}/{cid}")
    assert _request(anon, headers).status_code == 404


def test_request_validation(anon, make_user):
    _, _, headers = make_user(UserRole.CIUDADANO)
    assert anon.post(f"{D}/requests", headers=headers, json={"container_code": "C"}).status_code == 422


def test_history_only_own_unless_staff(client, anon, make_user):
    _container(client)
    uid, _, mine = make_user(UserRole.CIUDADANO, email="a@eco.pe")
    other, _, theirs = make_user(UserRole.CIUDADANO, email="b@eco.pe")
    _request(anon, mine)
    assert len(anon.get(f"{D}/requests/citizen/{uid}", headers=mine).json()) == 1
    assert anon.get(f"{D}/requests/citizen/{uid}", headers=theirs).status_code == 403
    assert len(client.get(f"{D}/requests/citizen/{uid}").json()) == 1  # ADMIN sí puede


def test_empty_container_resets_state_and_collects_packages(client, anon, make_user):
    cid = _container(client)["id"]
    uid, _, headers = make_user(UserRole.CIUDADANO)
    _request(anon, headers)
    for citizen in (10, 11, 12):  # llena el contenedor
        client.post(f"{C}/{cid}/report-full", headers=token_for(citizen))

    r = anon.post(f"{D}/containers/CONT-RIMAC-01/empty", headers=token_for(1, "OPERARIO"))
    assert r.status_code == 200
    state = client.get(f"{C}/").json()[0]
    assert state["status"] == "DISPONIBLE" and state["current_reports_count"] == 0
    with TestingSessionLocal() as db:
        assert db.query(DropAndGoRequest).one().status == "RECOLECTADA"


def test_empty_unknown_container(client):
    assert client.post(f"{D}/containers/NOPE/empty").status_code == 404


def test_announce_arrival_notifies_each_citizen_once(client, anon, make_user):
    _container(client)
    uid, _, headers = make_user(UserRole.CIUDADANO)
    _request(anon, headers)
    _request(anon, headers)  # dos paquetes del mismo vecino -> una sola alerta
    _request(anon, headers, sector="Otro Sector")
    r = anon.post(f"{D}/sectors/Rímac Centro/announce-arrival", headers=token_for(1, "CONDUCTOR"))
    assert r.status_code == 200
    with TestingSessionLocal() as db:
        notes = db.query(CitizenAlertNotification).all()
        assert len(notes) == 1 and notes[0].citizen_id == uid


def test_failing_observer_rolls_back_whole_operation(client, anon, make_user):
    """Atomicidad: si un observador falla, no queda ningún cambio a medias."""
    cid = _container(client)["id"]
    _, _, headers = make_user(UserRole.CIUDADANO)
    _request(anon, headers)
    for citizen in (10, 11, 12):
        client.post(f"{C}/{cid}/report-full", headers=token_for(citizen))

    class Boom(ICollectionObserver):
        def update(self, db, event):
            raise RuntimeError("observador roto")

    CollectionEventBus().subscribe("CONTAINER_EMPTIED", Boom())
    from fastapi.testclient import TestClient
    from app.main import app

    r = TestClient(app, raise_server_exceptions=False, headers=token_for(1, "ADMIN")).post(
        f"{D}/containers/CONT-RIMAC-01/empty")
    assert r.status_code == 500 and r.json() == {"detail": "Error interno del servidor"}
    assert client.get(f"{C}/").json()[0]["status"] == "LLENO"  # el contador no se reinició
    with TestingSessionLocal() as db:
        assert db.query(DropAndGoRequest).one().status == "REGISTRADA"
# ------------------------------------------------- colisión del código (P-12)
GEN = "app.modules.drop_and_go.repository.generate_unique_eco_code"


def test_code_collision_is_retried(client, anon, make_user, monkeypatch):
    _container(client)
    _, _, headers = make_user(UserRole.CIUDADANO)
    first = _request(anon, headers).json()["package_code"]

    codes = iter([first, "ECO-2026-ABCDEF0123"])  # repite, luego uno nuevo
    monkeypatch.setattr(GEN, lambda: next(codes))

    r = _request(anon, headers)
    assert r.status_code == 201
    assert r.json()["package_code"] == "ECO-2026-ABCDEF0123"


def test_persistent_collision_is_409_not_500(client, anon, make_user, monkeypatch):
    _container(client)
    _, _, headers = make_user(UserRole.CIUDADANO)
    first = _request(anon, headers).json()["package_code"]

    monkeypatch.setattr(GEN, lambda: first)  # siempre repite
    assert _request(anon, headers).status_code == 409