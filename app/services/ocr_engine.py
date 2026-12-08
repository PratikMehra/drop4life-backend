import os
import shutil
import cv2
import numpy as np
import pytesseract
from app.services.nlp_engine import extract_blood_group, extract_component

MEDICAL_KEYWORDS = [
    "hospital", "clinic", "doctor", "dr.", "dr ", "rx", "patient", "blood",
    "unit", "units", "platelets", "plasma", "requisition", "transfusion",
    "aiims", "hamidia", "medical", "diagnosis", "hb", "hemoglobin", "urgent",
    "ward", "icu", "opd", "pathology", "lab", "report", "prescription", "date",
    "crossmatch", "group", "bhopal", "doctor", "mbbs", "md"
]

def _configure_tesseract() -> bool:
    if shutil.which("tesseract"):
        return True
    common_paths = [
        r"C:\Program Files\Tesseract-OCR\tesseract.exe",
        r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
    ]
    for path in common_paths:
        if os.path.exists(path):
            pytesseract.pytesseract.tesseract_cmd = path
            return True
    return False

def verify_prescription_image(image_bytes: bytes) -> dict:
    np_arr = np.frombuffer(image_bytes, np.uint8)
    img = cv2.imdecode(np_arr, cv2.IMREAD_COLOR)

    if img is None:
        return {
            "is_ai_verified": False,
            "ocr_confidence": 0,
            "reason": "Valid image file upload karein (JPG/PNG).",
            "extracted_text": "",
            "matched_keywords": [],
            "detected_blood_group": None,
            "detected_component": "Whole Blood",
            "engine": "OpenCV",
        }

    # Step 1: OpenCV Image Pre-processing (Grayscale + Denoise + Threshold)
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    denoised = cv2.bilateralFilter(gray, 9, 75, 75)
    processed = cv2.adaptiveThreshold(
        denoised, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, 31, 10
    )

    tesseract_ready = _configure_tesseract()

    if tesseract_ready:
        raw_text = pytesseract.image_to_string(processed, config="--psm 6")
        # Agar adaptive threshold se kam text mile toh normal grayscale par retry karein
        if len(raw_text.strip()) < 15:
            raw_text = pytesseract.image_to_string(gray, config="--psm 6")

        lower_text = raw_text.lower()
        matched = sorted(list({kw for kw in MEDICAL_KEYWORDS if kw in lower_text}))
        detected_bg = extract_blood_group(raw_text)
        detected_comp = extract_component(raw_text)

        score = 0
        if len(raw_text.strip()) >= 20:
            score += 20
        score += min(55, len(matched) * 18)
        if detected_bg:
            score += 25
        score = min(98, score)

        is_verified = score >= 40 or (len(matched) >= 2) or (detected_bg is not None and len(matched) >= 1)

        return {
            "is_ai_verified": is_verified,
            "ocr_confidence": score,
            "reason": (
                "Prescription OCR se successfully verify ho gayi hai."
                if is_verified
                else "Clear medical keywords/blood group nahi mile. Kripya saaf doctor slip upload karein."
            ),
            "extracted_text": raw_text.strip()[:500],
            "matched_keywords": matched,
            "detected_blood_group": detected_bg,
            "detected_component": detected_comp,
            "engine": "OpenCV + Tesseract OCR",
        }

    # Fallback agar Windows par Tesseract.exe abhi install nahi hua hai:
    # OpenCV se document paper brightness & text-edge density check karta hai
    edges = cv2.Canny(gray, 50, 150)
    edge_ratio = float(np.count_nonzero(edges)) / float(edges.size)
    mean_brightness = float(np.mean(gray))
    looks_like_doc = (mean_brightness > 95) and (0.01 <= edge_ratio <= 0.35)
    confidence = 72 if looks_like_doc else 25

    return {
        "is_ai_verified": looks_like_doc,
        "ocr_confidence": confidence,
        "reason": (
            "OpenCV Document Check pass (Full text extraction ke liye Windows par Tesseract-OCR install karein)."
            if looks_like_doc
            else "Image clear document/prescription jaisi nahi lag rahi."
        ),
        "extracted_text": "Tesseract-OCR executable local PC par installed nahi hai (OpenCV fallback active).",
        "matched_keywords": ["opencv-document-check"] if looks_like_doc else [],
        "detected_blood_group": None,
        "detected_component": "Whole Blood",
        "engine": "OpenCV Document Analysis (Install Tesseract for full OCR)",
    }