from unittest.mock import MagicMock, create_autospec

import pytest
from pydantic import ValidationError

from app.core.exceptions import ForbiddenError, NotFoundError, ValidationDomainError
from app.modules.auth.dependencies import CurrentUser
from app.modules.auth.models import UserRole
from app.modules.drop_and_go.schemas import DropAndGoCreateInput
from app.modules.drop_and_go.service import DropAndGoService
from app.modules.governance.repository import PolicyRepository, StaffRepository
from app.modules.governance.schemas import (
    StaffAssignmentInput,
    StaffCreateInput,
    StaffPasswordResetInput,
    StaffUpdateInput,
)
from app.modules.governance.service import GovernanceService
from app.modules.waste_reports.schemas import WasteReportCreate
from app.modules.waste_reports.service import WasteReportService


# -------------------------------------------------------------- Drop & Go
@pytest.fixture
def dng():
    db, repo, containers, bus = MagicMock(), MagicMock(), MagicMock(), MagicMock()
    return DropAndGoService(db, repo, containers, bus), db, repo, containers, bus


def _payload():
    return DropAndGoCreateInput(container_code="C-1", material_type="plastico", weight_range_declared="5-10kg")


def test_create_request_requires_active_container(dng):
    svc, _, repo, containers, _ = dng
    containers.get_by_code.return_value = None
    with pytest.raises(NotFoundError):
        svc.create_request(CurrentUser(1, UserRole.CIUDADANO), _payload())
    repo.register.assert_not_called()


def test_create_request_uses_token_identity(dng):
    svc, _, repo, containers, _ = dng
    containers.get_by_code.return_value = MagicMock(status="DISPONIBLE")
    svc.create_request(CurrentUser(7, UserRole.CIUDADANO), _payload())
    assert repo.register.call_args.args[0] == 7


def test_history_access_rules(dng):
    svc, _, repo, *_ = dng
    svc.history(CurrentUser(1, UserRole.CIUDADANO), 1)
    svc.history(CurrentUser(99, UserRole.ADMIN), 1)
    with pytest.raises(ForbiddenError):
        svc.history(CurrentUser(2, UserRole.CIUDADANO), 1)


def test_empty_container_publishes_and_commits(dng):
    svc, db, _, containers, bus = dng
    containers.get_by_code.return_value = MagicMock()
    svc.empty_container("C-1")
    bus.publish.assert_called_once()
    db.commit.assert_called_once()


def test_empty_unknown_container(dng):
    svc, _, _, containers, bus = dng
    containers.get_by_code.return_value = None
    with pytest.raises(NotFoundError):
        svc.empty_container("X")
    bus.publish.assert_not_called()


def test_observer_failure_rolls_back_everything(dng):
    svc, db, _, containers, bus = dng
    containers.get_by_code.return_value = MagicMock()
    bus.publish.side_effect = RuntimeError("observer roto")
    with pytest.raises(RuntimeError):
        svc.empty_container("C-1")
    db.rollback.assert_called_once()
    db.commit.assert_not_called()


def test_announce_arrival(dng):
    svc, db, _, _, bus = dng
    svc.announce_arrival("Rímac Centro")
    assert bus.publish.call_args.args[1]["zone_sector"] == "Rímac Centro"
    db.commit.assert_called_once()


# ------------------------------------------------------------- Gobernanza
# Integrante 3 (RF-017 / RF-022): los métodos de personal reciben ahora al gestor
# (CurrentUser) para aplicar el alcance por rol. Esta prueba se actualizó a la
# nueva firma; el comportamiento que verifica (delegar y 404) no cambia.
ADMIN_MANAGER = CurrentUser(9999, UserRole.ADMIN)
SUPERVISOR_MANAGER = CurrentUser(50, UserRole.SUPERVISOR)


def _staff_user(role: UserRole, user_id: int = 1) -> MagicMock:
    return MagicMock(id=user_id, role=role.value)


def _gov():
    policies = create_autospec(PolicyRepository, instance=True)
    staff = create_autospec(StaffRepository, instance=True)
    return GovernanceService(policies, staff), policies, staff


def _create(role: str) -> StaffCreateInput:
    return StaffCreateInput(full_name="Eva", email="eva@eco.pe", password="Clave1234", role=role)


def test_governance_service_delegates_and_404():
    svc, policies, staff = _gov()
    svc.list_policies()
    svc.update_parameter("K", MagicMock())
    svc.upsert_multiplier(MagicMock())
    svc.register_staff(ADMIN_MANAGER, _create("SUPERVISOR"))
    staff.list_staff.return_value = []
    staff.assignments_for.return_value = {}
    svc.list_staff(ADMIN_MANAGER)
    staff.get_staff.return_value = _staff_user(UserRole.CONDUCTOR)
    svc.deactivate_staff(ADMIN_MANAGER, 1)
    staff.deactivate.assert_called_once()
    staff.get_staff.return_value = None
    with pytest.raises(NotFoundError):
        svc.deactivate_staff(ADMIN_MANAGER, 2)


@pytest.mark.parametrize("role", ["COORDINADOR", "SUPERVISOR", "OPERARIO", "CONDUCTOR"])
def test_admin_can_manage_every_staff_role(role):
    svc, _, staff = _gov()
    svc.register_staff(ADMIN_MANAGER, _create(role))
    staff.create.assert_called_once()


@pytest.mark.parametrize("role", ["COORDINADOR", "SUPERVISOR"])
def test_supervisor_cannot_create_coordinator_or_supervisor(role):
    svc, _, staff = _gov()
    with pytest.raises(ForbiddenError):
        svc.register_staff(SUPERVISOR_MANAGER, _create(role))
    staff.create.assert_not_called()


def test_supervisor_can_create_field_staff():
    svc, _, staff = _gov()
    svc.register_staff(SUPERVISOR_MANAGER, _create("CONDUCTOR"))
    svc.register_staff(SUPERVISOR_MANAGER, _create("OPERARIO"))
    assert staff.create.call_count == 2


def test_supervisor_lists_only_field_staff():
    svc, _, staff = _gov()
    driver = _staff_user(UserRole.CONDUCTOR, 3)
    staff.list_staff.return_value = [driver]
    assignment = MagicMock(user_id=3)
    staff.assignments_for.return_value = {3: assignment}
    result = svc.list_staff(SUPERVISOR_MANAGER)
    staff.list_staff.assert_called_once_with(["CONDUCTOR", "OPERARIO"])
    assert result == [driver] and driver.assignment is assignment


def test_role_without_scope_sees_nothing():
    svc, _, staff = _gov()
    staff.list_staff.return_value = []
    staff.assignments_for.return_value = {}
    svc.list_staff(CurrentUser(1, UserRole.COORDINADOR))
    staff.list_staff.assert_called_once_with([])


def test_update_unknown_staff_is_404():
    svc, _, staff = _gov()
    staff.get_staff.return_value = None
    with pytest.raises(NotFoundError):
        svc.update_staff(ADMIN_MANAGER, 99, MagicMock())
    staff.update.assert_not_called()


@pytest.mark.parametrize("role", [UserRole.COORDINADOR, UserRole.SUPERVISOR])
def test_supervisor_cannot_edit_a_coordinator(role):
    svc, _, staff = _gov()
    staff.get_staff.return_value = _staff_user(role)
    with pytest.raises(ForbiddenError):
        svc.update_staff(SUPERVISOR_MANAGER, 1, MagicMock())
    with pytest.raises(ForbiddenError):
        svc.reset_staff_password(SUPERVISOR_MANAGER, 1, "Clave1234")
    with pytest.raises(ForbiddenError):
        svc.deactivate_staff(SUPERVISOR_MANAGER, 1)
    staff.update.assert_not_called()
    staff.reset_password.assert_not_called()
    staff.deactivate.assert_not_called()


def test_update_and_password_reset_delegate_for_managed_user():
    svc, _, staff = _gov()
    user = _staff_user(UserRole.OPERARIO)
    staff.get_staff.return_value = user
    staff.update.return_value = user
    staff.assignment_of.return_value = None
    assert svc.update_staff(SUPERVISOR_MANAGER, 1, MagicMock()) is user
    svc.reset_staff_password(SUPERVISOR_MANAGER, 1, "Clave1234")
    staff.reset_password.assert_called_once_with(user, "Clave1234")


def test_assign_shift_only_to_field_roles():
    svc, _, staff = _gov()
    staff.get_staff.return_value = _staff_user(UserRole.COORDINADOR)
    with pytest.raises(ForbiddenError):
        svc.assign_shift(ADMIN_MANAGER, 1, StaffAssignmentInput(shift="TARDE", zone_sector="Rímac"))
    staff.upsert_assignment.assert_not_called()


def test_assign_shift_records_the_manager():
    svc, _, staff = _gov()
    user = _staff_user(UserRole.CONDUCTOR)
    staff.get_staff.return_value = user
    payload = StaffAssignmentInput(shift="Mañana", zone_sector=" Rímac Centro ")
    svc.assign_shift(SUPERVISOR_MANAGER, 1, payload)
    staff.upsert_assignment.assert_called_once_with(user, payload, 50)
    assert payload.shift == "MANANA" and payload.zone_sector == "Rímac Centro"


@pytest.mark.parametrize("shift", ["MADRUGADA", "", "dia"])
def test_assignment_schema_rejects_unknown_shift(shift):
    with pytest.raises(ValidationError):
        StaffAssignmentInput(shift=shift, zone_sector="Rímac")


def test_update_schema_has_no_role_field():
    payload = StaffUpdateInput(full_name="Eva", email="eva@eco.pe", role="ADMIN")
    assert "role" not in payload.model_dump()


def test_password_reset_schema_enforces_strength():
    with pytest.raises(ValidationError):
        StaffPasswordResetInput(new_password="abc")
    assert StaffPasswordResetInput(new_password="Nueva1234").new_password == "Nueva1234"


@pytest.mark.parametrize("role", ["ADMIN", "CIUDADANO", "INVENTADO"])
def test_staff_schema_blocks_privilege_escalation(role):
    with pytest.raises(ValidationError):
        StaffCreateInput(full_name="Eva", email="eva@eco.pe", password="Clave1234", role=role)


def test_staff_schema_accepts_staff_role():
    s = StaffCreateInput(full_name="Eva", email="eva@eco.pe", password="Clave1234", role="SUPERVISOR")
    assert s.role == UserRole.SUPERVISOR


# ----------------------------------------------------------- Denuncias
def test_waste_service_validates_location():
    repo, geo = MagicMock(), MagicMock()
    payload = WasteReportCreate(description="Desmonte", photo_evidence_url="/x.jpg",
                                address_reference="Jr. Trujillo", latitude=-12.03, longitude=-77.03)
    geo.is_within_rimac.return_value = False
    with pytest.raises(ValidationDomainError):
        WasteReportService(repo, geo).create(1, payload)
    repo.create.assert_not_called()
    geo.is_within_rimac.return_value = True
    WasteReportService(repo, geo).create(1, payload)
    repo.create.assert_called_once_with(1, payload)
    WasteReportService(repo, geo).pending()
    repo.get_pending.assert_called_once()
