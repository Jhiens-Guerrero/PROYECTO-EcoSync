"""Libro de puntos contra PostgreSQL real: debit/refund y concurrencia (P-13).

Cada hilo abre su propia sesión, igual que dos peticiones HTTP simultáneas,
y el bloqueo ``SELECT ... FOR UPDATE`` de ``locked_citizen`` debe serializarlas.
"""
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

from sqlalchemy import func, select

from app.core.exceptions import ConflictError
from app.modules.auth.models import User, UserRole
from app.modules.rewards.models import PointsTransaction
from app.modules.rewards.repository import PointsRepository
from app.modules.rewards.service import RewardsService
from tests.integration.conftest import TestingSessionLocal


def _svc(db):
    return RewardsService(PointsRepository(db))


def _citizen_with(make_user, points: int) -> int:
    """Crea un ciudadano con saldo inicial, asentado en el libro (vía refund)."""
    uid, _, _ = make_user(UserRole.CIUDADANO)
    with TestingSessionLocal() as db:
        _svc(db).refund(uid, points, "Saldo inicial de prueba")
        db.commit()
    return uid


def _balance(uid: int) -> int:
    with TestingSessionLocal() as db:
        return db.get(User, uid).eco_points_balance


def _ledger(uid: int) -> tuple[int, int]:
    """(suma de puntos, número de asientos) del ciudadano en el libro."""
    with TestingSessionLocal() as db:
        total, count = db.execute(
            select(func.coalesce(func.sum(PointsTransaction.points), 0),
                   func.count(PointsTransaction.id))
            .where(PointsTransaction.citizen_id == uid)
        ).one()
        return int(total), int(count)


def _run_in_parallel(*jobs):
    barrier = Barrier(len(jobs))

    def wrap(job):
        with TestingSessionLocal() as db:
            barrier.wait(timeout=10)
            try:
                job(_svc(db))
                db.commit()
                return "ok"
            except ConflictError:
                db.rollback()
                return "conflict"

    with ThreadPoolExecutor(max_workers=len(jobs)) as pool:
        return [f.result(timeout=20) for f in [pool.submit(wrap, j) for j in jobs]]


def test_debit_and_refund_persist_in_ledger(make_user):
    uid = _citizen_with(make_user, 50)
    with TestingSessionLocal() as db:
        assert _svc(db).debit(uid, 20, "Canje") == 30
        assert _svc(db).refund(uid, 5, "Anulación parcial") == 35
        db.commit()

    assert _balance(uid) == 35
    assert _ledger(uid) == (35, 3)  # saldo inicial + débito + reintegro


def test_concurrent_debits_never_overdraw(make_user):
    uid = _citizen_with(make_user, 10)
    debit_10 = lambda svc: svc.debit(uid, 10, "Canje concurrente")

    results = _run_in_parallel(debit_10, debit_10)

    assert sorted(results) == ["conflict", "ok"]
    assert _balance(uid) == 0
    assert _ledger(uid) == (0, 2)  # saldo inicial + un único débito


def test_concurrent_debit_and_refund_are_serialized(make_user):
    uid = _citizen_with(make_user, 50)

    results = _run_in_parallel(
        lambda svc: svc.debit(uid, 20, "Canje concurrente"),
        lambda svc: svc.refund(uid, 5, "Reintegro concurrente"),
    )

    assert results == ["ok", "ok"]
    assert _balance(uid) == 50 - 20 + 5


def test_ledger_matches_balance(make_user):
    uid = _citizen_with(make_user, 40)
    with TestingSessionLocal() as db:
        svc = _svc(db)
        svc.debit(uid, 15, "Canje A")
        svc.refund(uid, 15, "Anulación A")
        svc.debit(uid, 7, "Canje B")
        db.commit()

    total, _ = _ledger(uid)
    assert total == _balance(uid) == 33