"""Pruebas unitarias del motor de recompensas con el repositorio simulado.

Se usa ``create_autospec`` igual que en ``tests/unit/test_auth_service.py``: si
la firma del repositorio real cambia, estas pruebas fallan en lugar de pasar
contra un doble que ya no se parece al original.
"""
from unittest.mock import MagicMock, create_autospec

import pytest

from app.core.exceptions import ConflictError, ValidationDomainError
from app.modules.rewards.models import CREDIT, REDEMPTION
from app.modules.rewards.repository import PointsRepository
from app.modules.rewards.service import MAX_PACKAGE_WEIGHT_KG, RewardsService


def multiplier(points_per_kg: int = 5, co2: float = 1.45):
    return MagicMock(points_per_kg=points_per_kg, co2_saved_per_kg=co2)


def citizen(balance: int = 0, citizen_id: int = 1):
    return MagicMock(id=citizen_id, full_name="Ana Ríos", eco_points_balance=balance)


@pytest.fixture
def svc():
    repo = create_autospec(PointsRepository, instance=True)
    repo.transaction_for_package.return_value = None
    repo.multiplier_for.return_value = multiplier()
    repo.active_materials.return_value = ["PLASTICO", "PAPEL"]
    return RewardsService(repo), repo


# ------------------------------------------------------------------ cálculo
def test_quote_multiplies_weight_by_the_material_rate(svc):
    service, repo = svc
    repo.multiplier_for.return_value = multiplier(points_per_kg=5, co2=1.45)

    points, co2 = service.quote("PLASTICO", 4.0)
    assert points == 20
    assert co2 == pytest.approx(5.8)


def test_quote_rounds_points_to_the_nearest_integer(svc):
    service, repo = svc
    repo.multiplier_for.return_value = multiplier(points_per_kg=3)
    assert service.quote("PAPEL", 2.5)[0] == 8  # 7.5 → 8


def test_quote_is_case_insensitive_for_the_material(svc):
    service, repo = svc
    service.quote("plastico", 1.0)
    repo.multiplier_for.assert_called_once_with("plastico")


@pytest.mark.parametrize("weight", [0.0, -3.0])
def test_quote_rejects_non_positive_weight(svc, weight):
    service, _ = svc
    with pytest.raises(ValidationDomainError):
        service.quote("PLASTICO", weight)


def test_quote_rejects_an_implausible_weight(svc):
    service, _ = svc
    with pytest.raises(ValidationDomainError):
        service.quote("PLASTICO", MAX_PACKAGE_WEIGHT_KG + 1)


def test_quote_rejects_an_unknown_material_and_lists_the_valid_ones(svc):
    service, repo = svc
    repo.multiplier_for.return_value = None

    with pytest.raises(ValidationDomainError) as exc:
        service.quote("URANIO", 2.0)
    assert "PLASTICO" in str(exc.value.detail)


# ------------------------------------------------------------ acreditación
def test_credit_package_writes_the_entry_and_updates_the_balance(svc):
    service, repo = svc
    repo.locked_citizen.return_value = citizen(balance=10)

    result = service.credit_package(1, "ECO-2026-AB12", "PLASTICO", 4.0)

    assert result == {"points_awarded": 20, "co2_saved_kg": 5.8, "new_balance": 30}
    entry = repo.add.call_args.args[0]
    assert entry.transaction_type == CREDIT
    assert entry.points == 20
    assert entry.package_code == "ECO-2026-AB12"
    assert entry.material_type == "PLASTICO"
    assert entry.weight_kg == 4.0


def test_credit_package_never_commits_on_its_own(svc):
    """El ``commit`` corresponde al caso de uso, para mantener la atomicidad."""
    service, repo = svc
    repo.locked_citizen.return_value = citizen()
    service.credit_package(1, "ECO-2026-AB12", "PLASTICO", 1.0)
    assert not hasattr(repo, "commit") or not repo.commit.called


def test_crediting_the_same_package_twice_is_rejected(svc):
    service, repo = svc
    repo.transaction_for_package.return_value = MagicMock()

    with pytest.raises(ConflictError):
        service.credit_package(1, "ECO-2026-AB12", "PLASTICO", 4.0)
    repo.add.assert_not_called()


def test_credit_fails_before_touching_the_balance_if_the_material_is_unknown(svc):
    service, repo = svc
    repo.multiplier_for.return_value = None

    with pytest.raises(ValidationDomainError):
        service.credit_package(1, "ECO-2026-AB12", "URANIO", 4.0)
    repo.add.assert_not_called()
    repo.locked_citizen.assert_not_called()


def test_credit_fails_when_the_citizen_does_not_exist(svc):
    service, repo = svc
    repo.locked_citizen.return_value = None
    with pytest.raises(ValidationDomainError):
        service.credit_package(99, "ECO-2026-AB12", "PLASTICO", 1.0)


# ---------------------------------------------------------------- rechazo
def test_rejection_awards_zero_points_without_penalty(svc):
    """RF-015: el rechazo cierra el ciclo sin castigar al ciudadano."""
    service, repo = svc
    repo.citizen.return_value = citizen(balance=42)

    result = service.record_rejection(1, "ECO-2026-AB12", "contiene restos orgánicos")

    assert result["points_awarded"] == 0
    assert result["new_balance"] == 42  # el saldo no baja
    entry = repo.add.call_args.args[0]
    assert entry.points == 0
    assert "restos orgánicos" in entry.description
    repo.locked_citizen.assert_not_called()  # no se modifica el saldo


def test_rejecting_an_already_processed_package_is_rejected(svc):
    service, repo = svc
    repo.transaction_for_package.return_value = MagicMock()
    with pytest.raises(ConflictError):
        service.record_rejection(1, "ECO-2026-AB12", "motivo")


def test_rejection_of_an_unknown_citizen_reports_zero_balance(svc):
    service, repo = svc
    repo.citizen.return_value = None
    assert service.record_rejection(1, "ECO-2026-AB12", "motivo")["new_balance"] == 0


# ------------------------------------------------------------------ canje
def test_debit_subtracts_points_and_writes_a_redemption_entry(svc):
    service, repo = svc
    user = citizen(balance=100)
    repo.locked_citizen.return_value = user

    assert service.debit(1, 30, "Canje: descuento en arbitrios") == 70
    assert user.eco_points_balance == 70
    entry = repo.add.call_args.args[0]
    assert entry.transaction_type == REDEMPTION
    assert entry.points == -30
    assert entry.package_code is None


def test_debit_refuses_to_leave_the_balance_negative(svc):
    service, repo = svc
    user = citizen(balance=10)
    repo.locked_citizen.return_value = user

    with pytest.raises(ConflictError) as exc:
        service.debit(1, 50, "Canje caro")
    assert "insuficiente" in str(exc.value.detail).lower()
    assert user.eco_points_balance == 10
    repo.add.assert_not_called()


def test_debit_allows_spending_the_exact_balance(svc):
    service, repo = svc
    repo.locked_citizen.return_value = citizen(balance=50)
    assert service.debit(1, 50, "Canje exacto") == 0


@pytest.mark.parametrize("points", [0, -5])
def test_debit_rejects_non_positive_amounts(svc, points):
    service, repo = svc
    with pytest.raises(ValidationDomainError):
        service.debit(1, points, "Canje inválido")
    repo.add.assert_not_called()


def test_debit_locks_the_citizen_row_before_checking_the_balance(svc):
    """Sin el bloqueo, dos canjes simultáneos podrían dejar el saldo negativo."""
    service, repo = svc
    repo.locked_citizen.return_value = citizen(balance=100)
    service.debit(1, 10, "Canje")
    repo.locked_citizen.assert_called_once_with(1)
    repo.citizen.assert_not_called()


def test_debit_fails_for_an_unknown_citizen(svc):
    service, repo = svc
    repo.locked_citizen.return_value = None
    with pytest.raises(ValidationDomainError):
        service.debit(99, 10, "Canje")


# ----------------------------------------------------------------- RF-005
def test_wallet_combines_balance_totals_and_history(svc):
    service, repo = svc
    repo.citizen.return_value = citizen(balance=120, citizen_id=1)
    repo.totals_of.return_value = {
        "total_credited": 150,
        "total_redeemed": 30,
        "total_weight_kg": 24.5,
        "total_co2_saved_kg": 31.2,
    }
    repo.history_of.return_value = [MagicMock(), MagicMock()]

    wallet = service.wallet(1)

    assert wallet["eco_points_balance"] == 120
    assert wallet["full_name"] == "Ana Ríos"
    assert wallet["total_credited"] == 150
    assert wallet["total_redeemed"] == 30
    assert len(wallet["transactions"]) == 2


def test_wallet_of_an_unknown_citizen_fails(svc):
    service, repo = svc
    repo.citizen.return_value = None
    with pytest.raises(ValidationDomainError):
        service.wallet(99)

# ------------------------------------------------------------------ refund
def test_refund_adds_positive_redemption_and_raises_balance(svc):
    service, repo = svc
    user = citizen(balance=20)
    repo.locked_citizen.return_value = user

    assert service.refund(1, 30, "Anulación de canje") == 50
    assert user.eco_points_balance == 50
    entry = repo.add.call_args.args[0]
    assert entry.transaction_type == REDEMPTION
    assert entry.points == 30
    assert entry.package_code is None


@pytest.mark.parametrize("points", [0, -5])
def test_refund_rejects_non_positive_points(svc, points):
    service, repo = svc
    with pytest.raises(ValidationDomainError):
        service.refund(1, points, "Devolución inválida")
    repo.add.assert_not_called()


def test_refund_unknown_citizen_adds_nothing(svc):
    service, repo = svc
    repo.locked_citizen.return_value = None
    with pytest.raises(ValidationDomainError):
        service.refund(99, 10, "Devolución a nadie")
    repo.add.assert_not_called()