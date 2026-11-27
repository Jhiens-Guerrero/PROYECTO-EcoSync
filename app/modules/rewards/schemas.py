"""DTO de la Billetera Ecológica (RF-005)."""
from datetime import datetime

from pydantic import BaseModel, ConfigDict


class TransactionResponse(BaseModel):
    id: int
    transaction_type: str
    points: int
    package_code: str | None
    material_type: str | None
    weight_kg: float | None
    co2_saved_kg: float | None
    description: str
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class WalletResponse(BaseModel):
    """Saldo, impacto acumulado e historial de movimientos del ciudadano."""

    citizen_id: int
    full_name: str
    eco_points_balance: int
    total_credited: int
    total_redeemed: int
    total_weight_kg: float
    total_co2_saved_kg: float
    transactions: list[TransactionResponse]


class AwardResult(BaseModel):
    """Resultado del cálculo de recompensas de un paquete (RF-016)."""

    points_awarded: int
    co2_saved_kg: float
    new_balance: int
