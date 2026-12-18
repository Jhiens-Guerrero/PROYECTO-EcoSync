"""Entidades del catálogo de recompensas y de los canjes (RF-020, RF-006)."""
from datetime import datetime, timezone

from sqlalchemy import Boolean, CheckConstraint, DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


def _utc_now() -> datetime:
    """UTC sin zona horaria: las columnas son DateTime "naive" (Sonar S6903)."""
    return datetime.now(timezone.utc).replace(tzinfo=None)

# Ciclo de vida de un canje.
REDEMPTION_REQUESTED = "SOLICITADO"
REDEMPTION_DELIVERED = "ENTREGADO"
REDEMPTION_CANCELLED = "ANULADO"
REDEMPTION_STATUSES = (REDEMPTION_REQUESTED, REDEMPTION_DELIVERED, REDEMPTION_CANCELLED)

# Solo sugerencias para la interfaz: la categoría es texto libre para que el
# coordinador añada incentivos nuevos sin modificar código (RF-020).
SUGGESTED_CATEGORIES = ("DESCUENTO_ARBITRIOS", "CUPON_COMERCIO", "TRANSFERENCIA", "OTRO")


class Reward(Base):
    """Recompensa canjeable. Nunca se borra: se desactiva (``is_active=False``)."""

    __tablename__ = "rewards"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
    description: Mapped[str] = mapped_column(String(300), default="", nullable=False)
    category: Mapped[str] = mapped_column(String(40), nullable=False)
    points_cost: Mapped[int] = mapped_column(Integer, nullable=False)
    # NULL = stock ilimitado.
    stock: Mapped[int | None] = mapped_column(Integer, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=_utc_now, onupdate=_utc_now, nullable=False
    )

    __table_args__ = (
        CheckConstraint("points_cost > 0", name="ck_reward_points_cost_positive"),
        CheckConstraint("stock IS NULL OR stock >= 0", name="ck_reward_stock_not_negative"),
    )


class Redemption(Base):
    """Canje de un ciudadano.

    ``reward_name`` y ``points_spent`` son una instantánea tomada al canjear:
    si luego cambia el precio o se desactiva la recompensa, el historial y la
    anulación siguen usando lo que realmente se pagó.

    ``citizen_id`` sigue la convención del proyecto (sin FK a ``users``);
    ``reward_id`` sí declara FK porque ``rewards`` es tabla propia del módulo.
    """

    __tablename__ = "redemptions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    citizen_id: Mapped[int] = mapped_column(Integer, index=True, nullable=False)
    reward_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("rewards.id"), index=True, nullable=False
    )
    reward_name: Mapped[str] = mapped_column(String(120), nullable=False)
    points_spent: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(
        String(20), default=REDEMPTION_REQUESTED, index=True, nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utc_now, nullable=False)
    delivered_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    handled_by_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
