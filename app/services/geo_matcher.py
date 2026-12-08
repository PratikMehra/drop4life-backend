import math
from datetime import date
from app.services.compatibility import get_compatible_donor_groups

def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return round(2 * r * math.atan2(math.sqrt(a), math.sqrt(1 - a)), 2)

def is_eligible_90_days(last_donated_date) -> bool:
    if not last_donated_date:
        return True
    try:
        donated = date.fromisoformat(str(last_donated_date)[:10])
        return (date.today() - donated).days >= 90
    except ValueError:
        return True

def match_nearby_volunteers(
    volunteers: list[dict],
    target_lat: float,
    target_lng: float,
    required_bg: str,
    urgency: str = "CRITICAL",
    radius_km: float = 10.0,
) -> dict:
    compatible_groups = get_compatible_donor_groups(required_bg)
    matched = []
    skipped_90_days = 0

    for user in volunteers:
        if user.get("role") not in ("student_volunteer", "police"):
            continue
        if not user.get("is_active", True):
            continue

        donor_bg = (user.get("blood_group") or "").upper()
        if donor_bg not in compatible_groups:
            continue

        if not is_eligible_90_days(user.get("last_donated_date")):
            skipped_90_days += 1
            continue

        u_lat = user.get("current_lat") or 23.2599
        u_lng = user.get("current_lng") or 77.4126
        dist = haversine_km(target_lat, target_lng, u_lat, u_lng)
        if dist > radius_km:
            continue

        is_exact = donor_bg == required_bg.upper()
        is_police = user.get("role") == "police"

        # Priority Scoring: Exact Match + Police First-Responder + Distance
        score = 40.0 if is_exact else 20.0
        if is_police:
            score += 30.0 if urgency == "CRITICAL" else 15.0
        score += max(0.0, 30.0 - (dist * 2.5))

        matched.append({
            "volunteer_id": user["id"],
            "full_name": user["full_name"],
            "phone": user["phone"],
            "role": user["role"],
            "blood_group": donor_bg,
            "college_or_station": user.get("college_or_station") or "Bhopal",
            "match_type": "Exact Match" if is_exact else "Compatible Fallback",
            "distance_km": dist,
            "eta_mins": max(3, round(dist * 3.0)),
            "priority_score": round(score, 1),
            "live_lat": u_lat,
            "live_lng": u_lng,
            "points": user.get("points", 0),
        })

    matched.sort(key=lambda x: x["priority_score"], reverse=True)
    return {
        "matched_volunteers": matched[:10],
        "skipped_90_day_rule": skipped_90_days,
        "compatible_groups_searched": compatible_groups,
    }