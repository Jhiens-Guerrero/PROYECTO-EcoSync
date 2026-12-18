from typing import List

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.modules.auth.dependencies import CurrentUser, require_roles
from app.modules.auth.models import UserRole
from app.modules.governance.repository import PolicyRepository, StaffRepository
from app.modules.governance.schemas import (
    MultiplierCreateInput,
    MultiplierResponse,
    ParameterResponse,
    ParameterUpdateInput,
    PoliciesResponse,
    StaffAssignmentInput,
    StaffAssignmentResponse,
    StaffCreateInput,
    StaffPasswordResetInput,
    StaffResponse,
    StaffUpdateInput,
)
from app.modules.governance.service import GovernanceService

# Menor privilegio por endpoint: las políticas siguen siendo solo del ADMIN;
# el personal lo gestionan ADMIN y SUPERVISOR, con el alcance que fija el servicio.
POLICY_ADMINS = (UserRole.ADMIN,)
STAFF_MANAGERS = (UserRole.ADMIN, UserRole.SUPERVISOR)

router = APIRouter(
    prefix="/governance",
    tags=["Gobernanza y Politicas de Negocio (HU-017 / HU-018 / HU-022)"],
)


def get_service(db: Session = Depends(get_db)) -> GovernanceService:
    return GovernanceService(PolicyRepository(db), StaffRepository(db))


# ------------------------------------------------------------------ RF-018
@router.get(
    "/policies",
    response_model=PoliciesResponse,
    dependencies=[Depends(require_roles(*POLICY_ADMINS))],
)
def list_business_policies(service: GovernanceService = Depends(get_service)):
    return service.list_policies()


@router.put(
    "/policies/parameters/{param_key}",
    response_model=ParameterResponse,
    dependencies=[Depends(require_roles(*POLICY_ADMINS))],
)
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
    dependencies=[Depends(require_roles(*POLICY_ADMINS))],
)
def upsert_material_multiplier(
    payload: MultiplierCreateInput, service: GovernanceService = Depends(get_service)
):
    return service.upsert_multiplier(payload)


# --------------------------------------------------------- RF-017 / RF-022
@router.post("/staff", response_model=StaffResponse, status_code=status.HTTP_201_CREATED)
def register_operational_staff(
    payload: StaffCreateInput,
    manager: CurrentUser = Depends(require_roles(*STAFF_MANAGERS)),
    service: GovernanceService = Depends(get_service),
):
    return service.register_staff(manager, payload)


@router.get("/staff", response_model=List[StaffResponse])
def list_staff(
    manager: CurrentUser = Depends(require_roles(*STAFF_MANAGERS)),
    service: GovernanceService = Depends(get_service),
):
    """Personal visible según el rol: ADMIN ve todo; SUPERVISOR, solo CONDUCTOR y OPERARIO."""
    return service.list_staff(manager)


@router.put("/staff/{user_id}", response_model=StaffResponse)
def update_staff_member(
    user_id: int,
    payload: StaffUpdateInput,
    manager: CurrentUser = Depends(require_roles(*STAFF_MANAGERS)),
    service: GovernanceService = Depends(get_service),
):
    """Edita nombre, correo y sector; ``is_active: true`` reactiva. El rol no se edita."""
    return service.update_staff(manager, user_id, payload)


@router.put("/staff/{user_id}/password", status_code=status.HTTP_204_NO_CONTENT)
def reset_staff_password(
    user_id: int,
    payload: StaffPasswordResetInput,
    manager: CurrentUser = Depends(require_roles(*STAFF_MANAGERS)),
    service: GovernanceService = Depends(get_service),
):
    service.reset_staff_password(manager, user_id, payload.new_password)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.put("/staff/{user_id}/assignment", response_model=StaffAssignmentResponse)
def assign_staff_shift(
    user_id: int,
    payload: StaffAssignmentInput,
    manager: CurrentUser = Depends(require_roles(*STAFF_MANAGERS)),
    service: GovernanceService = Depends(get_service),
):
    """Turno (MANANA, TARDE, NOCHE) y zona de un CONDUCTOR u OPERARIO (RF-022)."""
    return service.assign_shift(manager, user_id, payload)


@router.delete("/staff/{user_id}")
def deactivate_staff_member(
    user_id: int,
    manager: CurrentUser = Depends(require_roles(*STAFF_MANAGERS)),
    service: GovernanceService = Depends(get_service),
):
    service.deactivate_staff(manager, user_id)
    return {"status": "success", "message": f"Usuario {user_id} desactivado correctamente"}
