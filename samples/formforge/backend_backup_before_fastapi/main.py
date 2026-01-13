# backend/main.py

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from routes.forms import forms_bp
from routes.submissions import submissions_bp
from routes.public import public_bp

# Create the FastAPI app
app = FastAPI(title="FormForge API")

# Allow the frontend to call the backend (Vite runs at port 5173)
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

# Register routers
app.include_router(forms_bp, prefix="/api/forms")
app.include_router(submissions_bp, prefix="/api/submissions")
app.include_router(public_bp, prefix="/api/forms/public")


@app.get("/api/health")
def health():
    return {"status": "ok"}