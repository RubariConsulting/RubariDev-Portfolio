# backend/models.py

from typing import List, Dict, Any, Optional
from bson import ObjectId
from pydantic import BaseModel, Field


# ---------- Shared helpers ----------

class PyObjectId(ObjectId):
    """Pydantic-compatible wrapper around MongoDB ObjectId."""

    @classmethod
    def __get_validators__(cls):
        yield cls.validate

    @classmethod
    def validate(cls, v):
        if isinstance(v, ObjectId):
            return v
        try:
            return ObjectId(str(v))
        except Exception as e:
            raise ValueError("Invalid ObjectId") from e


class MongoBaseModel(BaseModel):
    id: Optional[PyObjectId] = Field(default=None, alias="_id")

    class Config:
        arbitrary_types_allowed = True
        json_encoders = {ObjectId: str}
        allow_population_by_field_name = True


# ---------- Forms ----------

class FormBase(MongoBaseModel):
    title: str
    fields: List[Dict[str, Any]] = Field(default_factory=list)


class FormCreate(FormBase):
    # If we later add authentication, we can populate this
    owner_id: Optional[str] = None


class FormUpdate(BaseModel):
    title: Optional[str] = None
    fields: Optional[List[Dict[str, Any]]] = None


# ---------- Submissions ----------

class SubmissionBase(MongoBaseModel):
    form_id: str
    answers: Dict[str, Any]


class SubmissionCreate(SubmissionBase):
    pass


class SubmissionOut(SubmissionBase):
    created_at: str