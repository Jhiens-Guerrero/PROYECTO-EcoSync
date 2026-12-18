from datetime import datetime

from pydantic import BaseModel, EmailStr, Field, field_validator

from app.core.security import validate_password_strength
from app.modules.auth.models import STAFF_ROLES, UserRole
from app.modules.governance.models import SHIFTS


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


class StaffUpdateInput(BaseModel):
    """Edición de un miembro del personal (RF-017, RF-022).

    No tiene campo ``role``: la edición nunca puede servir para escalar
    privilegios. Si el cliente lo envía, Pydantic lo ignora.
    ``is_active=True`` reactiva a un usuario desactivado.
    """

    full_name: str = Field(..., min_length=2, max_length=120)
    email: EmailStr
    zone_sector: str = Field("Rímac Centro", min_length=1, max_length=80)
    is_active: bool | None = None


class StaffPasswordResetInput(BaseModel):
    new_password: str

    @field_validator("new_password")
    @classmethod
    def _strong(cls, value: str) -> str:
        return validate_password_strength(value)


class StaffAssignmentInput(BaseModel):
    shift: str = Field(..., examples=["TARDE"])
    zone_sector: str = Field(..., min_length=1, max_length=80, examples=["Rímac Centro"])

    @field_validator("shift")
    @classmethod
    def _known_shift(cls, value: str) -> str:
        normalized = value.strip().upper().replace("Ñ", "N")
        if normalized not in SHIFTS:
            raise ValueError("Turno no válido; use: " + ", ".join(SHIFTS))
        return normalized

    @field_validator("zone_sector")
    @classmethod
    def _strip_zone(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("La zona no puede estar vacía")
        return value


class StaffAssignmentResponse(BaseModel):
    shift: str
    zone_sector: str
    assigned_by_id: int | None
    updated_at: datetime

    model_config = {"from_attributes": True}


class StaffResponse(BaseModel):
    """DTO de salida: deliberadamente SIN ``password_hash``."""

    id: int
    full_name: str
    email: EmailStr
    role: UserRole
    zone_sector: str
    is_active: bool
    assignment: StaffAssignmentResponse | None = None

    model_config = {"from_attributes": True}
