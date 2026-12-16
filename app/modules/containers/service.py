from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import ConflictError, NotFoundError, ValidationDomainError
from app.modules.containers.models import (
    Container,
    ContainerCitizenReport,
    ContainerFullEvent,
)
from app.modules.containers.repository import ContainerRepository
from app.modules.containers.schemas import ContainerCreate, ContainerUpdate
from app.modules.governance.repository import PolicyRepository

THRESHOLD_KEY = "DEFAULT_CONTAINER_REPORT_THRESHOLD"


class ContainerService:
    """Casos de uso de gestión de contenedores (reglas de negocio)."""

    def __init__(self, repo: ContainerRepository):
        self.repo = repo

    def create(self, payload: ContainerCreate) -> Container:
        if not self.repo.is_within_rimac(payload.latitude, payload.longitude):
            raise ValidationDomainError("El contenedor debe ubicarse dentro del distrito del Rímac")
        entity = Container(
            code=payload.code,
            name=payload.name,
            address=payload.address,
            latitude=payload.latitude,
            longitude=payload.longitude,
            geom=self.repo.point(payload.latitude, payload.longitude),
            status="DISPONIBLE",
            current_reports_count=0,
            capacity_kg=payload.capacity_kg,
        )
        return self.repo.add(entity)

    def list_all(self):
        return self.repo.list_all()

    def nearby(self, lat: float, lon: float, radius_m: float):
        return self.repo.find_nearby(lat=lat, lon=lon, radius_m=radius_m)

    def update(self, container_id: int, payload: ContainerUpdate) -> Container:
        container = self.repo.get(container_id)
        if container is None or container.status == "INACTIVO":
            raise NotFoundError("Contenedor no encontrado o inactivo")
        if not self.repo.is_within_rimac(payload.latitude, payload.longitude):
            raise ValidationDomainError(
                "Las nuevas coordenadas deben estar dentro del distrito del Rímac"
            )
        container.name = payload.name
        container.address = payload.address
        container.latitude = payload.latitude
        container.longitude = payload.longitude
        container.capacity_kg = payload.capacity_kg
        container.geom = self.repo.point(payload.latitude, payload.longitude)
        return self.repo.save(container)

    def deactivate(self, container_id: int) -> None:
        container = self.repo.get(container_id)
        if container is None or container.status == "INACTIVO":
            raise NotFoundError("Contenedor no encontrado o ya inactivo")
        container.status = "INACTIVO"
        self.repo.save(container)

    def reactivate(self, container_id: int) -> Container:
        """Devuelve a servicio un contenedor desactivado (RF-021).

        El contador se pone a cero, como al vaciarlo en recolección. Los votos
        ciudadanos anteriores se conservan: el historial no se borra.
        """
        container = self.repo.get(container_id)
        if container is None:
            raise NotFoundError("Contenedor no encontrado")
        if container.status != "INACTIVO":
            raise ConflictError("Solo se puede reactivar un contenedor inactivo")
        container.status = "DISPONIBLE"
        container.current_reports_count = 0
        return self.repo.save(container)


class ContainerThresholdService:
    """Registra reportes ciudadanos de "contenedor lleno" aplicando el umbral vigente.

    El umbral se lee de la política persistida (RF-018, editable en caliente desde
    gobernanza); si aún no existe en BD se usa el valor por defecto de la configuración.
    """

    def __init__(self, db: Session):
        self.db = db
        self.settings = get_settings()
        self.policies = PolicyRepository(db)

    def current_threshold(self) -> int:
        value = self.policies.get_value(THRESHOLD_KEY)
        if value is None:
            return self.settings.DEFAULT_CONTAINER_REPORT_THRESHOLD
        return max(1, int(value))

    def report_container_full(self, container_id: int, citizen_id: int) -> dict:
        if citizen_id <= 0:
            raise ValidationDomainError("El identificador del ciudadano debe ser positivo")

        threshold = self.current_threshold()
        self.db.rollback()  # cierra la lectura previa; el bloqueo se toma a continuación

        container = self.db.scalar(
            select(Container).where(Container.id == container_id).with_for_update()
        )
        if container is None or container.status == "INACTIVO":
            self.db.rollback()
            raise NotFoundError("Contenedor no encontrado o inactivo")

        if container.status == "LLENO":
            self.db.rollback()
            raise ConflictError("El contenedor ya se encuentra lleno")

        duplicate = self.db.scalar(
            select(ContainerCitizenReport).where(
                ContainerCitizenReport.container_id == container_id,
                ContainerCitizenReport.citizen_id == citizen_id,
            )
        )
        if duplicate:
            self.db.rollback()
            raise ConflictError("El ciudadano ya reportó este contenedor")

        try:
            self.db.add(ContainerCitizenReport(container_id=container_id, citizen_id=citizen_id))
            container.current_reports_count += 1

            if container.current_reports_count >= threshold:
                container.status = "LLENO"
                self.db.add(ContainerFullEvent(container_id=container_id, event_type="container.full"))

            self.db.commit()
            self.db.refresh(container)
        except Exception:
            self.db.rollback()
            raise

        return {
            "container_code": container.code,
            "reports_registered": container.current_reports_count,
            "threshold_required": threshold,
            "current_status": container.status,
            "ready_for_tsp_collection": container.status == "LLENO",
        }
