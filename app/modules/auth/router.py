from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.rate_limit import limit_auth_attempts
from app.modules.auth.dependencies import CurrentUser, get_current_user
from app.modules.auth.models import UserRole
from app.modules.auth.repository import UserRepository
from app.modules.auth.schemas import (
    CitizenRegisterInput,
    CitizenRegisterOutput,
    LoginInput,
    LoginOutput,
    MeOutput,
    TokenOutput,
)
from app.modules.auth.service import (
    AuthService,
    EmailAlreadyRegisteredError,
    InvalidCredentialsError,
    InvalidRoleError,
)

router = APIRouter(prefix="/auth", tags=["Autenticacion y Roles"])


def get_auth_service(db: Session = Depends(get_db)) -> AuthService:
    return AuthService(UserRepository(db))


@router.post(
    "/register",
    response_model=CitizenRegisterOutput,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(limit_auth_attempts)],
)
def register_citizen(
    payload: CitizenRegisterInput,
    service: AuthService = Depends(get_auth_service),
) -> CitizenRegisterOutput:
    try:
        return service.register_citizen(payload)
    except EmailAlreadyRegisteredError:
        raise HTTPException(status.HTTP_409_CONFLICT, "Correo electrónico ya registrado")


@router.post("/login", response_model=LoginOutput, dependencies=[Depends(limit_auth_attempts)])
def login(payload: LoginInput, service: AuthService = Depends(get_auth_service)) -> LoginOutput:
    try:
        return service.login(payload)
    except InvalidCredentialsError:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Credenciales inválidas o usuario inactivo")
    except InvalidRoleError as error:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            f"Acceso denegado: la cuenta no cuenta con el rol {error.expected_role.value}",
        )


@router.post("/token", response_model=TokenOutput, dependencies=[Depends(limit_auth_attempts)])
def oauth2_token(
    form: OAuth2PasswordRequestForm = Depends(),
    service: AuthService = Depends(get_auth_service),
) -> TokenOutput:
    """Flujo OAuth2 *Resource Owner Password Credentials* (``username`` = correo).

    Es el endpoint que usa el botón «Authorize» de Swagger (``/docs``).
    """
    try:
        return TokenOutput(access_token=service.issue_token(form.username, form.password))
    except InvalidCredentialsError:
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            "Credenciales inválidas o usuario inactivo",
            headers={"WWW-Authenticate": "Bearer"},
        )


@router.get("/me", response_model=MeOutput)
def me(
    current: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MeOutput:
    user = UserRepository(db).find_by_id(current.id)
    if user is None or not user.is_active:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Usuario no disponible")
    return MeOutput(
        id=user.id,
        full_name=user.full_name,
        email=user.email,
        role=UserRole(user.role),
        zone_sector=user.zone_sector,
        eco_points=user.eco_points_balance,
    )
