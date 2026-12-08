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