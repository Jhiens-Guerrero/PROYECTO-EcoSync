"""Consultas de la bandeja, SIEMPRE acotadas al destinatario (``citizen_id``)."""
from datetime import datetime
from typing import List

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.modules.drop_and_go.models import CitizenAlertNotification as Alert


class NotificationRepository:
    def __init__(self, db: Session):
        self.db = db

    def list_for(self, citizen_id: int, unread_only: bool = False, limit: int = 50) -> List[Alert]:
        stmt = (
            select(Alert)
            .where(Alert.citizen_id == citizen_id)
            .order_by(Alert.created_at.desc(), Alert.id.desc())
            .limit(limit)
        )
        if unread_only:
            stmt = stmt.where(Alert.read_at.is_(None))
        return list(self.db.scalars(stmt).all())

    def unread_count(self, citizen_id: int) -> int:
        stmt = select(func.count()).select_from(Alert).where(
            Alert.citizen_id == citizen_id, Alert.read_at.is_(None)
        )
        return int(self.db.scalar(stmt) or 0)

    def get_for(self, citizen_id: int, notification_id: int) -> Alert | None:
        """Destinatario e id en la MISMA consulta: la alerta ajena no se distingue de la inexistente."""
        stmt = select(Alert).where(Alert.id == notification_id, Alert.citizen_id == citizen_id)
        return self.db.scalar(stmt)

    def mark_all_read(self, citizen_id: int, when: datetime) -> int:
        """Un solo ``UPDATE`` en SQL; devuelve cuántas alertas cambiaron."""
        stmt = (
            update(Alert)
            .where(Alert.citizen_id == citizen_id, Alert.read_at.is_(None))
            .values(read_at=when)
        )
        return int(self.db.execute(stmt).rowcount or 0)
