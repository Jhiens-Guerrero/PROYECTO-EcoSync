"""Endpoints de la Billetera Ecológica (RF-005)."""
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.exceptions import ForbiddenError
from app.modules.auth.dependencies import CurrentUser, require_roles
from app.modules.auth.models import UserRole
from app.modules.rewards.repository import PointsRepository
from app.modules.rewards.schemas import WalletResponse
from app.modules.rewards.service import RewardsService

router = APIRouter(prefix="/rewards", tags=["Billetera Ecologica (HU-005)"])

ANY_AUTHENTICATED = tuple(UserRole)
WALLET_AUDITORS = (UserRole.ADMIN, UserRole.COORDINADOR, UserRole.SUPERVISOR)


def get_rewards_service(db: Session = Depends(get_db)) -> RewardsService:
    return RewardsService(PointsRepository(db))


@router.get("/wallet", response_model=WalletResponse)
def my_wallet(
    user: CurrentUser = Depends(require_roles(*ANY_AUTHENTICATED)),
    service: RewardsService = Depends(get_rewards_service),
):
    """Saldo, impacto ambiental acumulado e historial del propio usuario."""
    return service.wallet(user.id)


@router.get("/wallet/{citizen_id}", response_model=WalletResponse)
def citizen_wallet(
    citizen_id: int,
    viewer: CurrentUser = Depends(require_roles(*ANY_AUTHENTICATED)),
    service: RewardsService = Depends(get_rewards_service),
):
    """Billetera de un ciudadano; solo la propia, salvo para los roles de auditoría."""
    if viewer.id != citizen_id and viewer.role not in WALLET_AUDITORS:
        raise ForbiddenError("Solo puedes consultar tu propia billetera")
    return service.wallet(citizen_id)
