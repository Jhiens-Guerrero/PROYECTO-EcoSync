from typing import List

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.modules.auth.dependencies import CurrentUser, require_roles
from app.modules.auth.models import UserRole
from app.modules.containers.repository import ContainerRepository
from app.modules.waste_reports.repository import WasteReportRepository
from app.modules.waste_reports.schemas import WasteReportCreate, WasteReportResponse
from app.modules.waste_reports.service import WasteReportService

router = APIRouter(prefix="/waste-reports", tags=["Waste Reports"])


def get_service(db: Session = Depends(get_db)) -> WasteReportService:
    return WasteReportService(WasteReportRepository(db), ContainerRepository(db))


@router.post("/", response_model=WasteReportResponse, status_code=status.HTTP_201_CREATED)
def create_report(
    payload: WasteReportCreate,
    user: CurrentUser = Depends(require_roles(UserRole.CIUDADANO)),
    service: WasteReportService = Depends(get_service),
):
    return service.create(user.id, payload)


@router.get(
    "/pending",
    response_model=List[WasteReportResponse],
    dependencies=[Depends(require_roles(UserRole.ADMIN, UserRole.COORDINADOR, UserRole.SUPERVISOR))],
)
def get_pending_reports(service: WasteReportService = Depends(get_service)):
    return service.pending()
