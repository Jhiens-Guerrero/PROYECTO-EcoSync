from datetime import datetime

from pydantic import BaseModel, Field


class WasteReportCreate(BaseModel):
    # citizen_id sale del token JWT, no del cuerpo.
    description: str = Field(..., min_length=5, max_length=250, examples=["Acumulación de desmonte y bolsas rotas"])
    photo_evidence_url: str = Field(..., min_length=1, max_length=300, examples=["/static/uploads/denuncia_rimac_01.jpg"])
    address_reference: str = Field(..., min_length=3, max_length=200, examples=["Cruce Av. Alcázar con Jr. Tarapacá"])
    latitude: float = Field(..., ge=-90.0, le=90.0, examples=[-12.0251])
    longitude: float = Field(..., ge=-180.0, le=180.0, examples=[-77.0312])


class WasteReportResponse(BaseModel):
    id: int
    citizen_id: int
    description: str
    photo_evidence_url: str
    address_reference: str
    latitude: float
    longitude: float
    status: str
    created_at: datetime

    model_config = {"from_attributes": True}
