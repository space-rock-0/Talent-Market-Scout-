from pydantic import BaseModel, Field
from typing import Optional, Dict, Any
from uuid import uuid4


class ChatRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=8000, description="User prompt or objective")
    session_id: str = Field(default="default-session", min_length=1, max_length=100, pattern=r"^[A-Za-z0-9_-]+$")
    mode: str = Field(default="autonomous", min_length=1, max_length=32, pattern=r"^[A-Za-z0-9_-]+$")


class ChatResponse(BaseModel):
    session_id: str
    response: str
    metadata: Optional[Dict[str, Any]] = None


class ScoutRunRequest(BaseModel):
    role: str = Field(..., min_length=1, max_length=120)
    location: str = Field(..., min_length=1, max_length=120)
    seniority: str | None = None
    work_mode: str | None = None
    currency: str | None = Field(default=None, pattern="^[A-Z]{3}$")
    postings: list[dict[str, Any]] = Field(default_factory=list, max_length=500)
    live_source: bool = False
    live_max_searches: int = Field(default=3, ge=1, le=3)
    approve_plan: bool = False
    thread_id: str = Field(default_factory=lambda: str(uuid4()), min_length=1, max_length=100)
    user_id: str | None = Field(default=None, pattern=r"^[A-Za-z0-9_-]{1,64}$")


class ScoutResumeRequest(BaseModel):
    answers: list[str] = Field(default_factory=list, max_length=3)
    approve: bool | None = None
    plan_updates: dict[str, Any] = Field(default_factory=dict)
