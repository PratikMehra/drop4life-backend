from fastapi import APIRouter, HTTPException, Header
from typing import Optional
from app.database import supabase
from app.schemas.user_schema import UserSignup, UserLogin
from app.utils.security import hash_password, verify_password, create_access_token, decode_access_token

router = APIRouter(prefix="/api/auth", tags=["Authentication"])

@router.post("/signup")
def signup(user: UserSignup):
    existing = supabase.table("users").select("id").eq("email", user.email.lower()).execute()
    if existing.data:
        raise HTTPException(status_code=400, detail="Is email se account pehle se bana hua hai.")

    new_user = {
        "full_name": user.full_name,
        "email": user.email.lower(),
        "phone": user.phone,
        "password_hash": hash_password(user.password),
        "role": user.role,
        "blood_group": user.blood_group,
        "college_or_station": user.college_or_station,
        "abha_id": user.abha_id,
    }

    res = supabase.table("users").insert(new_user).execute()
    created = res.data[0]
    created.pop("password_hash", None)

    token = create_access_token({"sub": created["id"], "role": created["role"]})
    return {"message": "Account successfully created", "access_token": token, "user": created}

@router.post("/login")
def login(credentials: UserLogin):
    res = supabase.table("users").select("*").eq("email", credentials.email.lower()).execute()
    if not res.data:
        raise HTTPException(status_code=401, detail="Invalid email ya password.")

    user = res.data[0]
    if not verify_password(credentials.password, user["password_hash"]):
        raise HTTPException(status_code=401, detail="Invalid email ya password.")

    user.pop("password_hash", None)
    token = create_access_token({"sub": user["id"], "role": user["role"]})
    return {"message": "Login successful", "access_token": token, "user": user}

@router.get("/me")
def get_profile(authorization: Optional[str] = Header(default=None)):
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Login token missing hai.")

    token = authorization.split(" ")[1]
    payload = decode_access_token(token)
    if not payload:
        raise HTTPException(status_code=401, detail="Token invalid ya expire ho gaya hai.")

    res = supabase.table("users").select("*").eq("id", payload["sub"]).execute()
    if not res.data:
        raise HTTPException(status_code=404, detail="User nahi mila.")

    user = res.data[0]
    user.pop("password_hash", None)
    return {"user": user}