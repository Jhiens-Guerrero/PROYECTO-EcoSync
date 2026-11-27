"""Pruebas de integración del ciclo completo: depósito → validación → puntos.

Las tablas se truncan antes de cada prueba (ver ``conftest.clean_database``), así
que los multiplicadores de material se siembran explícitamente en cada caso en
lugar de depender del arranque de la aplicación.
"""
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.modules.auth.models import User, UserRole
from app.modules.drop_and_go.models import STATUS_PROCESSED, STATUS_REJECTED
from app.modules.governance.seed import seed_policies
from app.modules.rewards.models import PointsTransaction
from tests.integration.conftest import TestingSessionLocal, token_for

P = "/api/v1/plant"
RW = "/api/v1/rewards"
C = "/api/v1/containers"
D = "/api/v1/drop-and-go"

CONTAINER = {
    "code": "CONT-PLANT-01",
    "name": "Acopio de prueba",
    "address": "Jr. Trujillo cdra. 4",
    "latitude": -12.0365,
    "longitude": -77.0241,
}


@pytest.fixture(autouse=True)
def multipliers():
    """PLASTICO=5 pts/kg (1.45 kg CO₂), PAPEL=3, VIDRIO=2, METAL=8."""
    with TestingSessionLocal() as db:
        seed_policies(db)


@pytest.fixture
def operator(make_user):
    _, _, headers = make_user(UserRole.OPERARIO, email="operario@eco.pe")
    return TestClient(app, headers=headers)


@pytest.fixture
def citizen(make_user):
    citizen_id, _, headers = make_user(UserRole.CIUDADANO, email="ciudadana@eco.pe")
    return citizen_id, TestClient(app, headers=headers)


@pytest.fixture
def package(client, citizen):
    """Contenedor + solicitud Drop & Go lista para validarse en planta."""
    assert client.post(f"{C}/", json=CONTAINER).status_code == 201
    _, api = citizen
    response = api.post(
        f"{D}/requests",
        json={
            "container_code": CONTAINER["code"],
            "material_type": "PLASTICO",
            "weight_range_declared": "5-10kg",
            "zone_sector": "Rímac Centro",
        },
    )
    assert response.status_code == 201, response.text
    return response.json()["package_code"]


def _balance(citizen_id: int) -> int:
    with TestingSessionLocal() as db:
        return db.get(User, citizen_id).eco_points_balance


# ------------------------------------------------------------------ RF-014
def test_operator_identifies_the_package_by_its_code(operator, package, citizen):
    citizen_id, _ = citizen
    body = operator.get(f"{P}/packages/{package}").json()

    assert body["package_code"] == package
    assert body["citizen_id"] == citizen_id
    assert body["citizen_name"] == "Usuario CIUDADANO"
    assert body["material_type_declared"] == "PLASTICO"
    assert body["can_be_validated"] is True
    assert "PLASTICO" in body["available_materials"]


def test_lookup_of_an_unknown_package_is_404(operator):
    assert operator.get(f"{P}/packages/ECO-2026-ZZZZ").status_code == 404


def test_lookup_is_case_insensitive(operator, package):
    assert operator.get(f"{P}/packages/{package.lower()}").status_code == 200


# --------------------------------------------------------- RF-015 / RF-016
def test_validating_a_package_credits_the_citizen(operator, package, citizen):
    citizen_id, citizen_api = citizen

    response = operator.post(
        f"{P}/packages/{package}/validate",
        json={"rejected": False, "weight_kg": 7.4, "material_type": "PLASTICO"},
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["status"] == STATUS_PROCESSED
    assert body["points_awarded"] == 37  # 7.4 kg × 5 pts/kg = 37
    assert body["co2_saved_kg"] == pytest.approx(10.73)
    assert body["new_balance"] == 37
    assert _balance(citizen_id) == 37

    # El ciudadano ve el movimiento en su billetera (RF-005).
    wallet = citizen_api.get(f"{RW}/wallet").json()
    assert wallet["eco_points_balance"] == 37
    assert wallet["total_credited"] == 37
    assert wallet["total_weight_kg"] == pytest.approx(7.4)
    assert len(wallet["transactions"]) == 1
    assert wallet["transactions"][0]["package_code"] == package


def test_operator_can_correct_the_material_and_points_follow(operator, package):
    """El ciudadano declaró PLASTICO (5 pts/kg); el operario corrige a PAPEL (3)."""
    body = operator.post(
        f"{P}/packages/{package}/validate",
        json={"rejected": False, "weight_kg": 10.0, "material_type": "PAPEL"},
    ).json()

    assert body["points_awarded"] == 30
    assert body["material_type_confirmed"] == "PAPEL"


def test_rejected_package_closes_with_zero_points_and_no_penalty(
    operator, package, citizen
):
    citizen_id, _ = citizen
    body = operator.post(
        f"{P}/packages/{package}/validate",
        json={"rejected": True, "rejection_reason": "Contiene restos orgánicos"},
    ).json()

    assert body["status"] == STATUS_REJECTED
    assert body["points_awarded"] == 0
    assert body["new_balance"] == 0
    assert _balance(citizen_id) == 0  # sin penalización: el saldo no baja


def test_a_package_cannot_be_validated_twice(operator, package, citizen):
    citizen_id, _ = citizen
    payload = {"rejected": False, "weight_kg": 5.0, "material_type": "PLASTICO"}

    assert operator.post(f"{P}/packages/{package}/validate", json=payload).status_code == 200
    assert operator.post(f"{P}/packages/{package}/validate", json=payload).status_code == 409
    assert _balance(citizen_id) == 25  # se acreditó una sola vez

    with TestingSessionLocal() as db:
        rows = db.query(PointsTransaction).filter_by(package_code=package).all()
        assert len(rows) == 1


def test_an_unknown_material_does_not_close_the_package(operator, package, citizen):
    citizen_id, _ = citizen
    response = operator.post(
        f"{P}/packages/{package}/validate",
        json={"rejected": False, "weight_kg": 5.0, "material_type": "URANIO"},
    )

    assert response.status_code == 422
    assert _balance(citizen_id) == 0
    # El paquete debe seguir validable: la transacción se revirtió entera.
    assert operator.get(f"{P}/packages/{package}").json()["can_be_validated"] is True


def test_incoherent_payloads_are_rejected_by_the_schema(operator, package):
    assert operator.post(f"{P}/packages/{package}/validate", json={"rejected": False}).status_code == 422
    assert operator.post(f"{P}/packages/{package}/validate", json={"rejected": True}).status_code == 422
    assert operator.post(
        f"{P}/packages/{package}/validate",
        json={"rejected": False, "weight_kg": -2, "material_type": "PLASTICO"},
    ).status_code == 422


def test_quote_previews_points_without_persisting(operator, package, citizen):
    citizen_id, _ = citizen
    body = operator.get(f"{P}/quote", params={"material_type": "METAL", "weight_kg": 3.0}).json()

    assert body["points"] == 24  # 3 kg × 8 pts/kg
    assert _balance(citizen_id) == 0
    assert operator.get(f"{P}/packages/{package}").json()["can_be_validated"] is True


# ------------------------------------------------------------------ RF-005
def test_wallet_accumulates_several_packages(operator, client, citizen):
    citizen_id, citizen_api = citizen
    assert client.post(f"{C}/", json=CONTAINER).status_code == 201

    codes = []
    for material, weight in (("PLASTICO", 2.0), ("PAPEL", 4.0), ("METAL", 1.0)):
        created = citizen_api.post(
            f"{D}/requests",
            json={
                "container_code": CONTAINER["code"],
                "material_type": material,
                "weight_range_declared": "0-5kg",
                "zone_sector": "Rímac Centro",
            },
        ).json()
        codes.append((created["package_code"], material, weight))

    for code, material, weight in codes:
        operator.post(
            f"{P}/packages/{code}/validate",
            json={"rejected": False, "weight_kg": weight, "material_type": material},
        )

    wallet = citizen_api.get(f"{RW}/wallet").json()
    assert wallet["eco_points_balance"] == 10 + 12 + 8  # 30
    assert wallet["total_credited"] == 30
    assert wallet["total_redeemed"] == 0
    assert wallet["total_weight_kg"] == pytest.approx(7.0)
    assert len(wallet["transactions"]) == 3


def test_empty_wallet_is_well_formed(citizen):
    _, api = citizen
    wallet = api.get(f"{RW}/wallet").json()
    assert wallet["eco_points_balance"] == 0
    assert wallet["transactions"] == []
    assert wallet["total_co2_saved_kg"] == 0.0


def test_a_citizen_cannot_read_another_citizens_wallet(citizen, make_user):
    citizen_id, _ = citizen
    _, _, other = make_user(UserRole.CIUDADANO, email="otro.ciudadano@eco.pe")
    assert TestClient(app, headers=other).get(f"{RW}/wallet/{citizen_id}").status_code == 403


def test_a_supervisor_can_audit_any_wallet(citizen, make_user):
    citizen_id, _ = citizen
    _, _, sup = make_user(UserRole.SUPERVISOR, email="supervisor@eco.pe")
    assert TestClient(app, headers=sup).get(f"{RW}/wallet/{citizen_id}").status_code == 200


# ------------------------------------------------------------ autorización
PLANT_ENDPOINTS = [
    ("get", f"{P}/packages/ECO-2026-AB12", None),
    ("get", f"{P}/quote?material_type=PLASTICO&weight_kg=1", None),
    ("post", f"{P}/packages/ECO-2026-AB12/validate",
     {"rejected": False, "weight_kg": 1.0, "material_type": "PLASTICO"}),
]
PLANT_ALLOWED = {"OPERARIO", "ADMIN"}
ALL_ROLES = ["CIUDADANO", "ADMIN", "COORDINADOR", "SUPERVISOR", "OPERARIO", "CONDUCTOR"]


@pytest.mark.parametrize("method,url,body", PLANT_ENDPOINTS)
def test_plant_without_token_is_401(anon, method, url, body):
    assert anon.request(method.upper(), url, json=body).status_code == 401


@pytest.mark.parametrize("method,url,body", PLANT_ENDPOINTS)
def test_plant_forbidden_roles_get_403(anon, method, url, body):
    for role in ALL_ROLES:
        if role in PLANT_ALLOWED:
            continue
        response = anon.request(method.upper(), url, json=body, headers=token_for(1, role))
        assert response.status_code == 403, f"{role} en {method.upper()} {url}"


def test_wallet_requires_authentication(anon):
    assert anon.get(f"{RW}/wallet").status_code == 401
