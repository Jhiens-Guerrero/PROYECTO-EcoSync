"""Pruebas unitarias del núcleo de seguridad (escritas antes de la implementación: TDD)."""
import time

import jwt
import pytest

from app.core import security
from app.core.rate_limit import RateLimiter, RateLimitExceeded


def test_hash_is_salted_and_verifiable():
    h1 = security.hash_password("Clave1234")
    h2 = security.hash_password("Clave1234")
    assert h1 != h2  # sal distinta en cada hash
    assert security.verify_password("Clave1234", h1)
    assert not security.verify_password("otra", h1)


def test_legacy_sha256_hash_still_verifies_and_needs_rehash():
    import hashlib

    legacy = hashlib.sha256(b"Clave1234").hexdigest()
    assert security.verify_password("Clave1234", legacy)
    assert security.needs_rehash(legacy)
    assert not security.needs_rehash(security.hash_password("Clave1234"))


@pytest.mark.parametrize("pwd", ["corta1", "sinnumeros", "12345678"])
def test_weak_passwords_are_rejected(pwd):
    with pytest.raises(ValueError):
        security.validate_password_strength(pwd)


def test_strong_password_is_accepted():
    assert security.validate_password_strength("Clave1234") == "Clave1234"


def test_token_roundtrip_contains_subject_and_role():
    token = security.create_access_token(subject=7, role="ADMIN")
    claims = security.decode_access_token(token)
    assert claims["sub"] == "7" and claims["role"] == "ADMIN"


def test_expired_token_is_rejected():
    token = security.create_access_token(subject=1, role="CIUDADANO", expires_minutes=-1)
    with pytest.raises(security.InvalidTokenError):
        security.decode_access_token(token)


def test_tampered_token_is_rejected():
    token = security.create_access_token(subject=1, role="CIUDADANO")
    bad = jwt.encode({"sub": "1", "role": "ADMIN"}, "otra-clave-distinta-de-32-bytes-minimo!", algorithm="HS256")
    for t in (token + "x", bad):
        with pytest.raises(security.InvalidTokenError):
            security.decode_access_token(t)


def test_rate_limiter_blocks_after_max_calls_and_recovers():
    limiter = RateLimiter(max_calls=2, window_seconds=0.2)
    limiter.check("ip")
    limiter.check("ip")
    with pytest.raises(RateLimitExceeded):
        limiter.check("ip")
    limiter.check("otro")  # claves independientes
    time.sleep(0.25)
    limiter.check("ip")  # ventana vencida


def test_rate_limiter_reset():
    limiter = RateLimiter(max_calls=1, window_seconds=60)
    limiter.check("k")
    limiter.reset()
    limiter.check("k")
