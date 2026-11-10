"""Observer + Decorator + Singleton con observadores y sesión simulados."""
import logging
from unittest.mock import MagicMock

import pytest

from app.core.singleton import SingletonMeta
from app.modules.drop_and_go.observers import (
    CONTAINER_EMPTIED,
    TRUCK_ARRIVING_SECTOR,
    CitizenSectorAlertObserver,
    CollectionEventBus,
    ContainerCounterResetObserver,
    ICollectionObserver,
    LoggingObserverDecorator,
    PackageStatusCollectedObserver,
)


@pytest.fixture(autouse=True)
def fresh_singleton():
    SingletonMeta.reset()
    yield
    SingletonMeta.reset()


def test_bus_is_singleton():
    assert CollectionEventBus() is CollectionEventBus()
    SingletonMeta.reset(CollectionEventBus)
    assert CollectionEventBus() is not None


def test_bus_publish_notifies_only_subscribed_observers():
    bus = CollectionEventBus()
    custom = MagicMock(spec=ICollectionObserver)
    bus.subscribe("OTRO_EVENTO", custom)
    db = MagicMock()
    assert bus.publish(db, {"event_type": "OTRO_EVENTO", "x": 1}) == 1
    custom.update.assert_called_once_with(db, {"event_type": "OTRO_EVENTO", "x": 1})
    assert bus.publish(db, {"event_type": "SIN_OBSERVADORES"}) == 0


def test_default_subscriptions():
    bus = CollectionEventBus()
    assert len(bus._observers[CONTAINER_EMPTIED]) == 2
    assert len(bus._observers[TRUCK_ARRIVING_SECTOR]) == 1


def test_decorator_logs_and_delegates(caplog):
    inner = MagicMock(spec=ICollectionObserver)
    with caplog.at_level(logging.INFO, logger="ecosystem.events"):
        LoggingObserverDecorator(inner).update(MagicMock(), {"event_type": "E"})
    inner.update.assert_called_once()
    assert "procesó E" in caplog.text


def test_decorator_logs_and_reraises_errors(caplog):
    inner = MagicMock(spec=ICollectionObserver)
    inner.update.side_effect = RuntimeError("fallo")
    with caplog.at_level(logging.ERROR, logger="ecosystem.events"):
        with pytest.raises(RuntimeError):
            LoggingObserverDecorator(inner).update(MagicMock(), {"event_type": "E"})
    assert "falló" in caplog.text


def test_counter_reset_observer():
    db = MagicMock()
    container = MagicMock(status="LLENO", current_reports_count=3)
    db.scalar.return_value = container
    ContainerCounterResetObserver().update(db, {"container_code": "C-1"})
    assert container.status == "DISPONIBLE" and container.current_reports_count == 0


def test_counter_reset_ignores_unknown_container():
    db = MagicMock()
    db.scalar.return_value = None
    ContainerCounterResetObserver().update(db, {"container_code": "NOPE"})  # no lanza


def test_package_observer_marks_collected():
    db = MagicMock()
    pkgs = [MagicMock(status="REGISTRADA"), MagicMock(status="REGISTRADA")]
    db.scalars.return_value.all.return_value = pkgs
    PackageStatusCollectedObserver().update(db, {"container_code": "C-1"})
    assert all(p.status == "RECOLECTADA" for p in pkgs)


def test_alert_observer_notifies_each_citizen_once():
    db = MagicMock()
    reqs = [MagicMock(citizen_id=1, package_code="P1"),
            MagicMock(citizen_id=1, package_code="P2"),
            MagicMock(citizen_id=2, package_code="P3")]
    db.scalars.return_value.all.return_value = reqs
    CitizenSectorAlertObserver().update(db, {"zone_sector": "Rímac Centro"})
    assert db.add.call_count == 2
