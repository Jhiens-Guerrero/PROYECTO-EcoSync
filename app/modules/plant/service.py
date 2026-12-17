"""Casos de uso del procesamiento en planta (RF-014, RF-015, RF-016)."""
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.core.exceptions import ConflictError, NotFoundError, ValidationDomainError
from app.modules.auth.dependencies import CurrentUser
from app.modules.drop_and_go.models import (
    CLOSED_STATUSES,
    STATUS_COLLECTED,
    STATUS_PROCESSED,
    STATUS_REGISTERED,
    STATUS_REJECTED,
)
from app.modules.plant.repository import PlantRepository
from app.modules.plant.schemas import PackageValidationInput
from app.modules.rewards.repository import PointsRepository
from app.modules.rewards.service import RewardsService

# Estados desde los que todavía puede validarse un paquete. Se admite
# REGISTRADA además de RECOLECTADA porque en la práctica un ciudadano puede
# llevar el paquete directamente a la planta sin pasar por el camión.
VALIDATABLE_STATUSES = (STATUS_COLLECTED, STATUS_REGISTERED)


class PlantValidationService:
    def __init__(
        self,
        db: Session,
        repo: PlantRepository | None = None,
        rewards: RewardsService | None = None,
    ):
        self.db = db
        self.repo = repo or PlantRepository(db)
        self.rewards = rewards or RewardsService(PointsRepository(db))

    # ------------------------------------------------------------- RF-014
    def lookup(self, package_code: str) -> dict:
        """Recupera los datos del paquete a partir de su código identificador."""
        package = self.repo.find_package(package_code)
        if package is None:
            raise NotFoundError(f"No existe ningún paquete con el código {package_code}")

        return {
            "package_code": package.package_code,
            "citizen_id": package.citizen_id,
            "citizen_name": self.repo.citizen_name(package.citizen_id),
            "material_type_declared": package.material_type,
            "weight_range_declared": package.weight_range_declared,
            "container_code": package.container_code,
            "zone_sector": package.zone_sector,
            "status": package.status,
            "created_at": package.created_at,
            "available_materials": self.rewards.repo.active_materials(),
            "can_be_validated": package.status in VALIDATABLE_STATUSES,
        }

    def quote(self, material_type: str, weight_kg: float) -> dict:
        """Previsualiza los puntos sin confirmar nada."""
        points, co2 = self.rewards.quote(material_type, weight_kg)
        return {
            "material_type": material_type.upper(),
            "weight_kg": weight_kg,
            "points": points,
            "co2_saved_kg": co2,
        }

    # ------------------------------------------------- RF-015 y RF-016
    def validate_package(
        self, package_code: str, payload: PackageValidationInput, operator: CurrentUser
    ) -> dict:
        """Registra el pesaje, clasifica el material y acredita los puntos.

        Todo ocurre en una sola transacción: el estado del paquete, el asiento
        del libro de puntos y el nuevo saldo del ciudadano se confirman juntos o
        no se confirma ninguno.
        """
        # Se cierra cualquier lectura previa antes de tomar el bloqueo, igual
        # que hace ContainerThresholdService con los reportes ciudadanos.
        self.db.rollback()

        package = self.repo.lock_package(package_code)
        if package is None:
            self.db.rollback()
            raise NotFoundError(f"No existe ningún paquete con el código {package_code}")

        if package.status in CLOSED_STATUSES:
            self.db.rollback()
            raise ConflictError(
                f"El paquete {package.package_code} ya fue procesado "
                f"(estado actual: {package.status})"
            )
        if package.status not in VALIDATABLE_STATUSES:
            self.db.rollback()
            raise ValidationDomainError(
                f"El paquete no puede validarse en estado {package.status}"
            )

        try:
            if payload.rejected:
                result = self.rewards.record_rejection(
                    citizen_id=package.citizen_id,
                    package_code=package.package_code,
                    reason=payload.rejection_reason or "material no reciclable",
                )
                package.status = STATUS_REJECTED
                package.rejection_reason = payload.rejection_reason
                package.material_type_confirmed = None
                package.weight_kg_real = None
            else:
                # El validador del esquema garantiza que ambos vienen informados.
                if payload.weight_kg is None or payload.material_type is None:
                    raise ValidationDomainError(
                        "Peso y material son obligatorios para aceptar el paquete"
                    )
                result = self.rewards.credit_package(
                    citizen_id=package.citizen_id,
                    package_code=package.package_code,
                    material_type=payload.material_type,
                    weight_kg=payload.weight_kg,
                )
                package.status = STATUS_PROCESSED
                package.material_type_confirmed = payload.material_type.upper()
                package.weight_kg_real = payload.weight_kg
                package.rejection_reason = None

            package.points_awarded = result["points_awarded"]
            package.validated_by_id = operator.id
            # UTC sin zona horaria: la columna es DateTime "naive" (Sonar S6903).
            package.processed_at = datetime.now(timezone.utc).replace(tzinfo=None)

            self.db.commit()
            self.db.refresh(package)
        except Exception:
            self.db.rollback()
            raise

        return {
            "package_code": package.package_code,
            "citizen_id": package.citizen_id,
            "status": package.status,
            "weight_kg_real": package.weight_kg_real,
            "material_type_confirmed": package.material_type_confirmed,
            "points_awarded": result["points_awarded"],
            "co2_saved_kg": result["co2_saved_kg"],
            "new_balance": result["new_balance"],
            "rejection_reason": package.rejection_reason,
            "processed_at": package.processed_at,
        }
