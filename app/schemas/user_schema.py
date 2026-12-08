from pydantic import BaseModel
from typing import Optional

class UserSignup(BaseModel):
    full_name: str
    email: str
    phone: str
    password: str
    role: str = "patient"  # patient, student_volunteer, police, blood_bank_admin
    blood_group: Optional[str] = "O+"
    college_or_station: Optional[str] = None
    abha_id: Optional[str] = None

class UserLogin(BaseModel):
    email: str
    password: str