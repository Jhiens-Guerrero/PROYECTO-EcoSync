import logging
from contextlib import asynccontextmanager
from sqlalchemy import text

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import get_settings
from app.core.database import Base, SessionLocal, engine, init_postgis_extension
from app.core.web import SecurityHeadersMiddleware, register_exception_handlers

# Importación explícita: si un módulo está roto, la app NO arranca (no se oculta el error).
from app.modules.auth import models as _auth_models  # noqa: F401
from app.modules.auth.router import router as auth_router
from app.modules.containers import models as _container_models  # noqa: F401
from app.modules.containers.router import router as containers_router
from app.modules.drop_and_go import models as _dng_models  # noqa: F401
from app.modules.drop_and_go.router import router as drop_and_go_router
from app.modules.governance import models as _gov_models  # noqa: F401
from app.modules.governance.router import router as governance_router
from app.modules.governance.seed import seed_admin, seed_policies
from app.modules.waste_reports import models as _waste_models  # noqa: F401
from app.modules.waste_reports.router import router as waste_reports_router
from app.modules.routing import models as _routing_models  # noqa: F401
from app.modules.routing.router import router as routing_router
from app.modules.plant.router import router as plant_router
from app.modules.rewards import models as _rewards_models  # noqa: F401
from app.modules.rewards.router import router as rewards_router
from app.modules.catalog import models as _catalog_models  # noqa: F401  (Integrante 3)
from app.modules.catalog.router import router as catalog_router
from app.modules.notifications.router import router as notifications_router  # Integrante 3
from app.modules.dashboard.router import router as dashboard_router  # Integrante 3

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

settings = get_settings()

INIT_LOCK_KEY = 827341


@asynccontextmanager
async def lifespan(_: FastAPI):
    settings.assert_production_ready()
    # Varios trabajadores arrancan a la vez: solo uno inicializa la BD; los demás esperan.
    with engine.connect() as lock_conn:
        lock_conn.execute(text("SELECT pg_advisory_lock(:k)"), {"k": INIT_LOCK_KEY})
        lock_conn.commit()
        try:
            init_postgis_extension()
            Base.metadata.create_all(bind=engine)
            with SessionLocal() as db:
                seed_policies(db)
                seed_admin(db)
        finally:
            lock_conn.execute(text("SELECT pg_advisory_unlock(:k)"), {"k": INIT_LOCK_KEY})
            lock_conn.commit()
    yield


def create_app() -> FastAPI:
    app = FastAPI(title=settings.PROJECT_NAME, version="2.0.0-Sprint3", lifespan=lifespan)

    app.add_middleware(SecurityHeadersMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins_list,  # lista blanca explícita, no "*"
        allow_methods=["GET", "POST", "PUT", "DELETE"],
        allow_headers=["Authorization", "Content-Type"],
    )
    register_exception_handlers(app)

    for router in (
        auth_router,
        containers_router,
        drop_and_go_router,
        governance_router,
        routing_router,
        waste_reports_router,
        plant_router,    # Integrante 2 — RF-014, RF-015, RF-016
        rewards_router,  # Integrante 2 — RF-005
        catalog_router,  # Integrante 3 — RF-006, RF-020
        notifications_router,  # Integrante 3 — RF-012
        dashboard_router,  # Integrante 3 — RF-019
    ):
        app.include_router(router, prefix=settings.API_V1_STR)

    @app.get("/health", tags=["Infraestructura"])
    def health():
        return {"status": "ok"}

    return app


app = create_app()