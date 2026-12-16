"""Pruebas unitarias de la validación en planta con sesión y servicios simulados."""
from datetime import datetime
from unittest.mock import MagicMock

import pytest
from pydantic import ValidationError

from app.core.exceptions import ConflictError, NotFoundError, ValidationDomainError
from app.modules.auth.dependencies import CurrentUser
from app.modules.auth.models import UserRole
from app.modules.drop_and_go.models import (
    STATUS_COLLECTED,
    STATUS_PROCESSED,
    STATUS_REGISTERED,
    STATUS_REJECTED,
)
from app.modules.plant.schemas import PackageValidationInput
from app.modules.plant.service import PlantValidationService

OPERATOR = CurrentUser(42, UserRole.OPERARIO)


def fake_package(status: str = STATUS_COLLECTED):
    package = MagicMock()
    package.package_code = "ECO-2026-AB12"
    package.citizen_id = 7
    package.status = status
    package.material_type = "PLASTICO"
    package.weight_range_declared = "5-10kg"
    package.container_code = "CONT-RIMAC-01"
    package.zone_sector = "Rímac Centro"
    package.created_at = datetime(2026, 11, 10, 9, 0)
    return package


@pytest.fixture
def svc():
    db, repo, rewards = MagicMock(), MagicMock(), MagicMock()
    rewards.repo.active_materials.return_value = ["PLASTICO", "PAPEL"]
    rewards.credit_package.return_value = {
        "points_awarded": 37,
        "co2_saved_kg": 10.73,
        "new_balance": 137,
    }
    rewards.record_rejection.return_value = {
        "points_awarded": 0,
        "co2_saved_kg": 0.0,
        "new_balance": 100,
    }
    return PlantValidationService(db, repo=repo, rewards=rewards), db, repo, rewards


# ------------------------------------------------------------------ RF-014
def test_lookup_returns_the_citizen_and_declared_material(svc):
    service, _, repo, _ = svc
    repo.find_package.return_value = fake_package()
    repo.citizen_name.return_value = "Ana Ríos"

    data = service.lookup("ECO-2026-AB12")

    assert data["citizen_id"] == 7
    assert data["citizen_name"] == "Ana Ríos"
    assert data["material_type_declared"] == "PLASTICO"
    assert data["available_materials"] == ["PLASTICO", "PAPEL"]
    assert data["can_be_validated"] is True


def test_lookup_of_an_unknown_code_is_404(svc):
    service, _, repo, _ = svc
    repo.find_package.return_value = None
    with pytest.raises(NotFoundError):
        service.lookup("ECO-2026-XXXX")


def test_lookup_flags_an_already_processed_package_as_not_validatable(svc):
    service, _, repo, _ = svc
    repo.find_package.return_value = fake_package(status=STATUS_PROCESSED)
    assert service.lookup("ECO-2026-AB12")["can_be_validated"] is False


def test_lookup_does_not_expose_the_citizen_email(svc):
    """El operario solo necesita el nombre para confirmar la correspondencia."""
    service, _, repo, _ = svc
    repo.find_package.return_value = fake_package()
    repo.citizen_name.return_value = "Ana Ríos"
    assert "email" not in service.lookup("ECO-2026-AB12")


# ------------------------------------------------------ esquema de entrada
def test_accepting_requires_weight_and_material():
    with pytest.raises(ValidationError):
        PackageValidationInput(rejected=False)
    with pytest.raises(ValidationError):
        PackageValidationInput(rejected=False, weight_kg=3.0)


def test_rejecting_requires_a_reason():
    with pytest.raises(ValidationError):
        PackageValidationInput(rejected=True)
    assert PackageValidationInput(rejected=True, rejection_reason="contaminado").rejected


@pytest.mark.parametrize("weight", [0, -1, 501])
def test_schema_rejects_impossible_weights(weight):
    with pytest.raises(ValidationError):
        PackageValidationInput(rejected=False, weight_kg=weight, material_type="PLASTICO")


# --------------------------------------------------------- RF-015 / RF-016
def test_validation_credits_points_and_closes_the_package(svc):
    service, db, repo, rewards = svc
    package = fake_package()
    repo.lock_package.return_value = package

    result = service.validate_package(
        "ECO-2026-AB12",
        PackageValidationInput(rejected=False, weight_kg=7.4, material_type="PLASTICO"),
        OPERATOR,
    )

    rewards.credit_package.assert_called_once_with(
        citizen_id=7, package_code="ECO-2026-AB12", material_type="PLASTICO", weight_kg=7.4
    )
    assert package.status == STATUS_PROCESSED
    assert package.weight_kg_real == 7.4
    assert package.material_type_confirmed == "PLASTICO"
    assert package.points_awarded == 37
    assert package.validated_by_id == 42  # trazabilidad del operario
    assert package.processed_at is not None
    assert result["new_balance"] == 137
    db.commit.assert_called_once()


def test_operator_can_correct_the_declared_material(svc):
    service, _, repo, rewards = svc
    package = fake_package()  # el ciudadano declaró PLASTICO
    repo.lock_package.return_value = package

    service.validate_package(
        "ECO-2026-AB12",
        PackageValidationInput(rejected=False, weight_kg=2.0, material_type="papel"),
        OPERATOR,
    )

    assert package.material_type == "PLASTICO"  # lo declarado se conserva
    assert package.material_type_confirmed == "PAPEL"  # lo corregido se guarda aparte
    assert rewards.credit_package.call_args.kwargs["material_type"] == "papel"


def test_rejected_package_awards_zero_and_records_the_reason(svc):
    service, db, repo, rewards = svc
    package = fake_package()
    repo.lock_package.return_value = package

    result = service.validate_package(
        "ECO-2026-AB12",
        PackageValidationInput(rejected=True, rejection_reason="Contiene restos orgánicos"),
        OPERATOR,
    )

    assert package.status == STATUS_REJECTED
    assert package.points_awarded == 0
    assert package.rejection_reason == "Contiene restos orgánicos"
    assert package.weight_kg_real is None
    assert result["new_balance"] == 100
    rewards.credit_package.assert_not_called()
    db.commit.assert_called_once()


def test_a_package_collected_or_registered_can_be_validated(svc):
    service, _, repo, _ = svc
    for status in (STATUS_COLLECTED, STATUS_REGISTERED):
        repo.lock_package.return_value = fake_package(status=status)
        service.validate_package(
            "ECO-2026-AB12",
            PackageValidationInput(rejected=False, weight_kg=1.0, material_type="PLASTICO"),
            OPERATOR,
        )


@pytest.mark.parametrize("status", [STATUS_PROCESSED, STATUS_REJECTED])
def test_validating_a_closed_package_is_409(svc, status):
    service, db, repo, rewards = svc
    repo.lock_package.return_value = fake_package(status=status)

    with pytest.raises(ConflictError):
        service.validate_package(
            "ECO-2026-AB12",
            PackageValidationInput(rejected=False, weight_kg=1.0, material_type="PLASTICO"),
            OPERATOR,
        )
    rewards.credit_package.assert_not_called()
    db.commit.assert_not_called()


def test_validating_an_unexpected_status_is_422(svc):
    service, _, repo, rewards = svc
    repo.lock_package.return_value = fake_package(status="EN_TRANSITO")

    with pytest.raises(ValidationDomainError):
        service.validate_package(
            "ECO-2026-AB12",
            PackageValidationInput(rejected=False, weight_kg=1.0, material_type="PLASTICO"),
            OPERATOR,
        )
    rewards.credit_package.assert_not_called()


def test_validating_an_unknown_package_is_404(svc):
    service, db, repo, _ = svc
    repo.lock_package.return_value = None

    with pytest.raises(NotFoundError):
        service.validate_package(
            "ECO-2026-XXXX",
            PackageValidationInput(rejected=False, weight_kg=1.0, material_type="PLASTICO"),
            OPERATOR,
        )
    db.commit.assert_not_called()


def test_a_failure_in_the_rewards_engine_rolls_everything_back(svc):
    """Si la acreditación falla, el paquete NO puede quedar marcado como procesado."""
    service, db, repo, rewards = svc
    repo.lock_package.return_value = fake_package()
    rewards.credit_package.side_effect = ValidationDomainError("material inválido")

    with pytest.raises(ValidationDomainError):
        service.validate_package(
            "ECO-2026-AB12",
            PackageValidationInput(rejected=False, weight_kg=1.0, material_type="URANIO"),
            OPERATOR,
        )
    db.commit.assert_not_called()
    assert db.rollback.called


def test_validation_takes_a_row_lock_on_the_package(svc):
    """Dos operarios escaneando el mismo código deben serializarse."""
    service, _, repo, _ = svc
    repo.lock_package.return_value = fake_package()
    service.validate_package(
        "ECO-2026-AB12",
        PackageValidationInput(rejected=False, weight_kg=1.0, material_type="PLASTICO"),
        OPERATOR,
    )
    repo.lock_package.assert_called_once_with("ECO-2026-AB12")
    repo.find_package.assert_not_called()


# ------------------------------------------------------------------- quote
def test_quote_delegates_to_the_rewards_engine(svc):
    service, _, _, rewards = svc
    rewards.quote.return_value = (20, 5.8)
    assert service.quote("plastico", 4.0) == {
        "material_type": "PLASTICO",
        "weight_kg": 4.0,
        "points": 20,
        "co2_saved_kg": 5.8,
    }
