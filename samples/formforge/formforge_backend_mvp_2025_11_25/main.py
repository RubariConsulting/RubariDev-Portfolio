# backend/main.py

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from routes.forms import forms_bp
from routes.submissions import submissions_bp
from routes.public import public_bp
from auth import auth_bp

app = FastAPI(title="FormForge API")

# CORS so Vite (localhost:5173) can call the API
origins = [
    "http://localhost:5173",
    "http://127.0.0.1:5173",
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Routers
app.include_router(auth_bp)
app.include_router(forms_bp, prefix="/api/forms", tags=["forms"])
app.include_router(submissions_bp, prefix="/api/forms", tags=["submissions"])
app.include_router(public_bp, prefix="/api/forms/public", tags=["public"])


@app.get("/api/health")
def health():
    return {"status": "ok"}