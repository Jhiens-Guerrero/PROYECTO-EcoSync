"""Libro mayor de Puntos Ecológicos (RF-005, RF-016).

El saldo del ciudadano (``User.eco_points_balance``) es un campo derivado que se
mantiene al día por rendimiento, pero la fuente de verdad es este libro de
asientos: cada acreditación y cada canje deja una fila inmutable. Así el
historial de RF-005 es auditable y el saldo siempre puede reconstruirse.
"""
from datetime import datetime

from sqlalchemy import DateTime, Float, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base

# Tipos de asiento.
CREDIT = "ACREDITACION"
REDEMPTION = "CANJE"


class PointsTransaction(Base):
    """Asiento del libro de puntos.

    ``points`` es positivo en las acreditaciones y negativo en los canjes, de
    modo que el saldo es simplemente la suma de la columna.

    ``package_code`` es único: la restricción impide acreditar dos veces el
    mismo paquete aunque dos operarios lo validen a la vez. En los canjes queda
    en ``NULL``, y PostgreSQL admite varios ``NULL`` en un índice único.
    """

    __tablename__ = "points_transactions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    citizen_id: Mapped[int] = mapped_column(Integer, index=True, nullable=False)
    transaction_type: Mapped[str] = mapped_column(String(20), nullable=False)
    points: Mapped[int] = mapped_column(Integer, nullable=False)
    package_code: Mapped[str | None] = mapped_column(
        String(25), unique=True, index=True, nullable=True
    )
    material_type: Mapped[str | None] = mapped_column(String(40), nullable=True)
    weight_kg: Mapped[float | None] = mapped_column(Float, nullable=True)
    co2_saved_kg: Mapped[float | None] = mapped_column(Float, nullable=True)
    description: Mapped[str] = mapped_column(String(200), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, index=True, nullable=False
    )
