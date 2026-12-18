"""Integrante 3 — Pruebas unitarias del panel de control (RF-019)."""
from datetime import datetime, timedelta
from unittest.mock import MagicMock, create_autospec

import pytest

from app.core.exceptions import ValidationDomainError
from app.modules.dashboard.repository import DashboardRepository
from app.modules.dashboard.schemas import DashboardMetrics
from app.modules.dashboard.service import DashboardService

NOW = datetime(2026, 12, 15, 15, 0, 0)


@pytest.fixture
def repo():
    r = create_autospec(DashboardRepository, instance=True)
    r.container_counts.return_value = {"available": 4, "full": 2, "inactive": 1}
    r.route_counts.return_value = {"active": 1, "completed_in_period": 3, "stops_completed_in_period": 9}
    r.package_counts.return_value = {"packages_processed": 5, "packages_rejected": 1}
    r.ledger_totals.return_value = {"total_weight_kg": 12.5, "total_co2_saved_kg": 18.1,
                                    "points_awarded": 60, "points_redeemed_net": 40}
    r.pending_redemptions.return_value = 2
    r.pending_waste_reports.return_value = 3
    r.materials.return_value = [{"material_type": "PLASTICO", "weight_kg": 12.5, "points": 60}]
    return r


def test_snapshot_bounds_the_period(repo):
    DashboardService(MagicMock(), repo).snapshot(7, now=NOW)
    since = NOW - timedelta(days=7)
    for method in (repo.route_counts, repo.package_counts, repo.ledger_totals, repo.materials):
        method.assert_called_once_with(since)


def test_snapshot_format_matches_contract(repo):
    data = DashboardService(MagicMock(), repo).snapshot(30, now=NOW)
    metrics = DashboardMetrics.model_validate(data)
    assert metrics.period_days == 30 and metrics.generated_at == NOW
    assert metrics.containers.active == 6  # disponibles + llenos
    assert metrics.points.points_redeemed_net == 40
    assert metrics.points.redemptions_pending_delivery == 2
    assert metrics.waste.pending_reports == 3
    assert metrics.processing.total_weight_kg == 12.5
    assert metrics.materials[0].material_type == "PLASTICO"


@pytest.mark.parametrize("days", [0, 366, -5])
def test_period_out_of_range_is_rejected(repo, days):
    with pytest.raises(ValidationDomainError):
        DashboardService(MagicMock(), repo).snapshot(days)
    repo.container_counts.assert_not_called()
