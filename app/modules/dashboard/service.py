"""Caso de uso del panel de control (RF-019)."""
from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from app.core.exceptions import ValidationDomainError
from app.modules.dashboard.repository import DashboardRepository

MIN_PERIOD_DAYS = 1
MAX_PERIOD_DAYS = 365


class DashboardService:
    def __init__(self, db: Session, repo: DashboardRepository | None = None):
        self.db = db
        self.repo = repo or DashboardRepository(db)

    def snapshot(self, period_days: int = 30, now: datetime | None = None) -> dict:
        """Métricas del sistema. Los indicadores "del periodo" cuentan desde ``now - period_days``;
        los de estado (contenedores, rutas activas, pendientes) son la foto actual."""
        if not MIN_PERIOD_DAYS <= period_days <= MAX_PERIOD_DAYS:
            raise ValidationDomainError(
                f"period_days debe estar entre {MIN_PERIOD_DAYS} y {MAX_PERIOD_DAYS}"
            )
        generated_at = now or datetime.now(timezone.utc).replace(tzinfo=None)
        since = generated_at - timedelta(days=period_days)

        containers = self.repo.container_counts()
        ledger = self.repo.ledger_totals(since)
        packages = self.repo.package_counts(since)

        return {
            "period_days": period_days,
            "generated_at": generated_at,
            "containers": {
                "active": containers["available"] + containers["full"],
                **containers,
            },
            "routes": self.repo.route_counts(since),
            "processing": {
                **packages,
                "total_weight_kg": ledger["total_weight_kg"],
                "total_co2_saved_kg": ledger["total_co2_saved_kg"],
            },
            "points": {
                "points_awarded": ledger["points_awarded"],
                "points_redeemed_net": ledger["points_redeemed_net"],
                "redemptions_pending_delivery": self.repo.pending_redemptions(),
            },
            "waste": {"pending_reports": self.repo.pending_waste_reports()},
            "materials": self.repo.materials(since),
        }
