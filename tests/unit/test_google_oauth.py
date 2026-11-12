"""Pruebas unitarias del inicio de sesión con Google (RF-001).

Ninguna sale a la red: el intercambio del código y la verificación del
``id_token`` se simulan, y lo que se comprueba son las reglas de seguridad
—que la identidad venga del token y no del cliente, que el personal no entre
por esta vía, que el rol se fuerce a CIUDADANO—, que es donde están los
errores que importan.
"""
from unittest.mock import create_autospec, patch
from urllib.parse import parse_qs, urlparse

import pytest

from app.modules.auth import google
from app.modules.auth.models import User, UserRole
from app.modules.auth.repository import IUserRepository
from app.modules.auth.service import (
    AuthService,
    InvalidCredentialsError,
    StaffMustUseCredentialsError,
)

IDENTITY = google.GoogleIdentity(
    email="ana@gmail.com", full_name="Ana Ríos", subject="1234567890"
)


@pytest.fixture
def repo():
    r = create_autospec(IUserRepository, instance=True)
    r.save.side_effect = lambda u: setattr(u, "id", u.id or 1) or u
    return r


def _settings(client_id="cid.apps.googleusercontent.com", secret="sec", redirect="http://x/cb"):
    """Doble de ``Settings`` con solo lo que el módulo de Google consulta."""
    from types import SimpleNamespace

    return SimpleNamespace(
        GOOGLE_CLIENT_ID=client_id,
        GOOGLE_CLIENT_SECRET=secret,
        GOOGLE_REDIRECT_URI=redirect,
    )


# ------------------------------------------------------------ configuración
def test_is_configured_requires_both_id_and_secret():
    with patch.object(google, "get_settings", return_value=_settings()):
        assert google.is_configured() is True
    with patch.object(google, "get_settings", return_value=_settings(client_id="")):
        assert google.is_configured() is False
    with patch.object(google, "get_settings", return_value=_settings(secret="")):
        assert google.is_configured() is False


def test_authorization_url_fails_without_configuration():
    with patch.object(google, "get_settings", return_value=_settings(client_id="")):
        with pytest.raises(google.GoogleOAuthNotConfiguredError):
            google.build_authorization_url("estado")


def test_exchange_code_fails_without_configuration():
    with patch.object(google, "get_settings", return_value=_settings(secret="")):
        with pytest.raises(google.GoogleOAuthNotConfiguredError):
            google.exchange_code("codigo")


# -------------------------------------------------------------- state y URL
def test_state_is_random_and_long_enough():
    primero, segundo = google.new_state(), google.new_state()
    assert primero != segundo
    assert len(primero) >= 32  # 32 bytes en base64url: no adivinable


def test_authorization_url_carries_the_expected_parameters():
    with patch.object(google, "get_settings", return_value=_settings()):
        url = google.build_authorization_url("mi-estado")

    parsed = urlparse(url)
    params = parse_qs(parsed.query)

    assert f"{parsed.scheme}://{parsed.netloc}{parsed.path}" == google.AUTHORIZATION_ENDPOINT
    assert params["client_id"] == ["cid.apps.googleusercontent.com"]
    assert params["redirect_uri"] == ["http://x/cb"]
    assert params["response_type"] == ["code"]
    assert params["state"] == ["mi-estado"]
    assert set(params["scope"][0].split()) == set(google.SCOPES)


# ------------------------------------------------------- claims → identidad
def _claims(**overrides):
    base = {
        "sub": "1234567890",
        "email": "Ana@Gmail.com",
        "email_verified": True,
        "name": "Ana Ríos",
        "iss": "https://accounts.google.com",
    }
    base.update(overrides)
    return base


def test_identity_normalises_the_email():
    identity = google.identity_from_claims(_claims())
    assert identity.email == "ana@gmail.com"
    assert identity.full_name == "Ana Ríos"
    assert identity.subject == "1234567890"


def test_identity_requires_a_verified_email():
    """Un correo no verificado permitiría apropiarse de la cuenta de otro."""
    with pytest.raises(google.GoogleOAuthError):
        google.identity_from_claims(_claims(email_verified=False))
    with pytest.raises(google.GoogleOAuthError):
        google.identity_from_claims(_claims(email_verified=None))


def test_identity_requires_an_email():
    with pytest.raises(google.GoogleOAuthError):
        google.identity_from_claims(_claims(email=""))


def test_identity_falls_back_to_the_email_when_there_is_no_name():
    identity = google.identity_from_claims(_claims(name=None))
    assert identity.full_name == "ana"


def test_identity_truncates_a_very_long_name():
    identity = google.identity_from_claims(_claims(name="N" * 400))
    assert len(identity.full_name) == 120  # cabe en User.full_name


# ------------------------------------------------- intercambio del código
def test_exchange_rejects_a_response_without_id_token():
    class FakeResponse:
        def raise_for_status(self):
            return None

        def json(self):
            return {"access_token": "solo-esto"}

    with patch.object(google, "get_settings", return_value=_settings()):
        with patch("httpx.post", return_value=FakeResponse()):
            with pytest.raises(google.GoogleOAuthError, match="id_token"):
                google.exchange_code("codigo")


def test_exchange_hides_the_internal_error_from_the_client():
    """El detalle podría contener el client_secret: no debe salir al cliente."""
    with patch.object(google, "get_settings", return_value=_settings()):
        with patch("httpx.post", side_effect=RuntimeError("secreto=abc123")):
            with pytest.raises(google.GoogleOAuthError) as exc:
                google.exchange_code("codigo")
    assert "abc123" not in str(exc.value)


def test_exchange_returns_the_identity_from_the_verified_token():
    class FakeResponse:
        def raise_for_status(self):
            return None

        def json(self):
            return {"id_token": "jwt-de-prueba"}

    with patch.object(google, "get_settings", return_value=_settings()):
        with patch("httpx.post", return_value=FakeResponse()):
            with patch.object(google, "_decode_id_token", return_value=_claims()):
                identity = google.exchange_code("codigo")
    assert identity.email == "ana@gmail.com"


# --------------------------------------------------- AuthService + Google
def test_first_google_login_creates_a_citizen(repo):
    repo.find_by_email.return_value = None

    out = AuthService(repo).login_with_google(IDENTITY)

    created: User = repo.save.call_args.args[0]
    assert created.email == "ana@gmail.com"
    assert created.role == "CIUDADANO"  # el proveedor externo no decide el rol
    assert out.role == UserRole.CIUDADANO
    assert out.access_token


def test_the_created_account_gets_an_unusable_password(repo):
    """Sin esto, una cuenta creada por Google quedaría sin contraseña válida."""
    from app.core.security import verify_password

    repo.find_by_email.return_value = None
    AuthService(repo).login_with_google(IDENTITY)
    created: User = repo.save.call_args.args[0]

    assert created.password_hash.startswith("$2")
    assert not verify_password("", created.password_hash)
    assert not verify_password("Clave1234", created.password_hash)


def test_second_google_login_reuses_the_account(repo):
    existing = User(id=5, full_name="Ana Ríos", email="ana@gmail.com",
                    password_hash="$2b$12$" + "x" * 53, role=UserRole.CIUDADANO.value,
                    zone_sector="Rímac Centro", eco_points_balance=40, is_active=True)
    repo.find_by_email.return_value = existing

    out = AuthService(repo).login_with_google(IDENTITY)

    repo.save.assert_not_called()
    assert out.user_id == 5 and out.eco_points == 40


@pytest.mark.parametrize(
    "role", [UserRole.ADMIN, UserRole.CONDUCTOR, UserRole.OPERARIO,
             UserRole.COORDINADOR, UserRole.SUPERVISOR]
)
def test_staff_accounts_cannot_log_in_with_google(repo, role):
    """RF-008 y RF-013: el personal entra solo con credenciales asignadas.

    Y además cierra una escalada real: quien controle el buzón de Google
    asociado a una cuenta de ADMIN entraría como ADMIN sin su contraseña.
    """
    repo.find_by_email.return_value = User(
        id=9, full_name="Admin", email="ana@gmail.com",
        password_hash="$2b$12$" + "x" * 53, role=role.value,
        zone_sector="Rímac Centro", eco_points_balance=0, is_active=True,
    )
    with pytest.raises(StaffMustUseCredentialsError):
        AuthService(repo).login_with_google(IDENTITY)
    repo.save.assert_not_called()


def test_a_deactivated_account_cannot_log_in_with_google(repo):
    repo.find_by_email.return_value = User(
        id=5, full_name="Ana", email="ana@gmail.com",
        password_hash="$2b$12$" + "x" * 53, role=UserRole.CIUDADANO.value,
        zone_sector="Rímac Centro", eco_points_balance=0, is_active=False,
    )
    with pytest.raises(InvalidCredentialsError):
        AuthService(repo).login_with_google(IDENTITY)
