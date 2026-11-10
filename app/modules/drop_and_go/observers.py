"""Patrones Observer + Decorator + Singleton para eventos de recolección.

* **Observer**: ``ICollectionObserver`` y observadores concretos.
* **Decorator**: ``LoggingObserverDecorator`` añade trazabilidad sin tocar al observador.
* **Singleton**: ``CollectionEventBus`` es único en el proceso (metaclase ``SingletonMeta``).

Los observadores NO hacen ``commit``: participan en la transacción del caso de uso, de
modo que todo se confirma o se revierte en bloque (atomicidad).
"""
import logging
import time
from abc import ABC, abstractmethod
from collections import defaultdict
from typing import Any, Dict, List

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.singleton import SingletonMeta
from app.modules.containers.models import Container
from app.modules.drop_and_go.dao import DropAndGoDAO

logger = logging.getLogger("ecosystem.events")

CONTAINER_EMPTIED = "CONTAINER_EMPTIED"
TRUCK_ARRIVING_SECTOR = "TRUCK_ARRIVING_SECTOR"


class ICollectionObserver(ABC):
    @abstractmethod
    def update(self, db: Session, event: Dict[str, Any]) -> None: ...


class ContainerCounterResetObserver(ICollectionObserver):
    def update(self, db: Session, event: Dict[str, Any]) -> None:
        container = db.scalar(select(Container).where(Container.code == event["container_code"]))
        if container is not None:
            container.status = "DISPONIBLE"
            container.current_reports_count = 0


class PackageStatusCollectedObserver(ICollectionObserver):
    def update(self, db: Session, event: Dict[str, Any]) -> None:
        for pkg in DropAndGoDAO(db).select_registered_by_container(event["container_code"]):
            pkg.status = "RECOLECTADA"


class CitizenSectorAlertObserver(ICollectionObserver):
    def update(self, db: Session, event: Dict[str, Any]) -> None:
        sector = event["zone_sector"]
        dao = DropAndGoDAO(db)
        notified: set[int] = set()
        for req in dao.select_registered_by_sector(sector):
            if req.citizen_id in notified:
                continue
            dao.insert_notification(
                citizen_id=req.citizen_id,
                title="Camión de Reciclaje en Proximidad",
                message=f"El camión recolector está en camino a {sector}. Saca tu paquete {req.package_code}.",
                channel="PUSH_NOTIFICATION",
            )
            notified.add(req.citizen_id)


class LoggingObserverDecorator(ICollectionObserver):
    """Decorator: registra duración y errores del observador envuelto y relanza."""

    def __init__(self, wrapped: ICollectionObserver):
        self._wrapped = wrapped

    def update(self, db: Session, event: Dict[str, Any]) -> None:
        name = type(self._wrapped).__name__
        started = time.perf_counter()
        try:
            self._wrapped.update(db, event)
        except Exception:
            logger.exception("Observer %s falló con el evento %s", name, event.get("event_type"))
            raise
        logger.info(
            "Observer %s procesó %s en %.1f ms",
            name,
            event.get("event_type"),
            (time.perf_counter() - started) * 1000,
        )


class CollectionEventBus(metaclass=SingletonMeta):
    """Subject (Observer) singleton: enruta eventos a sus observadores suscritos."""

    def __init__(self) -> None:
        self._observers: Dict[str, List[ICollectionObserver]] = defaultdict(list)
        self.subscribe(CONTAINER_EMPTIED, LoggingObserverDecorator(ContainerCounterResetObserver()))
        self.subscribe(CONTAINER_EMPTIED, LoggingObserverDecorator(PackageStatusCollectedObserver()))
        self.subscribe(TRUCK_ARRIVING_SECTOR, LoggingObserverDecorator(CitizenSectorAlertObserver()))

    def subscribe(self, event_type: str, observer: ICollectionObserver) -> None:
        self._observers[event_type].append(observer)

    def publish(self, db: Session, event: Dict[str, Any]) -> int:
        """Notifica a los observadores del evento; devuelve cuántos lo procesaron."""
        observers = self._observers.get(event["event_type"], [])
        for obs in observers:
            obs.update(db, event)
        return len(observers)
