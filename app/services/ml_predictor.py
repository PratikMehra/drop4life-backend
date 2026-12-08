import os
from datetime import date, timedelta
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestRegressor

BLOOD_GROUPS = ["A+", "A-", "B+", "B-", "O+", "O-", "AB+", "AB-"]
COMPONENTS = ["Whole Blood", "Platelets", "Plasma"]

BG_INDEX = {bg: idx for idx, bg in enumerate(BLOOD_GROUPS)}
COMP_INDEX = {comp: idx for idx, comp in enumerate(COMPONENTS)}

DATA_PATH = os.path.join(os.path.dirname(__file__), "..", "..", "ml_models", "bhopal_demand_data.csv")

_MODEL = None

def _dengue_seasonal_index(month: int) -> float:
    # Bhopal mein August-November monsoon/post-monsoon Dengue peak rehta hai
    weights = {
        1: 0.2, 2: 0.2, 3: 0.3, 4: 0.35, 5: 0.4, 6: 0.5,
        7: 0.7, 8: 0.9, 9: 1.0, 10: 0.95, 11: 0.75, 12: 0.45,
    }
    return weights.get(month, 0.4)

def _generate_bhopal_dataset() -> pd.DataFrame:
    rng = np.random.default_rng(42)
    rows = []
    start = date(2025, 1, 1)

    bg_demand_factor = {
        "O+": 1.35, "B+": 1.3, "A+": 1.15, "AB+": 0.85,
        "O-": 0.95, "B-": 0.75, "A-": 0.7, "AB-": 0.55,
    }
    comp_base = {"Whole Blood": 9.0, "Platelets": 6.5, "Plasma": 5.0}

    for day_offset in range(365):
        d = start + timedelta(days=day_offset)
        month = d.month
        dow = d.weekday()
        dengue_idx = _dengue_seasonal_index(month)
        weekend = 1 if dow >= 5 else 0

        for bg in BLOOD_GROUPS:
            for comp in COMPONENTS:
                base = comp_base[comp] * bg_demand_factor[bg]
                seasonal_boost = (dengue_idx * 9.5) if comp == "Platelets" else (dengue_idx * 3.0)
                weekend_boost = 2.0 if weekend else 0.0
                noise = float(rng.normal(0, 1.1))
                demand = max(1, int(round(base + seasonal_boost + weekend_boost + noise)))

                rows.append({
                    "date": d.isoformat(),
                    "month": month,
                    "day_of_week": dow,
                    "dengue_index": dengue_idx,
                    "is_weekend": weekend,
                    "blood_group": bg,
                    "component": comp,
                    "demand_units": demand,
                })

    df = pd.DataFrame(rows)
    os.makedirs(os.path.dirname(DATA_PATH), exist_ok=True)
    df.to_csv(DATA_PATH, index=False)
    return df

def _get_trained_model() -> RandomForestRegressor:
    global _MODEL
    if _MODEL is not None:
        return _MODEL

    if os.path.exists(DATA_PATH):
        df = pd.read_csv(DATA_PATH)
    else:
        df = _generate_bhopal_dataset()

    df["bg_code"] = df["blood_group"].map(BG_INDEX)
    df["comp_code"] = df["component"].map(COMP_INDEX)

    features = df[["month", "day_of_week", "dengue_index", "is_weekend", "bg_code", "comp_code"]]
    target = df["demand_units"]

    model = RandomForestRegressor(n_estimators=60, max_depth=10, random_state=42)
    model.fit(features, target)
    _MODEL = model
    return _MODEL

def predict_shortage_forecast(
    blood_group: str,
    component: str,
    current_stock_map: dict,
    days: int = 14,
) -> dict:
    model = _get_trained_model()
    bg = blood_group.upper() if blood_group.upper() in BG_INDEX else "O+"
    comp = component if component in COMP_INDEX else "Whole Blood"
    today = date.today()

    daily_forecast = []
    total_predicted = 0

    for i in range(1, days + 1):
        d = today + timedelta(days=i)
        dengue_idx = _dengue_seasonal_index(d.month)
        weekend = 1 if d.weekday() >= 5 else 0

        X = pd.DataFrame([{
            "month": d.month,
            "day_of_week": d.weekday(),
            "dengue_index": dengue_idx,
            "is_weekend": weekend,
            "bg_code": BG_INDEX[bg],
            "comp_code": COMP_INDEX[comp],
        }])
        pred = max(1, int(round(float(model.predict(X)[0]))))
        total_predicted += pred

        daily_forecast.append({
            "date": d.strftime("%d %b"),
            "iso_date": d.isoformat(),
            "predicted_units": pred,
            "is_weekend": bool(weekend),
        })

    # City-wide 8 blood groups risk heatmap (agle 7 din vs current stock)
    heatmap = []
    for g in BLOOD_GROUPS:
        week_demand = 0
        for i in range(1, 8):
            d = today + timedelta(days=i)
            X = pd.DataFrame([{
                "month": d.month,
                "day_of_week": d.weekday(),
                "dengue_index": _dengue_seasonal_index(d.month),
                "is_weekend": 1 if d.weekday() >= 5 else 0,
                "bg_code": BG_INDEX[g],
                "comp_code": COMP_INDEX[comp],
            }])
            week_demand += max(1, int(round(float(model.predict(X)[0]))))

        available = int(current_stock_map.get((g, comp), 0))
        gap = max(0, week_demand - available)

        if available == 0 or available < week_demand * 0.4:
            risk = "CRITICAL"
        elif available < week_demand * 0.85:
            risk = "WARNING"
        else:
            risk = "SAFE"

        heatmap.append({
            "blood_group": g,
            "current_stock": available,
            "predicted_7d_demand": week_demand,
            "shortage_gap": gap,
            "risk_level": risk,
        })

    selected_stock = int(current_stock_map.get((bg, comp), 0))
    dengue_now = _dengue_seasonal_index(today.month)
    if comp == "Platelets" and dengue_now >= 0.7:
        advisory = f"High Dengue Alert: Agle {days} din mein {bg} Platelets ki demand spike hogi. Advance camp plan karein."
    elif selected_stock < total_predicted * 0.5:
        advisory = f"Shortage Alert: Current {bg} ({comp}) stock ({selected_stock}u) agle {days} din ki predicted demand ({total_predicted}u) se kaafi kam hai."
    else:
        advisory = f"Stock Stable: {bg} ({comp}) ke liye regular donor replenishment maintain rakhein."

    return {
        "model": "Scikit-learn RandomForestRegressor",
        "blood_group": bg,
        "component": comp,
        "days": days,
        "current_city_stock": selected_stock,
        "total_predicted_demand": total_predicted,
        "advisory": advisory,
        "daily_forecast": daily_forecast,
        "heatmap": heatmap,
    }