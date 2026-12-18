# Seguridad (Semana 10) — OWASP Top 10 (2021), JWT, OAuth2

## Autenticación y autorización
- **Hash de contraseñas:** bcrypt con sal (`app/core/security.py`). Las cuentas antiguas con SHA-256 siguen entrando y se migran a bcrypt en su primer login.
- **Política de contraseñas:** ≥ 8 caracteres con letras y números (validador Pydantic).
- **JWT:** `POST /auth/login` y `POST /auth/token` emiten un token HS256 con `sub`, `role`, `iat`, `exp` (30 min por defecto). Al decodificar se fija la lista de algoritmos y se exigen `exp/sub/role` (evita `alg: none`).
- **OAuth2:** `POST /auth/token` implementa el flujo *Resource Owner Password Credentials* y `OAuth2PasswordBearer` protege los endpoints; es lo que usa el botón *Authorize* de `/docs`. No hay proveedor externo (Google, etc.): es OAuth2 con servidor de autorización propio.
- **Autorización por rol:** `require_roles(...)` en cada router; sin token → 401, rol incorrecto → 403. Matriz probada en `tests/integration/test_authorization.py`.
- **Alcance por rol en el personal (RF-017 / RF-022):** `/governance/staff*` admite ADMIN y SUPERVISOR, pero el servicio acota qué roles gestiona cada uno (`MANAGEABLE_ROLES`): ADMIN los cuatro roles operativos; SUPERVISOR solo CONDUCTOR y OPERARIO. Fuera de alcance → 403 y el registro no aparece en el listado. La edición no expone `role` (no es vía de escalada). Las políticas (`/governance/policies*`) siguen siendo solo ADMIN. Pruebas: `tests/integration/test_governance_staff.py`.
- **Identidad desde el token:** `citizen_id` ya no viaja en el cuerpo (evita suplantación).

## Matriz OWASP
| Riesgo | Mitigación | Evidencia |
| --- | --- | --- |
| A01 Control de acceso | Roles en todos los endpoints sensibles; staff gestionable por ADMIN (4 roles) y SUPERVISOR (solo CONDUCTOR/OPERARIO), nunca creable como ADMIN ni CIUDADANO, sin campo `role` en la edición; canjes y alertas acotados al ciudadano del token (ajena = 404) | `test_authorization.py`, `test_governance.py`, `test_governance_staff.py`, `test_catalog.py`, `test_notifications.py` |
| A02 Fallos criptográficos | bcrypt; clave JWT ≥ 32 caracteres; producción exige `SECRET_KEY` propia | `test_security_core.py`, `test_http_hardening.py` |
| A03 Inyección | SQLAlchemy parametrizado; validación Pydantic; frontend con `textContent` | `test_sql_injection_payload_is_inert` |
| A04 Diseño inseguro | Rol de registro fijo CIUDADANO; observadores atómicos (todo o nada) | `test_register_cannot_choose_role`, `test_failing_observer_rolls_back...` |
| A05 Configuración incorrecta | CORS con lista blanca y métodos acotados; cabeceras de seguridad; errores 500 genéricos; secretos solo por entorno | `test_http_hardening.py` |
| A07 Fallos de autenticación | Rate limit (5 intentos/min por IP y ruta, 429); mensaje idéntico para usuario inexistente y clave mala; usuarios inactivos bloqueados | `test_auth.py` |
| A08 Integridad | Tokens firmados y con expiración | `test_expired_token_is_rejected` |
| A09 Registro y monitoreo | Logging de eventos y de errores no controlados (`ecosystem.*`) | `test_observers.py` |

## Limitaciones conocidas
- El JWT es *stateless*: desactivar a un usuario surte efecto en `/auth/me` y en el login, pero un token ya emitido sigue válido hasta vencer (≤ 30 min). No hay *refresh token* ni lista de revocación.
- El *rate limit* es en memoria (por proceso): con varios workers de Gunicorn el límite es por worker. En producción conviene Redis o el proxy.
- La URL de la foto de denuncias es texto; no hay subida de archivos.
- A06 (componentes vulnerables) y A10 (SSRF) requieren `pip-audit`/Dependabot, que no están configurados.
