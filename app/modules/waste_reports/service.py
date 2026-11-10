from app.core.exceptions import ValidationDomainError
from app.modules.containers.repository import ContainerRepository
from app.modules.waste_reports.repository import WasteReportRepository
from app.modules.waste_reports.schemas import WasteReportCreate


class WasteReportService:
    """Valida que la denuncia esté dentro del distrito antes de persistirla."""

    def __init__(self, repo: WasteReportRepository, geo: ContainerRepository):
        self.repo = repo
        self.geo = geo

    def create(self, citizen_id: int, payload: WasteReportCreate):
        if not self.geo.is_within_rimac(payload.latitude, payload.longitude):
            raise ValidationDomainError("La denuncia debe ubicarse dentro del distrito del Rímac")
        return self.repo.create(citizen_id, payload)

    def pending(self):
        return self.repo.get_pending()
