# backend/database.py

from pymongo import MongoClient

# Use your local MongoDB
client = MongoClient("mongodb://localhost:27017")

db = client["formforge"]

# Collections
forms_collection = db["forms"]
submissions_collection = db["submissions"]