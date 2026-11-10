from typing import List

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.modules.auth.dependencies import CurrentUser, require_roles
from app.modules.auth.models import UserRole
from app.modules.drop_and_go.schemas import DropAndGoCreateInput, DropAndGoResponse, MessageResponse
from app.modules.drop_and_go.service import DropAndGoService

router = APIRouter(prefix="/drop-and-go", tags=["Solicitudes Drop & Go (HU-003 / HU-011)"])

ANY_AUTHENTICATED = tuple(UserRole)
FIELD_STAFF = (UserRole.ADMIN, UserRole.COORDINADOR, UserRole.OPERARIO, UserRole.CONDUCTOR)


def get_service(db: Session = Depends(get_db)) -> DropAndGoService:
    return DropAndGoService(db)


@router.post("/requests", response_model=DropAndGoResponse, status_code=status.HTTP_201_CREATED)
def create_drop_and_go_request(
    payload: DropAndGoCreateInput,
    user: CurrentUser = Depends(require_roles(UserRole.CIUDADANO)),
    service: DropAndGoService = Depends(get_service),
):
    return service.create_request(user, payload)


@router.get("/requests/citizen/{citizen_id}", response_model=List[DropAndGoResponse])
def get_citizen_requests(
    citizen_id: int,
    user: CurrentUser = Depends(require_roles(*ANY_AUTHENTICATED)),
    service: DropAndGoService = Depends(get_service),
):
    return service.history(user, citizen_id)


@router.post(
    "/containers/{container_code}/empty",
    response_model=MessageResponse,
    dependencies=[Depends(require_roles(*FIELD_STAFF))],
)
def mark_container_emptied(container_code: str, service: DropAndGoService = Depends(get_service)):
    service.empty_container(container_code)
    return MessageResponse(
        status="success",
        message=f"Contenedor {container_code} vaciado y solicitudes actualizadas.",
    )


@router.post(
    "/sectors/{zone_sector}/announce-arrival",
    response_model=MessageResponse,
    dependencies=[Depends(require_roles(UserRole.ADMIN, UserRole.COORDINADOR, UserRole.CONDUCTOR))],
)
def announce_truck_arrival(zone_sector: str, service: DropAndGoService = Depends(get_service)):
    service.announce_arrival(zone_sector)
    return MessageResponse(
        status="success", message=f"Alertas emitidas para vecinos del sector {zone_sector}."
    )
