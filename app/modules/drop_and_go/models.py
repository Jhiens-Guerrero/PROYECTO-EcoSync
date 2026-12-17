"""Entidades de Drop & Go.

ARCHIVO MODIFICADO. Respecto a la versión original se añaden únicamente las
columnas de trazabilidad del procesamiento en planta (RF-014, RF-015, RF-016) y
las constantes de estado. No se eliminó ni se renombró ninguna columna
existente, de modo que el código que ya usaba este modelo sigue funcionando.
"""
from datetime import datetime, timezone
import secrets

from sqlalchemy import DateTime, Float, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base

# Ciclo de vida de la solicitud (ERS §2.2: "Registrado", "Recolectado",
# "Procesado en Planta"). RECHAZADA cierra el ciclo con 0 puntos (RF-015).
STATUS_REGISTERED = "REGISTRADA"
STATUS_COLLECTED = "RECOLECTADA"
STATUS_PROCESSED = "PROCESADA"
STATUS_REJECTED = "RECHAZADA"

CLOSED_STATUSES = (STATUS_PROCESSED, STATUS_REJECTED)


def generate_unique_eco_code() -> str:
    # ECO-AAAA-XXXXXXXXXX: 10 hexadecimales = 16^10 ≈ 1,1 billones de valores.
    # Longitud 19 ≤ String(25) de la columna. El año es el actual (UTC).
    return f"ECO-{datetime.now(timezone.utc):%Y}-{secrets.token_hex(5).upper()}"


class DropAndGoRequest(Base):
    __tablename__ = "drop_and_go_requests"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    package_code: Mapped[str] = mapped_column(
        String(25), unique=True, index=True, default=generate_unique_eco_code
    )
    citizen_id: Mapped[int] = mapped_column(Integer, index=True, nullable=False)
    container_code: Mapped[str] = mapped_column(String(30), index=True, nullable=False)
    material_type: Mapped[str] = mapped_column(String(40), nullable=False)
    weight_range_declared: Mapped[str] = mapped_column(String(30), nullable=False)
    zone_sector: Mapped[str] = mapped_column(
        String(80), default="Rímac Centro", nullable=False
    )
    status: Mapped[str] = mapped_column(
        String(30), default=STATUS_REGISTERED, nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow
    )

    # ------------------- procesamiento en planta (RF-014, RF-015, RF-016) --
    # El material declarado por el ciudadano se conserva en ``material_type``;
    # el que el operario confirma o corrige se guarda aparte para poder auditar
    # la diferencia entre lo declarado y lo realmente recibido.
    material_type_confirmed: Mapped[str | None] = mapped_column(String(40), nullable=True)
    weight_kg_real: Mapped[float | None] = mapped_column(Float, nullable=True)
    points_awarded: Mapped[int | None] = mapped_column(Integer, nullable=True)
    rejection_reason: Mapped[str | None] = mapped_column(String(200), nullable=True)
    validated_by_id: Mapped[int | None] = mapped_column(Integer, index=True, nullable=True)
    processed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class CitizenAlertNotification(Base):
    __tablename__ = "citizen_alert_notifications"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    citizen_id: Mapped[int] = mapped_column(Integer, index=True, nullable=False)
    title: Mapped[str] = mapped_column(String(120), nullable=False)
    message: Mapped[str] = mapped_column(String(300), nullable=False)
    channel: Mapped[str] = mapped_column(
        String(40), default="PUSH_MOVIL", nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow
    )
    # Permite marcar la alerta como leída desde la app del ciudadano (RF-012).
    read_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)