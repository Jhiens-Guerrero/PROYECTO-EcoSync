"""Matriz de autorización: sin token = 401, rol incorrecto = 403 (OWASP A01)."""
import pytest

from tests.integration.conftest import token_for

C = "/api/v1/containers"
G = "/api/v1/governance"
D = "/api/v1/drop-and-go"
W = "/api/v1/waste-reports"
CAT = "/api/v1/catalog"

NEW_CONTAINER = {"code": "X-1", "name": "n", "address": "a", "latitude": -12.0365, "longitude": -77.0241}
UPDATE = {"name": "n", "address": "a", "latitude": -12.0365, "longitude": -77.0241, "capacity_kg": 10}
STAFF = {"full_name": "Eva Ruiz", "email": "eva@eco.pe", "password": "Clave1234", "role": "SUPERVISOR"}
STAFF_UPDATE = {"full_name": "Eva Ruiz", "email": "eva@eco.pe", "zone_sector": "Rímac Centro"}
PARAM = {"param_value": 3, "description": "umbral de prueba"}
DNG = {"container_code": "C-1", "material_type": "PLASTICO", "weight_range_declared": "5-10kg"}
REWARD = {"name": "Cupón", "category": "OTRO", "points_cost": 10}
REWARD_UPDATE = {"category": "OTRO", "points_cost": 10}
WASTE = {"description": "Desmonte", "photo_evidence_url": "/x.jpg", "address_reference": "Jr. X",
         "latitude": -12.03, "longitude": -77.03}

# (método, url, cuerpo, roles permitidos)
PROTECTED = [
    ("post", f"{C}/", NEW_CONTAINER, {"ADMIN", "COORDINADOR"}),
    ("put", f"{C}/1", UPDATE, {"ADMIN", "COORDINADOR"}),
    ("delete", f"{C}/1", None, {"ADMIN", "COORDINADOR"}),
    ("post", f"{C}/1/reactivate", None, {"ADMIN", "COORDINADOR"}),
    ("get", f"{G}/policies", None, {"ADMIN"}),
    ("put", f"{G}/policies/parameters/K", PARAM, {"ADMIN"}),
    ("post", f"{G}/policies/multipliers", {"material_type": "X1", "points_per_kg": 1}, {"ADMIN"}),
    # Integrante 3 (RF-022): antes {"ADMIN"}; el SUPERVISOR gestiona su personal de campo.
    # El alcance fino (qué roles ve/gestiona cada uno) se prueba en test_governance_staff.py.
    ("post", f"{G}/staff", STAFF, {"ADMIN", "SUPERVISOR"}),
    ("get", f"{G}/staff", None, {"ADMIN", "SUPERVISOR"}),
    ("delete", f"{G}/staff/1", None, {"ADMIN", "SUPERVISOR"}),
    ("put", f"{G}/staff/1", STAFF_UPDATE, {"ADMIN", "SUPERVISOR"}),
    ("put", f"{G}/staff/1/password", {"new_password": "Nueva1234"}, {"ADMIN", "SUPERVISOR"}),
    ("put", f"{G}/staff/1/assignment", {"shift": "TARDE", "zone_sector": "Rímac"}, {"ADMIN", "SUPERVISOR"}),
    ("post", f"{D}/containers/C-1/empty", None, {"ADMIN", "COORDINADOR", "OPERARIO", "CONDUCTOR"}),
    ("post", f"{D}/sectors/Rimac/announce-arrival", None, {"ADMIN", "COORDINADOR", "CONDUCTOR"}),
    ("post", f"{D}/requests", DNG, {"CIUDADANO"}),
    ("post", f"{W}/", WASTE, {"CIUDADANO"}),
    ("get", f"{W}/pending", None, {"ADMIN", "COORDINADOR", "SUPERVISOR"}),
    # Integrante 3 — catálogo (RF-020): gestión ADMIN + COORDINADOR
    ("get", f"{CAT}/rewards", None, {"ADMIN", "COORDINADOR"}),
    ("post", f"{CAT}/rewards", REWARD, {"ADMIN", "COORDINADOR"}),
    ("put", f"{CAT}/rewards/1", REWARD_UPDATE, {"ADMIN", "COORDINADOR"}),
    ("delete", f"{CAT}/rewards/1", None, {"ADMIN", "COORDINADOR"}),
    ("get", f"{CAT}/redemptions", None, {"ADMIN", "COORDINADOR"}),
    ("post", f"{CAT}/redemptions/1/deliver", None, {"ADMIN", "COORDINADOR"}),
    ("post", f"{CAT}/redemptions/1/cancel", None, {"ADMIN", "COORDINADOR"}),
    # Integrante 3 — canje (RF-006): solo el ciudadano, identificado por el token
    ("get", f"{CAT}/me", None, {"CIUDADANO"}),
    ("post", f"{CAT}/rewards/1/redeem", None, {"CIUDADANO"}),
    ("get", f"{CAT}/redemptions/me", None, {"CIUDADANO"}),
    # Integrante 3 — panel (RF-019). La bandeja (RF-012) admite a cualquier autenticado:
    # no hay rol prohibido, así que se prueba solo con 401 en test_notifications.py.
    ("get", "/api/v1/dashboard/metrics", None, {"ADMIN", "COORDINADOR", "SUPERVISOR"}),
    ("post", f"{C}/1/report-full", None,
     {"CIUDADANO", "ADMIN", "COORDINADOR", "SUPERVISOR", "OPERARIO", "CONDUCTOR"}),
]
ALL_ROLES = ["CIUDADANO", "ADMIN", "COORDINADOR", "SUPERVISOR", "OPERARIO", "CONDUCTOR"]


@pytest.mark.parametrize("method,url,body,_", PROTECTED)
def test_no_token_is_401(anon, method, url, body, _):
    assert anon.request(method.upper(), url, json=body).status_code == 401


@pytest.mark.parametrize("method,url,body,allowed", PROTECTED)
def test_forbidden_roles_get_403(anon, method, url, body, allowed):
    for role in ALL_ROLES:
        if role in allowed:
            continue
        r = anon.request(method.upper(), url, json=body, headers=token_for(1, role))
        assert r.status_code == 403, f"{role} en {method.upper()} {url}"


def test_public_endpoints_stay_public(anon):
    assert anon.get(f"{C}/").status_code == 200
    assert anon.get(f"{C}/nearby").status_code == 200
    assert anon.get("/health").json() == {"status": "ok"}
