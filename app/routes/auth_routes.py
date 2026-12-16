from fastapi import APIRouter, Depends, HTTPException, Header
from pydantic import BaseModel
from typing import Literal, Optional
from datetime import datetime, timedelta, timezone
import bcrypt, jwt, json, urllib.request
from app.config import settings
from app.database import supabase

JWT_SECRET = settings.JWT_SECRET

router = APIRouter(prefix="/api/auth", tags=["Authentication"])

class SignupRequest(BaseModel):
    full_name: str
    email: str
    phone: str
    password: str
    role: Literal["patient"] = "patient"
    blood_group: str = "O+"
    gender: str = "M"
    college_or_station: Optional[str] = ""

class LoginRequest(BaseModel):
    email: str
    password: str

class PhoneSignupRequest(BaseModel):
    full_name: str
    phone: str
    password: str
    role: Literal["patient"] = "patient"
    blood_group: str = "O+"
    gender: str = "M"
    college_or_station: Optional[str] = ""

class PhoneLoginRequest(BaseModel):
    phone: str
    password: str

class GoogleAuthRequest(BaseModel):
    credential: str

class ProfileUpdateRequest(BaseModel):
    full_name: Optional[str] = None
    phone: Optional[str] = None
    blood_group: Optional[str] = None
    gender: Optional[str] = None
    weight_kg: Optional[float] = None
    college_or_station: Optional[str] = None
    preferred_lang: Optional[str] = None

def create_token(user_id: str, role: str) -> str:
    payload = {
        "sub": user_id,
        "role": role,
        "exp": datetime.now(timezone.utc) + timedelta(days=7),
    }
    return jwt.encode(payload, JWT_SECRET, algorithm="HS256")

def sanitize_user(user: dict) -> dict:
    clean = dict(user)
    clean.pop("password_hash", None)
    return clean

def normalize_phone(phone: str) -> str:
    digits = "".join(ch for ch in phone if ch.isdigit())
    if len(digits) == 10:
        return f"+91{digits}"
    if len(digits) == 12 and digits.startswith("91"):
        return f"+{digits}"
    return phone.strip()

def get_user_from_header(authorization: Optional[str]) -> dict:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Missing or invalid token")
    token = authorization.split(" ", 1)[1]
    try:
        payload = jwt.decode(token, JWT_SECRET, algorithms=["HS256"])
        user_id = payload.get("sub")
    except Exception:
        raise HTTPException(status_code=401, detail="Invalid or expired token")
    res = supabase.table("users").select("*").eq("id", user_id).execute()
    if not res.data:
        raise HTTPException(status_code=404, detail="User not found")
    return res.data[0]

def get_authenticated_user(authorization: Optional[str] = Header(default=None)) -> dict:
    return get_user_from_header(authorization)

def require_roles(*allowed_roles: str):
    def role_dependency(user: dict = Depends(get_authenticated_user)) -> dict:
        if user.get("role") not in allowed_roles:
            raise HTTPException(status_code=403, detail="Insufficient permissions")
        return user

    return role_dependency

@router.post("/signup")
def signup(req: SignupRequest):
    existing = supabase.table("users").select("id").eq("email", req.email.lower()).execute()
    if existing.data:
        raise HTTPException(status_code=400, detail="Email already registered")

    pw_hash = bcrypt.hashpw(req.password.encode(), bcrypt.gensalt()).decode()
    new_user = {
        "full_name": req.full_name,
        "email": req.email.lower(),
        "phone": normalize_phone(req.phone),
        "password_hash": pw_hash,
        "role": req.role,
        "blood_group": req.blood_group,
        "gender": req.gender,
        "college_or_station": req.college_or_station or "Bhopal",
        "auth_provider": "email",
        "is_active": True,
    }
    res = supabase.table("users").insert(new_user).execute()
    user = res.data[0]
    try:
        supabase.table("user_roles").upsert({"user_id": user["id"], "role": req.role}).execute()
    except Exception:
        pass
    return {"access_token": create_token(user["id"], user["role"]), "user": sanitize_user(user)}

@router.post("/login")
def login(req: LoginRequest):
    res = supabase.table("users").select("*").eq("email", req.email.lower()).execute()
    if not res.data:
        raise HTTPException(status_code=401, detail="Invalid email or password")
    user = res.data[0]
    if not user.get("password_hash") or not bcrypt.checkpw(req.password.encode(), user["password_hash"].encode()):
        raise HTTPException(status_code=401, detail="Invalid email or password")
    return {"access_token": create_token(user["id"], user["role"]), "user": sanitize_user(user)}

@router.post("/phone-signup")
def phone_signup(req: PhoneSignupRequest):
    phone = normalize_phone(req.phone)
    existing = supabase.table("users").select("id").eq("phone", phone).execute()
    if existing.data:
        raise HTTPException(status_code=400, detail="Phone number already registered. Please login.")

    pw_hash = bcrypt.hashpw(req.password.encode(), bcrypt.gensalt()).decode()
    pseudo_email = f"{phone.replace('+', '')}@phone.drop4life.in"
    new_user = {
        "full_name": req.full_name,
        "email": pseudo_email,
        "phone": phone,
        "password_hash": pw_hash,
        "role": req.role,
        "blood_group": req.blood_group,
        "gender": req.gender,
        "college_or_station": req.college_or_station or "Bhopal",
        "auth_provider": "phone",
        "is_active": True,
    }
    res = supabase.table("users").insert(new_user).execute()
    user = res.data[0]
    try:
        supabase.table("user_roles").upsert({"user_id": user["id"], "role": req.role}).execute()
    except Exception:
        pass
    return {"access_token": create_token(user["id"], user["role"]), "user": sanitize_user(user)}

@router.post("/phone-login")
def phone_login(req: PhoneLoginRequest):
    phone = normalize_phone(req.phone)
    res = supabase.table("users").select("*").eq("phone", phone).execute()
    if not res.data:
        raise HTTPException(status_code=401, detail="Phone number not registered")
    user = res.data[0]
    if not user.get("password_hash") or not bcrypt.checkpw(req.password.encode(), user["password_hash"].encode()):
        raise HTTPException(status_code=401, detail="Invalid password / PIN")
    return {"access_token": create_token(user["id"], user["role"]), "user": sanitize_user(user)}

@router.post("/google")
def google_auth(req: GoogleAuthRequest):
    if not settings.GOOGLE_CLIENT_ID:
        raise HTTPException(status_code=503, detail="Google authentication is not configured")

    try:
        url = f"https://oauth2.googleapis.com/tokeninfo?id_token={req.credential}"
        with urllib.request.urlopen(url, timeout=8) as resp:
            info = json.loads(resp.read().decode())
    except Exception:
        raise HTTPException(status_code=401, detail="Google token verification failed")

    if info.get("aud") != settings.GOOGLE_CLIENT_ID:
        raise HTTPException(status_code=401, detail="Google token audience is invalid")
    if info.get("iss") not in {"accounts.google.com", "https://accounts.google.com"}:
        raise HTTPException(status_code=401, detail="Google token issuer is invalid")
    if str(info.get("email_verified")).lower() != "true":
        raise HTTPException(status_code=401, detail="Google account email is not verified")

    google_id = info.get("sub")
    email = (info.get("email") or "").lower()
    full_name = info.get("name") or "Drop4Life User"
    avatar_url = info.get("picture") or ""

    if not email:
        raise HTTPException(status_code=400, detail="Google account email not available")

    try:
        res = supabase.table("users").select("*").eq("email", email).execute()
        needs_onboarding = False

        if res.data:
            user = res.data[0]
            if not user.get("google_id"):
                supabase.table("users").update(
                    {"google_id": google_id, "avatar_url": avatar_url}
                ).eq("id", user["id"]).execute()
                user["google_id"] = google_id
                user["avatar_url"] = avatar_url
            if not user.get("phone"):
                needs_onboarding = True
        else:
            dummy_hash = bcrypt.hashpw(f"google_{google_id}".encode(), bcrypt.gensalt()).decode()
            new_user = {
                "full_name": full_name,
                "email": email,
                "phone": "",
                "password_hash": dummy_hash,
                "google_id": google_id,
                "avatar_url": avatar_url,
                "auth_provider": "google",
                "role": "patient",
                "blood_group": "O+",
                "gender": "M",
                "is_active": True,
            }
            created = supabase.table("users").insert(new_user).execute()
            user = created.data[0]
            try:
                supabase.table("user_roles").upsert({"user_id": user["id"], "role": "patient"}).execute()
            except Exception:
                pass
            needs_onboarding = True

        return {
            "access_token": create_token(user["id"], user["role"]),
            "user": sanitize_user(user),
            "needs_onboarding": needs_onboarding,
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"DB Error: {str(e)}")

@router.get("/me")
def get_me(user: dict = Depends(get_authenticated_user)):
    return {"user": sanitize_user(user)}

@router.patch("/profile")
def update_profile(req: ProfileUpdateRequest, user: dict = Depends(get_authenticated_user)):
    updates = {k: v for k, v in req.model_dump().items() if v is not None}
    if "phone" in updates and updates["phone"]:
        updates["phone"] = normalize_phone(updates["phone"])
    try:
        if updates:
            res = supabase.table("users").update(updates).eq("id", user["id"]).execute()
            user = res.data[0]
        return {"user": sanitize_user(user)}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Profile update error: {str(e)}")