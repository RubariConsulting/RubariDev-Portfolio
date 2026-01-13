# database.py
from pymongo import MongoClient
from pymongo.collection import Collection
import os

# --- MongoDB Connection ---
MONGO_URI = os.getenv("MONGO_URI", "mongodb://localhost:27017/")
DB_NAME = "formforge"

client = MongoClient(MONGO_URI)
db = client[DB_NAME]

# --- Collections ---
forms_collection: Collection = db["forms"]
submissions_collection: Collection = db["submissions"]
users_collection: Collection = db["users"]