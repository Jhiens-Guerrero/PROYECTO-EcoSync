"""Repository del motor de enrutamiento: encapsula las consultas de rutas."""
from datetime import date
from typing import List

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.auth.models import User
from app.modules.containers.models import Container
from app.modules.routing.models import (
    ROUTE_COMPLETED,
    STOP_PENDING,
    CollectionRoute,
    RouteStop,
)

CONTAINER_FULL = "LLENO"


class RouteRepository:
    def __init__(self, db: Session):
        self.db = db

    # ------------------------------------------------------------- consultas
    def full_containers(self) -> List[Container]:
        """Contenedores que superaron el umbral de reportes (RF-004 → RF-009).

        Son los únicos nodos que entran en la ruta: el ERS exige pasar
        "únicamente por los contenedores reportados como llenos".
        """
        stmt = (
            select(Container)
            .where(Container.status == CONTAINER_FULL)
            .order_by(Container.id)
        )
        return list(self.db.scalars(stmt).all())

    def route_for(self, driver_id: int, service_date: date) -> CollectionRoute | None:
        stmt = select(CollectionRoute).where(
            CollectionRoute.driver_id == driver_id,
            CollectionRoute.service_date == service_date,
        )
        return self.db.scalar(stmt)

    def get(self, route_id: int, *, for_update: bool = False) -> CollectionRoute | None:
        if not for_update:
            return self.db.get(CollectionRoute, route_id)
        # populate_existing: refresca el objeto aunque ya estuviera en la sesión,
        # para no leer un contador anterior al que escribió otra petición.
        stmt = (
            select(CollectionRoute)
            .where(CollectionRoute.id == route_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        return self.db.scalar(stmt)

    def stops_of(self, route_id: int) -> List[RouteStop]:
        stmt = (
            select(RouteStop)
            .where(RouteStop.route_id == route_id)
            .order_by(RouteStop.sequence)
        )
        return list(self.db.scalars(stmt).all())

    def get_stop(
        self, route_id: int, stop_id: int, *, for_update: bool = False
    ) -> RouteStop | None:
        stmt = select(RouteStop).where(
            RouteStop.id == stop_id, RouteStop.route_id == route_id
        )
        if for_update:
            stmt = stmt.with_for_update().execution_options(populate_existing=True)
        return self.db.scalar(stmt)

    def pending_stops(self, route_id: int) -> int:
        stmt = select(RouteStop).where(
            RouteStop.route_id == route_id, RouteStop.status == STOP_PENDING
        )
        return len(list(self.db.scalars(stmt).all()))

    def active_routes(self) -> List[CollectionRoute]:
        """Rutas que aún no terminaron, para el monitoreo en tiempo real (RF-023)."""
        stmt = (
            select(CollectionRoute)
            .where(CollectionRoute.status != ROUTE_COMPLETED)
            .order_by(CollectionRoute.service_date.desc(), CollectionRoute.id.desc())
        )
        return list(self.db.scalars(stmt).all())

    def driver_names(self, driver_ids: List[int]) -> dict[int, str]:
        """Nombres de los conductores indicados, para no hacer N+1 consultas."""
        if not driver_ids:
            return {}
        stmt = select(User).where(User.id.in_(driver_ids))
        return {user.id: user.full_name for user in self.db.scalars(stmt).all()}

    # ----------------------------------------------------------- persistencia
    def create_route(self, route: CollectionRoute, stops: List[RouteStop]) -> CollectionRoute:
        """Guarda la ruta y sus paradas en una sola transacción."""
        try:
            self.db.add(route)
            self.db.flush()  # asigna route.id sin cerrar la transacción
            for stop in stops:
                stop.route_id = route.id
                self.db.add(stop)
            self.db.commit()
            self.db.refresh(route)
        except Exception:
            self.db.rollback()
            raise
        return route
