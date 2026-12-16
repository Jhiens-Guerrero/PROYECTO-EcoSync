"""Pruebas de carga y estres para EcoSystem.

Uso:
    pip install locust
    locust -f locustfile.py --host http://localhost:8000

Opcional, para incluir rutas autenticadas sin chocar con el rate limiter:
    export ECO_TOKEN="<token de administrador>"
"""
import os
import random

from locust import HttpUser, between, task

# El token se obtiene UNA sola vez, fuera de la prueba. Si cada usuario
# simulado hiciera login, el rate limiter (5 intentos por minuto y por IP)
# devolveria 429 y la medicion no valdria nada.
TOKEN = os.environ.get("ECO_TOKEN", "")

# Coordenadas dentro del Rimac, para que las consultas espaciales devuelvan
# resultados reales en lugar de listas vacias.
PUNTOS_RIMAC = [
    (-12.0265, -77.0280),
    (-12.0330, -77.0290),
    (-12.0410, -77.0355),
    (-12.0290, -77.0215),
    (-12.0375, -77.0440),
]


class CiudadanoAnonimo(HttpUser):
    """Perfil mayoritario: consulta el mapa sin iniciar sesion."""

    weight = 8
    wait_time = between(1, 3)

    @task(5)
    def contenedores_cercanos(self):
        """Consulta PostGIS con ST_DWithin. Es la ruta mas cara del sistema."""
        lat, lon = random.choice(PUNTOS_RIMAC)
        radio = random.choice([500, 1000, 2500, 5000])
        self.client.get(
            f"/api/v1/containers/nearby?lat={lat}&lon={lon}&radius_m={radio}",
            name="/containers/nearby",
        )

    @task(3)
    def mapa_geojson(self):
        lat, lon = random.choice(PUNTOS_RIMAC)
        self.client.get(
            f"/api/v1/containers/nearby/geojson?lat={lat}&lon={lon}&radius_m=2500",
            name="/containers/nearby/geojson",
        )

    @task(2)
    def listado_completo(self):
        self.client.get("/api/v1/containers/", name="/containers/")

    @task(1)
    def salud(self):
        self.client.get("/health", name="/health")


class PersonalMunicipal(HttpUser):
    """Perfil minoritario: usuario autenticado consultando el panel."""

    weight = 2
    wait_time = between(2, 5)

    def on_start(self):
        if TOKEN:
            self.client.headers.update({"Authorization": f"Bearer {TOKEN}"})

    @task(3)
    def mi_perfil(self):
        self.client.get("/api/v1/auth/me", name="/auth/me")

    @task(2)
    def politicas(self):
        self.client.get("/api/v1/governance/policies", name="/governance/policies")
