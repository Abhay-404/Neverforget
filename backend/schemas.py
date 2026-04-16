from datetime import date, datetime
from typing import Optional, List, Dict
from pydantic import BaseModel


# ── User ──────────────────────────────────────────────
class UserCreate(BaseModel):
    name: str
    exam_date: Optional[date] = None
    exam_name: str = "UPSC Prelims"


class UserOut(BaseModel):
    id: int
    name: str
    exam_date: Optional[date]
    exam_name: str

    model_config = {"from_attributes": True}


# ── Ingest ────────────────────────────────────────────
class IngestTextRequest(BaseModel):
    content: str


class IngestURLRequest(BaseModel):
    url: str


class IngestYouTubeRequest(BaseModel):
    url: str


class CardPreview(BaseModel):
    card_type: str          # "flashcard" or "mcq"
    front: str
    hint: Optional[str] = None
    back: str
    options: Optional[Dict[str, str]] = None
    correct_option: Optional[str] = None
    explanation: Optional[str] = None


class IngestPreviewResponse(BaseModel):
    subject: str
    topic: str
    concept: str
    source_type: str
    cards: List[CardPreview]
    # YouTube metadata (only present for youtube source_type)
    video_id: Optional[str] = None
    video_title: Optional[str] = None
    video_thumbnail: Optional[str] = None
    content_source: Optional[str] = None  # "transcript", "audio", "metadata"


class GenerateMoreRequest(BaseModel):
    content: str
    subject: str
    topic: str
    concept: str
    existing_questions: List[str]  # fronts of cards already generated


class SaveCardsRequest(BaseModel):
    subject: str
    topic: str
    concept: str
    raw_content: str
    source_type: str
    source_url: Optional[str] = None
    cards: List[CardPreview]


class SaveCardsResponse(BaseModel):
    note_id: int
    cards_saved: int
    message: str


# ── Session ───────────────────────────────────────────
class SessionCard(BaseModel):
    card_id: int
    card_type: str
    front: str
    hint: Optional[str] = None
    back: str
    options: Optional[Dict[str, str]] = None
    correct_option: Optional[str] = None
    explanation: Optional[str] = None
    subject: str
    topic: str
    concept: str
    retrievability: float
    review_count: int


class SessionResponse(BaseModel):
    total_due: int
    estimated_minutes: int
    cards: List[SessionCard]


class ReviewRequest(BaseModel):
    rating: str          # "again", "hard", "good", "easy"
    response_time_ms: int = 5000


class ReviewResponse(BaseModel):
    card_id: int
    next_review_date: datetime
    interval_days: float
    stability: float
    message: str


# ── Dashboard ─────────────────────────────────────────
class SubjectCoverage(BaseModel):
    subject: str
    total_cards: int
    retention_pct: float   # average retrievability across all cards
    status: str            # "strong", "on_track", "behind", "critical"


class DashboardResponse(BaseModel):
    user: UserOut
    days_to_exam: Optional[int]
    total_cards: int
    due_today: int
    new_cards: int
    cards_at_risk: int        # retrievability < 0.6
    retention_rate: float     # overall average
    streak_days: int
    longest_streak: int = 0
    total_review_days: int = 0
    reviews_today: int = 0
    estimated_session_minutes: int
    subject_coverage: List[SubjectCoverage]
