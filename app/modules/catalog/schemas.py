"""DTO del catálogo de recompensas y de los canjes (RF-020, RF-006)."""
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator


def _strip_text(value: object) -> object:
    return value.strip() if isinstance(value, str) else value


class RewardCreateInput(BaseModel):
    name: str = Field(..., min_length=2, max_length=120, examples=["Descuento 10 % en arbitrios"])
    description: str = Field("", max_length=300)
    category: str = Field(..., min_length=2, max_length=40, examples=["DESCUENTO_ARBITRIOS"])
    points_cost: int = Field(..., ge=1, le=100_000, examples=[100])
    stock: int | None = Field(None, ge=0, examples=[None])

    @field_validator("name", "description", "category", mode="before")
    @classmethod
    def _strip(cls, value: object) -> object:
        return _strip_text(value)


class RewardUpdateInput(BaseModel):
    """Edición completa (PUT). El nombre es inmutable para no confundir instantáneas."""

    description: str = Field("", max_length=300)
    category: str = Field(..., min_length=2, max_length=40)
    points_cost: int = Field(..., ge=1, le=100_000)
    stock: int | None = Field(None, ge=0)
    is_active: bool = True

    @field_validator("description", "category", mode="before")
    @classmethod
    def _strip(cls, value: object) -> object:
        return _strip_text(value)


class RewardResponse(BaseModel):
    id: int
    name: str
    description: str
    category: str
    points_cost: int
    stock: int | None
    is_active: bool
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class CitizenRewardItem(BaseModel):
    id: int
    name: str
    description: str
    category: str
    points_cost: int
    stock: int | None
    affordable: bool
    available: bool


class CitizenCatalogResponse(BaseModel):
    eco_points_balance: int
    rewards: list[CitizenRewardItem]


class RedemptionResponse(BaseModel):
    id: int
    citizen_id: int
    citizen_name: str | None = None
    reward_id: int
    reward_name: str
    points_spent: int
    status: str
    created_at: datetime
    delivered_at: datetime | None
    cancelled_at: datetime | None
    handled_by_id: int | None

    model_config = ConfigDict(from_attributes=True)


class RedeemResponse(BaseModel):
    redemption: RedemptionResponse
    new_balance: int
    message: str
