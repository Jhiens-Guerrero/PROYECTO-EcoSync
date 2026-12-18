"""Casos de uso de la bandeja de alertas (RF-012)."""
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.core.exceptions import NotFoundError
from app.modules.auth.dependencies import CurrentUser
from app.modules.notifications.repository import NotificationRepository


class NotificationService:
    def __init__(self, db: Session, repo: NotificationRepository | None = None):
        self.db = db
        self.repo = repo or NotificationRepository(db)

    def inbox(self, user: CurrentUser, unread_only: bool = False, limit: int = 50) -> dict:
        return {
            "unread_count": self.repo.unread_count(user.id),
            "notifications": self.repo.list_for(user.id, unread_only, limit),
        }

    def mark_read(self, user: CurrentUser, notification_id: int):
        alert = self.repo.get_for(user.id, notification_id)
        if alert is None:
            raise NotFoundError("Alerta no encontrada")
        if alert.read_at is None:  # idempotente: la primera lectura no se sobrescribe
            alert.read_at = datetime.now(timezone.utc).replace(tzinfo=None)
            self.db.commit()
            self.db.refresh(alert)
        return alert

    def mark_all_read(self, user: CurrentUser) -> dict:
        updated = self.repo.mark_all_read(user.id, datetime.now(timezone.utc).replace(tzinfo=None))
        self.db.commit()
        return {"updated": updated}
