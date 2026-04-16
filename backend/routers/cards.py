from datetime import datetime
from typing import Optional, List

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session, joinedload
from pydantic import BaseModel

from database import get_db
from models import Card, CardMemoryState, User
from services.fsrs_service import _scheduler
from services.auth_service import get_current_user

router = APIRouter(prefix="/cards", tags=["cards"])


class CardOut(BaseModel):
    id: int
    card_type: str
    front: str
    hint: Optional[str] = None
    back: str
    options: Optional[dict] = None
    correct_option: Optional[str] = None
    explanation: Optional[str] = None
    subject: str
    topic: str
    concept: str
    ai_generated: bool
    verified: bool
    created_at: datetime
    # Memory info
    stability: float
    retrievability: float
    next_review_date: Optional[datetime] = None
    review_count: int
    status: str  # "new", "due", "weak", "strong"

    model_config = {"from_attributes": True}


class CardsListResponse(BaseModel):
    total: int
    cards: List[CardOut]
    subjects: List[str]     # available subjects for filter dropdown
    topics: List[str]       # available topics for filter dropdown


class CardUpdateRequest(BaseModel):
    front: Optional[str] = None
    hint: Optional[str] = None
    back: Optional[str] = None
    options: Optional[dict] = None
    correct_option: Optional[str] = None
    explanation: Optional[str] = None
    verified: Optional[bool] = None


@router.get("/", response_model=CardsListResponse)
def list_cards(
    user: User = Depends(get_current_user),
    subject: Optional[str] = Query(None),
    topic: Optional[str] = Query(None),
    status: Optional[str] = Query(None),
    search: Optional[str] = Query(None),
    sort: str = Query("newest"),
    db: Session = Depends(get_db),
):
    """List all cards with optional filters."""
    now = datetime.utcnow()

    query = (
        db.query(Card)
        .options(joinedload(Card.memory_state))
        .filter(Card.user_id == user.id)
    )

    if subject:
        query = query.filter(Card.subject == subject)
    if topic:
        query = query.filter(Card.topic == topic)
    if search:
        term = f"%{search}%"
        query = query.filter(
            (Card.front.ilike(term)) | (Card.back.ilike(term)) | (Card.concept.ilike(term))
        )

    all_cards = query.order_by(Card.created_at.desc()).all()

    # Build card outputs with computed memory fields
    results = []
    for card in all_cards:
        ms = card.memory_state
        stability = ms.stability if ms else 0.0
        review_count = ms.review_count if ms else 0
        next_review = ms.next_review_date if ms else None

        # Compute current retrievability
        elapsed = 0.0
        if ms and ms.last_reviewed_at:
            elapsed = (now - ms.last_reviewed_at).total_seconds() / 86400
        retrievability = (
            _scheduler.calculate_retrievability(stability, elapsed)
            if stability > 0
            else 0.0
        )

        # Determine status
        if not ms or ms.next_review_date is None:
            card_status = "new"
        elif retrievability < 0.6:
            card_status = "weak"
        elif ms.next_review_date <= now:
            card_status = "due"
        else:
            card_status = "strong"

        results.append(CardOut(
            id=card.id,
            card_type=card.card_type,
            front=card.front,
            hint=card.hint,
            back=card.back,
            options=card.options,
            correct_option=card.correct_option,
            explanation=card.explanation,
            subject=card.subject,
            topic=card.topic,
            concept=card.concept,
            ai_generated=card.ai_generated,
            verified=card.verified,
            created_at=card.created_at,
            stability=round(stability, 3),
            retrievability=round(retrievability, 3),
            next_review_date=next_review,
            review_count=review_count,
            status=card_status,
        ))

    # Apply status filter after computation
    if status:
        results = [c for c in results if c.status == status]

    # Sort
    if sort == "oldest":
        results.sort(key=lambda c: c.created_at)
    elif sort == "weakest":
        results.sort(key=lambda c: c.retrievability)
    # "newest" is already the default from the DB query

    # Collect distinct subjects/topics for filter dropdowns
    all_subjects = sorted(set(c.subject for c in results))
    all_topics = sorted(set(c.topic for c in results))

    return CardsListResponse(
        total=len(results),
        cards=results,
        subjects=all_subjects,
        topics=all_topics,
    )


@router.put("/{card_id}", response_model=CardOut)
def update_card(
    card_id: int,
    req: CardUpdateRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Edit a saved card's content."""
    card = (
        db.query(Card)
        .options(joinedload(Card.memory_state))
        .filter_by(id=card_id, user_id=user.id)
        .first()
    )
    if not card:
        raise HTTPException(404, "Card not found")

    if req.front is not None:
        card.front = req.front
    if req.hint is not None:
        card.hint = req.hint
    if req.back is not None:
        card.back = req.back
    if req.options is not None:
        card.options = req.options
    if req.correct_option is not None:
        card.correct_option = req.correct_option
    if req.explanation is not None:
        card.explanation = req.explanation
    if req.verified is not None:
        card.verified = req.verified

    db.commit()
    db.refresh(card)

    now = datetime.utcnow()
    ms = card.memory_state
    stability = ms.stability if ms else 0.0
    review_count = ms.review_count if ms else 0
    next_review = ms.next_review_date if ms else None
    elapsed = 0.0
    if ms and ms.last_reviewed_at:
        elapsed = (now - ms.last_reviewed_at).total_seconds() / 86400
    retrievability = (
        _scheduler.calculate_retrievability(stability, elapsed)
        if stability > 0
        else 0.0
    )
    if not ms or ms.next_review_date is None:
        card_status = "new"
    elif retrievability < 0.6:
        card_status = "weak"
    elif ms.next_review_date <= now:
        card_status = "due"
    else:
        card_status = "strong"

    return CardOut(
        id=card.id,
        card_type=card.card_type,
        front=card.front,
        hint=card.hint,
        back=card.back,
        options=card.options,
        correct_option=card.correct_option,
        explanation=card.explanation,
        subject=card.subject,
        topic=card.topic,
        concept=card.concept,
        ai_generated=card.ai_generated,
        verified=card.verified,
        created_at=card.created_at,
        stability=round(stability, 3),
        retrievability=round(retrievability, 3),
        next_review_date=next_review,
        review_count=review_count,
        status=card_status,
    )


@router.delete("/{card_id}")
def delete_card(card_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Delete a card and its related memory state + review logs."""
    from models import ReviewLog

    card = db.query(Card).filter_by(id=card_id, user_id=user.id).first()
    if not card:
        raise HTTPException(404, "Card not found")

    # Delete child records first (foreign key constraints)
    db.query(ReviewLog).filter_by(card_id=card_id).delete()
    db.query(CardMemoryState).filter_by(card_id=card_id).delete()
    db.delete(card)
    db.commit()
    return {"message": "Card deleted"}
