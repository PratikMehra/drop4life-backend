from datetime import datetime, timezone
from typing import Optional
from fastapi import APIRouter, HTTPException
from app.database import supabase
from app.schemas.bank_schema import InventoryUpdate

router = APIRouter(prefix="/api/bloodbanks", tags=["Blood Banks & Inventory"])

@router.get("")
def list_blood_banks(
    blood_group: Optional[str] = None,
    component: Optional[str] = None,
    search: Optional[str] = None,
):
    res = supabase.table("blood_banks").select("*, inventory(*)").execute()
    banks = res.data or []

    results = []
    for bank in banks:
        if search and search.lower() not in (bank["bank_name"] + " " + (bank.get("address") or "")).lower():
            continue

        stock = bank.get("inventory", [])
        if blood_group and blood_group != "All":
            stock = [item for item in stock if item["blood_group"] == blood_group]
        if component and component != "All":
            stock = [item for item in stock if item["component"] == component]

        if (blood_group and blood_group != "All") or (component and component != "All"):
            if not stock:
                continue

        bank["inventory"] = stock
        results.append(bank)

    return {"count": len(results), "blood_banks": results}

@router.patch("/inventory")
def update_inventory(payload: InventoryUpdate):
    if payload.units_available < 0:
        raise HTTPException(status_code=400, detail="Units 0 se kam nahi ho sakte.")

    data = {
        "bank_id": payload.bank_id,
        "blood_group": payload.blood_group,
        "component": payload.component,
        "units_available": payload.units_available,
        "last_updated": datetime.now(timezone.utc).isoformat(),
    }

    res = (
        supabase.table("inventory")
        .upsert(data, on_conflict="bank_id,blood_group,component")
        .execute()
    )
    return {"message": "Inventory updated", "item": res.data[0]}
from pydantic import BaseModel

class ReserveBagRequest(BaseModel):
    bank_id: str
    blood_group: str
    component: str = "PRBC"
    units: int = 1
    request_id: Optional[str] = None

@router.get("/units/{bank_id}")
def get_fefo_units(bank_id: str):
    """Returns serialized bag-level inventory sorted by FEFO (earliest expiry first)."""
    res = (
        supabase.table("blood_units")
        .select("*")
        .eq("bank_id", bank_id)
        .eq("tti_status", "NON_REACTIVE")
        .in_("unit_status", ["AVAILABLE", "SOFT_RESERVED"])
        .order("expires_at", desc=False)
        .execute()
    )
    return {"units": res.data or []}

@router.post("/reserve")
def reserve_bags_fefo(req: ReserveBagRequest):
    """Atomic 15-minute soft hold using PostgreSQL FOR UPDATE SKIP LOCKED."""
    res = supabase.rpc(
        "reserve_blood_units_fefo",
        {
            "p_bank_id": req.bank_id,
            "p_blood_group": req.blood_group,
            "p_component": req.component,
            "p_units": req.units,
            "p_request_id": req.request_id,
            "p_hold_minutes": 15,
        },
    ).execute()
    reserved = res.data or []
    if not reserved:
        raise HTTPException(status_code=409, detail="No eligible FEFO bags available right now.")
    return {
        "status": "reserved",
        "hold_minutes": 15,
        "reserved_bags": reserved,
    }