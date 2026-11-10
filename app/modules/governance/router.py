from typing import List

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.modules.auth.dependencies import require_roles
from app.modules.auth.models import UserRole
from app.modules.governance.repository import PolicyRepository, StaffRepository
from app.modules.governance.schemas import (
    MultiplierCreateInput,
    MultiplierResponse,
    ParameterResponse,
    ParameterUpdateInput,
    PoliciesResponse,
    StaffCreateInput,
    StaffResponse,
)
from app.modules.governance.service import GovernanceService

# Todo el módulo es administrativo: solo ADMIN (política de menor privilegio).
router = APIRouter(
    prefix="/governance",
    tags=["Gobernanza y Politicas de Negocio (HU-017 / HU-018)"],
    dependencies=[Depends(require_roles(UserRole.ADMIN))],
)


def get_service(db: Session = Depends(get_db)) -> GovernanceService:
    return GovernanceService(PolicyRepository(db), StaffRepository(db))


@router.get("/policies", response_model=PoliciesResponse)
def list_business_policies(service: GovernanceService = Depends(get_service)):
    return service.list_policies()


@router.put("/policies/parameters/{param_key}", response_model=ParameterResponse)
def update_system_parameter(
    param_key: str,
    payload: ParameterUpdateInput,
    service: GovernanceService = Depends(get_service),
):
    return service.update_parameter(param_key, payload)


@router.post(
    "/policies/multipliers",
    response_model=MultiplierResponse,
    status_code=status.HTTP_201_CREATED,
)
def upsert_material_multiplier(
    payload: MultiplierCreateInput, service: GovernanceService = Depends(get_service)
):
    return service.upsert_multiplier(payload)


@router.post("/staff", response_model=StaffResponse, status_code=status.HTTP_201_CREATED)
def register_operational_staff(
    payload: StaffCreateInput, service: GovernanceService = Depends(get_service)
):
    return service.register_staff(payload)


@router.get("/staff", response_model=List[StaffResponse])
def list_staff(service: GovernanceService = Depends(get_service)):
    return service.list_staff()


@router.delete("/staff/{user_id}")
def deactivate_staff_member(user_id: int, service: GovernanceService = Depends(get_service)):
    service.deactivate_staff(user_id)
    return {"status": "success", "message": f"Usuario {user_id} desactivado correctamente"}
