"""Catálogo de recompensas y canje de Puntos Ecológicos (Integrante 3 — RF-020, RF-006).

* ``models``     ``Reward`` (catálogo) y ``Redemption`` (canje con instantánea de nombre y precio).
* ``repository`` consultas y bloqueos ``SELECT … FOR UPDATE`` (``lock_reward``, ``lock_redemption``).
* ``service``    CRUD del catálogo, catálogo del ciudadano, canje, entrega y anulación.
* ``router``     10 endpoints bajo ``/catalog``.

La aritmética de puntos NO se reimplementa: el canje consume
``RewardsService.debit`` y la anulación ``RewardsService.refund`` (Integrante 2),
que asientan movimientos ``CANJE`` en el libro mayor sin hacer ``commit``. Este
módulo hace el único ``commit`` de cada caso de uso.

Orden fijo de bloqueos en toda escritura: canje → recompensa → ciudadano.
"""
