from unittest.mock import MagicMock

import pytest
from pydantic import ValidationError

from app.core.exceptions import ForbiddenError, NotFoundError, ValidationDomainError
from app.modules.auth.dependencies import CurrentUser
from app.modules.auth.models import UserRole
from app.modules.drop_and_go.schemas import DropAndGoCreateInput
from app.modules.drop_and_go.service import DropAndGoService
from app.modules.governance.schemas import StaffCreateInput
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
def test_governance_service_delegates_and_404():
    policies, staff = MagicMock(), MagicMock()
    svc = GovernanceService(policies, staff)
    svc.list_policies()
    svc.update_parameter("K", MagicMock())
    svc.upsert_multiplier(MagicMock())
    svc.register_staff(MagicMock())
    svc.list_staff()
    staff.get_staff.return_value = MagicMock()
    svc.deactivate_staff(1)
    staff.deactivate.assert_called_once()
    staff.get_staff.return_value = None
    with pytest.raises(NotFoundError):
        svc.deactivate_staff(2)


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
