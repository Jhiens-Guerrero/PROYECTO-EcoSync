"""Primitivas de seguridad: hash de contraseñas (bcrypt) y tokens JWT."""
import hashlib
import hmac
import re
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt

from app.core.config import get_settings


class InvalidTokenError(Exception):
    """Token ausente, mal formado, manipulado o vencido."""


# ---------------------------------------------------------------- contraseñas
def validate_password_strength(password: str) -> str:
    """Política mínima: 8+ caracteres, al menos una letra y un dígito."""
    if len(password) < 8:
        raise ValueError("La contraseña debe tener al menos 8 caracteres")
    if len(password.encode()) > 72:
        raise ValueError("La contraseña no debe superar 72 bytes")
    if not re.search(r"[A-Za-z]", password) or not re.search(r"\d", password):
        raise ValueError("La contraseña debe incluir letras y números")
    return password


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()


def _is_legacy_sha256(stored: str) -> bool:
    return bool(re.fullmatch(r"[0-9a-f]{64}", stored))


def verify_password(password: str, stored_hash: str) -> bool:
    """Verifica bcrypt; acepta SHA-256 heredado para poder migrar cuentas viejas."""
    if _is_legacy_sha256(stored_hash):
        digest = hashlib.sha256(password.encode()).hexdigest()
        return hmac.compare_digest(digest, stored_hash)
    try:
        return bcrypt.checkpw(password.encode(), stored_hash.encode())
    except ValueError:
        return False


def needs_rehash(stored_hash: str) -> bool:
    return _is_legacy_sha256(stored_hash)


# ----------------------------------------------------------------------- JWT
def create_access_token(subject: int | str, role: str, expires_minutes: int | None = None) -> str:
    settings = get_settings()
    minutes = settings.ACCESS_TOKEN_EXPIRE_MINUTES if expires_minutes is None else expires_minutes
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(subject),
        "role": role,
        "iat": now,
        "exp": now + timedelta(minutes=minutes),
    }
    return jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.JWT_ALGORITHM)


def decode_access_token(token: str) -> dict:
    settings = get_settings()
    try:
        return jwt.decode(
            token,
            settings.SECRET_KEY,
            algorithms=[settings.JWT_ALGORITHM],  # lista fija: evita "alg: none"
            options={"require": ["exp", "sub", "role"]},
        )
    except jwt.PyJWTError as exc:
        raise InvalidTokenError(str(exc)) from exc
