# Evidencias — Integrante 3 (RF-006, 012, 017, 019, 020, 022)

Generadas el 17/12/2026 sobre `main @ b48587c` + rama `feature/omar`.

| Archivo | Qué demuestra |
| --- | --- |
| `resumen_pytest.txt` | Suite completa: 528 pruebas en verde, cobertura global 97,26 % (mínimo 80 %) |
| `flujos_e2e.txt` | Las 7 pruebas manuales de la guía (24 comprobaciones) ejecutadas por HTTP contra el servidor real (uvicorn + PostgreSQL/PostGIS limpio) |
| `01_staff_supervisor.png` | SUPERVISOR: solo ve CONDUCTOR/OPERARIO; turno TARDE asignado; panel de gestión abierto |
| `02_staff_admin.png` | ADMIN: ve y gestiona los cuatro roles de personal |
| `03_catalogo_ciudadano.png` | Ciudadano: saldo, recompensas que alcanzan, recompensa agotada, mis canjes (por entregar / anulado) |
| `04_bandeja_alertas.png` | Alerta del conductor con la etiqueta "Nueva", contador de no leídas y una alerta ya leída |
| `05_panel_coordinador.png` | Métricas con refresco cada 30 s, catálogo y canjes por entregar |
| `06_panel_supervisor.png` | SUPERVISOR: solo la sección de métricas |
| `MATRIZ_REQUISITOS_INTEGRANTE_3.xlsx` | Filas RF-006, 012, 017, 019, 020 y 022 para la matriz común |

Las capturas se tomaron con Chrome sin interfaz (Playwright) contra la API real. Quedan pendientes:
- la construcción con `docker compose up --build`, que se verifica en el job `docker` de GitHub Actions;
- las capturas P-20 en la URL desplegada por el Integrante 1.
