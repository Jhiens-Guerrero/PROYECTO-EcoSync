from abc import ABC, abstractmethod

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.auth.models import User


class IUserRepository(ABC):
    """Abstracción de la que depende ``AuthService`` (Inversión de Dependencias)."""

    @abstractmethod
    def find_by_email(self, email: str) -> User | None: ...

    @abstractmethod
    def find_by_id(self, user_id: int) -> User | None: ...

    @abstractmethod
    def save(self, user: User) -> User: ...


class UserRepository(IUserRepository):
    def __init__(self, db: Session):
        self._db = db

    def find_by_email(self, email: str) -> User | None:
        return self._db.scalar(select(User).where(User.email == email.lower()))

    def find_by_id(self, user_id: int) -> User | None:
        return self._db.get(User, user_id)

    def save(self, user: User) -> User:
        self._db.add(user)
        self._db.commit()
        self._db.refresh(user)
        return user
