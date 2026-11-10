from typing import List

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.exceptions import ConflictError
from app.core.security import hash_password
from app.modules.auth.models import STAFF_ROLES, User
from app.modules.governance.models import MaterialPointMultiplier, SystemParameterPolicy
from app.modules.governance.schemas import (
    MultiplierCreateInput,
    ParameterUpdateInput,
    StaffCreateInput,
)


class PolicyRepository:
    """Repository de políticas de negocio (parámetros y multiplicadores)."""

    def __init__(self, db: Session):
        self.db = db

    def get_value(self, key: str) -> float | None:
        policy = self.db.scalar(
            select(SystemParameterPolicy).where(SystemParameterPolicy.param_key == key)
        )
        return None if policy is None else policy.param_value

    def list_parameters(self) -> List[SystemParameterPolicy]:
        return list(self.db.scalars(select(SystemParameterPolicy).order_by(SystemParameterPolicy.id)))

    def list_multipliers(self) -> List[MaterialPointMultiplier]:
        return list(self.db.scalars(select(MaterialPointMultiplier).order_by(MaterialPointMultiplier.id)))

    def upsert_parameter(self, key: str, payload: ParameterUpdateInput) -> SystemParameterPolicy:
        policy = self.db.scalar(
            select(SystemParameterPolicy).where(SystemParameterPolicy.param_key == key)
        )
        if policy is None:
            policy = SystemParameterPolicy(
                param_key=key,
                param_value=payload.param_value,
                unit=payload.unit,
                description=payload.description,
            )
            self.db.add(policy)
        else:
            policy.param_value = payload.param_value
            policy.description = payload.description
            policy.unit = payload.unit
        self.db.commit()
        self.db.refresh(policy)
        return policy

    def upsert_multiplier(self, payload: MultiplierCreateInput) -> MaterialPointMultiplier:
        key = payload.material_type.upper()
        entity = self.db.scalar(
            select(MaterialPointMultiplier).where(MaterialPointMultiplier.material_type == key)
        )
        if entity is None:
            entity = MaterialPointMultiplier(material_type=key)
            self.db.add(entity)
        entity.points_per_kg = payload.points_per_kg
        entity.co2_saved_per_kg = payload.co2_saved_per_kg
        self.db.commit()
        self.db.refresh(entity)
        return entity


class StaffRepository:
    def __init__(self, db: Session):
        self.db = db

    def create(self, payload: StaffCreateInput) -> User:
        user = User(
            full_name=payload.full_name,
            email=payload.email.lower(),
            password_hash=hash_password(payload.password),
            role=payload.role.value,
            zone_sector=payload.zone_sector,
            is_active=True,
        )
        try:
            self.db.add(user)
            self.db.commit()
        except IntegrityError:
            self.db.rollback()
            raise ConflictError("Correo electrónico ya registrado")
        self.db.refresh(user)
        return user

    def list_staff(self) -> List[User]:
        stmt = select(User).where(User.role.in_([r.value for r in STAFF_ROLES])).order_by(User.id)
        return list(self.db.scalars(stmt).all())

    def get_staff(self, user_id: int) -> User | None:
        user = self.db.get(User, user_id)
        if user is None or user.role not in {r.value for r in STAFF_ROLES}:
            return None
        return user

    def deactivate(self, user: User) -> None:
        user.is_active = False
        self.db.commit()
