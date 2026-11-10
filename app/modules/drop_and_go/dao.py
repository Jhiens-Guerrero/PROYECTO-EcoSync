"""DAO: acceso a datos "crudo" de la tabla ``drop_and_go_requests``.

El DAO solo sabe de filas/SQL (insertar, consultar, actualizar). Las reglas de negocio
y la composición de varios orígenes viven en el Repository y en el Service.
"""
from typing import List

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.drop_and_go.models import CitizenAlertNotification, DropAndGoRequest


class DropAndGoDAO:
    def __init__(self, db: Session):
        self.db = db

    def insert(self, **fields) -> DropAndGoRequest:
        row = DropAndGoRequest(**fields)
        self.db.add(row)
        self.db.flush()
        return row

    def select_by_citizen(self, citizen_id: int) -> List[DropAndGoRequest]:
        stmt = (
            select(DropAndGoRequest)
            .where(DropAndGoRequest.citizen_id == citizen_id)
            .order_by(DropAndGoRequest.created_at.desc(), DropAndGoRequest.id.desc())
        )
        return list(self.db.scalars(stmt).all())

    def select_registered_by_container(self, container_code: str) -> List[DropAndGoRequest]:
        stmt = select(DropAndGoRequest).where(
            DropAndGoRequest.container_code == container_code,
            DropAndGoRequest.status == "REGISTRADA",
        )
        return list(self.db.scalars(stmt).all())

    def select_registered_by_sector(self, sector: str) -> List[DropAndGoRequest]:
        stmt = select(DropAndGoRequest).where(
            DropAndGoRequest.zone_sector == sector,
            DropAndGoRequest.status == "REGISTRADA",
        )
        return list(self.db.scalars(stmt).all())

    def insert_notification(self, **fields) -> CitizenAlertNotification:
        row = CitizenAlertNotification(**fields)
        self.db.add(row)
        return row
