from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from typing import Optional
from datetime import datetime, timezone
import random
from app.database import supabase
from app.routes.auth_routes import require_roles

router = APIRouter(prefix="/api/clinical", tags=["Clinical, PIN & DPDP"])


class PinVerifyRequest(BaseModel):
    request_id: str
    pin: str
    donor_id: Optional[str] = None
    bank_id: Optional[str] = None
    hb_level: Optional[float] = None
    bp_reading: Optional[str] = None
    donation_type: str = "WHOLE_BLOOD"


class DeskVerifyRequest(BaseModel):
    verification_tier: str = "HOSPITAL_VERIFIED"  # HOSPITAL_VERIFIED | UNVERIFIED


class DonationStageRequest(BaseModel):
    journey_stage: str  # COLLECTED | SCREENED | SEPARATED | ISSUED_TO_HOSPITAL


class ConsentLogRequest(BaseModel):
    purpose_code: str  # SOS_DISPATCH | LOCATION_TRACKING | WHATSAPP_ALERTS
    action: str = "GRANTED"  # GRANTED | WITHDRAWN
    notice_version: str = "v1.0-dpdp-2025"


# --- 1. Generate or Fetch 4-Digit Arrival Handshake PIN ---
@router.post("/arrival-pin/{request_id}")
def generate_arrival_pin(
    request_id: str,
    user: dict = Depends(require_roles("patient", "police", "blood_bank_admin")),
):
    res = (
        supabase.table("emergency_requests")
        .select("id, patient_id, arrival_pin")
        .eq("id", request_id)
        .execute()
    )
    if not res.data:
        raise HTTPException(status_code=404, detail="SOS request not found")
    if user["role"] == "patient" and res.data[0].get("patient_id") != user["id"]:
        raise HTTPException(status_code=403, detail="You cannot access this SOS request")

    existing_pin = res.data[0].get("arrival_pin")
    if existing_pin:
        return {"request_id": request_id, "arrival_pin": existing_pin}

    pin = f"{random.randint(1000, 9999)}"
    supabase.table("emergency_requests").update({"arrival_pin": pin}).eq("id", request_id).execute()
    return {"request_id": request_id, "arrival_pin": pin}


# --- 2. Verify Arrival PIN at Blood Bank Desk & Log Blood Journey ---
@router.post("/verify-arrival-pin")
def verify_arrival_pin(
    req: PinVerifyRequest,
    _: dict = Depends(require_roles("blood_bank_admin")),
):
    res = supabase.table("emergency_requests").select("id, arrival_pin").eq("id", req.request_id).execute()
    if not res.data:
        raise HTTPException(status_code=404, detail="SOS request not found")

    stored_pin = res.data[0].get("arrival_pin")
    if not stored_pin or str(stored_pin).strip() != str(req.pin).strip():
        raise HTTPException(status_code=400, detail="Invalid 4-digit Arrival PIN")

    now_iso = datetime.now(timezone.utc).isoformat()
    supabase.table("emergency_requests").update({"status": "Fulfilled"}).eq("id", req.request_id).execute()

    donation_record = None
    if req.donor_id:
        don_res = supabase.table("donations").insert({
            "donor_id": req.donor_id,
            "bank_id": req.bank_id,
            "request_id": req.request_id,
            "donation_type": req.donation_type,
            "hb_level": req.hb_level,
            "bp_reading": req.bp_reading,
            "journey_stage": "COLLECTED",
            "donated_at": now_iso,
        }).execute()
        donation_record = don_res.data[0] if don_res.data else None

        # Update NBTC last donation date automatically
        date_field = "last_apheresis_date" if "SDP" in req.donation_type else "last_donated_date"
        supabase.table("users").update({date_field: now_iso[:10]}).eq("id", req.donor_id).execute()

    return {
        "verified": True,
        "message": "Arrival PIN verified! Donation logged & Blood Journey started.",
        "donation": donation_record,
    }


# --- 3. Non-Blocking Hospital Desk Verification (Admin 1-Click Approval) ---
@router.patch("/desk-verify/{request_id}")
def hospital_desk_verify(
    request_id: str,
    req: DeskVerifyRequest,
    _: dict = Depends(require_roles("blood_bank_admin")),
):
    is_verified = req.verification_tier == "HOSPITAL_VERIFIED"
    res = (
        supabase.table("emergency_requests")
        .update({
            "verification_tier": req.verification_tier,
            "is_ai_verified": is_verified,
        })
        .eq("id", request_id)
        .execute()
    )
    if not res.data:
        raise HTTPException(status_code=404, detail="SOS request not found")
    return {"request": res.data[0]}


# --- 4. Blood Journey Timeline & Mini-Vitals (Donor Retention) ---
@router.get("/blood-journey/{donor_id}")
def get_blood_journey(
    donor_id: str,
    user: dict = Depends(require_roles("patient", "student_volunteer", "police", "blood_bank_admin")),
):
    if user["role"] != "blood_bank_admin" and donor_id != user["id"]:
        raise HTTPException(status_code=403, detail="You cannot access this donation history")
    res = (
        supabase.table("donations")
        .select("*, blood_banks(bank_name)")
        .eq("donor_id", donor_id)
        .order("donated_at", desc=True)
        .execute()
    )
    return {"donations": res.data or []}


@router.patch("/donations/{donation_id}/stage")
def update_donation_stage(
    donation_id: str,
    req: DonationStageRequest,
    _: dict = Depends(require_roles("blood_bank_admin")),
):
    allowed = {"COLLECTED", "SCREENED", "SEPARATED", "ISSUED_TO_HOSPITAL"}
    if req.journey_stage not in allowed:
        raise HTTPException(status_code=400, detail=f"Stage must be one of {sorted(allowed)}")
    res = (
        supabase.table("donations")
        .update({"journey_stage": req.journey_stage})
        .eq("id", donation_id)
        .execute()
    )
    if not res.data:
        raise HTTPException(status_code=404, detail="Donation record not found")
    return {"donation": res.data[0]}


# --- 5. DPDP Rules 2025 Bilingual Consent Audit Ledger ---
@router.post("/consent")
def log_consent(
    req: ConsentLogRequest,
    user: dict = Depends(require_roles("patient", "student_volunteer", "police", "blood_bank_admin")),
):
    res = supabase.table("consent_audit_logs").insert({
        "user_id": user["id"],
        "notice_version": req.notice_version,
        "purpose_code": req.purpose_code,
        "action": req.action,
    }).execute()
    return {"logged": True, "record": res.data[0] if res.data else None}