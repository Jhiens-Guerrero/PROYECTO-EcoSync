from typing import List

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.modules.auth.dependencies import CurrentUser, get_current_user, require_roles
from app.modules.auth.models import UserRole
from app.modules.containers.repository import ContainerRepository
from app.modules.containers.schemas import ContainerCreate, ContainerResponse, ContainerUpdate
from app.modules.containers.service import ContainerService, ContainerThresholdService

router = APIRouter(prefix="/containers", tags=["Gestión Geoespacial de Contenedores"])

MANAGERS = (UserRole.ADMIN, UserRole.COORDINADOR)


def get_container_service(db: Session = Depends(get_db)) -> ContainerService:
    return ContainerService(ContainerRepository(db))


@router.post(
    "/",
    response_model=ContainerResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_roles(*MANAGERS))],
)
def create_container(payload: ContainerCreate, service: ContainerService = Depends(get_container_service)):
    return service.create(payload)


@router.get("/", response_model=List[ContainerResponse])
def list_containers(service: ContainerService = Depends(get_container_service)):
    return service.list_all()


@router.get("/nearby", response_model=List[ContainerResponse])
def get_nearby_containers(
    lat: float = Query(-12.033, ge=-90.0, le=90.0),
    lon: float = Query(-77.029, ge=-180.0, le=180.0),
    radius_m: float = Query(2500.0, ge=100.0, le=10000.0),
    service: ContainerService = Depends(get_container_service),
):
    return service.nearby(lat, lon, radius_m)


@router.get("/nearby/geojson")
def get_nearby_containers_geojson(
    lat: float = Query(-12.033, ge=-90.0, le=90.0),
    lon: float = Query(-77.029, ge=-180.0, le=180.0),
    radius_m: float = Query(2500.0, ge=100.0, le=10000.0),
    service: ContainerService = Depends(get_container_service),
):
    features = [
        {
            "type": "Feature",
            "geometry": {"type": "Point", "coordinates": [c.longitude, c.latitude]},
            "properties": {
                "id": c.id,
                "code": c.code,
                "name": c.name,
                "address": c.address,
                "status": c.status,
                "capacity_kg": c.capacity_kg,
                "current_reports_count": c.current_reports_count,
            },
        }
        for c in service.nearby(lat, lon, radius_m)
    ]
    return {"type": "FeatureCollection", "features": features}


@router.put(
    "/{container_id}",
    response_model=ContainerResponse,
    dependencies=[Depends(require_roles(*MANAGERS))],
)
def update_container(
    container_id: int,
    payload: ContainerUpdate,
    service: ContainerService = Depends(get_container_service),
):
    return service.update(container_id, payload)


@router.delete(
    "/{container_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_roles(*MANAGERS))],
)
def delete_container(container_id: int, service: ContainerService = Depends(get_container_service)):
    service.deactivate(container_id)


@router.post(
    "/{container_id}/reactivate",
    response_model=ContainerResponse,
    dependencies=[Depends(require_roles(*MANAGERS))],
)
def reactivate_container(container_id: int, service: ContainerService = Depends(get_container_service)):
    """RF-021: devuelve a servicio un contenedor desactivado (409 si no está inactivo)."""
    return service.reactivate(container_id)


@router.post("/{container_id}/report-full", status_code=status.HTTP_200_OK)
def report_container_full(
    container_id: int,
    current: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """El ciudadano sale del token (no del cuerpo): evita suplantar a otros."""
    return ContainerThresholdService(db).report_container_full(
        container_id=container_id, citizen_id=current.id
    )
