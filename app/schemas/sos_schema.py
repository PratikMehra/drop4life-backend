from pydantic import BaseModel
from typing import Optional

class SOSCreate(BaseModel):
    patient_id: Optional[str] = None
    raw_sos_text: Optional[str] = None
    required_blood_group: str
    component: str = "Whole Blood"
    units_needed: int = 1
    urgency: str = "CRITICAL"
    hospital_name: str
    lat: float
    lng: float
    is_ai_verified: bool = False
    ocr_confidence: int = 0
    swap_offered_blood_group: Optional[str] = None
    radius_km: float = 10.0

class DispatchResponse(BaseModel):
    action: str  # "Accepted", "Rejected", "Completed"
    live_lat: Optional[float] = None
    live_lng: Optional[float] = None

class LiveLocationUpdate(BaseModel):
    live_lat: float
    live_lng: float

class VolunteerStatusUpdate(BaseModel):
    is_active: bool
    current_lat: Optional[float] = None
    current_lng: Optional[float] = None