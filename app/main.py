from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.database import supabase
from app.routes.auth_routes import router as auth_router
from app.routes.bank_routes import router as bank_router
from app.routes.ai_routes import router as ai_router
from app.routes.sos_routes import router as sos_router
from app.routes.ml_routes import router as ml_router
from app.routes.clinical_routes import router as clinical_router
from app.routes.role_routes import router as role_router

app = FastAPI(title="Drop4Life API", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "https://drop4-life-jet.vercel.app",
    ],
    allow_origin_regex=r"https://.*\.vercel\.app",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_router)
app.include_router(bank_router)
app.include_router(ai_router)
app.include_router(sos_router)
app.include_router(ml_router)
app.include_router(clinical_router)
app.include_router(role_router)

@app.get("/")
def root():
    return {"app": "Drop4Life API", "status": "running", "docs": "/docs"}

@app.get("/api/health")
def health_check():
    try:
        res = supabase.table("blood_banks").select("id, bank_name, bank_type").execute()
        return {
            "status": "ok",
            "database": "connected",
            "blood_banks_loaded": len(res.data),
            "sample": res.data,
        }
    except Exception as e:
        return {"status": "error", "detail": str(e)}