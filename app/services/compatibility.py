# Medical RBC compatibility: Recipient -> Kaunse blood groups donate kar sakte hain
COMPATIBLE_DONORS = {
    "O-":  ["O-"],
    "O+":  ["O+", "O-"],
    "A-":  ["A-", "O-"],
    "A+":  ["A+", "A-", "O+", "O-"],
    "B-":  ["B-", "O-"],
    "B+":  ["B+", "B-", "O+", "O-"],
    "AB-": ["AB-", "A-", "B-", "O-"],
    "AB+": ["AB+", "AB-", "A+", "A-", "B+", "B-", "O+", "O-"],
}

def get_compatible_donor_groups(required_bg: str) -> list[str]:
    return COMPATIBLE_DONORS.get(required_bg.upper(), [required_bg.upper()])

def can_donate(donor_bg: str, recipient_bg: str) -> bool:
    if not donor_bg or not recipient_bg:
        return False
    return donor_bg.upper() in get_compatible_donor_groups(recipient_bg)

def find_blood_swap_matches(current_req: dict, open_requests: list[dict]) -> list[dict]:
    """
    Cross-Donation (Bipartite Swap) Matcher:
    Agar Patient A ko O+ chahiye aur unka family donor B+ de sakta hai,
    toh yeh Patient B ko dhundhega jise B+ chahiye aur unka donor O+ de sakta hai.
    """
    offered_bg = current_req.get("swap_offered_blood_group")
    needed_bg = current_req.get("required_blood_group")
    if not offered_bg or not needed_bg:
        return []

    matches = []
    for other in open_requests:
        if other.get("id") == current_req.get("id"):
            continue
        other_offered = other.get("swap_offered_blood_group")
        other_needed = other.get("required_blood_group")
        if not other_offered or not other_needed:
            continue

        if can_donate(other_offered, needed_bg) and can_donate(offered_bg, other_needed):
            matches.append({
                "swap_request_id": other["id"],
                "hospital_name": other.get("hospital_name"),
                "they_need": other_needed,
                "they_offer": other_offered,
                "urgency": other.get("urgency"),
                "match_note": f"Cross-Swap Ready: Unka {other_offered} donor aapko dega, aapka {offered_bg} donor unhe.",
            })
    return matches