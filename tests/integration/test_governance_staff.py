"""Integrante 3 — Gestión del personal operativo con alcance por rol (RF-017, RF-022).

ADMIN gestiona los cuatro roles de personal; SUPERVISOR solo CONDUCTOR y OPERARIO.
"""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.main import app
from app.modules.auth.models import User, UserRole
from app.modules.governance.models import StaffAssignment
from tests.integration.conftest import TestingSessionLocal

G = "/api/v1/governance"
LOGIN = "/api/v1/auth/login"


def _staff(role: str, email: str, password: str = "Clave1234") -> dict:
    return {"full_name": f"Personal {role}", "email": email, "password": password, "role": role}


def _update(email: str, **extra) -> dict:
    return {"full_name": "Nombre Editado", "email": email, "zone_sector": "Rímac Norte", **extra}


@pytest.fixture
def supervisor(make_user):
    _, _, headers = make_user(UserRole.SUPERVISOR, email="supervisor@eco.pe")
    return TestClient(app, headers=headers)


def _login(anon, email: str, password: str) -> int:
    return anon.post(LOGIN, json={"email": email, "password": password}).status_code


# ---------------------------------------------------------------- alcance
def test_supervisor_creates_a_driver(supervisor):
    r = supervisor.post(f"{G}/staff", json=_staff("CONDUCTOR", "chofer@eco.pe"))
    assert r.status_code == 201, r.text
    assert r.json()["role"] == "CONDUCTOR" and r.json()["assignment"] is None


@pytest.mark.parametrize("role", ["COORDINADOR", "SUPERVISOR"])
def test_supervisor_gets_403_creating_coordinator(supervisor, role):
    r = supervisor.post(f"{G}/staff", json=_staff(role, f"{role.lower()}2@eco.pe"))
    assert r.status_code == 403
    with TestingSessionLocal() as db:
        assert db.scalar(select(User).where(User.email == f"{role.lower()}2@eco.pe")) is None


def test_supervisor_does_not_see_coordinators(client, supervisor):
    client.post(f"{G}/staff", json=_staff("COORDINADOR", "coord@eco.pe"))
    client.post(f"{G}/staff", json=_staff("CONDUCTOR", "chofer@eco.pe"))
    seen = {s["email"] for s in supervisor.get(f"{G}/staff").json()}
    assert seen == {"chofer@eco.pe"}
    admin_sees = {s["email"] for s in client.get(f"{G}/staff").json()}
    assert {"coord@eco.pe", "chofer@eco.pe", "supervisor@eco.pe"} <= admin_sees


def test_supervisor_cannot_touch_a_coordinator(client, supervisor):
    cid = client.post(f"{G}/staff", json=_staff("COORDINADOR", "coord@eco.pe")).json()["id"]
    assert supervisor.put(f"{G}/staff/{cid}", json=_update("coord@eco.pe")).status_code == 403
    assert supervisor.put(f"{G}/staff/{cid}/password", json={"new_password": "Nueva1234"}).status_code == 403
    assert supervisor.delete(f"{G}/staff/{cid}").status_code == 403
    with TestingSessionLocal() as db:
        coord = db.get(User, cid)
        assert coord.is_active and coord.full_name == "Personal COORDINADOR"


def test_supervisor_cannot_manage_admin_or_citizen(supervisor, make_user):
    citizen_id, *_ = make_user(UserRole.CIUDADANO, email="vecina@eco.pe")
    assert supervisor.delete(f"{G}/staff/{citizen_id}").status_code == 404


def test_admin_edits_a_coordinator(client):
    cid = client.post(f"{G}/staff", json=_staff("COORDINADOR", "coord@eco.pe")).json()["id"]
    r = client.put(f"{G}/staff/{cid}", json=_update("Coord.Nuevo@eco.pe"))
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["full_name"] == "Nombre Editado"
    assert body["email"] == "coord.nuevo@eco.pe"
    assert body["zone_sector"] == "Rímac Norte"


def test_update_unknown_is_404(client):
    assert client.put(f"{G}/staff/999999", json=_update("x@eco.pe")).status_code == 404


# ------------------------------------------------------------- edición
def test_role_in_update_body_is_ignored(client, supervisor):
    sid = client.post(f"{G}/staff", json=_staff("OPERARIO", "op@eco.pe")).json()["id"]
    r = supervisor.put(f"{G}/staff/{sid}", json=_update("op@eco.pe", role="ADMIN"))
    assert r.status_code == 200
    assert r.json()["role"] == "OPERARIO"
    with TestingSessionLocal() as db:
        assert db.get(User, sid).role == "OPERARIO"


def test_duplicate_email_on_update_is_409(client):
    client.post(f"{G}/staff", json=_staff("OPERARIO", "uno@eco.pe"))
    sid = client.post(f"{G}/staff", json=_staff("OPERARIO", "dos@eco.pe")).json()["id"]
    assert client.put(f"{G}/staff/{sid}", json=_update("uno@eco.pe")).status_code == 409
    with TestingSessionLocal() as db:
        assert db.get(User, sid).email == "dos@eco.pe"


def test_invalid_update_payload_is_422(client):
    sid = client.post(f"{G}/staff", json=_staff("OPERARIO", "op@eco.pe")).json()["id"]
    assert client.put(f"{G}/staff/{sid}", json={"full_name": "E", "email": "op@eco.pe"}).status_code == 422
    assert client.put(f"{G}/staff/{sid}", json={"full_name": "Eva", "email": "malo"}).status_code == 422


# ---------------------------------------------------------- contraseña
def test_password_reset_allows_new_and_rejects_old(supervisor, anon):
    sid = supervisor.post(f"{G}/staff", json=_staff("CONDUCTOR", "chofer@eco.pe")).json()["id"]
    assert _login(anon, "chofer@eco.pe", "Clave1234") == 200
    r = supervisor.put(f"{G}/staff/{sid}/password", json={"new_password": "Nueva5678"})
    assert r.status_code == 204 and r.content == b""
    assert _login(anon, "chofer@eco.pe", "Nueva5678") == 200
    assert _login(anon, "chofer@eco.pe", "Clave1234") == 401


def test_weak_password_is_422(client):
    sid = client.post(f"{G}/staff", json=_staff("OPERARIO", "op@eco.pe")).json()["id"]
    assert client.put(f"{G}/staff/{sid}/password", json={"new_password": "abc"}).status_code == 422


# ------------------------------------------------- desactivar / reactivar
def test_deactivate_and_reactivate(supervisor, anon):
    sid = supervisor.post(f"{G}/staff", json=_staff("OPERARIO", "op@eco.pe")).json()["id"]
    assert supervisor.delete(f"{G}/staff/{sid}").status_code == 200
    assert _login(anon, "op@eco.pe", "Clave1234") == 401
    r = supervisor.put(f"{G}/staff/{sid}", json=_update("op@eco.pe", is_active=True))
    assert r.status_code == 200 and r.json()["is_active"] is True
    assert _login(anon, "op@eco.pe", "Clave1234") == 200


def test_update_without_is_active_keeps_state(client):
    sid = client.post(f"{G}/staff", json=_staff("OPERARIO", "op@eco.pe")).json()["id"]
    client.delete(f"{G}/staff/{sid}")
    r = client.put(f"{G}/staff/{sid}", json=_update("op@eco.pe"))
    assert r.json()["is_active"] is False


# ------------------------------------------------------------- turnos
def test_assignment_normalizes_and_upserts(supervisor):
    sid = supervisor.post(f"{G}/staff", json=_staff("CONDUCTOR", "chofer@eco.pe")).json()["id"]
    first = supervisor.put(f"{G}/staff/{sid}/assignment", json={"shift": "tarde", "zone_sector": "Rímac Centro"})
    assert first.status_code == 200, first.text
    assert first.json()["shift"] == "TARDE"
    second = supervisor.put(f"{G}/staff/{sid}/assignment", json={"shift": "tarde", "zone_sector": "Ciudad y Campo"})
    assert second.json()["zone_sector"] == "Ciudad y Campo"
    with TestingSessionLocal() as db:
        rows = db.scalar(select(func.count()).select_from(StaffAssignment).where(StaffAssignment.user_id == sid))
        assert rows == 1


def test_assignment_accepts_spanish_spelling(client):
    sid = client.post(f"{G}/staff", json=_staff("OPERARIO", "op@eco.pe")).json()["id"]
    r = client.put(f"{G}/staff/{sid}/assignment", json={"shift": "Mañana", "zone_sector": "Planta"})
    assert r.json()["shift"] == "MANANA" and r.json()["assigned_by_id"] == 9999


def test_assignment_rejected_for_coordinator(client):
    cid = client.post(f"{G}/staff", json=_staff("COORDINADOR", "coord@eco.pe")).json()["id"]
    r = client.put(f"{G}/staff/{cid}/assignment", json={"shift": "TARDE", "zone_sector": "Rímac"})
    assert r.status_code == 403


def test_assignment_unknown_shift_is_422(client):
    sid = client.post(f"{G}/staff", json=_staff("OPERARIO", "op@eco.pe")).json()["id"]
    r = client.put(f"{G}/staff/{sid}/assignment", json={"shift": "MADRUGADA", "zone_sector": "Rímac"})
    assert r.status_code == 422


def test_list_includes_assignment(supervisor):
    sid = supervisor.post(f"{G}/staff", json=_staff("CONDUCTOR", "chofer@eco.pe")).json()["id"]
    supervisor.put(f"{G}/staff/{sid}/assignment", json={"shift": "TARDE", "zone_sector": "Rímac Centro"})
    listed = {s["id"]: s for s in supervisor.get(f"{G}/staff").json()}
    assert listed[sid]["assignment"]["shift"] == "TARDE"
    assert listed[sid]["assignment"]["zone_sector"] == "Rímac Centro"
    assert "password" not in str(listed) and "hash" not in str(listed)


# ------------------------------------------------- políticas siguen cerradas
def test_opening_staff_did_not_open_policies(supervisor):
    assert supervisor.get(f"{G}/policies").status_code == 403
    assert supervisor.post(f"{G}/policies/multipliers",
                           json={"material_type": "X1", "points_per_kg": 1}).status_code == 403
