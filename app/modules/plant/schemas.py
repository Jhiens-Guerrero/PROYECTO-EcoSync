"""DTO del módulo de procesamiento en planta (RF-014, RF-015, RF-016)."""
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, model_validator


class PackageLookupResponse(BaseModel):
    """RF-014: datos que el operario ve al identificar el paquete.

    Incluye el nombre del ciudadano para que el operario confirme visualmente
    la correspondencia, pero NO su correo ni ningún otro dato de contacto:
    el operario no necesita esa información para pesar un paquete.
    """

    package_code: str
    citizen_id: int
    citizen_name: str
    material_type_declared: str
    weight_range_declared: str
    container_code: str
    zone_sector: str
    status: str
    created_at: datetime
    available_materials: list[str]
    can_be_validated: bool


class PackageValidationInput(BaseModel):
    """RF-015: peso real y clasificación del material, o rechazo del paquete."""

    rejected: bool = Field(
        False, description="Verdadero si el contenido es basura común o está contaminado"
    )
    weight_kg: float | None = Field(
        None, gt=0, le=500, examples=[7.4], description="Peso real leído en la balanza"
    )
    material_type: str | None = Field(
        None, min_length=2, max_length=40, examples=["PLASTICO"],
        description="Material confirmado o corregido por el operario",
    )
    rejection_reason: str | None = Field(
        None, max_length=200, examples=["Contiene restos orgánicos"]
    )

    @model_validator(mode="after")
    def _coherent(self) -> "PackageValidationInput":
        if self.rejected:
            if not self.rejection_reason:
                raise ValueError("Indica el motivo del rechazo")
            return self
        if self.weight_kg is None or self.material_type is None:
            raise ValueError(
                "Para aceptar un paquete debes indicar el peso real y el tipo de material"
            )
        return self


class PackageValidationResponse(BaseModel):
    """RF-016: resultado de la validación y los puntos acreditados."""

    package_code: str
    citizen_id: int
    status: str
    weight_kg_real: float | None
    material_type_confirmed: str | None
    points_awarded: int
    co2_saved_kg: float
    new_balance: int
    rejection_reason: str | None
    processed_at: datetime

    model_config = ConfigDict(from_attributes=True)


class QuoteResponse(BaseModel):
    """Previsualización de puntos antes de confirmar la validación."""

    material_type: str
    weight_kg: float
    points: int
    co2_saved_kg: float
