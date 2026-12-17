"""DTO de la bandeja de alertas (RF-012). No exponen ``citizen_id``."""
from datetime import datetime

from pydantic import BaseModel, ConfigDict


class NotificationResponse(BaseModel):
    id: int
    title: str
    message: str
    channel: str
    created_at: datetime
    read_at: datetime | None

    model_config = ConfigDict(from_attributes=True)


class InboxResponse(BaseModel):
    unread_count: int
    notifications: list[NotificationResponse]


class MarkAllResponse(BaseModel):
    updated: int
