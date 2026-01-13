# backend/main.py
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from routes.forms import forms_bp
from routes.submissions import submissions_bp
from routes.public import public_bp

app = FastAPI(
    title="FormForge API",
    version="0.1.0",
)

# CORS so the React dev server (5173) can talk to FastAPI (5001)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],       # in prod you can lock this down
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Routers – every endpoint is under /api/...
app.include_router(forms_bp, prefix="/api")
app.include_router(submissions_bp, prefix="/api")
app.include_router(public_bp, prefix="/api")


@app.get("/api/health")
async def health():
    return {"status": "ok"}