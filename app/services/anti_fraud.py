import hashlib
import io
from typing import Dict, Any, Tuple
from PIL import Image
from app.database import supabase


def strip_exif_and_hash(image_bytes: bytes) -> Tuple[bytes, str, str]:
    """
    1. Strips all EXIF metadata (GPS, camera ID) for DPDP privacy.
    2. Computes SHA-256 (exact duplicate) & 64-bit perceptual dHash (cropped/compressed duplicate).
    """
    sha256_hex = hashlib.sha256(image_bytes).hexdigest()

    img = Image.open(io.BytesIO(image_bytes))
    clean_img = Image.new(img.mode, img.size)
    clean_img.putdata(list(img.getdata()))

    out_buf = io.BytesIO()
    fmt = "PNG" if img.mode in ("RGBA", "P") else "JPEG"
    clean_img.convert("RGB" if fmt == "JPEG" else "RGBA").save(out_buf, format=fmt)
    scrubbed_bytes = out_buf.getvalue()

    # 64-bit difference hash (dHash) — fast, pure Pillow, catches WhatsApp re-compression
    gray = img.convert("L").resize((9, 8), Image.Resampling.LANCZOS)
    pixels = list(gray.getdata())
    bits = []
    for row in range(8):
        row_start = row * 9
        for col in range(8):
            bits.append("1" if pixels[row_start + col] > pixels[row_start + col + 1] else "0")
    phash_hex = f"{int(''.join(bits), 2):016x}"

    return scrubbed_bytes, sha256_hex, phash_hex


def hamming_distance_hex(h1: str, h2: str) -> int:
    try:
        return bin(int(h1, 16) ^ int(h2, 16)).count("1")
    except Exception:
        return 64


def check_and_record_prescription(
    image_bytes: bytes,
    ocr_engine: str = "tesseract",
    ocr_confidence: int = 0,
    request_id: str | None = None,
) -> Dict[str, Any]:
    """Checks prescription_hashes for exact or near-duplicate recycled slips."""
    scrubbed_bytes, sha256_hex, phash_hex = strip_exif_and_hash(image_bytes)

    # 1. Exact SHA-256 match
    exact = supabase.table("prescription_hashes").select("id, created_at").eq("sha256_hex", sha256_hex).execute()
    if exact.data:
        return {
            "is_duplicate_fraud": True,
            "reason": "Duplicate prescription detected (exact image already uploaded earlier).",
            "sha256_hex": sha256_hex,
            "phash_64bit": phash_hex,
            "scrubbed_bytes": scrubbed_bytes,
        }

    # 2. Near-duplicate perceptual hash match (Hamming distance <= 6)
    recent = (
        supabase.table("prescription_hashes")
        .select("id, phash_64bit")
        .order("created_at", desc=True)
        .limit(200)
        .execute()
    )
    for row in (recent.data or []):
        prev_hash = row.get("phash_64bit")
        if prev_hash and hamming_distance_hex(phash_hex, prev_hash) <= 6:
            return {
                "is_duplicate_fraud": True,
                "reason": "Recycled or screenshotted prescription detected (visual similarity match).",
                "sha256_hex": sha256_hex,
                "phash_64bit": phash_hex,
                "scrubbed_bytes": scrubbed_bytes,
            }

    # 3. Record fresh hash
    try:
        supabase.table("prescription_hashes").insert({
            "request_id": request_id,
            "sha256_hex": sha256_hex,
            "phash_64bit": phash_hex,
            "ocr_engine_used": ocr_engine,
            "ocr_confidence": int(ocr_confidence or 0),
        }).execute()
    except Exception:
        pass

    return {
        "is_duplicate_fraud": False,
        "reason": "Fresh prescription verified (EXIF scrubbed).",
        "sha256_hex": sha256_hex,
        "phash_64bit": phash_hex,
        "scrubbed_bytes": scrubbed_bytes,
    }