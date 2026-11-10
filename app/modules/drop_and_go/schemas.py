from datetime import datetime

from pydantic import BaseModel, Field


class DropAndGoCreateInput(BaseModel):
    # El ciudadano NO viaja en el cuerpo: se toma del token JWT.
    container_code: str = Field(..., min_length=3, max_length=30, examples=["CONT-RIMAC-01"])
    material_type: str = Field(..., min_length=2, max_length=40, examples=["PLASTICO"])
    weight_range_declared: str = Field(..., min_length=3, max_length=30, examples=["5-10kg"])
    zone_sector: str = Field("Rímac Centro", max_length=80, examples=["Rímac Centro"])


class DropAndGoResponse(BaseModel):
    id: int
    package_code: str
    citizen_id: int
    container_code: str
    material_type: str
    weight_range_declared: str
    zone_sector: str
    status: str
    created_at: datetime

    model_config = {"from_attributes": True}


class MessageResponse(BaseModel):
    status: str
    message: str
