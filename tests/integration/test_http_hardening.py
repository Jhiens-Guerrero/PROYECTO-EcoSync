"""Cabeceras de seguridad, CORS restringido y respuestas de error sin fuga de datos."""
from app.core.config import _INSECURE_DEFAULT_KEY, Settings, get_settings


def test_security_headers_present(anon):
    r = anon.get("/health")
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["x-frame-options"] == "DENY"
    assert r.headers["referrer-policy"] == "no-referrer"
    assert r.headers["cache-control"] == "no-store"


def test_cors_allows_only_configured_origins(anon):
    allowed = get_settings().cors_origins_list[0]  # independiente del .env de cada equipo
    ok = anon.options("/api/v1/containers/", headers={
        "Origin": allowed, "Access-Control-Request-Method": "GET"})
    assert ok.headers.get("access-control-allow-origin") == allowed
    bad = anon.options("/api/v1/containers/", headers={
        "Origin": "https://sitio-malicioso.example", "Access-Control-Request-Method": "GET"})
    assert "access-control-allow-origin" not in bad.headers


def test_cors_disallows_patch_method(anon):
    r = anon.options("/api/v1/containers/", headers={
        "Origin": get_settings().cors_origins_list[0], "Access-Control-Request-Method": "PATCH"})
    assert r.status_code == 400


def test_sql_injection_payload_is_inert(client):
    r = client.post("/api/v1/containers/", json={
        "code": "X'; DROP TABLE containers;--", "name": "n", "address": "a",
        "latitude": -12.0365, "longitude": -77.0241})
    assert r.status_code == 201
    assert client.get("/api/v1/containers/").status_code == 200  # la tabla sigue existiendo


def test_settings_reject_short_secret_and_insecure_prod_key():
    import pytest

    with pytest.raises(ValueError):
        Settings(SECRET_KEY="corta")
    with pytest.raises(RuntimeError):
        Settings(ENVIRONMENT="production", SECRET_KEY=_INSECURE_DEFAULT_KEY).assert_production_ready()
    Settings(ENVIRONMENT="production", SECRET_KEY="x" * 40).assert_production_ready()
    assert Settings(CORS_ORIGINS="http://a.com, http://b.com").cors_origins_list == ["http://a.com", "http://b.com"]
