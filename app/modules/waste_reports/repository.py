from typing import List

from geoalchemy2.elements import WKTElement
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.waste_reports.models import AbandonedWasteReport
from app.modules.waste_reports.schemas import WasteReportCreate


class WasteReportRepository:
    def __init__(self, db: Session):
        self.db = db

    def create(self, citizen_id: int, payload: WasteReportCreate) -> AbandonedWasteReport:
        entity = AbandonedWasteReport(
            citizen_id=citizen_id,
            description=payload.description,
            photo_evidence_url=payload.photo_evidence_url,
            address_reference=payload.address_reference,
            latitude=payload.latitude,
            longitude=payload.longitude,
            geom=WKTElement(f"POINT({payload.longitude} {payload.latitude})", srid=4326),
            status="PENDIENTE",
        )
        self.db.add(entity)
        self.db.commit()
        self.db.refresh(entity)
        return entity

    def get_pending(self) -> List[AbandonedWasteReport]:
        stmt = (
            select(AbandonedWasteReport)
            .where(AbandonedWasteReport.status == "PENDIENTE")
            .order_by(AbandonedWasteReport.created_at.desc(), AbandonedWasteReport.id.desc())
        )
        return list(self.db.scalars(stmt).all())
