from app.core.security import create_access_token, hash_password, needs_rehash, verify_password
from app.modules.auth.google import GoogleIdentity
from app.modules.auth.models import User, UserRole
from app.modules.auth.repository import IUserRepository
from app.modules.auth.schemas import (
    CitizenRegisterInput,
    CitizenRegisterOutput,
    LoginInput,
    LoginOutput,
)
import secrets


class EmailAlreadyRegisteredError(Exception):
    pass


class InvalidCredentialsError(Exception):
    pass


class InvalidRoleError(Exception):
    def __init__(self, expected_role: UserRole):
        self.expected_role = expected_role

class StaffMustUseCredentialsError(Exception):
    pass

class AuthService:
    def __init__(self, users: IUserRepository):
        self._users = users

    def register_citizen(self, payload: CitizenRegisterInput) -> CitizenRegisterOutput:
        email = payload.email.lower()
        if self._users.find_by_email(email):
            raise EmailAlreadyRegisteredError

        user = self._users.save(
            User(
                full_name=payload.full_name,
                email=email,
                password_hash=hash_password(payload.password),
                role=UserRole.CIUDADANO.value,  # el rol nunca lo elige el cliente
                zone_sector=payload.zone_sector,
            )
        )
        return CitizenRegisterOutput(
            id=user.id,
            full_name=user.full_name,
            role=UserRole(user.role),
            sector=user.zone_sector,
        )

    def authenticate(self, email: str, password: str) -> User:
        user = self._users.find_by_email(email.lower())
        # Mismo error para "no existe", "clave mala" e "inactivo": no filtra qué falló.
        if not user or not user.is_active or not verify_password(password, user.password_hash):
            raise InvalidCredentialsError

        if needs_rehash(user.password_hash):  # migración transparente SHA-256 -> bcrypt
            user.password_hash = hash_password(password)
            self._users.save(user)
        return user

    def login(self, payload: LoginInput) -> LoginOutput:
        user = self.authenticate(payload.email, payload.password)
        role = UserRole(user.role)
        if payload.expected_role is not None and role != payload.expected_role:
            raise InvalidRoleError(payload.expected_role)

        return LoginOutput(
            access_token=create_access_token(user.id, role.value),
            user_id=user.id,
            full_name=user.full_name,
            role=role,
            eco_points=user.eco_points_balance,
        )

    def issue_token(self, email: str, password: str) -> str:
        user = self.authenticate(email, password)
        return create_access_token(user.id, user.role)

  # ----------------------------------------------- Google OAuth 2.0 (RF-001)
    def login_with_google(self, identity: GoogleIdentity) -> LoginOutput:
        """Inicia sesión con una identidad ya verificada por Google.

        Si la cuenta no existe se crea como CIUDADANO, igual que en el registro
        por formulario: el proveedor externo nunca decide el rol.

        El personal operativo queda **excluido** de esta vía a propósito. RF-008
        y RF-013 exigen que conductores y operarios entren "exclusivamente con
        credenciales provistas por el Supervisor", y permitir lo contrario
        abriría una escalada real: quien controlase el buzón de Google asociado
        a una cuenta de ADMIN entraría como ADMIN sin saber su contraseña.
        """
        user = self._users.find_by_email(identity.email)

        if user is None:
            # Hash aleatorio e irrecuperable: la cuenta solo entra por Google
            # hasta que su dueño establezca una contraseña.
            user = self._users.save(
                User(
                    full_name=identity.full_name,
                    email=identity.email,
                    password_hash=hash_password(secrets.token_urlsafe(48)),
                    role=UserRole.CIUDADANO.value,
                    eco_points_balance=0, 
                )
            )
        else:
            if not user.is_active:
                raise InvalidCredentialsError
            if UserRole(user.role) != UserRole.CIUDADANO:
                raise StaffMustUseCredentialsError

        return self._session_for(user)

    # ------------------------------------------------------------- internos
    def _session_for(self, user: User) -> LoginOutput:
        role = UserRole(user.role)
        return LoginOutput(
            access_token=create_access_token(user.id, role.value),
            user_id=user.id,
            full_name=user.full_name,
            role=role,
            eco_points=user.eco_points_balance,
        )