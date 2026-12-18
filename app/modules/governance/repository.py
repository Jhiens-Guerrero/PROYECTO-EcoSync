from typing import Iterable, List

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.exceptions import ConflictError
from app.core.security import hash_password
from app.modules.auth.models import STAFF_ROLES, User
from app.modules.governance.models import (
    MaterialPointMultiplier,
    StaffAssignment,
    SystemParameterPolicy,
)
from app.modules.governance.schemas import (
    MultiplierCreateInput,
    ParameterUpdateInput,
    StaffAssignmentInput,
    StaffCreateInput,
    StaffUpdateInput,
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

    def list_staff(self, roles: Iterable[str] | None = None) -> List[User]:
        """Personal operativo; ``roles`` acota el listado al alcance del gestor."""
        allowed = [r.value for r in STAFF_ROLES] if roles is None else list(roles)
        stmt = select(User).where(User.role.in_(allowed)).order_by(User.id)
        return list(self.db.scalars(stmt).all())

    def get_staff(self, user_id: int) -> User | None:
        user = self.db.get(User, user_id)
        if user is None or user.role not in {r.value for r in STAFF_ROLES}:
            return None
        return user

    def deactivate(self, user: User) -> None:
        user.is_active = False
        self.db.commit()

    # ------------------------------------------------ Integrante 3 — RF-017 / RF-022
    def update(self, user: User, payload: StaffUpdateInput) -> User:
        """Edita datos del trabajador. El rol no se toca (no está en el esquema)."""
        user.full_name = payload.full_name
        user.email = payload.email.lower()
        user.zone_sector = payload.zone_sector
        if payload.is_active is not None:
            user.is_active = payload.is_active
        try:
            self.db.commit()
        except IntegrityError:
            self.db.rollback()
            raise ConflictError("Correo electrónico ya registrado") from None
        self.db.refresh(user)
        return user

    def reset_password(self, user: User, new_password: str) -> None:
        user.password_hash = hash_password(new_password)
        self.db.commit()

    def assignment_of(self, user_id: int) -> StaffAssignment | None:
        stmt = select(StaffAssignment).where(StaffAssignment.user_id == user_id)
        return self.db.scalar(stmt)

    def assignments_for(self, user_ids: Iterable[int]) -> dict[int, StaffAssignment]:
        """Asignaciones de varios usuarios en UNA consulta (sin N+1)."""
        ids = list(user_ids)
        if not ids:
            return {}
        stmt = select(StaffAssignment).where(StaffAssignment.user_id.in_(ids))
        return {a.user_id: a for a in self.db.scalars(stmt).all()}

    def upsert_assignment(
        self, user: User, payload: StaffAssignmentInput, assigned_by_id: int | None
    ) -> StaffAssignment:
        """Actualiza la asignación vigente o la crea (``user_id`` es UNIQUE)."""
        assignment = self.assignment_of(user.id)
        if assignment is None:
            assignment = StaffAssignment(user_id=user.id)
            self.db.add(assignment)
        assignment.shift = payload.shift
        assignment.zone_sector = payload.zone_sector
        assignment.assigned_by_id = assigned_by_id
        try:
            self.db.commit()
        except IntegrityError:
            # Dos gestores crean a la vez la primera asignación del mismo
            # trabajador: la restricción UNIQUE deja pasar solo a uno.
            self.db.rollback()
            raise ConflictError("La asignación se modificó al mismo tiempo; vuelve a intentarlo") from None
        self.db.refresh(assignment)
        return assignment
