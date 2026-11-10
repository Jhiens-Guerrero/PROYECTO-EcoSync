from typing import List

from sqlalchemy.orm import Session

from app.core.exceptions import ForbiddenError, NotFoundError
from app.modules.auth.dependencies import CurrentUser
from app.modules.auth.models import UserRole
from app.modules.containers.repository import ContainerRepository
from app.modules.drop_and_go.models import DropAndGoRequest
from app.modules.drop_and_go.observers import (
    CONTAINER_EMPTIED,
    TRUCK_ARRIVING_SECTOR,
    CollectionEventBus,
)
from app.modules.drop_and_go.repository import DropAndGoRepository
from app.modules.drop_and_go.schemas import DropAndGoCreateInput

HISTORY_VIEWERS = (UserRole.ADMIN, UserRole.COORDINADOR, UserRole.SUPERVISOR)


class DropAndGoService:
    def __init__(
        self,
        db: Session,
        repo: DropAndGoRepository | None = None,
        containers: ContainerRepository | None = None,
        bus: CollectionEventBus | None = None,
    ):
        self.db = db
        self.repo = repo or DropAndGoRepository(db)
        self.containers = containers or ContainerRepository(db)
        self.bus = bus or CollectionEventBus()

    def create_request(self, citizen: CurrentUser, payload: DropAndGoCreateInput) -> DropAndGoRequest:
        container = self.containers.get_by_code(payload.container_code)
        if container is None or container.status == "INACTIVO":
            raise NotFoundError("Contenedor no encontrado o inactivo")
        return self.repo.register(citizen.id, payload)

    def history(self, viewer: CurrentUser, citizen_id: int) -> List[DropAndGoRequest]:
        if viewer.id != citizen_id and viewer.role not in HISTORY_VIEWERS:
            raise ForbiddenError("Solo puedes ver tus propias solicitudes")
        return self.repo.history_of(citizen_id)

    def empty_container(self, container_code: str) -> None:
        if self.containers.get_by_code(container_code) is None:
            raise NotFoundError("Contenedor no encontrado")
        self._publish({"event_type": CONTAINER_EMPTIED, "container_code": container_code})

    def announce_arrival(self, zone_sector: str) -> None:
        self._publish({"event_type": TRUCK_ARRIVING_SECTOR, "zone_sector": zone_sector})

    def _publish(self, event: dict) -> None:
        try:
            self.bus.publish(self.db, event)
            self.db.commit()  # un único commit: los observadores comparten transacción
        except Exception:
            self.db.rollback()
            raise
