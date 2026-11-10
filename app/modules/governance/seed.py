"""Datos iniciales idempotentes (políticas) y creación del primer ADMIN.

Uso:  python -m app.modules.governance.seed
El ADMIN se crea solo si ADMIN_EMAIL y ADMIN_PASSWORD están definidos (entorno o .env).
"""
from app.core.config import Settings
from app.core.database import SessionLocal
from app.core.security import hash_password, validate_password_strength
from app.modules.auth.models import User, UserRole
from app.modules.governance.models import MaterialPointMultiplier, SystemParameterPolicy

INITIAL_MULTIPLIERS = [
    {"material_type": "PLASTICO", "points_per_kg": 5, "co2": 1.45},
    {"material_type": "PAPEL", "points_per_kg": 3, "co2": 0.95},
    {"material_type": "VIDRIO", "points_per_kg": 2, "co2": 0.30},
    {"material_type": "METAL", "points_per_kg": 8, "co2": 2.10},
]


def seed_policies(db) -> None:
    for m in INITIAL_MULTIPLIERS:
        exists = db.query(MaterialPointMultiplier).filter(
            MaterialPointMultiplier.material_type == m["material_type"]
        ).first()
        if not exists:
            db.add(
                MaterialPointMultiplier(
                    material_type=m["material_type"],
                    points_per_kg=m["points_per_kg"],
                    co2_saved_per_kg=m["co2"],
                )
            )
    thresh = db.query(SystemParameterPolicy).filter(
        SystemParameterPolicy.param_key == "DEFAULT_CONTAINER_REPORT_THRESHOLD"
    ).first()
    if not thresh:
        db.add(
            SystemParameterPolicy(
                param_key="DEFAULT_CONTAINER_REPORT_THRESHOLD",
                param_value=3.0,
                unit="reportes",
                description="Número mínimo de reportes ciudadanos distintos para activar estado LLENO",
            )
        )
    db.commit()


def seed_admin(db) -> bool:
    cfg = Settings()  # lee variables de entorno y .env (sin caché)
    email, password = cfg.ADMIN_EMAIL, cfg.ADMIN_PASSWORD
    if not email or not password:
        return False
    email = email.lower()
    if db.query(User).filter(User.email == email).first():
        return False
    db.add(
        User(
            full_name=cfg.ADMIN_NAME,
            email=email,
            password_hash=hash_password(validate_password_strength(password)),
            role=UserRole.ADMIN.value,
        )
    )
    db.commit()
    return True


def run_seed() -> None:
    db = SessionLocal()
    try:
        seed_policies(db)
        seed_admin(db)
    finally:
        db.close()


if __name__ == "__main__":
    run_seed()
