# Despliegue (Semana 11)

## Arquitectura
`navegador → web (Nginx, estáticos) → api (Gunicorn + Uvicorn workers) → db (PostGIS)`; los tres como contenedores en `docker-compose.yml`.

- **`Dockerfile`** (API): multi-stage, imagen `python:3.12-slim`, usuario no root (uid 10001), `HEALTHCHECK` a `/health`, `ENVIRONMENT=production` (rechaza `SECRET_KEY` por defecto).
- **`frontend/Dockerfile`**: compila con Node 22 y sirve con Nginx; la URL de la API se fija en el build (`VITE_API_URL` ← `PUBLIC_API_URL`).
- **`docker-compose.yml`**: `db` con healthcheck, `api` espera a que `db` esté sano, secretos obligatorios por `.env`, BD publicada solo en `127.0.0.1`.
- **CI** (`.github/workflows/ci.yml`): tests + cobertura con PostGIS, build del frontend y build de ambas imágenes.

## Modelos de servicio Cloud aplicados a EcoSystem
| Modelo | Qué es | Dónde encaja |
| --- | --- | --- |
| IaaS | Máquinas virtuales/red/almacenamiento | Servidor Ubuntu con Docker donde se ejecuta el compose (VPS, EC2, Compute Engine) |
| CaaS | Orquestación de contenedores | `docker compose` hoy; Kubernetes/ECS/Cloud Run para escalar la API |
| PaaS | Plataforma que ejecuta tu código | Alternativa: Render/Railway/Fly.io desplegando el `Dockerfile` |
| SaaS | Software completo para el usuario final | EcoSystem visto por el ciudadano; también GitHub (CI) y el mapa OSM |
| DaaS | Datos/BD como servicio | PostgreSQL+PostGIS gestionado (RDS, Cloud SQL, Supabase) en lugar del contenedor `db` |

## Pasos
1. `cp .env.example .env` y definir `POSTGRES_PASSWORD`, `SECRET_KEY` (`python -c "import secrets;print(secrets.token_urlsafe(48))"`), `ADMIN_*`, `CORS_ORIGINS` y `PUBLIC_API_URL`.
2. `docker compose up -d --build`.
3. Cargar el límite distrital una vez: `docker compose exec api python -m scripts.load_rimac_boundary`.
4. Verificar `http://<host>:8000/health` y abrir `http://<host>:8080`.
En producción real añade HTTPS (proxy inverso con certificado) y fija `CORS_ORIGINS` al dominio real.
