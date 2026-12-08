from fastapi import APIRouter
from app.database import supabase
from app.services.ml_predictor import predict_shortage_forecast

router = APIRouter(prefix="/api/ml", tags=["ML Predictive Analytics"])

@router.get("/predict-shortage")
def get_shortage_prediction(
    blood_group: str = "O+",
    component: str = "Whole Blood",
    days: int = 14,
):
    days = max(7, min(30, days))
    inv_res = supabase.table("inventory").select("blood_group, component, units_available").execute()

    stock_map = {}
    for row in (inv_res.data or []):
        key = (row["blood_group"], row["component"])
        stock_map[key] = stock_map.get(key, 0) + (row["units_available"] or 0)

    forecast = predict_shortage_forecast(
        blood_group=blood_group,
        component=component,
        current_stock_map=stock_map,
        days=days,
    )
    return {"status": "ok", "forecast": forecast}