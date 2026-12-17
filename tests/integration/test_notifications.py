"""Integrante 3 — Bandeja de alertas (RF-012) con el emisor real del Integrante 1/base.

La alerta la genera ``CitizenSectorAlertObserver`` cuando un CONDUCTOR anuncia la
llegada del camión; aquí solo se comprueba que el ciudadano la lee y la marca.
"""
from urllib.parse import quote

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.modules.auth.models import UserRole
from app.modules.drop_and_go.models import CitizenAlertNotification
from tests.integration.conftest import TestingSessionLocal

N = "/api/v1/notifications"
D = "/api/v1/drop-and-go"
C = "/api/v1/containers"
SECTOR = "Rímac Centro"
CONTAINER = {"code": "CONT-ALERT-01", "name": "Acopio", "address": "Jr. Trujillo 4",
             "latitude": -12.0365, "longitude": -77.0241}


@pytest.fixture
def ana(make_user):
    citizen_id, _, headers = make_user(UserRole.CIUDADANO, email="ana@eco.pe")
    return citizen_id, TestClient(app, headers=headers)


@pytest.fixture
def luis(make_user):
    citizen_id, _, headers = make_user(UserRole.CIUDADANO, email="luis@eco.pe")
    return citizen_id, TestClient(app, headers=headers)


@pytest.fixture
def driver(make_user):
    _, _, headers = make_user(UserRole.CONDUCTOR, email="chofer@eco.pe")
    return TestClient(app, headers=headers)


def _register_package(client, citizen_api, sector=SECTOR):
    client.post(f"{C}/", json=CONTAINER)  # 201 la primera vez, 409 después: da igual
    r = citizen_api.post(f"{D}/requests", json={
        "container_code": CONTAINER["code"], "material_type": "PLASTICO",
        "weight_range_declared": "5-10kg", "zone_sector": sector})
    assert r.status_code == 201, r.text


def _announce(driver, sector=SECTOR):
    r = driver.post(f"{D}/sectors/{quote(sector)}/announce-arrival")
    assert r.status_code == 200, r.text


def test_driver_announcement_reaches_citizen_inbox(client, ana, driver):
    _, api = ana
    _register_package(client, api)
    _announce(driver)
    inbox = api.get(f"{N}/me").json()
    assert inbox["unread_count"] == 1
    [alert] = inbox["notifications"]
    assert alert["title"] == "Camión de Reciclaje en Proximidad"
    assert SECTOR in alert["message"] and alert["read_at"] is None
    assert "citizen_id" not in alert


def test_mark_read_and_read_all(client, ana, driver):
    _, api = ana
    _register_package(client, api)
    _announce(driver)
    _announce(driver)
    alerts = api.get(f"{N}/me").json()["notifications"]
    assert len(alerts) == 2

    first = api.post(f"{N}/me/{alerts[0]['id']}/read")
    assert first.status_code == 200 and first.json()["read_at"] is not None
    again = api.post(f"{N}/me/{alerts[0]['id']}/read")
    assert again.json()["read_at"] == first.json()["read_at"]  # idempotente
    assert api.get(f"{N}/me").json()["unread_count"] == 1
    assert len(api.get(f"{N}/me", params={"unread_only": "true"}).json()["notifications"]) == 1

    assert api.post(f"{N}/me/read-all").json() == {"updated": 1}
    assert api.get(f"{N}/me").json()["unread_count"] == 0
    assert api.post(f"{N}/me/read-all").json() == {"updated": 0}


def test_foreign_notification_is_404_and_untouched(client, ana, luis, driver):
    _, ana_api = ana
    _, luis_api = luis
    _register_package(client, ana_api)
    _announce(driver)
    [alert] = ana_api.get(f"{N}/me").json()["notifications"]
    assert luis_api.post(f"{N}/me/{alert['id']}/read").status_code == 404
    assert luis_api.post(f"{N}/me/999999/read").status_code == 404
    assert luis_api.post(f"{N}/me/read-all").json() == {"updated": 0}
    assert luis_api.get(f"{N}/me").json() == {"unread_count": 0, "notifications": []}
    with TestingSessionLocal() as db:
        assert db.get(CitizenAlertNotification, alert["id"]).read_at is None


def test_other_sector_is_not_notified(client, ana, driver):
    _, api = ana
    _register_package(client, api, sector="Ciudad y Campo")
    _announce(driver)
    assert api.get(f"{N}/me").json()["unread_count"] == 0


def test_inbox_limit_validation(ana):
    _, api = ana
    assert api.get(f"{N}/me", params={"limit": 0}).status_code == 422
    assert api.get(f"{N}/me", params={"limit": 201}).status_code == 422


def test_inbox_requires_token(anon):
    assert anon.get(f"{N}/me").status_code == 401
    assert anon.post(f"{N}/me/1/read").status_code == 401
    assert anon.post(f"{N}/me/read-all").status_code == 401
