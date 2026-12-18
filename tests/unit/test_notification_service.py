"""Integrante 3 — Pruebas unitarias de la bandeja de alertas (RF-012)."""
from datetime import datetime
from unittest.mock import MagicMock, create_autospec

import pytest

from app.core.exceptions import NotFoundError
from app.modules.auth.dependencies import CurrentUser
from app.modules.auth.models import UserRole
from app.modules.notifications.repository import NotificationRepository
from app.modules.notifications.service import NotificationService

ANA = CurrentUser(7, UserRole.CIUDADANO)


@pytest.fixture
def parts():
    db = MagicMock()
    repo = create_autospec(NotificationRepository, instance=True)
    return NotificationService(db, repo), db, repo


def test_inbox_with_counter(parts):
    svc, _, repo = parts
    alerts = [MagicMock(), MagicMock()]
    repo.list_for.return_value = alerts
    repo.unread_count.return_value = 1
    result = svc.inbox(ANA, unread_only=True, limit=10)
    repo.list_for.assert_called_once_with(7, True, 10)
    repo.unread_count.assert_called_once_with(7)
    assert result == {"unread_count": 1, "notifications": alerts}


def test_empty_inbox(parts):
    svc, _, repo = parts
    repo.list_for.return_value = []
    repo.unread_count.return_value = 0
    assert svc.inbox(ANA) == {"unread_count": 0, "notifications": []}


def test_mark_read_sets_read_at_once(parts):
    svc, db, repo = parts
    alert = MagicMock(read_at=None)
    repo.get_for.return_value = alert
    svc.mark_read(ANA, 3)
    first = alert.read_at
    assert isinstance(first, datetime)
    db.commit.assert_called_once()
    svc.mark_read(ANA, 3)  # segunda vez: no se sobrescribe ni se vuelve a confirmar
    assert alert.read_at is first
    db.commit.assert_called_once()


def test_foreign_or_unknown_alert_is_404(parts):
    svc, db, repo = parts
    repo.get_for.return_value = None
    with pytest.raises(NotFoundError):
        svc.mark_read(ANA, 99)
    repo.get_for.assert_called_once_with(7, 99)
    db.commit.assert_not_called()


def test_mark_all_returns_count(parts):
    svc, db, repo = parts
    repo.mark_all_read.return_value = 4
    assert svc.mark_all_read(ANA) == {"updated": 4}
    assert repo.mark_all_read.call_args.args[0] == 7
    db.commit.assert_called_once()
