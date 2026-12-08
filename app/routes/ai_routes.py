from fastapi import APIRouter, UploadFile, File, HTTPException
from pydantic import BaseModel
from app.services.nlp_engine import parse_sos_text
from app.services.ocr_engine import verify_prescription_image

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

    result = verify_prescription_image(image_bytes)
    return {"status": "ok", "filename": file.filename, "ocr": result}