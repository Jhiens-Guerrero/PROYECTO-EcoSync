from app.modules.auth.models import UserRole

W = "/api/v1/waste-reports/"
BODY = {"description": "Acumulación de desmonte", "photo_evidence_url": "/static/uploads/x.jpg",
        "address_reference": "Cruce Av. Alcázar con Jr. Tarapacá", "latitude": -12.0365, "longitude": -77.0241}


def test_citizen_creates_report_with_own_identity(anon, make_user):
    uid, _, headers = make_user(UserRole.CIUDADANO)
    r = anon.post(W, json={**BODY, "citizen_id": 777}, headers=headers)
    assert r.status_code == 201
    assert r.json()["citizen_id"] == uid and r.json()["status"] == "PENDIENTE"


def test_report_outside_rimac_is_rejected(anon, make_user):
    _, _, headers = make_user(UserRole.CIUDADANO)
    r = anon.post(W, json={**BODY, "latitude": -12.1, "longitude": -76.9}, headers=headers)
    assert r.status_code == 422


def test_report_validation(anon, make_user):
    _, _, headers = make_user(UserRole.CIUDADANO)
    assert anon.post(W, json={**BODY, "latitude": 500}, headers=headers).status_code == 422
    assert anon.post(W, json={**BODY, "description": "x"}, headers=headers).status_code == 422


def test_pending_listing_for_supervisors_only(client, anon, make_user):
    _, _, citizen = make_user(UserRole.CIUDADANO)
    anon.post(W, json=BODY, headers=citizen)
    anon.post(W, json=BODY, headers=citizen)
    assert len(client.get(f"{W}pending").json()) == 2
    assert anon.get(f"{W}pending", headers=citizen).status_code == 403
