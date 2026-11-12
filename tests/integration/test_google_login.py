"""Integración del inicio de sesión con Google (RF-001).

El intercambio del código se simula parcheando ``google.exchange_code``: lo que
se prueba es el comportamiento de la API —códigos de estado, creación de la
cuenta, exclusión del personal, rate limit—, no el servicio de Google.
"""
from unittest.mock import patch

import pytest

from app.modules.auth import google
from app.modules.auth.models import User, UserRole
from tests.integration.conftest import TestingSessionLocal

BASE = "/api/v1/auth/google"

IDENTITY = google.GoogleIdentity(
    email="ana@gmail.com", full_name="Ana Ríos", subject="1234567890"
)


@pytest.fixture
def configured():
    """Simula un entorno con credenciales de Google presentes."""
    with patch.object(google, "is_configured", return_value=True):
        yield


# --------------------------------------------------------------- authorize
def test_authorize_returns_503_without_configuration(anon):
    with patch.object(google, "is_configured", return_value=False):
        assert anon.get(f"{BASE}/authorize").status_code == 503


def test_authorize_returns_the_url_and_the_state(anon, configured):
    with patch.object(
        google, "build_authorization_url", return_value="https://accounts.google.com/o/x"
    ):
        body = anon.get(f"{BASE}/authorize").json()

    assert body["authorization_url"].startswith("https://accounts.google.com/")
    assert len(body["state"]) >= 32


def test_two_authorize_calls_return_different_states(anon, configured):
    with patch.object(google, "build_authorization_url", return_value="https://x/y"):
        first = anon.get(f"{BASE}/authorize").json()["state"]
        second = anon.get(f"{BASE}/authorize").json()["state"]
    assert first != second


# ---------------------------------------------------------------- callback
def test_callback_creates_a_citizen_and_returns_a_session(anon):
    with patch.object(google, "exchange_code", return_value=IDENTITY):
        response = anon.post(f"{BASE}/callback", json={"code": "codigo-de-google"})

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["role"] == "CIUDADANO"
    assert body["full_name"] == "Ana Ríos"
    assert body["access_token"]

    with TestingSessionLocal() as db:
        user = db.query(User).one()
    assert user.email == "ana@gmail.com"
    assert user.role == "CIUDADANO"
    assert user.password_hash.startswith("$2")  # hash inutilizable, no vacío


def test_the_token_works_against_a_protected_endpoint(anon):
    with patch.object(google, "exchange_code", return_value=IDENTITY):
        token = anon.post(f"{BASE}/callback", json={"code": "codigo"}).json()["access_token"]

    me = anon.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200
    assert me.json()["email"] == "ana@gmail.com"


def test_logging_in_twice_does_not_duplicate_the_account(anon):
    with patch.object(google, "exchange_code", return_value=IDENTITY):
        first = anon.post(f"{BASE}/callback", json={"code": "codigo-1"}).json()
        second = anon.post(f"{BASE}/callback", json={"code": "codigo-2"}).json()

    assert first["user_id"] == second["user_id"]
    with TestingSessionLocal() as db:
        assert db.query(User).count() == 1


def test_an_existing_citizen_keeps_their_points(anon, make_user):
    citizen_id, _, _ = make_user(UserRole.CIUDADANO, email="ana@gmail.com")
    with TestingSessionLocal() as db:
        db.get(User, citizen_id).eco_points_balance = 150
        db.commit()

    with patch.object(google, "exchange_code", return_value=IDENTITY):
        body = anon.post(f"{BASE}/callback", json={"code": "codigo"}).json()

    assert body["user_id"] == citizen_id
    assert body["eco_points"] == 150


@pytest.mark.parametrize(
    "role", ["ADMIN", "CONDUCTOR", "OPERARIO", "COORDINADOR", "SUPERVISOR"]
)
def test_staff_gets_403_and_a_clear_message(anon, make_user, role):
    make_user(UserRole(role), email="ana@gmail.com")

    with patch.object(google, "exchange_code", return_value=IDENTITY):
        response = anon.post(f"{BASE}/callback", json={"code": "codigo"})

    assert response.status_code == 403
    assert "credenciales asignadas" in response.json()["detail"]


def test_a_deactivated_account_gets_401(anon, make_user):
    make_user(UserRole.CIUDADANO, email="ana@gmail.com", active=False)
    with patch.object(google, "exchange_code", return_value=IDENTITY):
        assert anon.post(f"{BASE}/callback", json={"code": "codigo"}).status_code == 401


def test_an_invalid_code_gets_401(anon):
    with patch.object(
        google, "exchange_code", side_effect=google.GoogleOAuthError("código inválido")
    ):
        assert anon.post(f"{BASE}/callback", json={"code": "codigo-malo"}).status_code == 401


def test_callback_returns_503_without_configuration(anon):
    with patch.object(
        google, "exchange_code", side_effect=google.GoogleOAuthNotConfiguredError
    ):
        assert anon.post(f"{BASE}/callback", json={"code": "codigo"}).status_code == 503


def test_a_too_short_code_is_rejected_by_the_schema(anon):
    assert anon.post(f"{BASE}/callback", json={"code": "abc"}).status_code == 422
    assert anon.post(f"{BASE}/callback", json={}).status_code == 422


def test_the_callback_is_rate_limited(anon):
    """Sin rate limit este endpoint sería una vía abierta para forzar códigos."""
    with patch.object(
        google, "exchange_code", side_effect=google.GoogleOAuthError("inválido")
    ):
        codes = [anon.post(f"{BASE}/callback", json={"code": f"codigo-{i}"}).status_code
                 for i in range(8)]
    assert 429 in codes


def test_the_identity_never_comes_from_the_request_body(anon):
    """El cuerpo solo admite ``code``: un correo enviado ahí debe ignorarse."""
    with patch.object(google, "exchange_code", return_value=IDENTITY):
        body = anon.post(
            f"{BASE}/callback",
            json={"code": "codigo", "email": "atacante@evil.com", "role": "ADMIN"},
        ).json()

    assert body["role"] == "CIUDADANO"
    with TestingSessionLocal() as db:
        assert db.query(User).one().email == "ana@gmail.com"
