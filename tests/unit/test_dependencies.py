import pytest
from fastapi import HTTPException

from app.core.security import create_access_token
from app.modules.auth.dependencies import CurrentUser, get_current_user, require_roles
from app.modules.auth.models import UserRole


def test_get_current_user_valid_token():
    user = get_current_user(create_access_token(3, "OPERARIO"))
    assert user == CurrentUser(id=3, role=UserRole.OPERARIO)


@pytest.mark.parametrize("token", ["", "basura", create_access_token(1, "ROL_FALSO")])
def test_get_current_user_invalid(token):
    with pytest.raises(HTTPException) as exc:
        get_current_user(token)
    assert exc.value.status_code == 401
    assert exc.value.headers["WWW-Authenticate"] == "Bearer"


def test_require_roles_allows_and_denies():
    checker = require_roles(UserRole.ADMIN, UserRole.COORDINADOR)
    admin = CurrentUser(1, UserRole.ADMIN)
    assert checker(admin) is admin
    with pytest.raises(HTTPException) as exc:
        checker(CurrentUser(2, UserRole.CIUDADANO))
    assert exc.value.status_code == 403
