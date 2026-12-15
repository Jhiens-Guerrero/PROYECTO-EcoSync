"""Repository del módulo de planta: búsqueda y bloqueo de paquetes."""
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.auth.models import User
from app.modules.drop_and_go.models import DropAndGoRequest


class PlantRepository:
    def __init__(self, db: Session):
        self.db = db

    def find_package(self, package_code: str) -> DropAndGoRequest | None:
        stmt = select(DropAndGoRequest).where(
            DropAndGoRequest.package_code == package_code.strip().upper()
        )
        return self.db.scalar(stmt)

    def lock_package(self, package_code: str) -> DropAndGoRequest | None:
        """Toma el paquete con ``SELECT … FOR UPDATE``.

        Dos operarios pueden escanear el mismo código a la vez; el bloqueo
        serializa la validación para que solo una de las dos prospere.
        """
        stmt = (
            select(DropAndGoRequest)
            .where(DropAndGoRequest.package_code == package_code.strip().upper())
            .with_for_update()
        )
        return self.db.scalar(stmt)

    def citizen_name(self, citizen_id: int) -> str:
        user = self.db.get(User, citizen_id)
        return user.full_name if user is not None else "Ciudadano no encontrado"
