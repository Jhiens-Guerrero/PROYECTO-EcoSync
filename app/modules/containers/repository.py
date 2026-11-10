from typing import List

from geoalchemy2.elements import WKTElement
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.exceptions import ConflictError
from app.modules.containers.models import Container, DistrictBoundary

RIMAC_UBIGEO = "150128"


class ContainerRepository:
    """Repository: encapsula las consultas (incluidas las espaciales PostGIS)."""

    def __init__(self, db: Session):
        self.db = db

    @staticmethod
    def point(latitude: float, longitude: float) -> WKTElement:
        return WKTElement(f"POINT({longitude} {latitude})", srid=4326)

    def is_within_rimac(self, latitude: float, longitude: float) -> bool:
        point = func.ST_SetSRID(func.ST_MakePoint(longitude, latitude), 4326)
        stmt = select(func.ST_Covers(DistrictBoundary.geom, point)).where(
            DistrictBoundary.ubigeo == RIMAC_UBIGEO
        )
        result = self.db.scalar(stmt)
        if result is None:
            raise RuntimeError("No se encontro el limite distrital del Rimac.")
        return bool(result)

    def add(self, entity: Container) -> Container:
        try:
            self.db.add(entity)
            self.db.commit()
            self.db.refresh(entity)
        except IntegrityError:
            self.db.rollback()
            raise ConflictError("El código del contenedor ya está registrado")
        return entity

    def get(self, container_id: int) -> Container | None:
        return self.db.get(Container, container_id)

    def get_by_code(self, code: str) -> Container | None:
        return self.db.scalar(select(Container).where(Container.code == code))

    def list_all(self) -> List[Container]:
        return list(self.db.scalars(select(Container).order_by(Container.id)).all())

    def find_nearby(self, lat: float, lon: float, radius_m: float = 2500.0) -> List[Container]:
        ref_point = func.ST_SetSRID(func.ST_MakePoint(lon, lat), 4326)
        stmt = select(Container).where(
            Container.status != "INACTIVO",
            func.ST_DWithin(Container.geom, ref_point, radius_m),
        )
        return list(self.db.scalars(stmt).all())

    def save(self, container: Container) -> Container:
        try:
            self.db.commit()
            self.db.refresh(container)
        except Exception:
            self.db.rollback()
            raise
        return container
