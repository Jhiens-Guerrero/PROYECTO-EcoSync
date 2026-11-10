"""Unitarias de AuthService con un repositorio *mock* (sin base de datos)."""
from unittest.mock import MagicMock, create_autospec

import pytest

from app.core.security import hash_password, verify_password
from app.modules.auth.models import User, UserRole
from app.modules.auth.repository import IUserRepository
from app.modules.auth.schemas import CitizenRegisterInput, LoginInput
from app.modules.auth.service import (
    AuthService,
    EmailAlreadyRegisteredError,
    InvalidCredentialsError,
    InvalidRoleError,
)


@pytest.fixture
def repo():
    r = create_autospec(IUserRepository, instance=True)
    r.save.side_effect = lambda u: setattr(u, "id", u.id or 1) or u
    return r


def _user(role=UserRole.CIUDADANO, password="Clave1234", active=True, legacy=False):
    import hashlib

    pwd_hash = hashlib.sha256(password.encode()).hexdigest() if legacy else hash_password(password)
    return User(id=5, full_name="Ana", email="ana@eco.pe", password_hash=pwd_hash,
                role=role.value, zone_sector="Rímac Centro", eco_points_balance=12, is_active=active)


def test_register_hashes_password_and_forces_citizen_role(repo):
    repo.find_by_email.return_value = None
    out = AuthService(repo).register_citizen(
        CitizenRegisterInput(full_name="Ana Pérez", email="ANA@eco.pe", password="Clave1234")
    )
    saved: User = repo.save.call_args.args[0]
    assert saved.email == "ana@eco.pe"
    assert saved.role == "CIUDADANO"
    assert saved.password_hash != "Clave1234" and verify_password("Clave1234", saved.password_hash)
    assert out.role == UserRole.CIUDADANO


def test_register_duplicate_email(repo):
    repo.find_by_email.return_value = _user()
    with pytest.raises(EmailAlreadyRegisteredError):
        AuthService(repo).register_citizen(
            CitizenRegisterInput(full_name="Ana Pérez", email="ana@eco.pe", password="Clave1234")
        )
    repo.save.assert_not_called()


def test_login_success_returns_token(repo):
    repo.find_by_email.return_value = _user()
    out = AuthService(repo).login(LoginInput(email="ana@eco.pe", password="Clave1234"))
    assert out.access_token and out.eco_points == 12 and out.role == UserRole.CIUDADANO


@pytest.mark.parametrize("found,pwd", [(None, "Clave1234"), ("user", "mala")])
def test_login_invalid_credentials(repo, found, pwd):
    repo.find_by_email.return_value = _user() if found else None
    with pytest.raises(InvalidCredentialsError):
        AuthService(repo).login(LoginInput(email="ana@eco.pe", password=pwd))


def test_login_inactive_user(repo):
    repo.find_by_email.return_value = _user(active=False)
    with pytest.raises(InvalidCredentialsError):
        AuthService(repo).login(LoginInput(email="ana@eco.pe", password="Clave1234"))


def test_login_wrong_expected_role(repo):
    repo.find_by_email.return_value = _user()
    with pytest.raises(InvalidRoleError) as exc:
        AuthService(repo).login(
            LoginInput(email="ana@eco.pe", password="Clave1234", expected_role=UserRole.ADMIN)
        )
    assert exc.value.expected_role == UserRole.ADMIN


def test_legacy_hash_is_upgraded_on_successful_login(repo):
    user = _user(legacy=True)
    repo.find_by_email.return_value = user
    AuthService(repo).login(LoginInput(email="ana@eco.pe", password="Clave1234"))
    assert len(user.password_hash) == 60  # bcrypt
    repo.save.assert_called_once_with(user)


def test_issue_token(repo):
    repo.find_by_email.return_value = _user(role=UserRole.ADMIN)
    from app.core.security import decode_access_token

    claims = decode_access_token(AuthService(repo).issue_token("ana@eco.pe", "Clave1234"))
    assert claims["role"] == "ADMIN" and claims["sub"] == "5"
