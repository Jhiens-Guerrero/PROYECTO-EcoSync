"""Endpoint del panel de control (RF-019)."""
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.modules.auth.dependencies import require_roles
from app.modules.auth.models import UserRole
from app.modules.dashboard.schemas import DashboardMetrics
from app.modules.dashboard.service import MAX_PERIOD_DAYS, MIN_PERIOD_DAYS, DashboardService

DASHBOARD_VIEWERS = (UserRole.ADMIN, UserRole.COORDINADOR, UserRole.SUPERVISOR)

router = APIRouter(prefix="/dashboard", tags=["Panel de Control (HU-019)"])


def get_dashboard_service(db: Session = Depends(get_db)) -> DashboardService:
    return DashboardService(db)


@router.get(
    "/metrics",
    response_model=DashboardMetrics,
    dependencies=[Depends(require_roles(*DASHBOARD_VIEWERS))],
)
def dashboard_metrics(
    period_days: int = Query(30, ge=MIN_PERIOD_DAYS, le=MAX_PERIOD_DAYS),
    service: DashboardService = Depends(get_dashboard_service),
):
    return service.snapshot(period_days)
