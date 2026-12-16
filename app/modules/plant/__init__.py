"""Módulo de procesamiento en planta (RF-013, RF-014, RF-015, RF-016).

Es el punto donde la solicitud Drop & Go se cierra: el operario identifica el
paquete por su código, registra el peso real de la balanza y clasifica el
material. A partir de ese dato el motor de recompensas (``app.modules.rewards``)
calcula y acredita los Puntos Ecológicos del ciudadano.

El módulo no define entidades propias: opera sobre ``DropAndGoRequest`` y sobre
el libro de puntos, de modo que no duplica el modelo de datos existente.
"""
