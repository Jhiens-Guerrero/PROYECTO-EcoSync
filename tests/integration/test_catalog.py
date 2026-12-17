"""Integrante 3 — Catálogo (RF-020) y canje (RF-006) contra PostgreSQL real.

Los puntos se otorgan con el motor real del Integrante 2
(``RewardsService.credit_package``), nunca escribiendo el saldo a mano, para que
el libro mayor y el saldo derivado sigan cuadrando.
"""
from concurrent.futures import ThreadPoolExecutor
from itertools import count
from threading import Barrier

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.core.exceptions import DomainError
from app.main import app
from app.modules.auth.dependencies import CurrentUser
from app.modules.auth.models import User, UserRole
from app.modules.catalog.models import Redemption, Reward
from app.modules.catalog.service import CatalogService
from app.modules.governance.seed import seed_policies
from app.modules.rewards.models import REDEMPTION, PointsTransaction
from app.modules.rewards.repository import PointsRepository
from app.modules.rewards.service import RewardsService
from tests.integration.conftest import TestingSessionLocal

CAT = "/api/v1/catalog"
WALLET = "/api/v1/rewards/wallet"
_packages = count(1)


@pytest.fixture(autouse=True)
def multipliers():
    """PLASTICO = 5 puntos/kg."""
    with TestingSessionLocal() as db:
        seed_policies(db)


def give_points(citizen_id: int, points: int) -> None:
    """Acredita ``points`` (múltiplo de 5) con el flujo real del libro mayor."""
    assert points % 5 == 0
    with TestingSessionLocal() as db:
        RewardsService(PointsRepository(db)).credit_package(
            citizen_id, f"ECO-TEST-{next(_packages):04d}", "PLASTICO", points / 5
        )
        db.commit()


def balance(citizen_id: int) -> int:
    with TestingSessionLocal() as db:
        return db.get(User, citizen_id).eco_points_balance


def ledger(citizen_id: int) -> list[int]:
    with TestingSessionLocal() as db:
        stmt = (
            select(PointsTransaction.points)
            .where(PointsTransaction.citizen_id == citizen_id,
                   PointsTransaction.transaction_type == REDEMPTION)
            .order_by(PointsTransaction.id)
        )
        return list(db.scalars(stmt).all())


def stock_of(reward_id: int) -> int | None:
    with TestingSessionLocal() as db:
        return db.get(Reward, reward_id).stock


def redemptions_count() -> int:
    with TestingSessionLocal() as db:
        return db.scalar(select(func.count()).select_from(Redemption))


@pytest.fixture
def coordinator(make_user):
    _, _, headers = make_user(UserRole.COORDINADOR, email="coord@eco.pe")
    return TestClient(app, headers=headers)


@pytest.fixture
def citizen(make_user):
    citizen_id, _, headers = make_user(UserRole.CIUDADANO, email="ana@eco.pe")
    return citizen_id, TestClient(app, headers=headers)


@pytest.fixture
def other_citizen(make_user):
    citizen_id, _, headers = make_user(UserRole.CIUDADANO, email="luis@eco.pe")
    return citizen_id, TestClient(app, headers=headers)


def new_reward(api: TestClient, name: str = "Descuento 10 % en arbitrios", **extra) -> dict:
    body = {"name": name, "category": "DESCUENTO_ARBITRIOS", "points_cost": 100, **extra}
    r = api.post(f"{CAT}/rewards", json=body)
    assert r.status_code == 201, r.text
    return r.json()


# ------------------------------------------------------------- RF-020 gestión
def test_coordinator_manages_catalog_without_code_changes(coordinator):
    r = coordinator.post(f"{CAT}/rewards", json={
        "name": "Entrada a la Feria Verde", "description": "Ingreso libre",
        "category": " feria_verde ", "points_cost": 30, "stock": 10})
    assert r.status_code == 201, r.text
    assert r.json()["category"] == "FERIA_VERDE" and r.json()["stock"] == 10
    listed = coordinator.get(f"{CAT}/rewards").json()
    assert [x["name"] for x in listed] == ["Entrada a la Feria Verde"]


def test_admin_also_manages_catalog(client):
    assert new_reward(client)["points_cost"] == 100


def test_duplicate_reward_name_is_409(coordinator):
    new_reward(coordinator)
    r = coordinator.post(f"{CAT}/rewards", json={"name": "Descuento 10 % en arbitrios",
                                                 "category": "OTRO", "points_cost": 5})
    assert r.status_code == 409


@pytest.mark.parametrize("body", [
    {"name": "X", "category": "OTRO", "points_cost": 10},
    {"name": "Cupón", "category": "OTRO", "points_cost": 0},
    {"name": "Cupón", "category": "OTRO", "points_cost": 10, "stock": -1},
    {"name": "Cupón", "category": "O", "points_cost": 10},
])
def test_invalid_reward_is_422(coordinator, body):
    assert coordinator.post(f"{CAT}/rewards", json=body).status_code == 422


def test_update_and_deactivate_reward(coordinator):
    rid = new_reward(coordinator)["id"]
    r = coordinator.put(f"{CAT}/rewards/{rid}", json={"description": "Nuevo", "category": "otro",
                                                       "points_cost": 120, "stock": 3})
    assert r.status_code == 200 and r.json()["points_cost"] == 120 and r.json()["category"] == "OTRO"
    assert coordinator.put(f"{CAT}/rewards/999", json={"category": "OTRO", "points_cost": 1}).status_code == 404
    assert coordinator.delete(f"{CAT}/rewards/{rid}").status_code == 204
    assert coordinator.delete(f"{CAT}/rewards/{rid}").status_code == 404
    with TestingSessionLocal() as db:
        assert db.get(Reward, rid) is not None  # nunca se borra la fila
    active_only = coordinator.get(f"{CAT}/rewards", params={"include_inactive": "false"}).json()
    assert active_only == []


def test_citizen_catalog_shows_only_active(coordinator, citizen):
    citizen_id, api = citizen
    give_points(citizen_id, 50)
    keep = new_reward(coordinator, "Cupón bodega", points_cost=40, stock=0)
    gone = new_reward(coordinator, "Ya no existe", points_cost=10)
    coordinator.delete(f"{CAT}/rewards/{gone['id']}")
    body = api.get(f"{CAT}/me").json()
    assert body["eco_points_balance"] == 50
    assert [r["id"] for r in body["rewards"]] == [keep["id"]]
    assert body["rewards"][0]["affordable"] is True and body["rewards"][0]["available"] is False


# ------------------------------------------------------------- RF-006 canje
def test_redeem_debits_and_records_ledger(coordinator, citizen):
    citizen_id, api = citizen
    give_points(citizen_id, 150)
    rid = new_reward(coordinator, stock=5)["id"]

    r = api.post(f"{CAT}/rewards/{rid}/redeem")
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["new_balance"] == 50
    assert body["redemption"]["status"] == "SOLICITADO" and body["redemption"]["points_spent"] == 100
    assert balance(citizen_id) == 50 and ledger(citizen_id) == [-100] and stock_of(rid) == 4

    wallet = api.get(WALLET).json()
    assert wallet["eco_points_balance"] == 50 and wallet["total_redeemed"] == 100
    assert any(t["transaction_type"] == "CANJE" and t["points"] == -100 for t in wallet["transactions"])


def test_redeem_with_insufficient_balance_is_409_and_nothing_changes(coordinator, citizen):
    citizen_id, api = citizen
    give_points(citizen_id, 50)
    rid = new_reward(coordinator, stock=5)["id"]
    r = api.post(f"{CAT}/rewards/{rid}/redeem")
    assert r.status_code == 409 and "Saldo insuficiente" in r.json()["detail"]
    assert balance(citizen_id) == 50 and stock_of(rid) == 5 and redemptions_count() == 0
    assert ledger(citizen_id) == []


def test_redeem_unknown_or_inactive_reward(coordinator, citizen):
    citizen_id, api = citizen
    give_points(citizen_id, 200)
    assert api.post(f"{CAT}/rewards/999/redeem").status_code == 404
    rid = new_reward(coordinator)["id"]
    coordinator.delete(f"{CAT}/rewards/{rid}")
    assert api.post(f"{CAT}/rewards/{rid}/redeem").status_code == 422
    assert balance(citizen_id) == 200


def test_last_unit_cannot_be_redeemed_twice(coordinator, citizen):
    citizen_id, api = citizen
    give_points(citizen_id, 300)
    rid = new_reward(coordinator, stock=1)["id"]
    assert api.post(f"{CAT}/rewards/{rid}/redeem").status_code == 201
    second = api.post(f"{CAT}/rewards/{rid}/redeem")
    assert second.status_code == 409 and "agotó" in second.json()["detail"]
    assert ledger(citizen_id) == [-100] and stock_of(rid) == 0


def test_unlimited_stock_allows_repeated_redemptions(coordinator, citizen):
    citizen_id, api = citizen
    give_points(citizen_id, 300)
    rid = new_reward(coordinator)["id"]
    for _ in range(3):
        assert api.post(f"{CAT}/rewards/{rid}/redeem").status_code == 201
    assert balance(citizen_id) == 0 and stock_of(rid) is None


def test_citizen_sees_only_own_redemptions(coordinator, citizen, other_citizen):
    ana_id, ana = citizen
    luis_id, luis = other_citizen
    give_points(ana_id, 100)
    give_points(luis_id, 100)
    rid = new_reward(coordinator)["id"]
    ana.post(f"{CAT}/rewards/{rid}/redeem")
    luis.post(f"{CAT}/rewards/{rid}/redeem")
    mine = ana.get(f"{CAT}/redemptions/me").json()
    assert len(mine) == 1 and mine[0]["citizen_id"] == ana_id
    all_ = coordinator.get(f"{CAT}/redemptions", params={"status": "SOLICITADO"}).json()
    assert {r["citizen_name"] for r in all_} == {"Usuario CIUDADANO"} and len(all_) == 2


def test_status_filter_validation(coordinator):
    assert coordinator.get(f"{CAT}/redemptions", params={"status": "PERDIDO"}).status_code == 422


# ------------------------------------------------------- entrega y anulación
def _redeem_one(coordinator, citizen, stock=3) -> tuple[int, int, TestClient, int]:
    citizen_id, api = citizen
    give_points(citizen_id, 100)
    rid = new_reward(coordinator, stock=stock)["id"]
    redemption_id = api.post(f"{CAT}/rewards/{rid}/redeem").json()["redemption"]["id"]
    return citizen_id, rid, api, redemption_id


def test_cancel_refunds_points_and_stock_and_is_in_ledger(coordinator, citizen):
    citizen_id, rid, api, red_id = _redeem_one(coordinator, citizen)
    assert balance(citizen_id) == 0 and stock_of(rid) == 2
    r = coordinator.post(f"{CAT}/redemptions/{red_id}/cancel")
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "ANULADO" and r.json()["cancelled_at"] is not None
    assert balance(citizen_id) == 100 and stock_of(rid) == 3
    assert ledger(citizen_id) == [-100, 100]
    history = api.get(WALLET).json()["transactions"]
    assert any("Anulación del canje" in t["description"] for t in history)


def test_cancel_twice_is_409(coordinator, citizen):
    citizen_id, _, _, red_id = _redeem_one(coordinator, citizen)
    assert coordinator.post(f"{CAT}/redemptions/{red_id}/cancel").status_code == 200
    assert coordinator.post(f"{CAT}/redemptions/{red_id}/cancel").status_code == 409
    assert ledger(citizen_id) == [-100, 100]


def test_deliver_then_cancel_is_409(coordinator, citizen):
    citizen_id, _, _, red_id = _redeem_one(coordinator, citizen)
    r = coordinator.post(f"{CAT}/redemptions/{red_id}/deliver")
    assert r.status_code == 200 and r.json()["status"] == "ENTREGADO" and r.json()["delivered_at"]
    assert coordinator.post(f"{CAT}/redemptions/{red_id}/cancel").status_code == 409
    assert coordinator.post(f"{CAT}/redemptions/{red_id}/deliver").status_code == 409
    assert balance(citizen_id) == 0


def test_unknown_redemption_is_404(coordinator):
    assert coordinator.post(f"{CAT}/redemptions/999/deliver").status_code == 404
    assert coordinator.post(f"{CAT}/redemptions/999/cancel").status_code == 404


def test_price_change_does_not_alter_past_redemption(coordinator, citizen):
    citizen_id, rid, api, red_id = _redeem_one(coordinator, citizen)
    coordinator.put(f"{CAT}/rewards/{rid}", json={"category": "OTRO", "points_cost": 500})
    coordinator.delete(f"{CAT}/rewards/{rid}")
    [mine] = api.get(f"{CAT}/redemptions/me").json()
    assert mine["points_spent"] == 100 and mine["reward_name"] == "Descuento 10 % en arbitrios"
    coordinator.post(f"{CAT}/redemptions/{red_id}/cancel")
    assert balance(citizen_id) == 100  # se devuelve lo pagado, no el precio nuevo


# ------------------------------------------------------------- concurrencia
@pytest.fixture
def slow_ledger(monkeypatch):
    """Alarga la sección crítica: debit/refund esperan 0,3 s con los bloqueos tomados.

    Sin esto las transacciones son tan cortas que casi nunca se solapan y una
    prueba de concurrencia podría pasar aunque faltara un ``FOR UPDATE``.
    """
    import time

    for name in ("debit", "refund"):
        original = getattr(RewardsService, name)

        def slowed(self, *args, _original=original, **kwargs):
            result = _original(self, *args, **kwargs)
            time.sleep(0.3)
            return result

        monkeypatch.setattr(RewardsService, name, slowed)


def _parallel(jobs):
    barrier = Barrier(len(jobs))

    def run(job):
        with TestingSessionLocal() as db:
            barrier.wait(timeout=10)
            try:
                job(CatalogService(db))
                return 200
            except DomainError as exc:
                return exc.status_code

    with ThreadPoolExecutor(max_workers=len(jobs)) as pool:
        return sorted(f.result(timeout=30) for f in [pool.submit(run, j) for j in jobs])


def test_concurrent_redemptions_never_leave_negative_balance(slow_ledger, coordinator, citizen):
    citizen_id, _ = citizen
    give_points(citizen_id, 100)
    rid = new_reward(coordinator)["id"]
    me = CurrentUser(citizen_id, UserRole.CIUDADANO)
    codes = _parallel([lambda s: s.redeem(me, rid)] * 2)
    assert codes == [200, 409]
    assert balance(citizen_id) == 0 and ledger(citizen_id) == [-100]


def test_concurrent_last_unit(slow_ledger, coordinator, citizen, other_citizen):
    ana_id, _ = citizen
    luis_id, _ = other_citizen
    give_points(ana_id, 100)
    give_points(luis_id, 100)
    rid = new_reward(coordinator, stock=1)["id"]
    ana = CurrentUser(ana_id, UserRole.CIUDADANO)
    luis = CurrentUser(luis_id, UserRole.CIUDADANO)
    codes = _parallel([lambda s: s.redeem(ana, rid), lambda s: s.redeem(luis, rid)])
    assert codes == [200, 409]
    assert stock_of(rid) == 0 and redemptions_count() == 1
    assert sorted([balance(ana_id), balance(luis_id)]) == [0, 100]


def test_concurrent_cancellations_refund_once(slow_ledger, coordinator, citizen):
    citizen_id, _, _, red_id = _redeem_one(coordinator, citizen)
    manager = CurrentUser(1, UserRole.COORDINADOR)
    codes = _parallel([lambda s: s.cancel(red_id, manager)] * 2)
    assert codes == [200, 409]
    assert ledger(citizen_id) == [-100, 100] and balance(citizen_id) == 100


def test_concurrent_deliver_and_cancel(slow_ledger, coordinator, citizen):
    citizen_id, _, _, red_id = _redeem_one(coordinator, citizen)
    manager = CurrentUser(1, UserRole.COORDINADOR)
    codes = _parallel([lambda s: s.cancel(red_id, manager), lambda s: s.mark_delivered(red_id, manager)])
    assert codes == [200, 409]
    with TestingSessionLocal() as db:
        status = db.get(Redemption, red_id).status
    refunded = ledger(citizen_id) == [-100, 100]
    assert (status == "ANULADO") == refunded
