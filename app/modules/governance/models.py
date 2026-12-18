from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


def _utc_now() -> datetime:
    """UTC sin zona horaria: las columnas son DateTime "naive" (Sonar S6903)."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


class SystemParameterPolicy(Base):
    __tablename__ = "system_parameter_policies"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    param_key: Mapped[str] = mapped_column(String(60), unique=True, index=True, nullable=False)
    param_value: Mapped[float] = mapped_column(Float, nullable=False)
    unit: Mapped[str] = mapped_column(String(30), default="unidades", nullable=False)
    description: Mapped[str] = mapped_column(String(200), nullable=False)


class MaterialPointMultiplier(Base):
    __tablename__ = "material_point_multipliers"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    material_type: Mapped[str] = mapped_column(String(40), unique=True, index=True, nullable=False)
    points_per_kg: Mapped[int] = mapped_column(Integer, nullable=False)
    co2_saved_per_kg: Mapped[float] = mapped_column(Float, default=1.45, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


# --------------------------------------------- Integrante 3 — RF-022 (turnos y zonas)
SHIFT_MORNING = "MANANA"
SHIFT_AFTERNOON = "TARDE"
SHIFT_NIGHT = "NOCHE"
SHIFTS = (SHIFT_MORNING, SHIFT_AFTERNOON, SHIFT_NIGHT)


class StaffAssignment(Base):
    """Turno y zona de trabajo vigentes de un CONDUCTOR u OPERARIO (RF-022).

    Tabla propia en lugar de columnas nuevas en ``users``: ``create_all`` crea
    tablas nuevas al arrancar, pero no añade columnas a tablas existentes, y
    ``auth/models.py`` pertenece al módulo base. ``user_id`` es único: cada
    trabajador tiene a lo sumo una asignación vigente (se actualiza, no se apila).

    ``assigned_by_id`` no declara FK porque el gestor puede ser el ADMIN de
    pruebas (id 9999) que solo existe en el token.
    """

    __tablename__ = "staff_assignments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id"), unique=True, index=True, nullable=False
    )
    shift: Mapped[str] = mapped_column(String(20), nullable=False)
    zone_sector: Mapped[str] = mapped_column(String(80), nullable=False)
    assigned_by_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=_utc_now, onupdate=_utc_now, nullable=False
    )
