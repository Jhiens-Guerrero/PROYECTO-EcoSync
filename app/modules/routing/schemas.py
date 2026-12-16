"""DTO de entrada/salida del motor de enrutamiento."""
from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field


class RouteStopResponse(BaseModel):
    id: int
    sequence: int = Field(..., description="Orden de visita; 1 es la primera parada")
    container_id: int
    container_code: str
    container_name: str
    address: str
    latitude: float
    longitude: float
    distance_from_previous_m: float
    eta_minutes: float = Field(..., description="Minutos estimados desde el inicio de la jornada")
    status: str
    completed_at: datetime | None

    model_config = ConfigDict(from_attributes=True)


class RouteResponse(BaseModel):
    id: int
    driver_id: int
    service_date: date
    status: str
    total_distance_m: float
    estimated_duration_min: float
    stops_count: int
    completed_stops: int
    created_at: datetime
    finished_at: datetime | None
    stops: list[RouteStopResponse] = []

    model_config = ConfigDict(from_attributes=True)


class RouteSummaryResponse(BaseModel):
    """Vista reducida para el monitoreo del Supervisor (RF-023)."""

    id: int
    driver_id: int
    driver_name: str | None = None
    service_date: date
    status: str
    stops_count: int
    completed_stops: int
    pending_stops: int
    progress_percent: float
    total_distance_m: float
    estimated_duration_min: float = 0.0


class StopCompletedResponse(BaseModel):
    status: str
    message: str
    route_status: str
    completed_stops: int
    pending_stops: int


class RouteGeoJSONFeature(BaseModel):
    type: str
    geometry: dict
    properties: dict


class RouteGeoJSON(BaseModel):
    """Ruta lista para dibujarse en Leaflet (RF-010)."""

    type: str = "FeatureCollection"
    features: list[RouteGeoJSONFeature]
