"""DTO de autenticación.

ARCHIVO MODIFICADO. Se conservan todos los esquemas originales y se añaden los
dos del flujo de Google OAuth 2.0 (RF-001).
"""
from pydantic import BaseModel, EmailStr, Field, field_validator

from app.core.security import validate_password_strength
from app.modules.auth.models import UserRole


class CitizenRegisterInput(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=120)
    email: EmailStr
    password: str
    zone_sector: str = Field("Rímac Centro", max_length=80)

    @field_validator("password")
    @classmethod
    def _strong(cls, value: str) -> str:
        return validate_password_strength(value)


class LoginInput(BaseModel):
    email: EmailStr
    password: str
    # Opcional: si se envía, el login falla (403) cuando la cuenta no tiene ese rol.
    expected_role: UserRole | None = None


class CitizenRegisterOutput(BaseModel):
    id: int
    full_name: str
    role: UserRole
    sector: str


class LoginOutput(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user_id: int
    full_name: str
    role: UserRole
    eco_points: int


class TokenOutput(BaseModel):
    access_token: str
    token_type: str = "bearer"


class MeOutput(BaseModel):
    id: int
    full_name: str
    email: EmailStr
    role: UserRole
    zone_sector: str
    eco_points: int


# ------------------------------------------------- Google OAuth 2.0 (RF-001)
class GoogleAuthorizeOutput(BaseModel):
    """URL de consentimiento de Google y el ``state`` que el cliente debe guardar."""

    authorization_url: str
    state: str = Field(
        ...,
        description=(
            "Guárdalo en sessionStorage y compáralo al volver: es la defensa "
            "contra CSRF del flujo OAuth."
        ),
    )


class GoogleCallbackInput(BaseModel):
    """Código de autorización que Google devuelve en la redirección."""

    code: str = Field(..., min_length=10, max_length=2048)
