"""Repository: expone operaciones del dominio Drop & Go apoyándose en el DAO."""
from typing import List

from sqlalchemy.orm import Session

from app.modules.drop_and_go.dao import DropAndGoDAO
from app.modules.drop_and_go.models import DropAndGoRequest
from app.modules.drop_and_go.schemas import DropAndGoCreateInput


class DropAndGoRepository:
    def __init__(self, db: Session, dao: DropAndGoDAO | None = None):
        self.db = db
        self.dao = dao or DropAndGoDAO(db)

    def register(self, citizen_id: int, payload: DropAndGoCreateInput) -> DropAndGoRequest:
        entity = self.dao.insert(
            citizen_id=citizen_id,
            container_code=payload.container_code,
            material_type=payload.material_type.upper(),
            weight_range_declared=payload.weight_range_declared,
            zone_sector=payload.zone_sector,
            status="REGISTRADA",
        )
        self.db.commit()
        self.db.refresh(entity)
        return entity

    def history_of(self, citizen_id: int) -> List[DropAndGoRequest]:
        return self.dao.select_by_citizen(citizen_id)
