"""Autenticación (JWT Bearer / OAuth2) y autorización por rol como dependencias."""
from dataclasses import dataclass

from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer

from app.core.config import get_settings
from app.core.security import InvalidTokenError, decode_access_token
from app.modules.auth.models import UserRole

oauth2_scheme = OAuth2PasswordBearer(tokenUrl=f"{get_settings().API_V1_STR}/auth/token")


@dataclass(frozen=True)
class CurrentUser:
    id: int
    role: UserRole


def get_current_user(token: str = Depends(oauth2_scheme)) -> CurrentUser:
    unauthorized = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Token inválido o vencido",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        claims = decode_access_token(token)
        return CurrentUser(id=int(claims["sub"]), role=UserRole(claims["role"]))
    except (InvalidTokenError, ValueError, KeyError):
        raise unauthorized


def require_roles(*allowed: UserRole):
    """Fábrica de dependencias: 403 si el rol del token no está permitido."""

    def checker(user: CurrentUser = Depends(get_current_user)) -> CurrentUser:
        if user.role not in allowed:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="No tienes permisos para esta operación",
            )
        return user

    return checker
