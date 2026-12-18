"""Casos de uso del catálogo de recompensas (RF-020) y del canje (RF-006).

Concurrencia. Toda escritura toma los bloqueos en el mismo orden fijo:

    canje (lock_redemption) → recompensa (lock_reward) → ciudadano (debit/refund)

Con un orden único dos transacciones nunca se esperan mutuamente en sentido
inverso, así que PostgreSQL no tiene que abortar ninguna por *deadlock*. Además:

* ``redeem`` bloquea la recompensa: la última unidad de stock no se entrega dos veces.
* ``debit`` (Integrante 2) bloquea al ciudadano: dos canjes simultáneos no dejan saldo negativo.
* ``cancel`` y ``mark_delivered`` bloquean el canje: no puede anularse dos veces
  (doble reintegro) ni entregarse y anularse a la vez.

Cada caso de uso hace un único ``commit`` al final, o ``rollback`` si algo
falla: el saldo, el asiento del libro, el stock y el canje quedan siempre de
acuerdo entre sí.
"""
from datetime import datetime, timezone

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.exceptions import ConflictError, NotFoundError, ValidationDomainError
from app.modules.auth.dependencies import CurrentUser
from app.modules.catalog.models import (
    REDEMPTION_CANCELLED,
    REDEMPTION_DELIVERED,
    REDEMPTION_REQUESTED,
    Redemption,
    Reward,
)
from app.modules.catalog.repository import CatalogRepository
from app.modules.catalog.schemas import RewardCreateInput, RewardUpdateInput
from app.modules.rewards.repository import PointsRepository
from app.modules.rewards.service import RewardsService


def normalize_category(category: str) -> str:
    """Texto libre en mayúsculas: sin Enum, para crear categorías sin tocar código."""
    return category.strip().upper()


class CatalogService:
    def __init__(
        self,
        db: Session,
        repo: CatalogRepository | None = None,
        rewards: RewardsService | None = None,
    ):
        self.db = db
        self.repo = repo or CatalogRepository(db)
        self.rewards = rewards or RewardsService(PointsRepository(db))

    # ------------------------------------------------------ RF-020: gestión
    def list_rewards(self, include_inactive: bool = True) -> list[Reward]:
        return self.repo.list_rewards(include_inactive)

    def create_reward(self, payload: RewardCreateInput) -> Reward:
        reward = Reward(
            name=payload.name,
            description=payload.description,
            category=normalize_category(payload.category),
            points_cost=payload.points_cost,
            stock=payload.stock,
            is_active=True,
        )
        try:
            self.repo.add(reward)
            self.db.commit()
        except IntegrityError:
            self.db.rollback()
            raise ConflictError("Ya existe una recompensa con ese nombre") from None
        self.db.refresh(reward)
        return reward

    def update_reward(self, reward_id: int, payload: RewardUpdateInput) -> Reward:
        # Se bloquea para no pisar el stock que un canje simultáneo está descontando.
        self.db.rollback()
        reward = self.repo.lock_reward(reward_id)
        if reward is None:
            self.db.rollback()
            raise NotFoundError("Recompensa no encontrada")
        try:
            reward.description = payload.description
            reward.category = normalize_category(payload.category)
            reward.points_cost = payload.points_cost
            reward.stock = payload.stock
            reward.is_active = payload.is_active
            self.db.commit()
        except Exception:
            self.db.rollback()
            raise
        self.db.refresh(reward)
        return reward

    def deactivate_reward(self, reward_id: int) -> None:
        """Desactivación lógica: los canjes históricos siguen referenciando la fila."""
        self.db.rollback()
        reward = self.repo.lock_reward(reward_id)
        if reward is None or not reward.is_active:
            self.db.rollback()
            raise NotFoundError("Recompensa no encontrada o ya inactiva")
        reward.is_active = False
        self.db.commit()

    def list_redemptions(self, status: str | None = None) -> list[dict]:
        return self._with_names(self.repo.list_redemptions(status))

    # ------------------------------------------------- RF-006: el ciudadano
    def citizen_catalog(self, citizen: CurrentUser) -> dict:
        user = self.repo.citizen(citizen.id)
        if user is None:
            raise NotFoundError("Ciudadano no encontrado")
        balance = user.eco_points_balance
        items = [
            {
                "id": r.id,
                "name": r.name,
                "description": r.description,
                "category": r.category,
                "points_cost": r.points_cost,
                "stock": r.stock,
                "affordable": balance >= r.points_cost,
                "available": r.stock is None or r.stock > 0,
            }
            for r in self.repo.list_rewards(include_inactive=False)
        ]
        return {"eco_points_balance": balance, "rewards": items}

    def my_redemptions(self, citizen: CurrentUser) -> list[Redemption]:
        return self.repo.redemptions_of(citizen.id)

    def redeem(self, citizen: CurrentUser, reward_id: int) -> dict:
        self.db.rollback()  # cierra lecturas previas antes de bloquear
        reward = self.repo.lock_reward(reward_id)  # 1.er bloqueo: recompensa
        if reward is None:
            self.db.rollback()
            raise NotFoundError("Recompensa no encontrada")
        if not reward.is_active:
            self.db.rollback()
            raise ValidationDomainError("Esta recompensa ya no está disponible")
        if reward.stock is not None and reward.stock <= 0:
            self.db.rollback()
            raise ConflictError("Esta recompensa se agotó")

        try:
            # 2.º bloqueo: ciudadano. Lanza 409 si el saldo no alcanza.
            new_balance = self.rewards.debit(
                citizen.id, reward.points_cost, f"Canje: {reward.name}"
            )
            if reward.stock is not None:
                reward.stock -= 1
            redemption = Redemption(
                citizen_id=citizen.id,
                reward_id=reward.id,
                reward_name=reward.name,
                points_spent=reward.points_cost,
                status=REDEMPTION_REQUESTED,
            )
            self.repo.add(redemption)
            self.db.commit()
            self.db.refresh(redemption)
        except Exception:
            self.db.rollback()  # nada queda a medias
            raise

        return {
            "redemption": redemption,
            "new_balance": new_balance,
            "message": (
                f"Canjeaste «{redemption.reward_name}» por {redemption.points_spent} puntos. "
                "Te avisaremos cuando esté lista para entregarse."
            ),
        }

    # --------------------------------------- RF-020: entrega y anulación
    def mark_delivered(self, redemption_id: int, manager: CurrentUser) -> Redemption:
        self.db.rollback()
        redemption = self._locked_requested(redemption_id)
        try:
            redemption.status = REDEMPTION_DELIVERED
            redemption.delivered_at = datetime.now(timezone.utc).replace(tzinfo=None)
            redemption.handled_by_id = manager.id
            self.db.commit()
            self.db.refresh(redemption)
        except Exception:
            self.db.rollback()
            raise
        return redemption

    def cancel(self, redemption_id: int, manager: CurrentUser) -> Redemption:
        self.db.rollback()
        redemption = self._locked_requested(redemption_id)  # 1.er bloqueo: canje
        reward = self.repo.lock_reward(redemption.reward_id)  # 2.º: recompensa
        try:
            # 3.er bloqueo: ciudadano (dentro de refund).
            self.rewards.refund(
                redemption.citizen_id,
                redemption.points_spent,
                f"Anulación del canje #{redemption.id}: {redemption.reward_name}",
            )
            if reward is not None and reward.stock is not None:
                reward.stock += 1
            redemption.status = REDEMPTION_CANCELLED
            redemption.cancelled_at = datetime.now(timezone.utc).replace(tzinfo=None)
            redemption.handled_by_id = manager.id
            self.db.commit()
            self.db.refresh(redemption)
        except Exception:
            self.db.rollback()
            raise
        return redemption

    # ------------------------------------------------------------ internos
    def _locked_requested(self, redemption_id: int) -> Redemption:
        redemption = self.repo.lock_redemption(redemption_id)
        if redemption is None:
            self.db.rollback()
            raise NotFoundError("Canje no encontrado")
        if redemption.status != REDEMPTION_REQUESTED:
            status = redemption.status
            self.db.rollback()
            raise ConflictError(f"El canje ya está {status}; solo se gestionan canjes SOLICITADO")
        return redemption

    def _with_names(self, redemptions: list[Redemption]) -> list[dict]:
        names = self.repo.names_of(r.citizen_id for r in redemptions)
        return [
            {
                "id": r.id,
                "citizen_id": r.citizen_id,
                "citizen_name": names.get(r.citizen_id),
                "reward_id": r.reward_id,
                "reward_name": r.reward_name,
                "points_spent": r.points_spent,
                "status": r.status,
                "created_at": r.created_at,
                "delivered_at": r.delivered_at,
                "cancelled_at": r.cancelled_at,
                "handled_by_id": r.handled_by_id,
            }
            for r in redemptions
        ]
