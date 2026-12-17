"""Formato del código de paquete Drop & Go (RF-002)."""
import re
from datetime import datetime, timezone

from app.modules.drop_and_go.models import generate_unique_eco_code

PATTERN = re.compile(r"^ECO-\d{4}-[0-9A-F]{10}$")


def test_code_format_and_length():
    code = generate_unique_eco_code()
    assert PATTERN.match(code), code
    assert len(code) <= 25  # longitud de la columna package_code


def test_code_uses_current_year():
    year = datetime.now(timezone.utc).year
    assert generate_unique_eco_code().startswith(f"ECO-{year}-")


def test_codes_do_not_repeat_in_a_sample():
    codes = {generate_unique_eco_code() for _ in range(10_000)}
    assert len(codes) == 10_000