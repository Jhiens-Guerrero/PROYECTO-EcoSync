"""Infraestructura de pruebas de integración: API real + PostgreSQL/PostGIS de pruebas.

Usa SIEMPRE la base ``ecosystem_test_db`` (nunca la de desarrollo).
"""
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import sessionmaker

from app.core.config import get_settings
from app.core.database import Base, get_db
from app.core.rate_limit import auth_limiter
from app.core.security import create_access_token, hash_password
from app.core.singleton import SingletonMeta
from app.main import app  # importa todos los modelos
from app.modules.auth.models import User, UserRole
from app.modules.containers.models import DistrictBoundary  # noqa: F401

settings = get_settings()
test_url = make_url(settings.DATABASE_URL).set(database="ecosystem_test_db")
assert test_url.database == "ecosystem_test_db"

test_engine = create_engine(test_url, pool_pre_ping=True)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)

ROOT = Path(__file__).resolve().parents[2]
GEOJSON_PATH = ROOT / "data" / "geo" / "rimac.geojson"
PRESERVED_TABLES = {"district_boundaries"}


def override_get_db():
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()


app.dependency_overrides[get_db] = override_get_db


@pytest.fixture(scope="session", autouse=True)
def prepare_test_database():
    with test_engine.begin() as conn:
        conn.execute(text("CREATE EXTENSION IF NOT EXISTS postgis"))
    Base.metadata.drop_all(bind=test_engine, tables=[
        t for t in Base.metadata.sorted_tables if t.name not in PRESERVED_TABLES
    ])
    Base.metadata.create_all(bind=test_engine)

    data = json.loads(GEOJSON_PATH.read_text(encoding="utf-8-sig"))
    feature = data["features"][0]
    assert feature["properties"]["IDDIST"] == "150128"
    with test_engine.begin() as conn:
        conn.execute(
            text("""
                INSERT INTO district_boundaries (ubigeo, name, geom)
                VALUES ('150128', 'RIMAC',
                        ST_Multi(ST_SetSRID(ST_GeomFromGeoJSON(:g), 4326)))
                ON CONFLICT (ubigeo) DO UPDATE SET geom = EXCLUDED.geom
            """),
            {"g": json.dumps(feature["geometry"])},
        )
    yield
    test_engine.dispose()


def _truncate():
    names = [t.name for t in Base.metadata.sorted_tables if t.name not in PRESERVED_TABLES]
    with test_engine.begin() as conn:
        conn.execute(text(f"TRUNCATE TABLE {', '.join(names)} RESTART IDENTITY CASCADE"))


@pytest.fixture(autouse=True)
def clean_database():
    _truncate()
    auth_limiter.reset()
    SingletonMeta.reset()
    yield
    _truncate()


def token_for(user_id: int, role: str = "CIUDADANO") -> dict:
    return {"Authorization": f"Bearer {create_access_token(user_id, role)}"}


@pytest.fixture
def anon():
    """Cliente sin credenciales."""
    return TestClient(app)


@pytest.fixture
def client():
    """Cliente autenticado como ADMIN (para pruebas de contenedores)."""
    return TestClient(app, headers=token_for(9999, "ADMIN"))


@pytest.fixture
def make_user():
    """Crea un usuario real en BD y devuelve (id, password, headers)."""

    def _make(role: UserRole = UserRole.CIUDADANO, email: str | None = None,
              password: str = "Clave1234", active: bool = True):
        with TestingSessionLocal() as db:
            user = User(
                full_name=f"Usuario {role.value}",
                email=(email or f"{role.value.lower()}@eco.pe"),
                password_hash=hash_password(password),
                role=role.value,
                is_active=active,
            )
            db.add(user)
            db.commit()
            db.refresh(user)
            return user.id, password, token_for(user.id, role.value)

    return _make


@pytest.fixture
def db_engine():
    return test_engine
