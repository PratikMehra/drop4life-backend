from fastapi import APIRouter, UploadFile, File, HTTPException
from pydantic import BaseModel
from app.services.nlp_engine import parse_sos_text
from app.services.ocr_engine import verify_prescription_image
from app.services.anti_fraud import check_and_record_prescription

router = APIRouter(prefix="/api/ai", tags=["AI Engine (NLP & OCR)"])


class SOSParseRequest(BaseModel):
    text: str


@router.post("/parse-sos")
def parse_sos(payload: SOSParseRequest):
    if not payload.text.strip():
        raise HTTPException(status_code=400, detail="SOS text khali nahi ho sakta.")
    parsed = parse_sos_text(payload.text)
    return {"status": "ok", "parsed": parsed}


@router.post("/verify-prescription")
async def verify_prescription(file: UploadFile = File(...)):
    if not file.content_type or not file.content_type.startswith("image/"):
        raise HTTPException(status_code=400, detail="Sirf image file (JPG/PNG) upload karein.")

    image_bytes = await file.read()
    if len(image_bytes) > 8 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="Image 8 MB se chhoti honi chahiye.")

    # 1. Pehle EXIF strip + SHA-256 / Perceptual Hash duplicate fraud check
    fraud_check = check_and_record_prescription(image_bytes)
    if fraud_check["is_duplicate_fraud"]:
        return {
            "status": "ok",
            "filename": file.filename,
            "ocr": {
                "is_ai_verified": False,
                "ocr_confidence": 0,
                "reason": fraud_check["reason"],
                "fraud_flag": True,
            },
        }

    # 2. Ab EXIF-scrubbed image par OCR chalayein
    clean_bytes = fraud_check["scrubbed_bytes"]
    result = verify_prescription_image(clean_bytes)
    result["exif_scrubbed"] = True

    return {"status": "ok", "filename": file.filename, "ocr": result}