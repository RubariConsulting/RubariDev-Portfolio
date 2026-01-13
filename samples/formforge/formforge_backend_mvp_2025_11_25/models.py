# backend/models.py

from typing import List, Dict, Any, Optional
from pydantic import BaseModel, Field


# -------- Form models --------

class FormField(BaseModel):
    id: str
    label: str
    type: str
    required: bool = False
    options: Optional[List[str]] = None


class FormBase(BaseModel):
    title: str
    description: Optional[str] = ""
    fields: List[FormField] = Field(default_factory=list)


class FormCreate(FormBase):
    """Used when creating a new form."""
    pass


class FormUpdate(BaseModel):
    """Used when updating an existing form (all optional)."""
    title: Optional[str] = None
    description: Optional[str] = None
    fields: Optional[List[FormField]] = None


class FormOut(FormBase):
    """What we return to the frontend."""
    id: str
    created_at: str
    updated_at: str


# -------- Submission models --------

class SubmissionCreate(BaseModel):
    """Body for creating a submission (answers only; form_id is in the URL)."""
    answers: Dict[str, Any]


class SubmissionOut(BaseModel):
    id: str
    form_id: str
    answers: Dict[str, Any]
    created_at: str


# -------- Auth models --------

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