"""Casos de uso del motor de enrutamiento logístico (RF-009, RF-010, RF-011, RF-023)."""
from datetime import date, datetime
from typing import List
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import ConflictError, ForbiddenError, NotFoundError
from app.modules.auth.dependencies import CurrentUser
from app.modules.auth.models import UserRole
from app.modules.drop_and_go.service import DropAndGoService
from app.modules.governance.repository import PolicyRepository
from app.modules.routing.models import (
    ROUTE_COMPLETED,
    ROUTE_GENERATED,
    ROUTE_IN_PROGRESS,
    STOP_DONE,
    STOP_PENDING,
    CollectionRoute,
    RouteStop,
)
from app.modules.routing.repository import RouteRepository
from app.modules.routing.tsp import (
    GeoPoint,
    HaversineDistanceProvider,
    IDistanceProvider,
    OpenRouteServiceDistanceProvider,
    estimate_minutes,
    solve,
)

# Claves de política editables en caliente por el ADMIN (RF-018).
SPEED_KEY = "ROUTE_AVERAGE_SPEED_KMH"
SERVICE_KEY = "ROUTE_SERVICE_MINUTES_PER_STOP"

# Valores de respaldo si la política todavía no existe en la base de datos.
DEFAULT_AVERAGE_SPEED_KMH = 20.0
DEFAULT_SERVICE_MINUTES_PER_STOP = 6.0

# Roles que pueden supervisar rutas ajenas (RF-023).
ROUTE_SUPERVISORS = (UserRole.ADMIN, UserRole.COORDINADOR, UserRole.SUPERVISOR)


class NoFullContainersError(Exception):
    """No hay ningún contenedor lleno: no corresponde generar una ruta."""


def service_day(now: datetime | None = None) -> date:
    """Fecha de servicio según la zona horaria de negocio (P-11).

    El contenedor corre en UTC; sin esta conversión, entre las 19:00 y las
    23:59 de Lima la ruta de "hoy" se registraría con la fecha de mañana.
    """
    tz = ZoneInfo(get_settings().TIMEZONE)
    current = now.astimezone(tz) if now is not None else datetime.now(tz)
    return current.date()


def build_distance_provider() -> IDistanceProvider:
    """Elige el proveedor de distancias según la configuración disponible.

    Si ``OPENROUTESERVICE_API_KEY`` está definida se usan distancias reales por
    carretera; en caso contrario, el cálculo haversine local.
    """
    api_key = get_settings().OPENROUTESERVICE_API_KEY
    if api_key:
        return OpenRouteServiceDistanceProvider(api_key)
    return HaversineDistanceProvider()


class RoutingService:
    def __init__(
        self,
        db: Session,
        repo: RouteRepository | None = None,
        provider: IDistanceProvider | None = None,
        collections: DropAndGoService | None = None,
        policies: PolicyRepository | None = None,
    ):
        self.db = db
        self.repo = repo or RouteRepository(db)
        self.provider = provider or build_distance_provider()
        # Se reutiliza el servicio existente para vaciar contenedores (RF-011):
        # así el reinicio del contador y la actualización de paquetes siguen
        # pasando por los observadores ya probados, sin duplicar esa lógica.
        self.collections = collections or DropAndGoService(db)
        self.policies = policies or PolicyRepository(db)

    # ------------------------------------------------------------ parámetros
    def _policy(self, key: str, fallback: float) -> float:
        value = self.policies.get_value(key)
        if value is None or value <= 0:
            return fallback
        return float(value)

    @property
    def average_speed_kmh(self) -> float:
        return self._policy(SPEED_KEY, DEFAULT_AVERAGE_SPEED_KMH)

    @property
    def service_minutes_per_stop(self) -> float:
        return self._policy(SERVICE_KEY, DEFAULT_SERVICE_MINUTES_PER_STOP)

    @property
    def depot(self) -> GeoPoint:
        settings = get_settings()
        return GeoPoint(
            latitude=settings.MUNICIPAL_DEPOT_LAT,
            longitude=settings.MUNICIPAL_DEPOT_LON,
            label="Depósito municipal",
        )

    # ------------------------------------------------------------- RF-009
    def generate_daily_route(
        self, driver: CurrentUser, service_date: date | None = None
    ) -> CollectionRoute:
        """Genera (o recupera) la ruta optimizada del día para el conductor.

        Si el conductor ya tiene ruta para esa fecha se devuelve la existente:
        regenerarla a media jornada borraría el progreso de recolección.
        """
        day = service_date or service_day()

        existing = self.repo.route_for(driver.id, day)
        if existing is not None:
            return existing

        containers = self.repo.full_containers()
        if not containers:
            raise NoFullContainersError

        points = [self.depot] + [
            GeoPoint(latitude=c.latitude, longitude=c.longitude, label=c.code)
            for c in containers
        ]
        optimized = solve(points, self.provider)

        route = CollectionRoute(
            driver_id=driver.id,
            service_date=day,
            status=ROUTE_GENERATED,
            total_distance_m=round(optimized.total_distance_m, 2),
            estimated_duration_min=round(
                estimate_minutes(
                    optimized.total_distance_m,
                    self.average_speed_kmh,
                    self.service_minutes_per_stop,
                    optimized.stops_count,
                ),
                2,
            ),
            stops_count=optimized.stops_count,
            completed_stops=0,
        )

        stops: List[RouteStop] = []
        accumulated_minutes = 0.0
        # order[0] es el depósito: las paradas reales empiezan en order[1].
        for position, point_index in enumerate(optimized.order[1:], start=1):
            container = containers[point_index - 1]
            leg_m = optimized.leg_distances_m[position - 1]
            accumulated_minutes += estimate_minutes(
                leg_m, self.average_speed_kmh, self.service_minutes_per_stop, 1
            )
            stops.append(
                RouteStop(
                    container_id=container.id,
                    container_code=container.code,
                    container_name=container.name,
                    address=container.address,
                    sequence=position,
                    latitude=container.latitude,
                    longitude=container.longitude,
                    distance_from_previous_m=round(leg_m, 2),
                    eta_minutes=round(accumulated_minutes, 2),
                    status=STOP_PENDING,
                )
            )

        return self.repo.create_route(route, stops)

    # ------------------------------------------------------------- RF-010
    def get_route(self, route_id: int, viewer: CurrentUser) -> CollectionRoute:
        route = self.repo.get(route_id)
        if route is None:
            raise NotFoundError("Ruta no encontrada")
        if route.driver_id != viewer.id and viewer.role not in ROUTE_SUPERVISORS:
            raise ForbiddenError("Solo puedes consultar tus propias rutas")
        return route

    def stops_of(self, route_id: int) -> List[RouteStop]:
        return self.repo.stops_of(route_id)

    def today_route(self, driver: CurrentUser) -> CollectionRoute:
        route = self.repo.route_for(driver.id, service_day())
        if route is None:
            raise NotFoundError("Todavía no has generado la ruta de hoy")
        return route

    # ------------------------------------------------------------- RF-011
    def complete_stop(self, route_id: int, stop_id: int, driver: CurrentUser) -> dict:
        """Marca una parada como vaciada y propaga el vaciado del contenedor.

        El vaciado se delega en ``DropAndGoService.empty_container``, que publica
        el evento ``CONTAINER_EMPTIED``: los observadores reinician el contador
        de reportes y marcan como recolectados los paquetes del contenedor. Ese
        servicio hace el único ``commit``, de modo que el cambio de la parada y
        el del contenedor se confirman o se revierten en bloque.
        """
        # Orden fijo de bloqueos: primero la ruta y luego la parada. Así dos
        # peticiones simultáneas (doble toque) se serializan: la segunda espera
        # y ve la parada ya vaciada en lugar de contarla dos veces (P-11).
        route = self.repo.get(route_id, for_update=True)
        if route is None:
            raise NotFoundError("Ruta no encontrada")
        if route.driver_id != driver.id:
            raise ForbiddenError("Esta ruta pertenece a otro conductor")

        stop = self.repo.get_stop(route_id, stop_id, for_update=True)
        if stop is None:
            raise NotFoundError("Parada no encontrada en esta ruta")
        if stop.status == STOP_DONE:
            raise ConflictError("La parada ya fue marcada como vaciada")

        stop.status = STOP_DONE
        stop.completed_at = datetime.utcnow()
        route.completed_stops += 1
        route.status = (
            ROUTE_COMPLETED if route.completed_stops >= route.stops_count else ROUTE_IN_PROGRESS
        )
        if route.status == ROUTE_COMPLETED:
            route.finished_at = datetime.utcnow()

        # Commit único compartido con los observadores.
        self.collections.empty_container(stop.container_code)

        pending = max(0, route.stops_count - route.completed_stops)
        return {
            "status": "success",
            "message": f"Contenedor {stop.container_code} marcado como vaciado.",
            "route_status": route.status,
            "completed_stops": route.completed_stops,
            "pending_stops": pending,
        }

    # ------------------------------------------------------------- RF-023
    def active_routes(self) -> List[dict]:
        """Rutas en curso con su progreso, para el panel del Supervisor."""
        routes = self.repo.active_routes()
        names = self.repo.driver_names([r.driver_id for r in routes])
        summaries = []
        for route in routes:
            pending = max(0, route.stops_count - route.completed_stops)
            progress = (
                round(route.completed_stops / route.stops_count * 100, 1)
                if route.stops_count
                else 0.0
            )
            summaries.append(
                {
                    "id": route.id,
                    "driver_id": route.driver_id,
                    "driver_name": names.get(route.driver_id),
                    "service_date": route.service_date,
                    "status": route.status,
                    "stops_count": route.stops_count,
                    "completed_stops": route.completed_stops,
                    "pending_stops": pending,
                    "progress_percent": progress,
                    "total_distance_m": route.total_distance_m,
                    "estimated_duration_min": route.estimated_duration_min,
                }
            )
        return summaries

    # ------------------------------------------------------- representación
    def to_geojson(self, route: CollectionRoute, stops: List[RouteStop]) -> dict:
        """Convierte la ruta a GeoJSON para dibujarla en Leaflet (RF-010).

        Se emite una ``LineString`` depósito → paradas → depósito y un ``Point``
        por parada con su número de secuencia.
        """
        depot = self.depot
        line = (
            [[depot.longitude, depot.latitude]]
            + [[s.longitude, s.latitude] for s in stops]
            + [[depot.longitude, depot.latitude]]
        )

        features = [
            {
                "type": "Feature",
                "geometry": {"type": "LineString", "coordinates": line},
                "properties": {
                    "kind": "route",
                    "route_id": route.id,
                    "total_distance_m": route.total_distance_m,
                    "estimated_duration_min": route.estimated_duration_min,
                },
            },
            {
                "type": "Feature",
                "geometry": {"type": "Point", "coordinates": [depot.longitude, depot.latitude]},
                "properties": {"kind": "depot", "name": depot.label},
            },
        ]
        features.extend(
            {
                "type": "Feature",
                "geometry": {"type": "Point", "coordinates": [s.longitude, s.latitude]},
                "properties": {
                    "kind": "stop",
                    "stop_id": s.id,
                    "sequence": s.sequence,
                    "container_code": s.container_code,
                    "container_name": s.container_name,
                    "address": s.address,
                    "eta_minutes": s.eta_minutes,
                    "status": s.status,
                },
            }
            for s in stops
        )
        return {"type": "FeatureCollection", "features": features}
