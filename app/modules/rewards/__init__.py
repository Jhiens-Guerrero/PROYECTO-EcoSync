"""Motor de recompensas y Billetera Ecológica (RF-005, RF-016).

* ``models``     asiento ``PointsTransaction`` (libro mayor de puntos).
* ``repository`` consultas de multiplicadores, historial y saldo.
* ``service``    cálculo, acreditación y débito de puntos.
* ``router``     consulta de la billetera.

El débito (``RewardsService.debit``) lo consume el módulo de canje de
recompensas; ningún método confirma la transacción por su cuenta.
"""
