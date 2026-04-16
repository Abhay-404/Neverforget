from datetime import datetime, date
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from database import get_db
from models import User
from schemas import SessionResponse, SessionCard, ReviewRequest, ReviewResponse
from services.fsrs_service import get_due_cards, get_sprint_cards, process_review
from services.auth_service import get_current_user
from services.streak_service import record_review_activity

router = APIRouter(prefix="/session", tags=["session"])


@router.get("/today", response_model=SessionResponse)
def get_today_session(
    user: User = Depends(get_current_user),
    simulate_date: Optional[str] = Query(None),
    db: Session = Depends(get_db),
):
    sim_now = None
    if simulate_date:
        try:
            sim_now = datetime.combine(date.fromisoformat(simulate_date), datetime.min.time())
        except ValueError:
            pass

    cards = get_due_cards(db, user.id, as_of=sim_now)
    session_cards = [SessionCard(**c) for c in cards]
    est_minutes = max(1, round(len(session_cards) * 1.1))

    return SessionResponse(
        total_due=len(session_cards),
        estimated_minutes=est_minutes,
        cards=session_cards,
    )


@router.post("/review/{card_id}", response_model=ReviewResponse)
def submit_review(
    card_id: int,
    req: ReviewRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    valid_ratings = {"again", "hard", "good", "easy"}
    if req.rating not in valid_ratings:
        raise HTTPException(400, f"Invalid rating. Must be one of: {valid_ratings}")

    try:
        result = process_review(
            db=db,
            card_id=card_id,
            user_id=user.id,
            rating=req.rating,
            response_time_ms=req.response_time_ms,
        )
        record_review_activity(db, user.id)
        db.commit()
    except Exception as e:
        raise HTTPException(500, f"Review processing failed: {e}")

    return ReviewResponse(**result)


@router.get("/sprint", response_model=SessionResponse)
def get_sprint_session(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Exam Sprint: returns all cards with retention < 70%, worst first."""
    cards = get_sprint_cards(db, user.id, threshold=0.7)
    session_cards = [SessionCard(**c) for c in cards]
    est_minutes = max(1, round(len(session_cards) * 1.1))

    return SessionResponse(
        total_due=len(session_cards),
        estimated_minutes=est_minutes,
        cards=session_cards,
    )
