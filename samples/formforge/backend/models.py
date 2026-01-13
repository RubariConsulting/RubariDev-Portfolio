# backend/models.py

from pydantic import BaseModel, Field as PydField
from typing import List, Optional, Dict, Any


# ---------- Field Model ----------
class Field(BaseModel):
    id: str
    label: str
    type: str  # text, textarea, checkbox, number, dropdown
    required: bool = False
    options: Optional[List[str]] = None  # dropdown only


# ---------- Form Model ----------
class Form(BaseModel):
    id: str
    title: str
    fields: List[Field] = PydField(default_factory=list)


# ---------- Form Create / Update ----------
class FormCreateRequest(BaseModel):
    title: str
    fields: List[Field] = PydField(default_factory=list)


class FormUpdateRequest(BaseModel):
    title: Optional[str] = None
    fields: Optional[List[Field]] = None


# ---------- Submissions ----------
class Submission(BaseModel):
    form_id: str
    answers: Dict[str, Any]


class SubmissionCreate(BaseModel):
    answers: Dict[str, Any]


class SubmissionOut(BaseModel):
    id: str
    form_id: str
    answers: Dict[str, Any]
    created_at: str


# ---------- Auth placeholders ----------
class RegisterRequest(BaseModel):
    email: str
    password: str
    full_name: Optional[str] = None


class LoginRequest(BaseModel):
    email: str
    password: str


class UserOut(BaseModel):
    id: str
    email: str
    full_name: Optional[str] = None


# ---------- BACKWARD COMPATIBILITY ----------
FormCreate = FormCreateRequest
FormUpdate = FormUpdateRequest
FormOut = Form
FormField = Field