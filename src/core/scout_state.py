from datetime import date
from typing import Any, Literal
from operator import add
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field
from typing_extensions import TypedDict


class HiringRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    role: str = Field(min_length=1, max_length=120)
    location: str = Field(min_length=1, max_length=120)
    seniority: str | None = None
    work_mode: Literal["remote", "hybrid", "on-site"] | None = None
    currency: str | None = Field(default=None, pattern="^[A-Z]{3}$")


class SearchPlan(BaseModel):
    model_config = ConfigDict(extra="forbid")

    request: HiringRequest
    titles: list[str] = Field(min_length=1, max_length=8)
    location: str = Field(min_length=1, max_length=120)
    locations: list[str] = Field(default_factory=list, max_length=8)
    lookback_days: int = Field(default=30, ge=1, le=90)
    target_postings: int = Field(default=15, ge=1, le=500)


class JobPosting(BaseModel):
    salary_text: str | None = None
    salary_quote: str | None = None
    title: str
    company: str | None = None
    location: str | None = None
    url: str | None = None
    description: str | None = None
    posted_at: date | None = None
    salary_min: float | None = None
    salary_max: float | None = None
    salary_currency: str | None = None
    salary_period: Literal["hour", "month", "year"] | None = None
    salary_is_predicted: bool = False
    source: str | None = None


class MarketInsight(BaseModel):
    finding: str
    confidence: Literal["High", "Medium", "Low"]
    supporting_postings: int
    rationale: str


class Recommendations(BaseModel):
    suggested_title: str
    salary_band: str
    top_skills: list[str]


class HiringOutlook(BaseModel):
    label: Literal["Favourable", "Competitive", "Hard to fill", "Insufficient evidence"]
    reason: str


class RunNotes(BaseModel):
    questions_asked: list[str] = Field(default_factory=list)
    answers_given: list[str] = Field(default_factory=list)
    postings_analysed: int = 0
    assumptions: list[str] = Field(default_factory=list)


class EvidenceRef(BaseModel):
    salary_quote: str | None = None
    title: str
    company: str | None = None
    location: str | None = None
    url: str | None = None
    posted_at: date | None = None
    salary_min: float | None = None
    salary_max: float | None = None
    salary_currency: str | None = None
    salary_period: Literal["hour", "month", "year"] | None = None
    salary_is_predicted: bool = False
    source: str | None = None


class MarketBrief(BaseModel):
    summary: str
    insights: list[MarketInsight]
    recommendations: Recommendations
    hiring_outlook: HiringOutlook
    run_notes: RunNotes
    metrics: dict[str, Any] = Field(default_factory=dict)
    sources: list[EvidenceRef] = Field(default_factory=list)
    markdown: str = ""


class ScoutIntake(BaseModel):
    status: Literal["needs_clarification", "search_planned"]
    questions: list[str]
    plan: SearchPlan | None = None


class ScoutState(TypedDict, total=False):
    """Typed state shared by every node in the scout graph."""

    request: HiringRequest
    intake_complete: bool
    questions: list[str]
    clarification_answers: list[str]
    search_attempt: int
    plan: SearchPlan
    postings: list[JobPosting]
    candidate_postings: list[dict[str, Any]]
    live_source: bool
    live_max_searches: int
    approve_plan: bool
    plan_approved: bool
    plan_source: str
    fetch_error: str | None
    filter_reasons: dict[str, int]
    metrics: dict[str, Any]
    analysis_batches: int
    analysis_results: Annotated[list[dict[str, Any]], add]
    brief: MarketBrief
    result: ScoutIntake
