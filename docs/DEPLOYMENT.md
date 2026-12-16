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

## Despliegue público con HTTPS (Integrante 1, P-21 / P-34)

Estado: plantilla lista. Los valores reales (dominio, IP del servidor, credenciales de Google) se completan en el servidor y **no se guardan en el repositorio**.

1. **Servidor**: Ubuntu con Docker y Docker Compose; abrir solo 80/443 (y SSH) en el firewall. Los puertos 8000 y 8080 quedan ligados a `127.0.0.1` en `docker-compose.yml`.
2. **DNS**: registro A de `<DOMINIO>` hacia la IP pública del servidor.
3. **Configuración**: `cp .env.example .env` y definir `SECRET_KEY`, `POSTGRES_PASSWORD`, `ADMIN_*`, `PUBLIC_API_URL=https://<DOMINIO>/api/v1`, `CORS_ORIGINS=https://<DOMINIO>`, `GOOGLE_*` y `GOOGLE_REDIRECT_URI=https://<DOMINIO>/index.html`.
4. **Arranque**: `docker compose up -d --build` y `docker compose exec api python -m scripts.load_rimac_boundary`.
5. **Proxy TLS**: instalar Caddy y usar `deploy/Caddyfile.example` (reemplazando `<DOMINIO>`), luego `systemctl reload caddy`.
6. **Límite de intentos (P-34)**: la API ve la conexión de Caddy como `127.0.0.1` o como la IP del puente Docker, no la del usuario. Gunicorn solo acepta `X-Forwarded-For` de las IPs de `FORWARDED_ALLOW_IPS`. Comprobar con `docker compose logs api` qué IP llega y poner esa en `FORWARDED_ALLOW_IPS`. Si el puerto 8000 no fuera accesible desde Internet, `*` es aceptable; si lo fuera, cualquiera podría falsificar la cabecera.
7. **Verificación**: `https://<DOMINIO>/health` responde `{"status":"ok"}`; al hacer 6 intentos fallidos de login desde un equipo, ese equipo recibe 429 y otro equipo sigue pudiendo entrar.
8. **Copias de seguridad**: volcado diario de PostgreSQL (`docker compose exec db pg_dump -U $POSTGRES_USER $POSTGRES_DB > backup.sql`) guardado fuera del servidor.
9. **Rotación de contraseñas**: las contraseñas que estuvieron en `docs/bookstack/` deben cambiarse en ese servidor; siguen en el historial de Git.
