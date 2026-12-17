"""Endpoints de la bandeja de alertas (RF-012)."""
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.modules.auth.dependencies import CurrentUser, require_roles
from app.modules.auth.models import UserRole
from app.modules.notifications.schemas import (
    InboxResponse,
    MarkAllResponse,
    NotificationResponse,
)
from app.modules.notifications.service import NotificationService

# Cualquier usuario autenticado consulta SU bandeja (hoy solo los ciudadanos reciben alertas).
ANY_AUTHENTICATED = tuple(UserRole)

router = APIRouter(prefix="/notifications", tags=["Bandeja de Alertas (HU-012)"])


def get_notification_service(db: Session = Depends(get_db)) -> NotificationService:
    return NotificationService(db)


@router.get("/me", response_model=InboxResponse)
def my_inbox(
    unread_only: bool = Query(False),
    limit: int = Query(50, ge=1, le=200),
    user: CurrentUser = Depends(require_roles(*ANY_AUTHENTICATED)),
    service: NotificationService = Depends(get_notification_service),
):
    return service.inbox(user, unread_only, limit)


@router.post("/me/read-all", response_model=MarkAllResponse)
def mark_all_read(
    user: CurrentUser = Depends(require_roles(*ANY_AUTHENTICATED)),
    service: NotificationService = Depends(get_notification_service),
):
    return service.mark_all_read(user)


@router.post("/me/{notification_id}/read", response_model=NotificationResponse)
def mark_read(
    notification_id: int,
    user: CurrentUser = Depends(require_roles(*ANY_AUTHENTICATED)),
    service: NotificationService = Depends(get_notification_service),
):
    return service.mark_read(user, notification_id)
