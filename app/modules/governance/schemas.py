from pydantic import BaseModel, EmailStr, Field, field_validator

from app.core.security import validate_password_strength
from app.modules.auth.models import STAFF_ROLES, UserRole


class ParameterUpdateInput(BaseModel):
    param_value: float
    description: str = Field(..., min_length=3, max_length=200)
    unit: str = Field("unidades", max_length=30)


class ParameterResponse(BaseModel):
    id: int
    param_key: str
    param_value: float
    unit: str
    description: str

    model_config = {"from_attributes": True}


class MultiplierCreateInput(BaseModel):
    material_type: str = Field(..., min_length=2, max_length=40, examples=["PLASTICO"])
    points_per_kg: int = Field(..., ge=0, le=1000, examples=[5])
    co2_saved_per_kg: float = Field(1.45, ge=0, examples=[1.45])


class MultiplierResponse(BaseModel):
    id: int
    material_type: str
    points_per_kg: int
    co2_saved_per_kg: float
    is_active: bool

    model_config = {"from_attributes": True}


class PoliciesResponse(BaseModel):
    system_parameters: list[ParameterResponse]
    material_multipliers: list[MultiplierResponse]


class StaffCreateInput(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=120)
    email: EmailStr
    password: str
    role: UserRole = Field(..., examples=["COORDINADOR"])
    zone_sector: str = Field("Rímac Centro", max_length=80)

    @field_validator("password")
    @classmethod
    def _strong(cls, value: str) -> str:
        return validate_password_strength(value)

    @field_validator("role")
    @classmethod
    def _staff_only(cls, value: UserRole) -> UserRole:
        # Mitigación de escalada de privilegios: aquí nunca se crean ADMIN ni CIUDADANO.
        if value not in STAFF_ROLES:
            raise ValueError("Rol no permitido; use: " + ", ".join(r.value for r in STAFF_ROLES))
        return value


class StaffResponse(BaseModel):
    """DTO de salida: deliberadamente SIN ``password_hash``."""

    id: int
    full_name: str
    email: EmailStr
    role: UserRole
    zone_sector: str
    is_active: bool

    model_config = {"from_attributes": True}
