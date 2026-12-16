from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel
from typing import Literal, Optional
from datetime import datetime, timezone
from app.database import supabase

# Agar aapne require_roles kisi aur file (e.g. app.dependencies) mein rakha hai toh path update kar lein
from app.routes.auth_routes import require_roles

router = APIRouter(prefix="/api/roles", tags=["Role Verification & Onboarding"])


class RoleApplyRequest(BaseModel):
    requested_role: Literal["student_volunteer", "police"]
    organization: str
    id_reference: Optional[str] = ""


class RoleReviewRequest(BaseModel):
    action: Literal["APPROVE", "REJECT"]


# 1. Patient -> Apply for Volunteer / Police Role
@router.post("/apply")
def apply_for_role(
    req: RoleApplyRequest,
    current_user: dict = Depends(require_roles("patient", "student_volunteer", "police", "blood_bank_admin")),
):
    if current_user.get("role") != "patient":
        raise HTTPException(status_code=400, detail="Aapke paas pehle se verified responder/admin role hai.")

    org = req.organization.strip()
    if len(org) < 2:
        raise HTTPException(status_code=400, detail="College ya Police Station ka naam darj karein.")

    # Duplicate pending application block karein
    existing = (
        supabase.table("role_requests")
        .select("id, status")
        .eq("user_id", current_user["id"])
        .eq("status", "PENDING")
        .execute()
    )
    if existing.data:
        raise HTTPException(status_code=400, detail="Aapki application pehle se Admin review mein pending hai.")

    res = (
        supabase.table("role_requests")
        .insert({
            "user_id": current_user["id"],
            "requested_role": req.requested_role,
            "organization": org,
            "id_reference": (req.id_reference or "").strip(),
            "status": "PENDING",
        })
        .execute()
    )
    return {"message": "Application submit ho gayi! Admin approval ke baad role active hoga.", "request": res.data[0]}


# 2. Logged-in User -> Apni Latest Application ka Status Dekhein
@router.get("/my-request")
def get_my_role_request(
    current_user: dict = Depends(require_roles("patient", "student_volunteer", "police", "blood_bank_admin")),
):
    res = (
        supabase.table("role_requests")
        .select("*")
        .eq("user_id", current_user["id"])
        .order("created_at", desc=True)
        .limit(1)
        .execute()
    )
    return {"request": res.data[0] if res.data else None}


# 3. Admin Only -> Saari Pending Applications Dekhein
@router.get("/pending")
def list_pending_role_requests(
    current_user: dict = Depends(require_roles("blood_bank_admin")),
):
    reqs = (
        supabase.table("role_requests")
        .select("*")
        .eq("status", "PENDING")
        .order("created_at", desc=True)
        .execute()
    ).data or []

    if not reqs:
        return {"requests": []}

    user_ids = list({r["user_id"] for r in reqs})
    users_data = (
        supabase.table("users")
        .select("id, full_name, email, phone, blood_group")
        .in_("id", user_ids)
        .execute()
    ).data or []
    user_map = {u["id"]: u for u in users_data}

    enriched = [{**r, "applicant": user_map.get(r["user_id"], {})} for r in reqs]
    return {"requests": enriched}


# 4. Admin Only -> 1-Click Approve ya Reject
@router.post("/{request_id}/review")
def review_role_request(
    request_id: str,
    body: RoleReviewRequest,
    current_user: dict = Depends(require_roles("blood_bank_admin")),
):
    found = supabase.table("role_requests").select("*").eq("id", request_id).execute()
    if not found.data:
        raise HTTPException(status_code=404, detail="Role request nahi mili.")

    role_req = found.data[0]
    if role_req["status"] != "PENDING":
        raise HTTPException(status_code=400, detail=f"Yeh request pehle hi {role_req['status']} ho chuki hai.")

    new_status = "APPROVED" if body.action == "APPROVE" else "REJECTED"
    now_iso = datetime.now(timezone.utc).isoformat()

    supabase.table("role_requests").update({
        "status": new_status,
        "reviewed_by": current_user["id"],
        "reviewed_at": now_iso,
    }).eq("id", request_id).execute()

    if new_status == "APPROVED":
        supabase.table("users").update({
            "role": role_req["requested_role"],
            "college_or_station": role_req["organization"],
        }).eq("id", role_req["user_id"]).execute()

        try:
            supabase.table("user_roles").upsert({
                "user_id": role_req["user_id"],
                "role": role_req["requested_role"],
                "verified_by": current_user["id"],
            }).execute()
        except Exception:
            pass

    return {"status": new_status, "message": f"Request {new_status.lower()} successfully."}