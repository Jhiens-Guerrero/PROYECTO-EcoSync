# EcoSystem — Gestión de residuos reciclables del Rímac

API **FastAPI + PostgreSQL/PostGIS** y frontend **TypeScript + Bootstrap 5 (Vite)**.

| Capa | Tecnología |
| --- | --- |
| Backend | Python 3.12, FastAPI, SQLAlchemy 2, GeoAlchemy2, Pydantic 2 |
| Seguridad | bcrypt, JWT (PyJWT), OAuth2 Password Flow, roles, rate limiting |
| Base de datos | PostgreSQL 16 + PostGIS 3.4 |
| Frontend | TypeScript (estricto), Bootstrap 5, Leaflet, Vite |
| Calidad | pytest, pytest-cov (mínimo 80 %), GitHub Actions |
| Despliegue | Docker, Docker Compose, Nginx, Gunicorn |

## Arranque rápido con Docker
```bash
cp .env.example .env          # cambia POSTGRES_PASSWORD, SECRET_KEY y ADMIN_*
docker compose up --build     # API :8000 · Web :8080 · BD :5432 (solo localhost)
```
Documentación interactiva: http://localhost:8000/docs (botón *Authorize* con el flujo OAuth2).

## Desarrollo local
```bash
python -m venv venv && source venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env                       # ajusta DATABASE_URL
docker compose up -d db                    # solo la base de datos
python -m scripts.load_rimac_boundary      # polígono del distrito (tras la 1ª ejecución de la API)
python -m app.modules.containers.seed      # contenedores de ejemplo
uvicorn app.main:app --reload

cd frontend && cp .env.example .env && npm install && npm run dev   # http://localhost:5173
```
El primer ADMIN se crea al arrancar con `ADMIN_EMAIL` / `ADMIN_PASSWORD`.

## Pruebas
```bash
createdb ecosystem_test_db                 # base separada; requiere PostGIS
pytest                                     # unitarias + integración + cobertura (falla si < 80 %)
```
Ver [docs/TESTING.md](docs/TESTING.md), [docs/SECURITY.md](docs/SECURITY.md) y [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md).

## Estructura
```
app/core/        config, seguridad (bcrypt/JWT), rate limit, excepciones, Singleton, web (CORS/headers)
app/modules/     auth · containers · drop_and_go · governance · waste_reports · routing · plant · rewards · catalog · notifications · dashboard (router → service → repository [→ DAO])
frontend/src/    api.ts · auth.ts · ui.ts · pages/*.ts · styles/main.css
tests/unit       servicios con mocks (sin BD)
tests/integration API real + PostGIS
```
