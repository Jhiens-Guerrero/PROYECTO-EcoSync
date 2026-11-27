"""Repository del libro de puntos y del saldo del ciudadano."""
from typing import List

from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from app.modules.auth.models import User
from app.modules.governance.models import MaterialPointMultiplier
from app.modules.rewards.models import CREDIT, REDEMPTION, PointsTransaction


class PointsRepository:
    def __init__(self, db: Session):
        self.db = db

    # ------------------------------------------------------------ consultas
    def multiplier_for(self, material_type: str) -> MaterialPointMultiplier | None:
        """Multiplicador activo del material (gestionado por el ADMIN, RF-018)."""
        stmt = select(MaterialPointMultiplier).where(
            MaterialPointMultiplier.material_type == material_type.upper(),
            MaterialPointMultiplier.is_active.is_(True),
        )
        return self.db.scalar(stmt)

    def active_materials(self) -> List[str]:
        stmt = (
            select(MaterialPointMultiplier.material_type)
            .where(MaterialPointMultiplier.is_active.is_(True))
            .order_by(MaterialPointMultiplier.material_type)
        )
        return list(self.db.scalars(stmt).all())

    def transaction_for_package(self, package_code: str) -> PointsTransaction | None:
        stmt = select(PointsTransaction).where(
            PointsTransaction.package_code == package_code
        )
        return self.db.scalar(stmt)

    def history_of(self, citizen_id: int, limit: int = 100) -> List[PointsTransaction]:
        stmt = (
            select(PointsTransaction)
            .where(PointsTransaction.citizen_id == citizen_id)
            .order_by(PointsTransaction.created_at.desc(), PointsTransaction.id.desc())
            .limit(limit)
        )
        return list(self.db.scalars(stmt).all())

    def totals_of(self, citizen_id: int) -> dict:
        """Agregados del ciudadano calculados en la base de datos, no en Python."""
        stmt = select(
            func.coalesce(
                func.sum(
                    case(
                        (PointsTransaction.transaction_type == CREDIT, PointsTransaction.points),
                        else_=0,
                    )
                ),
                0,
            ),
            func.coalesce(
                func.sum(
                    case(
                        (
                            PointsTransaction.transaction_type == REDEMPTION,
                            -PointsTransaction.points,
                        ),
                        else_=0,
                    )
                ),
                0,
            ),
            func.coalesce(func.sum(PointsTransaction.weight_kg), 0.0),
            func.coalesce(func.sum(PointsTransaction.co2_saved_kg), 0.0),
        ).where(PointsTransaction.citizen_id == citizen_id)

        credited, redeemed, weight, co2 = self.db.execute(stmt).one()
        return {
            "total_credited": int(credited),
            "total_redeemed": int(redeemed),
            "total_weight_kg": round(float(weight), 3),
            "total_co2_saved_kg": round(float(co2), 3),
        }

    def citizen(self, citizen_id: int) -> User | None:
        return self.db.get(User, citizen_id)

    def locked_citizen(self, citizen_id: int) -> User | None:
        """Bloquea la fila del ciudadano para actualizar su saldo sin carreras."""
        stmt = select(User).where(User.id == citizen_id).with_for_update()
        return self.db.scalar(stmt)

    # ---------------------------------------------------------- persistencia
    def add(self, transaction: PointsTransaction) -> PointsTransaction:
        """Agrega el asiento SIN confirmar: el ``commit`` lo hace el caso de uso.

        Mantener la transacción abierta es lo que garantiza que el asiento, el
        saldo y el estado del paquete se guarden o se descarten en bloque.
        """
        self.db.add(transaction)
        self.db.flush()
        return transaction
