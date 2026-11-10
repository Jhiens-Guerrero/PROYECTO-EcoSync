from app.core.exceptions import NotFoundError
from app.modules.auth.models import User
from app.modules.governance.repository import PolicyRepository, StaffRepository
from app.modules.governance.schemas import (
    MultiplierCreateInput,
    ParameterUpdateInput,
    StaffCreateInput,
)


class GovernanceService:
    def __init__(self, policies: PolicyRepository, staff: StaffRepository):
        self.policies = policies
        self.staff = staff

    def list_policies(self) -> dict:
        return {
            "system_parameters": self.policies.list_parameters(),
            "material_multipliers": self.policies.list_multipliers(),
        }

    def update_parameter(self, key: str, payload: ParameterUpdateInput):
        return self.policies.upsert_parameter(key, payload)

    def upsert_multiplier(self, payload: MultiplierCreateInput):
        return self.policies.upsert_multiplier(payload)

    def register_staff(self, payload: StaffCreateInput) -> User:
        return self.staff.create(payload)

    def list_staff(self) -> list[User]:
        return self.staff.list_staff()

    def deactivate_staff(self, user_id: int) -> None:
        user = self.staff.get_staff(user_id)
        if user is None:
            raise NotFoundError("Usuario no encontrado")
        self.staff.deactivate(user)
