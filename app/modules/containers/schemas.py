from pydantic import BaseModel, Field , ConfigDict


class ContainerCreate(BaseModel):
    # Mismas longitudes que las columnas (String(30), String(120), String(200)):
    # un valor más largo debe responder 422, no fallar en la base de datos con 500.
    code: str = Field(
        ..., min_length=1, max_length=30, examples=["CONT-RIMAC-01"]
    )

    name: str = Field(
        ..., min_length=1, max_length=120, examples=["Acopio Alameda de los Descalzos"]
    )

    address: str = Field(
        ..., min_length=1, max_length=200, examples=["Jr. Atahualpa cdra. 2, Rímac"]
    )

    latitude: float = Field(
        ..., ge=-90.0, le=90.0, examples=[-12.0365]
    )

    longitude: float = Field(
        ..., ge=-180.0, le=180.0, examples=[-77.0241]
    )

    capacity_kg: float = 150.0


class ContainerResponse(BaseModel):
    id: int
    code: str
    name: str
    address: str
    latitude: float
    longitude: float
    status: str
    current_reports_count: int
    capacity_kg: float

    model_config = ConfigDict(from_attributes=True)


class ContainerUpdate(BaseModel):
    name: str = Field(
        ..., min_length=1, max_length=120
    )

    address: str = Field(
        ..., min_length=1, max_length=200
    )

    latitude: float = Field(
        ..., ge=-90.0, le=90.0
    )

    longitude: float = Field(
        ..., ge=-180.0, le=180.0
    )

    capacity_kg: float = Field(
        ..., gt=0
    )

