"""Endpoints del catálogo de recompensas (RF-020) y del canje (RF-006)."""
from typing import List, Literal

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.modules.auth.dependencies import CurrentUser, require_roles
from app.modules.auth.models import UserRole
from app.modules.catalog.schemas import (
    CitizenCatalogResponse,
    RedeemResponse,
    RedemptionResponse,
    RewardCreateInput,
    RewardResponse,
    RewardUpdateInput,
)
from app.modules.catalog.service import CatalogService

CATALOG_MANAGERS = (UserRole.ADMIN, UserRole.COORDINADOR)
CITIZENS = (UserRole.CIUDADANO,)

RedemptionStatus = Literal["SOLICITADO", "ENTREGADO", "ANULADO"]

router = APIRouter(prefix="/catalog", tags=["Catalogo y Canje de Recompensas (HU-006 / HU-020)"])


def get_catalog_service(db: Session = Depends(get_db)) -> CatalogService:
    return CatalogService(db)


# ------------------------------------------------------------ RF-006: ciudadano
@router.get("/me", response_model=CitizenCatalogResponse)
def my_catalog(
    citizen: CurrentUser = Depends(require_roles(*CITIZENS)),
    service: CatalogService = Depends(get_catalog_service),
):
    """Recompensas activas con ``affordable`` (alcanza el saldo) y ``available`` (hay stock)."""
    return service.citizen_catalog(citizen)


@router.post(
    "/rewards/{reward_id}/redeem",
    response_model=RedeemResponse,
    status_code=status.HTTP_201_CREATED,
)
def redeem_reward(
    reward_id: int,
    citizen: CurrentUser = Depends(require_roles(*CITIZENS)),
    service: CatalogService = Depends(get_catalog_service),
):
    """Canjea una recompensa con los puntos del ciudadano del token (no hay ``citizen_id`` en el cuerpo)."""
    return service.redeem(citizen, reward_id)


@router.get("/redemptions/me", response_model=List[RedemptionResponse])
def my_redemptions(
    citizen: CurrentUser = Depends(require_roles(*CITIZENS)),
    service: CatalogService = Depends(get_catalog_service),
):
    return service.my_redemptions(citizen)


# ------------------------------------------------------------ RF-020: gestión
@router.get(
    "/rewards",
    response_model=List[RewardResponse],
    dependencies=[Depends(require_roles(*CATALOG_MANAGERS))],
)
def list_rewards(
    include_inactive: bool = Query(True),
    service: CatalogService = Depends(get_catalog_service),
):
    return service.list_rewards(include_inactive)


@router.post(
    "/rewards",
    response_model=RewardResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_roles(*CATALOG_MANAGERS))],
)
def create_reward(payload: RewardCreateInput, service: CatalogService = Depends(get_catalog_service)):
    return service.create_reward(payload)


@router.put(
    "/rewards/{reward_id}",
    response_model=RewardResponse,
    dependencies=[Depends(require_roles(*CATALOG_MANAGERS))],
)
def update_reward(
    reward_id: int,
    payload: RewardUpdateInput,
    service: CatalogService = Depends(get_catalog_service),
):
    return service.update_reward(reward_id, payload)


@router.delete(
    "/rewards/{reward_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_roles(*CATALOG_MANAGERS))],
)
def deactivate_reward(reward_id: int, service: CatalogService = Depends(get_catalog_service)):
    """Desactivación lógica: la recompensa sale del catálogo, los canjes antiguos se conservan."""
    service.deactivate_reward(reward_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get(
    "/redemptions",
    response_model=List[RedemptionResponse],
    dependencies=[Depends(require_roles(*CATALOG_MANAGERS))],
)
def list_redemptions(
    status_filter: RedemptionStatus | None = Query(None, alias="status"),
    service: CatalogService = Depends(get_catalog_service),
):
    return service.list_redemptions(status_filter)


@router.post("/redemptions/{redemption_id}/deliver", response_model=RedemptionResponse)
def deliver_redemption(
    redemption_id: int,
    manager: CurrentUser = Depends(require_roles(*CATALOG_MANAGERS)),
    service: CatalogService = Depends(get_catalog_service),
):
    return service.mark_delivered(redemption_id, manager)


@router.post("/redemptions/{redemption_id}/cancel", response_model=RedemptionResponse)
def cancel_redemption(
    redemption_id: int,
    manager: CurrentUser = Depends(require_roles(*CATALOG_MANAGERS)),
    service: CatalogService = Depends(get_catalog_service),
):
    """Anula un canje SOLICITADO: devuelve los puntos (asiento CANJE positivo) y el stock."""
    return service.cancel(redemption_id, manager)
