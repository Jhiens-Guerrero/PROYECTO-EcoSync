"""Repository: expone operaciones del dominio Drop & Go apoyándose en el DAO."""
from typing import List

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.exceptions import ConflictError
from app.modules.drop_and_go.dao import DropAndGoDAO
from app.modules.drop_and_go.models import DropAndGoRequest, generate_unique_eco_code
from app.modules.drop_and_go.schemas import DropAndGoCreateInput

# Reintentos ante colisión del código aleatorio (P-12): una colisión nunca
# debe convertirse en un error 500.
MAX_CODE_ATTEMPTS = 3


class DropAndGoRepository:
    def __init__(self, db: Session, dao: DropAndGoDAO | None = None):
        self.db = db
        self.dao = dao or DropAndGoDAO(db)

    def register(self, citizen_id: int, payload: DropAndGoCreateInput) -> DropAndGoRequest:
        for _ in range(MAX_CODE_ATTEMPTS):
            try:
                with self.db.begin_nested():  # SAVEPOINT: solo se revierte este intento
                    entity = self.dao.insert(
                        package_code=generate_unique_eco_code(),
                        citizen_id=citizen_id,
                        container_code=payload.container_code,
                        material_type=payload.material_type.upper(),
                        weight_range_declared=payload.weight_range_declared,
                        zone_sector=payload.zone_sector,
                        status="REGISTRADA",
                    )
                break
            except IntegrityError as exc:
                if "package_code" not in str(exc.orig):
                    raise  # otra restricción: no es una colisión del código
        else:
            raise ConflictError("No se pudo generar un código único; inténtalo de nuevo")
        self.db.commit()
        self.db.refresh(entity)
        return entity

    def history_of(self, citizen_id: int) -> List[DropAndGoRequest]:
        return self.dao.select_by_citizen(citizen_id)