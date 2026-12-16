"""P-11: fecha de servicio en hora de Lima y bloqueo de la parada al completarla."""
from datetime import date, datetime, timezone
from unittest.mock import MagicMock, patch

import pytest

from app.core.exceptions import ConflictError
from app.modules.auth.dependencies import CurrentUser
from app.modules.auth.models import UserRole
from app.modules.routing import service as routing_service
from app.modules.routing.models import STOP_DONE, STOP_PENDING, ROUTE_IN_PROGRESS
from app.modules.routing.service import RoutingService, service_day
from app.modules.routing.tsp import HaversineDistanceProvider

DRIVER = CurrentUser(7, UserRole.CONDUCTOR)


def _lima_settings():
    return MagicMock(TIMEZONE="America/Lima")


# ------------------------------------------------------------- fecha de servicio
def test_service_day_uses_lima_not_utc_before_midnight_utc():
    # 02:30 UTC del 16 = 21:30 del 15 en Lima (UTC-5): el día de servicio es el 15.
    instant = datetime(2026, 12, 16, 2, 30, tzinfo=timezone.utc)
    with patch.object(routing_service, "get_settings", return_value=_lima_settings()):
        assert service_day(instant) == date(2026, 12, 15)


def test_service_day_rolls_over_at_lima_midnight():
    # 05:00 UTC del 16 = 00:00 del 16 en Lima.
    instant = datetime(2026, 12, 16, 5, 0, tzinfo=timezone.utc)
    with patch.object(routing_service, "get_settings", return_value=_lima_settings()):
        assert service_day(instant) == date(2026, 12, 16)


def test_service_day_without_argument_reads_the_clock():
    with patch.object(routing_service, "get_settings", return_value=_lima_settings()):
        assert isinstance(service_day(), date)


# ------------------------------------------------------------ bloqueo de paradas
@pytest.fixture
def svc():
    db, repo, collections, policies = MagicMock(), MagicMock(), MagicMock(), MagicMock()
    policies.get_value.return_value = None
    service = RoutingService(
        db,
        repo=repo,
        provider=HaversineDistanceProvider(),
        collections=collections,
        policies=policies,
    )
    return service, repo


def test_complete_stop_locks_the_route_before_reading_the_stop(svc):
    service, repo = svc
    route = MagicMock(id=1, driver_id=7, stops_count=2, completed_stops=0, status=ROUTE_IN_PROGRESS)
    repo.get.return_value = route
    repo.get_stop.return_value = MagicMock(status=STOP_PENDING, container_code="C-1")

    service.complete_stop(1, 10, DRIVER)

    repo.get.assert_called_once_with(1, for_update=True)
    repo.get_stop.assert_called_once_with(1, 10, for_update=True)


def test_second_completion_of_the_same_stop_is_a_conflict(svc):
    service, repo = svc
    route = MagicMock(id=1, driver_id=7, stops_count=2, completed_stops=1, status=ROUTE_IN_PROGRESS)
    repo.get.return_value = route
    repo.get_stop.return_value = MagicMock(status=STOP_DONE, container_code="C-1")

    with pytest.raises(ConflictError):
        service.complete_stop(1, 10, DRIVER)
