import hashlib

from app.core.security import create_access_token, verify_password
from app.modules.auth.models import User, UserRole
from tests.integration.conftest import TestingSessionLocal

BASE = "/api/v1/auth"
REG = {"full_name": "Ana Pérez", "email": "ana@eco.pe", "password": "Clave1234"}


def test_register_success_and_password_is_bcrypt(anon):
    r = anon.post(f"{BASE}/register", json=REG)
    assert r.status_code == 201
    assert r.json()["role"] == "CIUDADANO"
    assert "password" not in r.text
    with TestingSessionLocal() as db:
        stored = db.query(User).one().password_hash
    assert stored.startswith("$2") and verify_password("Clave1234", stored)


def test_register_cannot_choose_role(anon):
    r = anon.post(f"{BASE}/register", json={**REG, "role": "ADMIN"})
    assert r.status_code == 201 and r.json()["role"] == "CIUDADANO"


def test_register_weak_password(anon):
    assert anon.post(f"{BASE}/register", json={**REG, "password": "123"}).status_code == 422


def test_register_invalid_email(anon):
    assert anon.post(f"{BASE}/register", json={**REG, "email": "no-es-correo"}).status_code == 422


def test_register_duplicate_email_case_insensitive(anon):
    assert anon.post(f"{BASE}/register", json=REG).status_code == 201
    assert anon.post(f"{BASE}/register", json={**REG, "email": "ANA@eco.pe"}).status_code == 409


def test_login_returns_jwt_and_profile(anon, make_user):
    make_user(UserRole.CIUDADANO, email="c@eco.pe")
    r = anon.post(f"{BASE}/login", json={"email": "c@eco.pe", "password": "Clave1234"})
    assert r.status_code == 200
    data = r.json()
    assert data["token_type"] == "bearer" and data["access_token"].count(".") == 2
    assert data["role"] == "CIUDADANO"


def test_login_failures_share_same_message(anon, make_user):
    make_user(UserRole.CIUDADANO, email="c@eco.pe")
    bad_pwd = anon.post(f"{BASE}/login", json={"email": "c@eco.pe", "password": "Otra12345"})
    no_user = anon.post(f"{BASE}/login", json={"email": "x@eco.pe", "password": "Clave1234"})
    assert bad_pwd.status_code == no_user.status_code == 401
    assert bad_pwd.json() == no_user.json()  # no revela si el correo existe


def test_login_inactive_user(anon, make_user):
    make_user(UserRole.CIUDADANO, email="c@eco.pe", active=False)
    assert anon.post(f"{BASE}/login", json={"email": "c@eco.pe", "password": "Clave1234"}).status_code == 401


def test_login_expected_role_mismatch(anon, make_user):
    make_user(UserRole.CIUDADANO, email="c@eco.pe")
    r = anon.post(f"{BASE}/login", json={"email": "c@eco.pe", "password": "Clave1234", "expected_role": "ADMIN"})
    assert r.status_code == 403


def test_oauth2_password_flow_and_bearer_access(anon, make_user):
    make_user(UserRole.CIUDADANO, email="c@eco.pe")
    r = anon.post(f"{BASE}/token", data={"username": "c@eco.pe", "password": "Clave1234"})
    assert r.status_code == 200
    token = r.json()["access_token"]
    me = anon.get(f"{BASE}/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200 and me.json()["email"] == "c@eco.pe"


def test_oauth2_token_bad_credentials(anon):
    r = anon.post(f"{BASE}/token", data={"username": "x@eco.pe", "password": "Clave1234"})
    assert r.status_code == 401 and r.headers["www-authenticate"] == "Bearer"


def test_me_requires_valid_token(anon):
    assert anon.get(f"{BASE}/me").status_code == 401
    assert anon.get(f"{BASE}/me", headers={"Authorization": "Bearer basura"}).status_code == 401
    expired = create_access_token(1, "CIUDADANO", expires_minutes=-5)
    assert anon.get(f"{BASE}/me", headers={"Authorization": f"Bearer {expired}"}).status_code == 401


def test_me_for_deleted_or_inactive_user(anon, make_user):
    uid, _, headers = make_user(UserRole.CIUDADANO, active=False)
    assert anon.get(f"{BASE}/me", headers=headers).status_code == 401
    assert anon.get(f"{BASE}/me", headers={"Authorization": f"Bearer {create_access_token(9999, 'CIUDADANO')}"}).status_code == 401


def test_login_rate_limit_blocks_brute_force(anon):
    codes = [
        anon.post(f"{BASE}/login", json={"email": "x@eco.pe", "password": "Clave1234"}).status_code
        for _ in range(7)
    ]
    assert codes[:5] == [401] * 5
    assert codes[5:] == [429, 429]


def test_legacy_sha256_account_logs_in_and_is_migrated(anon):
    with TestingSessionLocal() as db:
        db.add(User(full_name="Vieja", email="vieja@eco.pe", role="CIUDADANO",
                    password_hash=hashlib.sha256(b"Clave1234").hexdigest()))
        db.commit()
    r = anon.post(f"{BASE}/login", json={"email": "vieja@eco.pe", "password": "Clave1234"})
    assert r.status_code == 200
    with TestingSessionLocal() as db:
        assert db.query(User).one().password_hash.startswith("$2")
