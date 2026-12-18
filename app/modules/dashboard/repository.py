"""Consultas agregadas del panel (RF-019): solo ``COUNT``/``SUM`` en SQL.

Las constantes de estado se importan de los módulos dueños para no repetir
cadenas. Contenedores y denuncias no declaran constantes en ``main``; sus
valores se nombran aquí una sola vez.
"""
from datetime import datetime

from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from app.modules.catalog.models import REDEMPTION_REQUESTED, Redemption
from app.modules.containers.models import Container
from app.modules.drop_and_go.models import STATUS_PROCESSED, STATUS_REJECTED, DropAndGoRequest
from app.modules.rewards.models import CREDIT, REDEMPTION, PointsTransaction
from app.modules.routing.models import ROUTE_COMPLETED, STOP_DONE, CollectionRoute, RouteStop
from app.modules.waste_reports.models import AbandonedWasteReport

CONTAINER_AVAILABLE = "DISPONIBLE"
CONTAINER_FULL = "LLENO"
CONTAINER_INACTIVE = "INACTIVO"
WASTE_PENDING = "PENDIENTE"


def _count_if(condition):
    return func.coalesce(func.sum(case((condition, 1), else_=0)), 0)


class DashboardRepository:
    def __init__(self, db: Session):
        self.db = db

    def container_counts(self) -> dict:
        available, full, inactive = self.db.execute(
            select(
                _count_if(Container.status == CONTAINER_AVAILABLE),
                _count_if(Container.status == CONTAINER_FULL),
                _count_if(Container.status == CONTAINER_INACTIVE),
            )
        ).one()
        return {"available": int(available), "full": int(full), "inactive": int(inactive)}

    def route_counts(self, since: datetime) -> dict:
        active, completed = self.db.execute(
            select(
                _count_if(CollectionRoute.status != ROUTE_COMPLETED),
                _count_if(
                    (CollectionRoute.status == ROUTE_COMPLETED)
                    & (CollectionRoute.finished_at >= since)
                ),
            )
        ).one()
        stops = self.db.scalar(
            select(func.count()).select_from(RouteStop).where(
                RouteStop.status == STOP_DONE, RouteStop.completed_at >= since
            )
        )
        return {
            "active": int(active),
            "completed_in_period": int(completed),
            "stops_completed_in_period": int(stops or 0),
        }

    def package_counts(self, since: datetime) -> dict:
        processed, rejected = self.db.execute(
            select(
                _count_if(DropAndGoRequest.status == STATUS_PROCESSED),
                _count_if(DropAndGoRequest.status == STATUS_REJECTED),
            ).where(DropAndGoRequest.processed_at >= since)
        ).one()
        return {"packages_processed": int(processed), "packages_rejected": int(rejected)}

    def ledger_totals(self, since: datetime) -> dict:
        """Peso, CO₂ y puntos del libro mayor del Integrante 2.

        ``CANJE`` es negativo al canjear y positivo al anular (``refund``), así
        que ``-SUM`` da el canje NETO de reintegros.
        """
        weight, co2, awarded, redeemed_sum = self.db.execute(
            select(
                func.coalesce(func.sum(PointsTransaction.weight_kg), 0.0),
                func.coalesce(func.sum(PointsTransaction.co2_saved_kg), 0.0),
                func.coalesce(
                    func.sum(case((PointsTransaction.transaction_type == CREDIT, PointsTransaction.points), else_=0)), 0
                ),
                func.coalesce(
                    func.sum(case((PointsTransaction.transaction_type == REDEMPTION, PointsTransaction.points), else_=0)), 0
                ),
            ).where(PointsTransaction.created_at >= since)
        ).one()
        return {
            "total_weight_kg": round(float(weight), 3),
            "total_co2_saved_kg": round(float(co2), 3),
            "points_awarded": int(awarded),
            "points_redeemed_net": -int(redeemed_sum),
        }

    def pending_redemptions(self) -> int:
        stmt = select(func.count()).select_from(Redemption).where(
            Redemption.status == REDEMPTION_REQUESTED
        )
        return int(self.db.scalar(stmt) or 0)

    def pending_waste_reports(self) -> int:
        stmt = select(func.count()).select_from(AbandonedWasteReport).where(
            AbandonedWasteReport.status == WASTE_PENDING
        )
        return int(self.db.scalar(stmt) or 0)

    def materials(self, since: datetime) -> list[dict]:
        weight = func.coalesce(func.sum(PointsTransaction.weight_kg), 0.0)
        stmt = (
            select(
                PointsTransaction.material_type,
                weight.label("weight_kg"),
                func.coalesce(func.sum(PointsTransaction.points), 0).label("points"),
            )
            .where(
                PointsTransaction.material_type.is_not(None),
                PointsTransaction.created_at >= since,
            )
            .group_by(PointsTransaction.material_type)
            .order_by(weight.desc(), PointsTransaction.material_type)
        )
        return [
            {"material_type": m, "weight_kg": round(float(w), 3), "points": int(p)}
            for m, w, p in self.db.execute(stmt).all()
        ]
