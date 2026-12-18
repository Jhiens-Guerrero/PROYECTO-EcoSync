# Informe técnico — Sección del Integrante 3

> Módulos `catalog`, `notifications` y `dashboard`, cambios en `governance` y la desviación
> «tiempo real por sondeo». La compila el Integrante 2 en el informe técnico general.

## 1. Alcance

| Requisito | Prioridad (SRS) | Implementación |
| --- | --- | --- |
| RF-017 Gestión de coordinadores | Must | `governance`: crear, editar, suspender (desactivar) y reactivar; restablecer contraseña |
| RF-022 Gestión de personal operativo | Must | `governance`: el SUPERVISOR gestiona CONDUCTOR/OPERARIO; turnos y zonas (`staff_assignments`) |
| RF-020 Gestión del catálogo | Should | `catalog`: CRUD con desactivación lógica y gestión de canjes |
| RF-006 Canje de recompensas | Should | `catalog`: canje y anulación sobre el libro mayor del Integrante 2 |
| RF-012 Notificación a ciudadanos | Should | `notifications`: bandeja sobre la emisión existente (`CitizenSectorAlertObserver`) |
| RF-019 Panel de control | Should | `dashboard`: métricas agregadas en SQL y refresco periódico |

## 2. Arquitectura

Se mantiene la arquitectura en capas del proyecto en cada módulo:
`router` (solo HTTP y roles) → `service` (reglas y transacción) → `repository` (SQL). Los errores de
negocio usan las excepciones de dominio de `app/core/exceptions.py`, que el manejador global traduce a
`{"detail": "..."}` con el código HTTP correspondiente (403, 404, 409, 422). Las tablas nuevas
(`staff_assignments`, `rewards`, `redemptions`) se crean con `Base.metadata.create_all` al arrancar,
igual que las demás; no se introdujo Alembic.

### 2.1 `governance` — alcance por rol (RF-017, RF-022)
- El router pasó de una dependencia global `ADMIN` a permisos **por endpoint**: las políticas siguen
  siendo solo de ADMIN, y `/staff*` admite ADMIN y SUPERVISOR.
- La regla fina está en el servicio, en la tabla `MANAGEABLE_ROLES`:
  ADMIN → {COORDINADOR, SUPERVISOR, OPERARIO, CONDUCTOR}; SUPERVISOR → {CONDUCTOR, OPERARIO}.
  Fuera de alcance → 403; si el usuario no es personal → 404. El rol de quien gestiona sale del JWT.
- `StaffUpdateInput` no tiene campo `role`: editar no puede servir para escalar privilegios.
- `StaffAssignment` es una tabla propia y no columnas en `users`, porque `create_all` no añade columnas
  a tablas existentes y `auth` pertenece al módulo base. `user_id` es único: una asignación vigente
  por trabajador, que se actualiza en lugar de apilarse. Los turnos son `MANANA|TARDE|NOCHE`, y el
  esquema normaliza «Mañana» o «tarde».
- **Interpretación de RF-017 «eliminar»:** se implementa como desactivación lógica (`is_active=False`).
  Borrar la fila rompería las referencias de rutas, validaciones en planta y asignaciones, y perdería
  la trazabilidad. La reactivación usa `PUT /staff/{id}` con `is_active: true`.

### 2.2 `catalog` — catálogo y canje (RF-020, RF-006)
- **Modelo:** `Reward` (nombre único, categoría en texto libre en mayúsculas para crear incentivos
  nuevos sin tocar código, `points_cost > 0` y `stock ≥ 0` o nulo = ilimitado, con restricciones
  CHECK en la base) y `Redemption` (estados SOLICITADO → ENTREGADO | ANULADO).
- **Instantánea:** cada canje copia `reward_name` y `points_spent`. Cambiar el precio o desactivar la
  recompensa no altera el historial, y una anulación devuelve exactamente lo pagado.
- **Contrato con el Integrante 2:** el canje llama a `RewardsService.debit()` y la anulación a
  `RewardsService.refund()`. Ninguno hace `commit`; el caso de uso del catálogo hace un único `commit`
  (o `rollback`), de modo que saldo, asiento del libro, stock y canje quedan siempre de acuerdo.
  `app/modules/rewards/` no se modificó.
- **Concurrencia:** todos los casos de uso toman los bloqueos (`SELECT … FOR UPDATE`) en el mismo
  orden: **canje → recompensa → ciudadano**. Así se garantiza que:
  - la última unidad no se entrega dos veces (bloqueo de la recompensa);
  - dos canjes simultáneos no dejan saldo negativo (bloqueo del ciudadano en `debit`);
  - un canje no se anula dos veces ni se entrega y anula a la vez (bloqueo del canje);
  - con un orden único no hay ciclos de espera, así que PostgreSQL no aborta transacciones por *deadlock*.

  Este diseño corrige dos defectos del plan inicial: la anulación sin bloqueo y el orden de bloqueos
  inverso entre canje y anulación.

### 2.3 `notifications` — bandeja (RF-012)
- La emisión ya existía: `POST /drop-and-go/sectors/{sector}/announce-arrival` dispara
  `CitizenSectorAlertObserver`, que inserta una alerta por ciudadano con paquetes REGISTRADA en el sector.
- El módulo solo lee esas alertas y fija `read_at`. No tiene modelo propio.
- Toda consulta filtra por el destinatario del token, con id y destinatario en la misma consulta: una
  alerta ajena devuelve 404, igual que una inexistente, y no revela su existencia.
- Marcar como leída es idempotente (no sobrescribe la primera lectura); «marcar todas» es un único `UPDATE`.

### 2.4 `dashboard` — panel de control (RF-019)
- Solo lee tablas de los tres integrantes: contenedores, rutas y paradas, Drop & Go, libro de puntos,
  canjes y denuncias.
- Las métricas se calculan con `COUNT`/`SUM` y `CASE` en SQL (`dashboard/repository.py`); nunca se
  cargan tablas completas en memoria. Son 8 consultas por petición, independientemente del volumen.
- Hay dos tipos de indicador. Los **del periodo** (`period_days` de 1 a 365) cuentan desde
  `ahora − period_days`; los **de estado** (contenedores, rutas activas, canjes por entregar,
  denuncias pendientes) son la foto actual.
- `points_redeemed_net = −SUM(points)` de los movimientos `CANJE`: `debit` asienta negativo y `refund`
  positivo, así que el valor ya descuenta las anulaciones.

## 3. Desviación respecto al SRS: «tiempo real» por sondeo

El SRS describe el panel (RF-019) como visualización «en tiempo real», y el ERS sugiere WebSockets.
**Decisión:** se implementa con **sondeo periódico cada 30 s** desde el frontend, con el mismo patrón
que el monitoreo de rutas del Integrante 1 (`monitor.ts`).

| Criterio | WebSockets | Sondeo cada 30 s (elegido) |
| --- | --- | --- |
| Cambios de arquitectura | Gunicorn/Uvicorn con conexiones persistentes, Nginx con `Upgrade`, posiblemente Redis para varios *workers* | Ninguno |
| Coherencia con el proyecto | Tecnología nueva solo para una pantalla | Mismo patrón que `monitor.ts` |
| Latencia | Inmediata | ≤ 30 s, suficiente para indicadores de gestión que cambian en minutos |
| Costo por petición | — | 8 consultas agregadas en SQL |

Mitigaciones: el sondeo se puede pausar, no se lanza mientras la pestaña está oculta
(`document.hidden`), y al volver a la pestaña se pide un dato fresco. Tampoco se adoptaron Redis,
Alembic ni un framework de frontend.

## 4. Seguridad (OWASP A01 — Control de acceso)
- Menor privilegio por endpoint (`require_roles`) y alcance fino en el servicio, con la matriz probada
  en `tests/integration/test_authorization.py`.
- El ciudadano se identifica solo por el token: no hay `citizen_id` en el cuerpo del canje, y los
  canjes y alertas ajenos son invisibles (404).
- `docs/SECURITY.md` actualiza la fila A01 y añade el párrafo «Alcance por rol en el personal».
- Limitación conocida: una cuenta desactivada conserva su JWT hasta que expira (30 min). Endurecerlo es
  la tarea P-23 del Integrante 1.

## 5. Calidad y pruebas
- TDD: commits `test(...)` antes de `feat(...)` en los tres bloques; las pruebas nuevas fallaban con el código anterior.
- Unitarias con `create_autospec` (el repositorio y `RewardsService` respetan sus firmas reales).
  Verifican, entre otras cosas, el **orden** de los bloqueos.
- Integración contra PostgreSQL/PostGIS real, incluidas 4 pruebas de concurrencia (hilos + `Barrier`).
  El fixture `slow_ledger` alarga la sección crítica para que las carreras ocurran de verdad: al quitar
  cualquiera de los `FOR UPDATE`, las pruebas fallan.
- Resultado sobre `main @ b48587c` + rama `feature/omar`: ver `docs/evidencias/integrante-3/resumen_pytest.txt`
  (todas en verde; cobertura global > 97 %, mínimo exigido 80 %).
- Sonar S6903: los módulos nuevos usan `datetime.now(timezone.utc).replace(tzinfo=None)` en lugar de
  `datetime.utcnow()`, la misma convención que adoptó el equipo en `plant`.

## 6. Limitaciones y trabajo futuro
- Los canjes no generan un comprobante QR: queda fuera del alcance (la tarea P-14 es de Drop & Go).
- Las alertas solo se ven en la aplicación (el observador las guarda con canal `PUSH_NOTIFICATION`, pero no hay envío real a correo ni a notificaciones push del sistema operativo).
- El panel no guarda series históricas; cada petición calcula la foto del periodo.
