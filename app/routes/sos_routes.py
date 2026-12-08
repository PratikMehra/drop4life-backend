from datetime import datetime, date, timezone
from io import BytesIO
from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse
from app.database import supabase
from app.schemas.sos_schema import (
    SOSCreate,
    DispatchResponse,
    LiveLocationUpdate,
    VolunteerStatusUpdate,
)
from app.services.geo_matcher import match_nearby_volunteers
from app.services.compatibility import find_blood_swap_matches
from app.services.certificate import generate_donor_certificate_pdf
from app.utils.seed_data import seed_bhopal_demo_data

router = APIRouter(prefix="/api/sos", tags=["SOS, Geo-Matching & Volunteers"])

@router.post("/seed-demo")
def seed_demo():
    return seed_bhopal_demo_data()

@router.post("")
def create_sos_request(payload: SOSCreate):
    req_data = {
        "patient_id": payload.patient_id,
        "raw_sos_text": payload.raw_sos_text,
        "required_blood_group": payload.required_blood_group.upper(),
        "component": payload.component,
        "units_needed": payload.units_needed,
        "urgency": payload.urgency,
        "hospital_name": payload.hospital_name,
        "lat": payload.lat,
        "lng": payload.lng,
        "is_ai_verified": payload.is_ai_verified,
        "ocr_confidence": payload.ocr_confidence,
        "swap_offered_blood_group": payload.swap_offered_blood_group,
        "status": "Pending",
    }

    res = supabase.table("emergency_requests").insert(req_data).execute()
    created_req = res.data[0]

    # 1. Fetch all active volunteers & run Haversine + 90-day + Police Priority + Compatibility
    users_res = supabase.table("users").select("*").execute()
    match_result = match_nearby_volunteers(
        volunteers=users_res.data or [],
        target_lat=payload.lat,
        target_lng=payload.lng,
        required_bg=payload.required_blood_group,
        urgency=payload.urgency,
        radius_km=payload.radius_km,
    )

    # 2. Save dispatch logs for matched volunteers
    dispatches = []
    for v in match_result["matched_volunteers"]:
        log_res = supabase.table("dispatch_logs").insert({
            "request_id": created_req["id"],
            "volunteer_id": v["volunteer_id"],
            "priority_score": v["priority_score"],
            "distance_km": v["distance_km"],
            "response_status": "Notified",
            "live_lat": v["live_lat"],
            "live_lng": v["live_lng"],
        }).execute()
        log_row = log_res.data[0]
        dispatches.append({**v, "dispatch_id": log_row["id"], "response_status": "Notified"})

    # 3. Check Cross-Donation Blood Swap matches if offered
    swap_matches = []
    if payload.swap_offered_blood_group:
        open_reqs = (
            supabase.table("emergency_requests")
            .select("*")
            .in_("status", ["Pending", "Matched"])
            .execute()
            .data or []
        )
        swap_matches = find_blood_swap_matches(created_req, open_reqs)

    return {
        "message": "SOS broadcast & geo-matching complete",
        "request": created_req,
        "matched_volunteers": dispatches,
        "skipped_90_day_rule": match_result["skipped_90_day_rule"],
        "compatible_groups_searched": match_result["compatible_groups_searched"],
        "swap_matches": swap_matches,
    }

@router.get("/active")
def list_active_sos():
    res = (
        supabase.table("emergency_requests")
        .select("*")
        .in_("status", ["Pending", "Matched"])
        .order("created_at", desc=True)
        .limit(20)
        .execute()
    )
    return {"requests": res.data or []}

@router.get("/request/{request_id}")
def get_sos_details(request_id: str):
    req_res = supabase.table("emergency_requests").select("*").eq("id", request_id).execute()
    if not req_res.data:
        raise HTTPException(status_code=404, detail="SOS request nahi mili.")

    logs_res = (
        supabase.table("dispatch_logs")
        .select("*, users(id, full_name, phone, role, blood_group, college_or_station, points)")
        .eq("request_id", request_id)
        .order("priority_score", desc=True)
        .execute()
    )
    return {"request": req_res.data[0], "dispatches": logs_res.data or []}

@router.post("/dispatch/{dispatch_id}/respond")
def respond_to_dispatch(dispatch_id: str, payload: DispatchResponse):
    if payload.action not in ("Accepted", "Rejected", "Completed"):
        raise HTTPException(status_code=400, detail="Action Accepted, Rejected, ya Completed hona chahiye.")

    existing = supabase.table("dispatch_logs").select("*").eq("id", dispatch_id).execute()
    if not existing.data:
        raise HTTPException(status_code=404, detail="Dispatch record nahi mila.")
    dispatch = existing.data[0]

    update_fields = {
        "response_status": payload.action,
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }
    if payload.live_lat is not None and payload.live_lng is not None:
        update_fields["live_lat"] = payload.live_lat
        update_fields["live_lng"] = payload.live_lng

    updated = supabase.table("dispatch_logs").update(update_fields).eq("id", dispatch_id).execute().data[0]

    # Request status & Volunteer Gamification points update karein
    if payload.action == "Accepted":
        supabase.table("emergency_requests").update({"status": "Matched"}).eq("id", dispatch["request_id"]).execute()
    elif payload.action == "Completed":
        supabase.table("emergency_requests").update({"status": "Fulfilled"}).eq("id", dispatch["request_id"]).execute()
        u_res = supabase.table("users").select("points, total_donations").eq("id", dispatch["volunteer_id"]).execute()
        if u_res.data:
            u = u_res.data[0]
            supabase.table("users").update({
                "points": (u.get("points") or 0) + 100,
                "total_donations": (u.get("total_donations") or 0) + 1,
                "last_donated_date": date.today().isoformat(),
            }).eq("id", dispatch["volunteer_id"]).execute()

    return {"message": f"Dispatch marked as {payload.action}", "dispatch": updated}

@router.patch("/dispatch/{dispatch_id}/location")
def update_live_location(dispatch_id: str, payload: LiveLocationUpdate):
    res = (
        supabase.table("dispatch_logs")
        .update({
            "live_lat": payload.live_lat,
            "live_lng": payload.live_lng,
            "updated_at": datetime.now(timezone.utc).isoformat(),
        })
        .eq("id", dispatch_id)
        .execute()
    )
    if not res.data:
        raise HTTPException(status_code=404, detail="Dispatch nahi mila.")
    return {"status": "ok", "dispatch": res.data[0]}

@router.get("/volunteer/{volunteer_id}/alerts")
def get_volunteer_alerts(volunteer_id: str):
    res = (
        supabase.table("dispatch_logs")
        .select("*, emergency_requests(*)")
        .eq("volunteer_id", volunteer_id)
        .order("updated_at", desc=True)
        .limit(15)
        .execute()
    )
    return {"alerts": res.data or []}

@router.patch("/volunteer/{volunteer_id}/status")
def update_volunteer_status(volunteer_id: str, payload: VolunteerStatusUpdate):
    fields = {"is_active": payload.is_active}
    if payload.current_lat is not None and payload.current_lng is not None:
        fields["current_lat"] = payload.current_lat
        fields["current_lng"] = payload.current_lng
    res = supabase.table("users").update(fields).eq("id", volunteer_id).execute()
    if not res.data:
        raise HTTPException(status_code=404, detail="Volunteer nahi mila.")
    user = res.data[0]
    user.pop("password_hash", None)
    return {"user": user}

@router.get("/leaderboard")
def get_leaderboard():
    res = (
        supabase.table("users")
        .select("id, full_name, role, blood_group, college_or_station, points, total_donations")
        .in_("role", ["student_volunteer", "police"])
        .order("points", desc=True)
        .limit(10)
        .execute()
    )
    return {"leaderboard": res.data or []}

@router.get("/certificate/{user_id}")
def download_certificate(user_id: str):
    res = supabase.table("users").select("*").eq("id", user_id).execute()
    if not res.data:
        raise HTTPException(status_code=404, detail="User nahi mila.")
    pdf_bytes = generate_donor_certificate_pdf(res.data[0])
    filename = f"Drop4Life_Certificate_{res.data[0]['full_name'].replace(' ', '_')}.pdf"
    return StreamingResponse(
        BytesIO(pdf_bytes),
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )