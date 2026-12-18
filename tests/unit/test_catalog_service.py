"""Integrante 3 — Pruebas unitarias del catálogo (RF-020) y del canje (RF-006).

Repositorio y motor de puntos se sustituyen con ``create_autospec`` (respetan las
firmas reales); la sesión es un ``MagicMock``. Se verifican las reglas de negocio
y el ORDEN de los bloqueos, que es lo que evita *deadlocks* y dobles reintegros.
"""
from unittest.mock import MagicMock, call, create_autospec

import pytest

from app.core.exceptions import ConflictError, NotFoundError, ValidationDomainError
from app.modules.auth.dependencies import CurrentUser
from app.modules.auth.models import UserRole
from app.modules.catalog.models import (
    REDEMPTION_CANCELLED,
    REDEMPTION_DELIVERED,
    REDEMPTION_REQUESTED,
    Redemption,
    Reward,
)
from app.modules.catalog.repository import CatalogRepository
from app.modules.catalog.schemas import RewardCreateInput, RewardUpdateInput
from app.modules.catalog.service import CatalogService
from app.modules.rewards.service import RewardsService

CITIZEN = CurrentUser(7, UserRole.CIUDADANO)
COORDINATOR = CurrentUser(3, UserRole.COORDINADOR)


@pytest.fixture
def parts():
    db = MagicMock()
    repo = create_autospec(CatalogRepository, instance=True)
    rewards = create_autospec(RewardsService, instance=True)
    return CatalogService(db, repo, rewards), db, repo, rewards


def _reward(**overrides) -> Reward:
    data = dict(id=1, name="X", description="", category="OTRO", points_cost=40, stock=5, is_active=True)
    data.update(overrides)
    return Reward(**data)


def _redemption(status: str = REDEMPTION_REQUESTED) -> Redemption:
    return Redemption(id=9, citizen_id=7, reward_id=1, reward_name="X", points_spent=40, status=status)


# ----------------------------------------------------------------- gestión
def test_create_reward_normalizes_category(parts):
    svc, db, repo, _ = parts
    payload = RewardCreateInput(name="Cupón", category="cupon comercio ", points_cost=10)
    reward = svc.create_reward(payload)
    assert reward.category == "CUPON COMERCIO" and reward.is_active is True
    repo.add.assert_called_once_with(reward)
    db.commit.assert_called_once()


def test_create_duplicate_name_is_409(parts):
    from sqlalchemy.exc import IntegrityError

    svc, db, *_ = parts
    db.commit.side_effect = IntegrityError("x", {}, Exception("dup"))
    with pytest.raises(ConflictError):
        svc.create_reward(RewardCreateInput(name="Cupón", category="OTRO", points_cost=10))
    db.rollback.assert_called()


def test_deactivate_sets_is_active_false_not_delete(parts):
    svc, db, repo, _ = parts
    reward = _reward()
    repo.lock_reward.return_value = reward
    svc.deactivate_reward(1)
    assert reward.is_active is False
    db.delete.assert_not_called()
    db.commit.assert_called_once()


@pytest.mark.parametrize("found", [None, "inactive"])
def test_deactivate_missing_or_inactive_is_404(parts, found):
    svc, _, repo, _ = parts
    repo.lock_reward.return_value = None if found is None else _reward(is_active=False)
    with pytest.raises(NotFoundError):
        svc.deactivate_reward(1)


def test_update_reward_locks_and_applies(parts):
    svc, db, repo, _ = parts
    reward = _reward()
    repo.lock_reward.return_value = reward
    svc.update_reward(1, RewardUpdateInput(category="feria verde", points_cost=60, stock=None))
    assert (reward.category, reward.points_cost, reward.stock) == ("FERIA VERDE", 60, None)
    db.commit.assert_called_once()


def test_update_unknown_reward_is_404(parts):
    svc, _, repo, _ = parts
    repo.lock_reward.return_value = None
    with pytest.raises(NotFoundError):
        svc.update_reward(1, RewardUpdateInput(category="OTRO", points_cost=1))


def test_list_redemptions_attaches_citizen_names(parts):
    svc, _, repo, _ = parts
    repo.list_redemptions.return_value = [_redemption()]
    repo.names_of.return_value = {7: "Ana"}
    [item] = svc.list_redemptions("SOLICITADO")
    repo.list_redemptions.assert_called_once_with("SOLICITADO")
    assert item["citizen_name"] == "Ana" and item["points_spent"] == 40


# --------------------------------------------------------- catálogo ciudadano
def test_citizen_catalog_marks_affordable_and_available(parts):
    svc, _, repo, _ = parts
    repo.citizen.return_value = MagicMock(eco_points_balance=50)
    repo.list_rewards.return_value = [
        _reward(id=1, points_cost=40, stock=3),
        _reward(id=2, points_cost=40, stock=0),
        _reward(id=3, points_cost=80, stock=None),
    ]
    result = svc.citizen_catalog(CITIZEN)
    repo.list_rewards.assert_called_once_with(include_inactive=False)
    by_id = {r["id"]: r for r in result["rewards"]}
    assert result["eco_points_balance"] == 50
    assert by_id[1]["affordable"] and by_id[1]["available"]
    assert by_id[2]["affordable"] and not by_id[2]["available"]
    assert not by_id[3]["affordable"] and by_id[3]["available"]


def test_citizen_catalog_unknown_citizen_is_404(parts):
    svc, _, repo, _ = parts
    repo.citizen.return_value = None
    with pytest.raises(NotFoundError):
        svc.citizen_catalog(CITIZEN)


# ------------------------------------------------------------------ canje
def test_redeem_calls_debit_with_reward_cost(parts):
    svc, db, repo, rewards = parts
    repo.lock_reward.return_value = _reward(name="X", points_cost=40)
    rewards.debit.return_value = 10
    result = svc.redeem(CITIZEN, 1)
    rewards.debit.assert_called_once_with(7, 40, "Canje: X")
    assert result["new_balance"] == 10
    db.commit.assert_called_once()


def test_redeem_snapshots_name_and_price(parts):
    svc, _, repo, rewards = parts
    reward = _reward(name="Cupón bodega", points_cost=40, stock=2)
    repo.lock_reward.return_value = reward
    rewards.debit.return_value = 0
    redemption = svc.redeem(CITIZEN, 1)["redemption"]
    assert (redemption.reward_name, redemption.points_spent) == ("Cupón bodega", 40)
    assert redemption.status == REDEMPTION_REQUESTED and redemption.citizen_id == 7
    assert reward.stock == 1


def test_redeem_unlimited_stock_untouched(parts):
    svc, _, repo, rewards = parts
    reward = _reward(stock=None)
    repo.lock_reward.return_value = reward
    rewards.debit.return_value = 0
    svc.redeem(CITIZEN, 1)
    assert reward.stock is None


def test_insufficient_balance_leaves_stock_untouched(parts):
    svc, db, repo, rewards = parts
    reward = _reward(stock=5)
    repo.lock_reward.return_value = reward
    rewards.debit.side_effect = ConflictError("Saldo insuficiente")
    with pytest.raises(ConflictError):
        svc.redeem(CITIZEN, 1)
    assert reward.stock == 5
    db.commit.assert_not_called()
    db.rollback.assert_called()
    repo.add.assert_not_called()


def test_redeem_locks_reward_before_debit():
    manager = MagicMock()
    repo = create_autospec(CatalogRepository, instance=True)
    rewards = create_autospec(RewardsService, instance=True)
    manager.attach_mock(repo.lock_reward, "lock_reward")
    manager.attach_mock(rewards.debit, "debit")
    repo.lock_reward.return_value = _reward()
    rewards.debit.return_value = 0
    CatalogService(MagicMock(), repo, rewards).redeem(CITIZEN, 1)
    names = [c[0] for c in manager.mock_calls]
    assert names.index("lock_reward") < names.index("debit")
    repo.get_reward.assert_not_called()


def test_inactive_reward_is_422(parts):
    svc, _, repo, rewards = parts
    repo.lock_reward.return_value = _reward(is_active=False)
    with pytest.raises(ValidationDomainError):
        svc.redeem(CITIZEN, 1)
    rewards.debit.assert_not_called()


def test_sold_out_is_409(parts):
    svc, _, repo, rewards = parts
    repo.lock_reward.return_value = _reward(stock=0)
    with pytest.raises(ConflictError):
        svc.redeem(CITIZEN, 1)
    rewards.debit.assert_not_called()


def test_unknown_reward_is_404(parts):
    svc, _, repo, rewards = parts
    repo.lock_reward.return_value = None
    with pytest.raises(NotFoundError):
        svc.redeem(CITIZEN, 1)
    rewards.debit.assert_not_called()


def test_my_redemptions_uses_token_identity(parts):
    svc, _, repo, _ = parts
    svc.my_redemptions(CITIZEN)
    repo.redemptions_of.assert_called_once_with(7)


# -------------------------------------------------- anulación y entrega
def test_cancel_locks_redemption_then_reward_then_refunds():
    manager = MagicMock()
    repo = create_autospec(CatalogRepository, instance=True)
    rewards = create_autospec(RewardsService, instance=True)
    manager.attach_mock(repo.lock_redemption, "lock_redemption")
    manager.attach_mock(repo.lock_reward, "lock_reward")
    manager.attach_mock(rewards.refund, "refund")
    redemption = _redemption()
    reward = _reward(stock=2)
    repo.lock_redemption.return_value = redemption
    repo.lock_reward.return_value = reward

    CatalogService(MagicMock(), repo, rewards).cancel(9, COORDINATOR)

    assert [c[0] for c in manager.mock_calls] == ["lock_redemption", "lock_reward", "refund"]
    assert manager.mock_calls[2] == call.refund(7, 40, "Anulación del canje #9: X")
    assert redemption.status == REDEMPTION_CANCELLED and redemption.handled_by_id == 3
    assert redemption.cancelled_at is not None and reward.stock == 3


@pytest.mark.parametrize("status", [REDEMPTION_DELIVERED, REDEMPTION_CANCELLED])
def test_cancel_non_requested_is_409(parts, status):
    svc, _, repo, rewards = parts
    repo.lock_redemption.return_value = _redemption(status)
    with pytest.raises(ConflictError):
        svc.cancel(9, COORDINATOR)
    rewards.refund.assert_not_called()


def test_cancel_unknown_is_404(parts):
    svc, _, repo, _ = parts
    repo.lock_redemption.return_value = None
    with pytest.raises(NotFoundError):
        svc.cancel(9, COORDINATOR)


def test_cancel_failure_rolls_back(parts):
    svc, db, repo, rewards = parts
    repo.lock_redemption.return_value = _redemption()
    repo.lock_reward.return_value = _reward()
    rewards.refund.side_effect = ValidationDomainError("Ciudadano no encontrado")
    with pytest.raises(ValidationDomainError):
        svc.cancel(9, COORDINATOR)
    db.commit.assert_not_called()


def test_deliver_sets_delivered_at(parts):
    svc, db, repo, rewards = parts
    redemption = _redemption()
    repo.lock_redemption.return_value = redemption
    svc.mark_delivered(9, COORDINATOR)
    assert redemption.status == REDEMPTION_DELIVERED and redemption.delivered_at is not None
    assert redemption.handled_by_id == 3
    rewards.refund.assert_not_called()
    db.commit.assert_called_once()


def test_deliver_twice_is_409(parts):
    svc, _, repo, _ = parts
    repo.lock_redemption.return_value = _redemption(REDEMPTION_DELIVERED)
    with pytest.raises(ConflictError):
        svc.mark_delivered(9, COORDINATOR)
