from app.modules.auth.models import User, UserRole
from app.modules.governance.models import SystemParameterPolicy
from app.modules.governance.seed import seed_admin, seed_policies
from tests.integration.conftest import TestingSessionLocal, token_for

G = "/api/v1/governance"
C = "/api/v1/containers"
STAFF = {"full_name": "Eva Ruiz", "email": "eva@eco.pe", "password": "Clave1234", "role": "SUPERVISOR"}


def test_policies_listing_and_update(client):
    with TestingSessionLocal() as db:
        seed_policies(db)
    data = client.get(f"{G}/policies").json()
    assert {m["material_type"] for m in data["material_multipliers"]} >= {"PLASTICO", "METAL"}
    r = client.put(f"{G}/policies/parameters/DEFAULT_CONTAINER_REPORT_THRESHOLD",
                   json={"param_value": 5, "description": "umbral nuevo", "unit": "reportes"})
    assert r.status_code == 200 and r.json()["param_value"] == 5


def test_hot_threshold_update_changes_container_behaviour(client):
    """RF-018: el umbral editado en gobernanza SÍ gobierna el estado LLENO."""
    client.put(f"{G}/policies/parameters/DEFAULT_CONTAINER_REPORT_THRESHOLD",
               json={"param_value": 2, "description": "umbral dos"})
    cid = client.post(f"{C}/", json={"code": "HOT-1", "name": "n", "address": "a",
                                      "latitude": -12.0365, "longitude": -77.0241}).json()["id"]
    first = client.post(f"{C}/{cid}/report-full", headers=token_for(10)).json()
    second = client.post(f"{C}/{cid}/report-full", headers=token_for(11)).json()
    assert first["current_status"] == "DISPONIBLE"
    assert second["current_status"] == "LLENO" and second["threshold_required"] == 2


def test_multiplier_create_then_update(client):
    body = {"material_type": "carton", "points_per_kg": 4}
    assert client.post(f"{G}/policies/multipliers", json=body).json()["material_type"] == "CARTON"
    r = client.post(f"{G}/policies/multipliers", json={**body, "points_per_kg": 9})
    assert r.json()["points_per_kg"] == 9
    assert len(client.get(f"{G}/policies").json()["material_multipliers"]) == 1


def test_multiplier_validation(client):
    assert client.post(f"{G}/policies/multipliers",
                       json={"material_type": "X1", "points_per_kg": -1}).status_code == 422


def test_staff_creation_never_leaks_hash(client):
    r = client.post(f"{G}/staff", json=STAFF)
    assert r.status_code == 201
    assert "password" not in r.text and "hash" not in r.text
    listing = client.get(f"{G}/staff")
    assert "hash" not in listing.text and len(listing.json()) == 1


def test_staff_cannot_be_created_as_admin(client):
    assert client.post(f"{G}/staff", json={**STAFF, "role": "ADMIN"}).status_code == 422


def test_staff_validation_and_duplicates(client):
    assert client.post(f"{G}/staff", json={**STAFF, "password": "x"}).status_code == 422
    assert client.post(f"{G}/staff", json={**STAFF, "email": "malo"}).status_code == 422
    assert client.post(f"{G}/staff", json=STAFF).status_code == 201
    assert client.post(f"{G}/staff", json=STAFF).status_code == 409


def test_deactivated_staff_cannot_login(client, anon):
    sid = client.post(f"{G}/staff", json=STAFF).json()["id"]
    assert anon.post("/api/v1/auth/login", json={"email": "eva@eco.pe", "password": "Clave1234"}).status_code == 200
    assert client.delete(f"{G}/staff/{sid}").status_code == 200
    assert anon.post("/api/v1/auth/login", json={"email": "eva@eco.pe", "password": "Clave1234"}).status_code == 401


def test_deactivate_unknown_or_non_staff_is_404(client, make_user):
    citizen_id, *_ = make_user(UserRole.CIUDADANO)
    assert client.delete(f"{G}/staff/999999").status_code == 404
    assert client.delete(f"{G}/staff/{citizen_id}").status_code == 404  # no se puede desactivar a un ciudadano/admin aquí


def test_seed_is_idempotent_and_creates_admin_from_env(monkeypatch):
    monkeypatch.setenv("ADMIN_EMAIL", "Root@Eco.pe")
    monkeypatch.setenv("ADMIN_PASSWORD", "Clave1234")
    with TestingSessionLocal() as db:
        seed_policies(db)
        seed_policies(db)
        assert db.query(SystemParameterPolicy).count() == 1
        assert seed_admin(db) is True
        assert seed_admin(db) is False
        admin = db.query(User).one()
        assert admin.role == "ADMIN" and admin.email == "root@eco.pe"


def test_seed_admin_skipped_without_env(monkeypatch):
    # Variables vacías tienen prioridad sobre cualquier .env local.
    monkeypatch.setenv("ADMIN_EMAIL", "")
    monkeypatch.setenv("ADMIN_PASSWORD", "")
    with TestingSessionLocal() as db:
        assert seed_admin(db) is False
