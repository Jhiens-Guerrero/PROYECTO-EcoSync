"""Panel de control operativo (Integrante 3 — RF-019).

Solo LEE tablas de los tres integrantes (contenedores, rutas, Drop & Go, libro de
puntos, canjes y denuncias). No tiene ``models.py``. Todas las métricas se
calculan con ``COUNT``/``SUM`` en SQL (``repository.py``), nunca cargando tablas
completas en memoria. El "tiempo real" se resuelve en el frontend con sondeo
cada 30 s (sin WebSockets: decisión de arquitectura documentada).
"""
