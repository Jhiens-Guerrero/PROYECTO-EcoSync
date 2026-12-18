"""Casos de uso de gobernanza: políticas de negocio (RF-018) y personal (RF-017, RF-022).

Alcance por rol del personal (Integrante 3):

* ``ADMIN`` gestiona los cuatro roles operativos (RF-017: coordinadores y acceso total).
* ``SUPERVISOR`` gestiona solo al personal de campo, CONDUCTOR y OPERARIO (RF-022).

Un SUPERVISOR no puede ver, crear, editar, desactivar ni cambiar la contraseña
de COORDINADOR o SUPERVISOR: así no puede ampliar su propio alcance. El rol de
la sesión sale siempre del token (``CurrentUser``), nunca del cuerpo.
"""
from app.core.exceptions import ForbiddenError, NotFoundError
from app.modules.auth.dependencies import CurrentUser
from app.modules.auth.models import STAFF_ROLES, User, UserRole
from app.modules.governance.models import StaffAssignment
from app.modules.governance.repository import PolicyRepository, StaffRepository
from app.modules.governance.schemas import (
    MultiplierCreateInput,
    ParameterUpdateInput,
    StaffAssignmentInput,
    StaffCreateInput,
    StaffUpdateInput,
)

MANAGEABLE_ROLES: dict[UserRole, tuple[UserRole, ...]] = {
    UserRole.ADMIN: tuple(STAFF_ROLES),
    UserRole.SUPERVISOR: (UserRole.CONDUCTOR, UserRole.OPERARIO),
}

# Únicos roles que trabajan por turno y zona (RF-022).
FIELD_ROLES: tuple[UserRole, ...] = (UserRole.CONDUCTOR, UserRole.OPERARIO)


class GovernanceService:
    def __init__(self, policies: PolicyRepository, staff: StaffRepository):
        self.policies = policies
        self.staff = staff

    # ------------------------------------------------------------- RF-018
    def list_policies(self) -> dict:
        return {
            "system_parameters": self.policies.list_parameters(),
            "material_multipliers": self.policies.list_multipliers(),
        }

    def update_parameter(self, key: str, payload: ParameterUpdateInput):
        return self.policies.upsert_parameter(key, payload)

    def upsert_multiplier(self, payload: MultiplierCreateInput):
        return self.policies.upsert_multiplier(payload)

    # ---------------------------------------------------- RF-017 / RF-022
    @staticmethod
    def scope_of(manager: CurrentUser) -> tuple[UserRole, ...]:
        return MANAGEABLE_ROLES.get(manager.role, ())

    def register_staff(self, manager: CurrentUser, payload: StaffCreateInput) -> User:
        if payload.role not in self.scope_of(manager):
            raise ForbiddenError(
                f"Tu rol no puede registrar personal con rol {payload.role.value}"
            )
        return self.staff.create(payload)

    def list_staff(self, manager: CurrentUser) -> list[User]:
        users = self.staff.list_staff([r.value for r in self.scope_of(manager)])
        assignments = self.staff.assignments_for(u.id for u in users)
        for user in users:
            # Atributo no mapeado: StaffResponse lo lee con from_attributes.
            user.assignment = assignments.get(user.id)
        return users

    def update_staff(self, manager: CurrentUser, user_id: int, payload: StaffUpdateInput) -> User:
        user = self._managed(manager, user_id)
        updated = self.staff.update(user, payload)
        updated.assignment = self.staff.assignment_of(updated.id)
        return updated

    def reset_staff_password(self, manager: CurrentUser, user_id: int, new_password: str) -> None:
        user = self._managed(manager, user_id)
        self.staff.reset_password(user, new_password)

    def deactivate_staff(self, manager: CurrentUser, user_id: int) -> None:
        user = self._managed(manager, user_id)
        self.staff.deactivate(user)

    def assign_shift(
        self, manager: CurrentUser, user_id: int, payload: StaffAssignmentInput
    ) -> StaffAssignment:
        user = self._managed(manager, user_id)
        if UserRole(user.role) not in FIELD_ROLES:
            raise ForbiddenError("Solo se asignan turno y zona a CONDUCTOR u OPERARIO")
        return self.staff.upsert_assignment(user, payload, manager.id)

    # ------------------------------------------------------------ internos
    def _managed(self, manager: CurrentUser, user_id: int) -> User:
        """404 si no es personal; 403 si su rol queda fuera del alcance del gestor."""
        user = self.staff.get_staff(user_id)
        if user is None:
            raise NotFoundError("Usuario no encontrado")
        if UserRole(user.role) not in self.scope_of(manager):
            raise ForbiddenError("No puedes gestionar a personal con ese rol")
        return user
