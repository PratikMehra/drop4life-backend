import re

BHOPAL_HOSPITALS = {
    "aiims": ("AIIMS Bhopal, Saket Nagar", 23.2067, 77.4590),
    "hamidia": ("Hamidia Hospital, Royal Market", 23.2625, 77.3887),
    "red cross": ("Red Cross Blood Bank, Shivaji Nagar", 23.2313, 77.4326),
    "jp hospital": ("JP Hospital, Tulsi Nagar", 23.2339, 77.4193),
    "bansal": ("Bansal Hospital, Shahpura", 23.1997, 77.4190),
    "chirayu": ("Chirayu Medical College, Bairagarh", 23.2712, 77.3220),
    "peoples": ("People's Hospital, Bhanpur", 23.3075, 77.4184),
    "ln medical": ("LN Medical College, Kolar Road", 23.1765, 77.4163),
    "rgpv": ("RGPV Campus, Airport Road", 23.3102, 77.3618),
    "mp nagar": ("MP Nagar, Bhopal", 23.2332, 77.4343),
}

WORD_NUMBERS = {
    "one": 1, "ek": 1, "a": 1,
    "two": 2, "do": 2,
    "three": 3, "teen": 3,
    "four": 4, "char": 4, "chaar": 4,
    "five": 5, "paanch": 5, "panch": 5,
}

def extract_blood_group(text: str):
    cleaned = text.upper()
    cleaned = re.sub(r"\bPOSITIVE\b|\bPOS\b|\+VE\b", "+", cleaned)
    cleaned = re.sub(r"\bNEGATIVE\b|\bNEG\b|-VE\b", "-", cleaned)
    cleaned = re.sub(r"(AB|A|B|O)\s*([+-])", r"\1\2", cleaned)

    match = re.search(r"\b(AB|A|B|O)([+-])", cleaned)
    if match:
        return f"{match.group(1)}{match.group(2)}"
    return None

def extract_units(text: str) -> int:
    lower = text.lower()
    digit_match = re.search(r"(\d+)\s*(unit|units|packet|packets|bag|bags|bottle|bottles|pouch)", lower)
    if digit_match:
        return max(1, min(10, int(digit_match.group(1))))

    for word, num in WORD_NUMBERS.items():
        if re.search(rf"\b{word}\s*(unit|units|packet|packets|bag|bags|bottle|bottles)\b", lower):
            return num
    return 1

def extract_component(text: str) -> str:
    lower = text.lower()
    if any(k in lower for k in ["platelet", "platelets", "sdp", "rdp", "dengue"]):
        return "Platelets"
    if any(k in lower for k in ["plasma", "ffp"]):
        return "Plasma"
    return "Whole Blood"

def extract_urgency(text: str) -> str:
    lower = text.lower()
    if any(k in lower for k in ["accident", "critical", "icu", "turant", "abhi", "urgent", "emergency", "immediately", "bleeding", "jaldi"]):
        return "CRITICAL"
    if any(k in lower for k in ["today", "aaj", "surgery", "operation", "soon"]):
        return "HIGH"
    return "NORMAL"

def extract_location(text: str):
    lower = text.lower()
    for key, (name, lat, lng) in BHOPAL_HOSPITALS.items():
        if key in lower:
            return name, lat, lng

    # Fallback: "at <Location>" ya "<Location> mein" extract karne ki koshish
    at_match = re.search(r"(?:at|in|near)\s+([A-Za-z0-9\s]{3,35}?)(?:\s+(?:hospital|bhopal|urgently|immediately|now)|[.,]|$)", text, re.IGNORECASE)
    if at_match:
        loc = at_match.group(1).strip().title()
        return f"{loc}, Bhopal", 23.2599, 77.4126

    return "Bhopal, Madhya Pradesh", 23.2599, 77.4126

def parse_sos_text(text: str) -> dict:
    blood_group = extract_blood_group(text)
    units = extract_units(text)
    component = extract_component(text)
    urgency = extract_urgency(text)
    hospital_name, lat, lng = extract_location(text)

    return {
        "raw_text": text,
        "blood_group": blood_group or "O+",
        "blood_group_detected": blood_group is not None,
        "units_needed": units,
        "component": component,
        "urgency": urgency,
        "hospital_name": hospital_name,
        "lat": lat,
        "lng": lng,
    }