"""Verificación REAL del id_token de Google (RF-001, P-07).

Las pruebas de ``test_google_oauth.py`` sustituyen ``_decode_id_token``; por eso
no detectaron que ``requirements.txt`` no incluía ``cryptography`` y que, sin
esa librería, PyJWT no puede verificar RS256 (el primer login real fallaría).

Aquí se ejecuta la verificación de verdad: se firma un token con una clave RSA
generada en la prueba y solo se sustituye la descarga de claves (red).
"""
import time
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa

from app.modules.auth import google

CLIENT_ID = "cid-test.apps.googleusercontent.com"


@pytest.fixture(scope="module")
def private_key():
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


@pytest.fixture
def jwks(monkeypatch, private_key):
    """Sustituye PyJWKClient para devolver la clave pública de prueba (sin red)."""
    client = MagicMock()
    client.get_signing_key_from_jwt.side_effect = lambda token: SimpleNamespace(
        key=private_key.public_key()
    )
    monkeypatch.setattr(jwt, "PyJWKClient", lambda uri: client)
    return client


@pytest.fixture(autouse=True)
def configured():
    settings = SimpleNamespace(
        GOOGLE_CLIENT_ID=CLIENT_ID,
        GOOGLE_CLIENT_SECRET="secreto-de-prueba",
        GOOGLE_REDIRECT_URI="http://localhost:8080/index.html",
    )
    with patch.object(google, "get_settings", return_value=settings):
        yield


def _token(private_key, **overrides) -> str:
    claims = {
        "iss": "https://accounts.google.com",
        "aud": CLIENT_ID,
        "sub": "1234567890",
        "email": "ana@gmail.com",
        "email_verified": True,
        "name": "Ana Ríos",
        "exp": int(time.time()) + 300,
    }
    claims.update(overrides)
    return jwt.encode(claims, private_key, algorithm="RS256")


def test_valid_rs256_token_is_verified_and_returns_claims(private_key, jwks):
    claims = google._decode_id_token(_token(private_key))
    assert claims["email"] == "ana@gmail.com"
    assert claims["sub"] == "1234567890"


def test_token_signed_with_another_key_is_rejected(jwks):
    other = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    with pytest.raises(jwt.InvalidSignatureError):
        google._decode_id_token(_token(other))


def test_wrong_audience_is_rejected(private_key, jwks):
    with pytest.raises(jwt.InvalidAudienceError):
        google._decode_id_token(_token(private_key, aud="otro-cliente"))


def test_foreign_issuer_is_rejected(private_key, jwks):
    with pytest.raises(google.GoogleOAuthError):
        google._decode_id_token(_token(private_key, iss="https://evil.example"))


def test_expired_token_is_rejected(private_key, jwks):
    with pytest.raises(jwt.ExpiredSignatureError):
        google._decode_id_token(_token(private_key, exp=int(time.time()) - 60))


def test_hs256_tokens_are_not_accepted(private_key, jwks):
    """La lista de algoritmos es fija (RS256): nunca se acepta HS256 ni 'none'."""
    forged = jwt.encode(
        {"iss": "https://accounts.google.com", "aud": CLIENT_ID, "sub": "1",
         "email": "x@y.pe", "exp": int(time.time()) + 300},
        "clave-simetrica-cualquiera-0123456789abcdef",
        algorithm="HS256",
    )
    with pytest.raises(jwt.PyJWTError):
        google._decode_id_token(forged)


def test_default_redirect_points_to_the_frontend_login_page():
    from app.core.config import Settings

    assert Settings.model_fields["GOOGLE_REDIRECT_URI"].default == (
        "http://localhost:8080/index.html"
    )
