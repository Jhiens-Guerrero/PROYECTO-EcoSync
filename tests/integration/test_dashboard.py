"""Integrante 3 — Panel de control (RF-019): métricas que cruzan los módulos de los tres integrantes."""
from datetime import date, datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.modules.auth.models import UserRole
from app.modules.catalog.models import Redemption, Reward
from app.modules.containers.models import Container
from app.modules.drop_and_go.models import DropAndGoRequest
from app.modules.governance.seed import seed_policies
from app.modules.rewards.models import PointsTransaction
from app.modules.rewards.repository import PointsRepository
from app.modules.rewards.service import RewardsService
from app.modules.routing.models import CollectionRoute, RouteStop
from app.modules.waste_reports.models import AbandonedWasteReport
from tests.integration.conftest import TestingSessionLocal, token_for

M = "/api/v1/dashboard/metrics"
C = "/api/v1/containers"
CAT = "/api/v1/catalog"


@pytest.fixture(autouse=True)
def multipliers():
    with TestingSessionLocal() as db:
        seed_policies(db)


@pytest.fixture
def coordinator(make_user):
    _, _, headers = make_user(UserRole.COORDINADOR, email="coord@eco.pe")
    return TestClient(app, headers=headers)


def _container(client, code: str) -> int:
    r = client.post(f"{C}/", json={"code": code, "name": code, "address": "Jr. X",
                                   "latitude": -12.0365, "longitude": -77.0241})
    assert r.status_code == 201, r.text
    return r.json()["id"]


def test_empty_dashboard_is_well_formed(client):
    r = client.get(M)
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["period_days"] == 30 and data["generated_at"]
    assert data["containers"] == {"active": 0, "available": 0, "full": 0, "inactive": 0}
    assert data["routes"] == {"active": 0, "completed_in_period": 0, "stops_completed_in_period": 0}
    assert data["processing"] == {"packages_processed": 0, "packages_rejected": 0,
                                  "total_weight_kg": 0.0, "total_co2_saved_kg": 0.0}
    assert data["points"] == {"points_awarded": 0, "points_redeemed_net": 0,
                              "redemptions_pending_delivery": 0}
    assert data["waste"] == {"pending_reports": 0}
    assert data["materials"] == []


@pytest.mark.parametrize("days", [0, 366])
def test_period_out_of_range_is_422(client, days):
    assert client.get(M, params={"period_days": days}).status_code == 422


def test_dashboard_counts_across_modules(client, make_user):
    citizen_id, *_ = make_user(UserRole.CIUDADANO, email="ana@eco.pe")
    # Contenedores (Integrante 1 / base): uno de cada estado.
    _container(client, "D-DISP")
    full_id = _container(client, "D-LLENO")
    inactive_id = _container(client, "D-INAC")
    client.delete(f"{C}/{inactive_id}")
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    with TestingSessionLocal() as db:
        db.get(Container, full_id).status = "LLENO"
        # Rutas (Integrante 1): una completada con una parada vaciada, otra en curso.
        done = CollectionRoute(driver_id=1, service_date=date.today(), status="COMPLETADA",
                               stops_count=1, completed_stops=1, finished_at=now)
        running = CollectionRoute(driver_id=2, service_date=date.today(), status="EN_CURSO")
        db.add_all([done, running])
        db.flush()
        db.add(RouteStop(route_id=done.id, container_id=full_id, container_code="D-LLENO",
                         container_name="x", address="x", sequence=1, latitude=-12.03,
                         longitude=-77.02, status="VACIADO", completed_at=now))
        # Planta (Integrante 2): un paquete validado (10 kg plástico = 50 pts) y otro rechazado.
        rewards = RewardsService(PointsRepository(db))
        rewards.credit_package(citizen_id, "ECO-D-0001", "PLASTICO", 10)
        rewards.record_rejection(citizen_id, "ECO-D-0002", "vidrio roto")
        for code, status in (("ECO-D-0001", "PROCESADA"), ("ECO-D-0002", "RECHAZADA")):
            db.add(DropAndGoRequest(package_code=code, citizen_id=citizen_id, container_code="D-DISP",
                                    material_type="PLASTICO", weight_range_declared="5-10kg",
                                    status=status, processed_at=now))
        # Denuncia pendiente (base).
        db.add(AbandonedWasteReport(citizen_id=citizen_id, description="Desmonte",
                                    photo_evidence_url="/x.jpg", address_reference="Jr. X",
                                    latitude=-12.03, longitude=-77.03,
                                    geom="SRID=4326;POINT(-77.03 -12.03)"))
        db.commit()
    # Canje SOLICITADO (Integrante 3) por el flujo real.
    rid = client.post(f"{CAT}/rewards", json={"name": "Cupón", "category": "OTRO", "points_cost": 20}).json()["id"]
    citizen_api = TestClient(app, headers=token_for(citizen_id, "CIUDADANO"))
    assert citizen_api.post(f"{CAT}/rewards/{rid}/redeem").status_code == 201

    data = client.get(M).json()
    assert data["containers"] == {"active": 2, "available": 1, "full": 1, "inactive": 1}
    assert data["routes"] == {"active": 1, "completed_in_period": 1, "stops_completed_in_period": 1}
    assert data["processing"]["packages_processed"] == 1
    assert data["processing"]["packages_rejected"] == 1
    assert data["processing"]["total_weight_kg"] == 10.0
    assert data["processing"]["total_co2_saved_kg"] == 14.5
    assert data["points"] == {"points_awarded": 50, "points_redeemed_net": 20,
                              "redemptions_pending_delivery": 1}
    assert data["waste"] == {"pending_reports": 1}
    assert data["materials"] == [{"material_type": "PLASTICO", "weight_kg": 10.0, "points": 50}]


def test_period_filter_excludes_old_rows(client, make_user):
    citizen_id, *_ = make_user(UserRole.CIUDADANO, email="ana@eco.pe")
    with TestingSessionLocal() as db:
        RewardsService(PointsRepository(db)).credit_package(citizen_id, "ECO-OLD-0001", "PLASTICO", 4)
        db.flush()
        tx = db.query(PointsTransaction).one()
        tx.created_at = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(days=40)
        db.commit()
    assert client.get(M, params={"period_days": 30}).json()["points"]["points_awarded"] == 0
    assert client.get(M, params={"period_days": 60}).json()["points"]["points_awarded"] == 20


def test_redeemed_is_net_of_refunds(client, make_user):
    citizen_id, _, headers = make_user(UserRole.CIUDADANO, email="ana@eco.pe")
    with TestingSessionLocal() as db:
        RewardsService(PointsRepository(db)).credit_package(citizen_id, "ECO-NET-0001", "PLASTICO", 20)
        db.commit()
    rid = client.post(f"{CAT}/rewards", json={"name": "Cupón", "category": "OTRO", "points_cost": 100}).json()["id"]
    red_id = TestClient(app, headers=headers).post(f"{CAT}/rewards/{rid}/redeem").json()["redemption"]["id"]
    assert client.get(M).json()["points"]["points_redeemed_net"] == 100
    client.post(f"{CAT}/redemptions/{red_id}/cancel")
    points = client.get(M).json()["points"]
    assert points["points_redeemed_net"] == 0 and points["redemptions_pending_delivery"] == 0
    with TestingSessionLocal() as db:
        assert db.query(Redemption).one().status == "ANULADO"
        assert db.query(Reward).one().is_active


@pytest.mark.parametrize("role", ["COORDINADOR", "SUPERVISOR"])
def test_viewers_can_read_dashboard(make_user, role):
    _, _, headers = make_user(UserRole(role), email=f"{role.lower()}@eco.pe")
    assert TestClient(app, headers=headers).get(M).status_code == 200
