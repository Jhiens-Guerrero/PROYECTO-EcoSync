"""Bandeja de alertas del ciudadano (Integrante 3 — RF-012).

La EMISIÓN de alertas ya existe y no se reimplementa: ``CitizenSectorAlertObserver``
(``app/modules/drop_and_go/observers.py``) inserta un ``CitizenAlertNotification``
por ciudadano con paquetes REGISTRADA en el sector cuando un conductor llama a
``POST /drop-and-go/sectors/{zone_sector}/announce-arrival``.

Este módulo solo LEE esas alertas y fija ``read_at``. No tiene ``models.py``: el
modelo pertenece a ``drop_and_go``. Toda consulta filtra por el destinatario del
token, así que una alerta ajena es indistinguible de una inexistente (404).
"""
