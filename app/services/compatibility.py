from datetime import date, datetime
from typing import List, Tuple, Optional

# 1. Red Blood Cell (Whole Blood / PRBC) Compatibility: Recipient -> Compatible Donors
RBC_COMPATIBILITY = {
    "O-":  ["O-"],
    "O+":  ["O+", "O-"],
    "A-":  ["A-", "O-"],
    "A+":  ["A+", "A-", "O+", "O-"],
    "B-":  ["B-", "O-"],
    "B+":  ["B+", "B-", "O+", "O-"],
    "AB-": ["AB-", "A-", "B-", "O-"],
    "AB+": ["AB+", "AB-", "A+", "A-", "B+", "B-", "O+", "O-"],
    "Oh-": ["Oh-"],
    "Oh+": ["Oh+", "Oh-"],
}

# 2. Reversed Plasma Compatibility: AB is universal plasma donor; O plasma only for O
PLASMA_COMPATIBILITY = {
    "O-":  ["O-", "O+", "A-", "A+", "B-", "B+", "AB-", "AB+"],
    "O+":  ["O+", "O-", "A+", "A-", "B+", "B-", "AB+", "AB-"],
    "A-":  ["A-", "A+", "AB-", "AB+"],
    "A+":  ["A+", "A-", "AB+", "AB-"],
    "B-":  ["B-", "B+", "AB-", "AB+"],
    "B+":  ["B+", "B-", "AB+", "AB-"],
    "AB-": ["AB-", "AB+"],
    "AB+": ["AB+", "AB-"],
    "Oh-": ["Oh-", "Oh+", "O-", "O+", "A-", "A+", "B-", "B+", "AB-", "AB+"],
    "Oh+": ["Oh+", "Oh-", "O+", "O-", "A+", "A-", "B+", "B-", "AB+", "AB-"],
}


def get_compatible_donors(blood_group: str, component: str = "Whole Blood") -> List[str]:
    """Returns clinically safe compatible donor blood groups based on component."""
    bg = (blood_group or "").strip()
    comp = (component or "Whole Blood").lower()
    if "plasma" in comp or "ffp" in comp or "cryo" in comp:
        return PLASMA_COMPATIBILITY.get(bg, [bg])
    return RBC_COMPATIBILITY.get(bg, [bg])


def is_compatible(donor_bg: str, recipient_bg: str, component: str = "Whole Blood") -> bool:
    """Checks whether a donor blood group can safely donate to a recipient."""
    return donor_bg in get_compatible_donors(recipient_bg, component)


def check_nbtc_eligibility(
    gender: Optional[str],
    last_donated_date: Optional[str],
    last_apheresis_date: Optional[str] = None,
    eligibility_status: Optional[str] = "ELIGIBLE",
    deferral_until: Optional[str] = None,
    requested_component: str = "Whole Blood",
) -> Tuple[bool, str]:
    """NBTC 2020/2025 Rules: 90d Male Whole Blood, 120d Female Whole Blood, 48h Single Apheresis."""
    today = date.today()

    if eligibility_status == "PERM_DEFERRED":
        return False, "Permanently deferred (Ambassador role active)"

    if deferral_until:
        try:
            def_date = datetime.fromisoformat(str(deferral_until)[:10]).date()
            if def_date > today:
                return False, f"Temporary deferral until {def_date.isoformat()}"
        except Exception:
            pass

    if "platelet" in (requested_component or "").lower() and last_apheresis_date:
        try:
            last_aph = datetime.fromisoformat(str(last_apheresis_date)[:10]).date()
            if (today - last_aph).days < 2:
                return False, "48-hour apheresis cooldown active"
        except Exception:
            pass

    if last_donated_date:
        try:
            last_wb = datetime.fromisoformat(str(last_donated_date)[:10]).date()
            required_days = 120 if (gender or "M").upper() == "F" else 90
            days_passed = (today - last_wb).days
            if days_passed < required_days:
                return False, f"NBTC {required_days}-day rule ({required_days - days_passed}d left)"
        except Exception:
            pass

    return True, "Eligible under NBTC 2025 guidelines"


def find_blood_swap_matches(
    required_bg: str,
    offered_bg: Optional[str],
    active_requests: Optional[List[dict]] = None,
    component: str = "Whole Blood",
    exclude_request_id: Optional[str] = None,
) -> List[dict]:
    """Bipartite cross-donation (Blood Swap) matcher with component-safe compatibility."""
    if not offered_bg or not active_requests:
        return []

    matches = []
    for other in active_requests:
        if exclude_request_id and other.get("id") == exclude_request_id:
            continue

        other_req_bg = other.get("required_blood_group")
        other_off_bg = other.get("swap_offered_blood_group")
        other_comp = other.get("component") or component

        if not other_req_bg or not other_off_bg:
            continue

        can_help_them = is_compatible(offered_bg, other_req_bg, other_comp)
        can_help_us = is_compatible(other_off_bg, required_bg, component)

        if can_help_them and can_help_us:
            matches.append({
                "swap_request_id": other.get("id"),
                "hospital_name": other.get("hospital_name") or "Bhopal Blood Centre",
                "their_required_bg": other_req_bg,
                "their_offered_bg": other_off_bg,
                "urgency": other.get("urgency", "HIGH"),
                "match_note": (
                    f"Your {offered_bg} donor matches their {other_req_bg} need, and their "
                    f"{other_off_bg} donor matches your {required_bg} need "
                    f"(Simultaneous licensed blood-centre check-in required)."
                ),
            })

    return matches


# Backward-compatibility aliases for existing geo_matcher & routes
COMPATIBLE_DONORS = RBC_COMPATIBILITY
get_compatible_donor_groups = get_compatible_donors
can_donate_to = is_compatible