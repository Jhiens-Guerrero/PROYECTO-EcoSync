# Testing y calidad (Semana 9)

| Tipo | Ubicación | Qué prueba | Cómo |
| --- | --- | --- | --- |
| Unitarias | `tests/unit/` | Servicios, observadores, dependencias y seguridad **sin BD** | `unittest.mock` (`MagicMock`, `create_autospec`, `patch`) |
| Integración | `tests/integration/` | API real + PostgreSQL/PostGIS (`ecosystem_test_db`) | `TestClient`, tablas truncadas en cada test |
| Concurrencia | `containers/test_container_threshold.py` | Votos simultáneos con `SELECT … FOR UPDATE` | hilos + `Barrier` |
| Concurrencia (Integrante 3) | `test_catalog.py` | Canjes simultáneos (saldo nunca negativo, última unidad), doble anulación y entrega/anulación cruzadas | hilos + `Barrier` + sección crítica alargada (`slow_ledger`) |
| Cobertura | `pytest.ini`, `.coveragerc` | Falla si cobertura < 80 % | `pytest-cov`, reporte en `htmlcov/` |

**Ejecutar:** `pytest` (todo) · `pytest tests/unit --no-cov` (rápido, sin BD).

## TDD
El núcleo de seguridad (`app/core/security.py`, `rate_limit.py`) se desarrolló con ciclo rojo-verde: primero `tests/unit/test_security_core.py` (falló por módulos inexistentes), luego la implementación. Para que sea demostrable en la presentación, **haz commits separados** `test:` (rojo) y `feat:` (verde) en los módulos nuevos; el historial Git es la evidencia que evaluará el profesor.

## Mocking
- Repositorios simulados con `create_autospec(IUserRepository)` → `AuthService` se prueba aislado.
- `Session` y `PolicyRepository` simulados para `ContainerThresholdService`.
- Bus de eventos y repositorios simulados en `DropAndGoService` (commit/rollback verificados).
