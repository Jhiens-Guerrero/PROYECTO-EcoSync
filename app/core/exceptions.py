"""Excepciones de dominio: la capa de negocio no depende de HTTP/FastAPI."""


class DomainError(Exception):
    status_code = 400

    def __init__(self, detail: str):
        super().__init__(detail)
        self.detail = detail


class NotFoundError(DomainError):
    status_code = 404


class ConflictError(DomainError):
    status_code = 409


class ValidationDomainError(DomainError):
    status_code = 422


class ForbiddenError(DomainError):
    status_code = 403
