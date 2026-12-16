from functools import lru_cache

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_INSECURE_DEFAULT_KEY = "dev-only-insecure-key-change-me-0123456789"


class Settings(BaseSettings):
    """Configuración de la aplicación (Singleton vía ``get_settings``).

    Todos los secretos se leen de variables de entorno / ``.env``; nada sensible
    debe quedar escrito en el código versionado.
    """

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    PROJECT_NAME: str = "EcoSystem API"
    API_V1_STR: str = "/api/v1"
    ENVIRONMENT: str = "development"
    # Zona horaria de negocio: la ruta "de hoy" se calcula en hora local (RF-009, P-11).
    TIMEZONE: str = "America/Lima"

    DATABASE_URL: str = (
        "postgresql+psycopg2://ecosystem_user:change_me@localhost:5432/ecosystem_rimac_db"
    )

    DEFAULT_CONTAINER_REPORT_THRESHOLD: int = 3
    MUNICIPAL_DEPOT_LAT: float = -12.0298
    MUNICIPAL_DEPOT_LON: float = -77.0285
    OPENROUTESERVICE_API_KEY: str = ""

    # Primer administrador (opcional; se crea al arrancar si no existe)
    ADMIN_EMAIL: str = ""
    ADMIN_PASSWORD: str = ""
    ADMIN_NAME: str = "Administrador EcoSystem"

    # Seguridad
    SECRET_KEY: str = _INSECURE_DEFAULT_KEY
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173,http://localhost:8080"
    RATE_LIMIT_ENABLED: bool = True
    LOGIN_RATE_LIMIT_CALLS: int = 5
    LOGIN_RATE_LIMIT_WINDOW_SECONDS: int = 60

    # Inicio de sesión con Google (RF-001). Vacías = el botón de Google queda oculto (503).
    GOOGLE_CLIENT_ID: str = ""
    GOOGLE_CLIENT_SECRET: str = ""
    # Debe ser la PÁGINA de login del frontend (Google redirige allí con GET) y coincidir
    # carácter por carácter con la URI registrada en Google Cloud Console.
    GOOGLE_REDIRECT_URI: str = "http://localhost:8080/index.html"

    @field_validator("SECRET_KEY")
    @classmethod
    def _min_length(cls, value: str) -> str:
        if len(value) < 32:
            raise ValueError("SECRET_KEY debe tener al menos 32 caracteres")
        return value

    @property
    def cors_origins_list(self) -> list[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]

    def assert_production_ready(self) -> None:
        """Falla al arrancar en producción si se usa la clave por defecto."""
        if self.ENVIRONMENT.lower() == "production" and self.SECRET_KEY == _INSECURE_DEFAULT_KEY:
            raise RuntimeError("SECRET_KEY por defecto no permitida en producción")


@lru_cache()
def get_settings() -> Settings:
    return Settings()
