"""Repository del catálogo: consultas y bloqueos de recompensas y canjes."""
from typing import Iterable, List

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.auth.models import User
from app.modules.catalog.models import Redemption, Reward


class CatalogRepository:
    def __init__(self, db: Session):
        self.db = db

    # ------------------------------------------------------------ recompensas
    def list_rewards(self, include_inactive: bool = True) -> List[Reward]:
        stmt = select(Reward).order_by(Reward.is_active.desc(), Reward.points_cost, Reward.id)
        if not include_inactive:
            stmt = stmt.where(Reward.is_active.is_(True))
        return list(self.db.scalars(stmt).all())

    def get_reward(self, reward_id: int) -> Reward | None:
        return self.db.get(Reward, reward_id)

    def lock_reward(self, reward_id: int) -> Reward | None:
        """``SELECT … FOR UPDATE``: serializa canjes y anulaciones sobre el stock."""
        stmt = select(Reward).where(Reward.id == reward_id).with_for_update()
        return self.db.scalar(stmt)

    def add(self, entity: Reward | Redemption) -> None:
        """Agrega SIN confirmar: el ``commit`` lo hace el caso de uso."""
        self.db.add(entity)

    # ----------------------------------------------------------------- canjes
    def list_redemptions(self, status: str | None = None) -> List[Redemption]:
        stmt = select(Redemption).order_by(Redemption.created_at.desc(), Redemption.id.desc())
        if status is not None:
            stmt = stmt.where(Redemption.status == status)
        return list(self.db.scalars(stmt).all())

    def redemptions_of(self, citizen_id: int) -> List[Redemption]:
        stmt = (
            select(Redemption)
            .where(Redemption.citizen_id == citizen_id)
            .order_by(Redemption.created_at.desc(), Redemption.id.desc())
        )
        return list(self.db.scalars(stmt).all())

    def lock_redemption(self, redemption_id: int) -> Redemption | None:
        """``SELECT … FOR UPDATE``: impide entregar y anular (o anular dos veces) a la vez."""
        stmt = select(Redemption).where(Redemption.id == redemption_id).with_for_update()
        return self.db.scalar(stmt)

    # -------------------------------------------------------------- ciudadano
    def citizen(self, citizen_id: int) -> User | None:
        return self.db.get(User, citizen_id)

    def names_of(self, user_ids: Iterable[int]) -> dict[int, str]:
        """Nombres de varios usuarios en UNA consulta (para la lista de canjes)."""
        ids = list(set(user_ids))
        if not ids:
            return {}
        rows = self.db.execute(select(User.id, User.full_name).where(User.id.in_(ids))).all()
        return {uid: name for uid, name in rows}
