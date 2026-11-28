from typing import Optional
from pydantic import BaseModel


class RecommendationItem(BaseModel):
    internship_id: int
    title: str
    company: str
    location: str
    application_url: str
    source: str = ""
    similarity_score: float
    match_percentage: float
    display_score: float
    matched_skills: list[str]
    missing_skills: list[str]
    match_label: str
    signal_breakdown: Optional[dict] = None
    # Added: lets the frontend compute "New This Week" without a separate call
    internship_created_at: Optional[str] = None
    # Phase 4.1: ranking_score for exposure event context (score_at_time)
    ranking_score: Optional[float] = None

    class Config:
        from_attributes = True


class RecommendationsResponse(BaseModel):
    recommendations: list[RecommendationItem]
    total: int
    generated_at: str
    session_id: str  # Phase 4.1: exposure session token for event context


class RefreshResponse(BaseModel):
    recommendations: list[RecommendationItem]
    count: int
    message: str
    session_id: str  # Phase 4.1: exposure session token for event context


class SkillGapItem(BaseModel):
    skill: str
    frequency: int
    relevance: float
    priority: str


class SkillGapResponse(BaseModel):
    missing_skills: list[SkillGapItem]
    strong_skills: list[str]
    top_match_count: int
    message: str
