"""DTO del panel de control (RF-019)."""
from datetime import datetime

from pydantic import BaseModel


class ContainerMetrics(BaseModel):
    active: int
    available: int
    full: int
    inactive: int


class RouteMetrics(BaseModel):
    active: int
    completed_in_period: int
    stops_completed_in_period: int


class ProcessingMetrics(BaseModel):
    packages_processed: int
    packages_rejected: int
    total_weight_kg: float
    total_co2_saved_kg: float


class PointsMetrics(BaseModel):
    points_awarded: int
    points_redeemed_net: int
    redemptions_pending_delivery: int


class WasteMetrics(BaseModel):
    pending_reports: int


class MaterialMetric(BaseModel):
    material_type: str
    weight_kg: float
    points: int


class DashboardMetrics(BaseModel):
    period_days: int
    generated_at: datetime
    containers: ContainerMetrics
    routes: RouteMetrics
    processing: ProcessingMetrics
    points: PointsMetrics
    waste: WasteMetrics
    materials: list[MaterialMetric]
