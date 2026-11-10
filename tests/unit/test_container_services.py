"""Unitarias de los servicios de contenedores con Session/Repository simulados."""
from unittest.mock import MagicMock, patch

import pytest

from app.core.exceptions import ConflictError, NotFoundError, ValidationDomainError
from app.modules.containers.models import Container, ContainerFullEvent
from app.modules.containers.schemas import ContainerCreate, ContainerUpdate
from app.modules.containers.service import ContainerService, ContainerThresholdService


# ----------------------------------------------------------- ContainerService
@pytest.fixture
def repo():
    r = MagicMock()
    r.point.return_value = "POINT"
    r.add.side_effect = lambda e: e
    r.save.side_effect = lambda e: e
    return r


def _create_payload():
    return ContainerCreate(code="C-1", name="Acopio", address="Jr. X", latitude=-12.03, longitude=-77.03)


def test_create_inside_rimac(repo):
    repo.is_within_rimac.return_value = True
    entity = ContainerService(repo).create(_create_payload())
    assert entity.status == "DISPONIBLE" and entity.current_reports_count == 0
    repo.add.assert_called_once()


def test_create_outside_rimac_is_rejected(repo):
    repo.is_within_rimac.return_value = False
    with pytest.raises(ValidationDomainError):
        ContainerService(repo).create(_create_payload())
    repo.add.assert_not_called()


def _update_payload():
    return ContainerUpdate(name="N", address="A", latitude=-12.03, longitude=-77.03, capacity_kg=10)


@pytest.mark.parametrize("found", [None, Container(status="INACTIVO")])
def test_update_missing_or_inactive(repo, found):
    repo.get.return_value = found
    with pytest.raises(NotFoundError):
        ContainerService(repo).update(1, _update_payload())


def test_update_outside_rimac(repo):
    repo.get.return_value = Container(status="DISPONIBLE")
    repo.is_within_rimac.return_value = False
    with pytest.raises(ValidationDomainError):
        ContainerService(repo).update(1, _update_payload())


def test_update_ok(repo):
    c = Container(status="DISPONIBLE")
    repo.get.return_value = c
    repo.is_within_rimac.return_value = True
    ContainerService(repo).update(1, _update_payload())
    assert c.name == "N" and c.capacity_kg == 10
    repo.save.assert_called_once_with(c)


def test_deactivate_flow(repo):
    c = Container(status="DISPONIBLE")
    repo.get.return_value = c
    ContainerService(repo).deactivate(1)
    assert c.status == "INACTIVO"
    repo.get.return_value = None
    with pytest.raises(NotFoundError):
        ContainerService(repo).deactivate(1)


def test_list_and_nearby_delegate(repo):
    svc = ContainerService(repo)
    svc.list_all()
    svc.nearby(-12.0, -77.0, 500)
    repo.list_all.assert_called_once()
    repo.find_nearby.assert_called_once_with(lat=-12.0, lon=-77.0, radius_m=500)


# --------------------------------------------------- ContainerThresholdService
@pytest.fixture
def svc():
    db = MagicMock()
    with patch("app.modules.containers.service.PolicyRepository") as policies:
        policies.return_value.get_value.return_value = None
        s = ContainerThresholdService(db)
        s.policy_mock = policies.return_value
        yield s


def test_threshold_falls_back_to_settings(svc):
    assert svc.current_threshold() == svc.settings.DEFAULT_CONTAINER_REPORT_THRESHOLD


def test_threshold_comes_from_policy_table(svc):
    svc.policy_mock.get_value.return_value = 5.0
    assert svc.current_threshold() == 5
    svc.policy_mock.get_value.return_value = 0
    assert svc.current_threshold() == 1  # nunca por debajo de 1


def test_invalid_citizen_id(svc):
    with pytest.raises(ValidationDomainError):
        svc.report_container_full(1, 0)


@pytest.mark.parametrize("container", [None, Container(status="INACTIVO")])
def test_container_not_found_or_inactive(svc, container):
    svc.db.scalar.return_value = container
    with pytest.raises(NotFoundError):
        svc.report_container_full(1, 10)
    svc.db.rollback.assert_called()


def test_full_container_conflict(svc):
    svc.db.scalar.return_value = Container(status="LLENO")
    with pytest.raises(ConflictError):
        svc.report_container_full(1, 10)


def test_duplicate_vote_conflict(svc):
    svc.db.scalar.side_effect = [Container(status="DISPONIBLE", current_reports_count=0), object()]
    with pytest.raises(ConflictError):
        svc.report_container_full(1, 10)


def test_reaching_threshold_marks_full_and_emits_event(svc):
    c = Container(code="C-1", status="DISPONIBLE", current_reports_count=2)
    svc.db.scalar.side_effect = [c, None]
    result = svc.report_container_full(1, 10)
    assert result["current_status"] == "LLENO" and result["ready_for_tsp_collection"] is True
    added = [call.args[0] for call in svc.db.add.call_args_list]
    assert any(isinstance(a, ContainerFullEvent) for a in added)
    svc.db.commit.assert_called_once()


def test_below_threshold_stays_available(svc):
    c = Container(code="C-1", status="DISPONIBLE", current_reports_count=0)
    svc.db.scalar.side_effect = [c, None]
    result = svc.report_container_full(1, 10)
    assert result["current_status"] == "DISPONIBLE" and result["reports_registered"] == 1


def test_commit_failure_rolls_back(svc):
    c = Container(code="C-1", status="DISPONIBLE", current_reports_count=0)
    svc.db.scalar.side_effect = [c, None]
    svc.db.commit.side_effect = RuntimeError("boom")
    with pytest.raises(RuntimeError):
        svc.report_container_full(1, 10)
    svc.db.rollback.assert_called()
