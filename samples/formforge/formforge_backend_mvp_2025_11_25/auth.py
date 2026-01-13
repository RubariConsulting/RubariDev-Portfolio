# backend/auth.py

from fastapi import APIRouter, HTTPException
from bson import ObjectId
import hashlib

from database import users_collection
from models import RegisterRequest, LoginRequest, UserOut

auth_bp = APIRouter(prefix="/api/auth", tags=["auth"])


def hash_password(password: str) -> str:
    return hashlib.sha256(password.encode("utf-8")).hexdigest()


@auth_bp.post("/register", response_model=UserOut)
def register(payload: RegisterRequest):
    email = payload.email.strip().lower()

    existing = users_collection.find_one({"email": email})
    if existing:
        raise HTTPException(status_code=400, detail="Email already registered")

    doc = {
        "email": email,
        "password_hash": hash_password(payload.password),
        "full_name": payload.full_name or "",
    }

    res = users_collection.insert_one(doc)
    return UserOut(
        id=str(res.inserted_id),
        email=email,
        full_name=doc["full_name"],
    )


@auth_bp.post("/login")
def login(payload: LoginRequest):
    email = payload.email.strip().lower()
    user = users_collection.find_one({"email": email})

    if not user:
        raise HTTPException(status_code=401, detail="Invalid email or password")

    if user.get("password_hash") != hash_password(payload.password):
        raise HTTPException(status_code=401, detail="Invalid email or password")

    # Super simple "token": just the user id as a string for now
    token = str(user["_id"])

    return {
        "token": token,
        "user": {
            "id": str(user["_id"]),
            "email": user["email"],
            "full_name": user.get("full_name", ""),
        },
    }