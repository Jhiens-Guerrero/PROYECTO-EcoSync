"""Endpoints del módulo de procesamiento en planta (RF-013, RF-014, RF-015, RF-016)."""
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.modules.auth.dependencies import CurrentUser, require_roles
from app.modules.auth.models import UserRole
from app.modules.plant.schemas import (
    PackageLookupResponse,
    PackageValidationInput,
    PackageValidationResponse,
    QuoteResponse,
)
from app.modules.plant.service import PlantValidationService

# RF-013: módulo de acceso exclusivo para el personal de planta. Se incluye
# ADMIN para soporte y auditoría; el ciudadano y el conductor quedan fuera.
PLANT_STAFF = (UserRole.OPERARIO, UserRole.ADMIN)

router = APIRouter(
    prefix="/plant",
    tags=["Procesamiento en Planta (HU-005)"],
    dependencies=[Depends(require_roles(*PLANT_STAFF))],
)


def get_plant_service(db: Session = Depends(get_db)) -> PlantValidationService:
    return PlantValidationService(db)


@router.get("/packages/{package_code}", response_model=PackageLookupResponse)
def lookup_package(
    package_code: str, service: PlantValidationService = Depends(get_plant_service)
):
    """RF-014: identifica el paquete y devuelve al ciudadano y el material declarado."""
    return service.lookup(package_code)


@router.get("/quote", response_model=QuoteResponse)
def quote_points(
    material_type: str = Query(..., min_length=2, max_length=40, examples=["PLASTICO"]),
    weight_kg: float = Query(..., gt=0, le=500, examples=[7.4]),
    service: PlantValidationService = Depends(get_plant_service),
):
    """Previsualiza los puntos antes de confirmar; no persiste nada."""
    return service.quote(material_type, weight_kg)


@router.post("/packages/{package_code}/validate", response_model=PackageValidationResponse)
def validate_package(
    package_code: str,
    payload: PackageValidationInput,
    operator: CurrentUser = Depends(require_roles(*PLANT_STAFF)),
    service: PlantValidationService = Depends(get_plant_service),
):
    """RF-015 y RF-016: registra el peso real y acredita los Puntos Ecológicos.

    El operario se identifica con el token: queda trazado quién validó cada
    paquete sin que el cliente pueda falsear ese dato.
    """
    return service.validate_package(package_code, payload, operator)
