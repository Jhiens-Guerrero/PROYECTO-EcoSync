"""Motor de recompensas: cálculo y acreditación de Puntos Ecológicos (RF-016, RF-005).

Sobre la palabra «asíncrono» del RF-016: la ERS la usa en el sentido de que la
acreditación queda **desacoplada del depósito del ciudadano** (§2.2: "para evitar
registros fraudulentos, la asignación de puntos se realizará de forma asíncrona"
tras el pesaje en planta), no en el sentido de un trabajo en segundo plano. Por
eso el cálculo se dispara al validar el paquete en planta y se confirma dentro
de la misma transacción que el cambio de estado: si una de las dos operaciones
falla, ninguna queda a medias y el ciudadano nunca ve puntos sin respaldo.
"""
from app.core.exceptions import ConflictError, ValidationDomainError
from app.modules.auth.models import User
from app.modules.rewards.models import CREDIT, REDEMPTION, PointsTransaction
from app.modules.rewards.repository import PointsRepository

MAX_PACKAGE_WEIGHT_KG = 500.0


class RewardsService:
    """Calcula y asienta los movimientos de puntos.

    Ninguno de sus métodos hace ``commit``: participan en la transacción del
    caso de uso que los invoca (validación en planta o canje de recompensa).
    """

    def __init__(self, repo: PointsRepository):
        self.repo = repo

    # ------------------------------------------------------------- cálculo
    def quote(self, material_type: str, weight_kg: float) -> tuple[int, float]:
        """Puntos y CO₂ evitado que corresponderían a ese material y peso.

        No persiste nada: sirve para previsualizar en la interfaz del operario
        antes de confirmar la validación.
        """
        if weight_kg <= 0:
            raise ValidationDomainError("El peso debe ser mayor que cero")
        if weight_kg > MAX_PACKAGE_WEIGHT_KG:
            raise ValidationDomainError(
                f"El peso no puede superar {MAX_PACKAGE_WEIGHT_KG:g} kg"
            )

        multiplier = self.repo.multiplier_for(material_type)
        if multiplier is None:
            disponibles = ", ".join(self.repo.active_materials()) or "ninguno configurado"
            raise ValidationDomainError(
                f"Material '{material_type}' no tiene multiplicador activo. "
                f"Materiales disponibles: {disponibles}"
            )

        points = int(round(weight_kg * multiplier.points_per_kg))
        co2 = round(weight_kg * multiplier.co2_saved_per_kg, 3)
        return points, co2

    # -------------------------------------------------------- acreditación
    def credit_package(
        self,
        citizen_id: int,
        package_code: str,
        material_type: str,
        weight_kg: float,
    ) -> dict:
        """Acredita los puntos de un paquete validado en planta.

        La doble acreditación se bloquea en dos niveles: una comprobación previa
        que devuelve un 409 legible, y la restricción ``unique`` sobre
        ``package_code``, que es la que realmente protege ante dos operarios
        validando el mismo paquete a la vez.
        """
        if self.repo.transaction_for_package(package_code) is not None:
            raise ConflictError(f"El paquete {package_code} ya fue acreditado")

        points, co2 = self.quote(material_type, weight_kg)

        self.repo.add(
            PointsTransaction(
                citizen_id=citizen_id,
                transaction_type=CREDIT,
                points=points,
                package_code=package_code,
                material_type=material_type.upper(),
                weight_kg=weight_kg,
                co2_saved_kg=co2,
                description=f"Validación en planta del paquete {package_code}",
            )
        )
        new_balance = self._apply_to_balance(citizen_id, points)
        return {"points_awarded": points, "co2_saved_kg": co2, "new_balance": new_balance}

    def record_rejection(self, citizen_id: int, package_code: str, reason: str) -> dict:
        """Deja constancia de un paquete rechazado: 0 puntos y sin penalización.

        RF-015 es explícito en que el rechazo no castiga al ciudadano, así que se
        asienta un movimiento de cero puntos solo para que el historial explique
        por qué ese paquete no sumó.
        """
        if self.repo.transaction_for_package(package_code) is not None:
            raise ConflictError(f"El paquete {package_code} ya fue procesado")

        self.repo.add(
            PointsTransaction(
                citizen_id=citizen_id,
                transaction_type=CREDIT,
                points=0,
                package_code=package_code,
                material_type=None,
                weight_kg=None,
                co2_saved_kg=0.0,
                description=f"Paquete {package_code} rechazado: {reason}",
            )
        )
        return {
            "points_awarded": 0,
            "co2_saved_kg": 0.0,
            "new_balance": self._balance_of(citizen_id),
        }

    # --------------------------------------------------------------- canje
    def debit(self, citizen_id: int, points: int, description: str) -> int:
        """Descuenta puntos del saldo; lo usa el canje de recompensas (RF-006).

        Bloquea la fila del ciudadano antes de comprobar el saldo, de modo que
        dos canjes simultáneos no puedan dejar el saldo en negativo.
        """
        if points <= 0:
            raise ValidationDomainError("El canje debe descontar al menos un punto")

        citizen = self.repo.locked_citizen(citizen_id)
        if citizen is None:
            raise ValidationDomainError("Ciudadano no encontrado")
        if citizen.eco_points_balance < points:
            raise ConflictError(
                f"Saldo insuficiente: tienes {citizen.eco_points_balance} puntos "
                f"y necesitas {points}"
            )

        self.repo.add(
            PointsTransaction(
                citizen_id=citizen_id,
                transaction_type=REDEMPTION,
                points=-points,
                package_code=None,
                description=description,
            )
        )
        citizen.eco_points_balance -= points
        return citizen.eco_points_balance

    def refund(self, citizen_id: int, points: int, description: str) -> int:
        """Devuelve puntos al ciudadano cuando se anula un canje.

        Bloquea y comprueba al ciudadano ANTES de añadir el asiento, para que
        no quede un movimiento pendiente en la sesión si el ciudadano no existe.
        """
        if points <= 0:
            raise ValidationDomainError("La devolución debe ser de al menos un punto")

        citizen = self.repo.locked_citizen(citizen_id)
        if citizen is None:
            raise ValidationDomainError("Ciudadano no encontrado")

        self.repo.add(
            PointsTransaction(
                citizen_id=citizen_id,
                transaction_type=REDEMPTION,
                points=points,
                package_code=None,
                description=description,
            )
        )
        citizen.eco_points_balance += points
        return citizen.eco_points_balance

    # ------------------------------------------------------------- RF-005
    def wallet(self, citizen_id: int) -> dict:
        citizen = self.repo.citizen(citizen_id)
        if citizen is None:
            raise ValidationDomainError("Ciudadano no encontrado")

        totals = self.repo.totals_of(citizen_id)
        return {
            "citizen_id": citizen.id,
            "full_name": citizen.full_name,
            "eco_points_balance": citizen.eco_points_balance,
            "transactions": self.repo.history_of(citizen_id),
            **totals,
        }

    # ------------------------------------------------------------ internos
    def _apply_to_balance(self, citizen_id: int, points: int) -> int:
        citizen = self.repo.locked_citizen(citizen_id)
        if citizen is None:
            raise ValidationDomainError("Ciudadano no encontrado")
        citizen.eco_points_balance += points
        return citizen.eco_points_balance

    def _balance_of(self, citizen_id: int) -> int:
        citizen: User | None = self.repo.citizen(citizen_id)
        return 0 if citizen is None else citizen.eco_points_balance
