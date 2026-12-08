from pydantic import BaseModel

class InventoryUpdate(BaseModel):
    bank_id: str
    blood_group: str          # A+, A-, B+, B-, O+, O-, AB+, AB-
    component: str = "Whole Blood"  # Whole Blood, Platelets, Plasma
    units_available: int