"""
FSRS Service — wraps the FSRS algorithm with SQLite persistence.
Uses only FSRSScheduler (pure computation) from fsrs.py.
All state is read from / written to the database.
"""
from datetime import datetime
from typing import List, Dict, Optional

from sqlalchemy.orm import Session

from fsrs import FSRSScheduler, MemoryState
from models import Card, CardMemoryState, ReviewLog


_scheduler = FSRSScheduler()

NEW_CARDS_PER_DAY = 30     # max new (unseen) cards introduced per session
REVIEW_CARDS_LIMIT = 200   # max review cards (already seen) per session


def _load_memory_state(db_state: Optional[CardMemoryState]) -> MemoryState:
    """Convert a DB row into a MemoryState object."""
    state = MemoryState()
    if db_state:
        state.stability = db_state.stability
        state.difficulty = db_state.difficulty
        state.retrievability = db_state.retrievability
    return state


def _save_memory_state(
    db: Session,
    card_id: int,
    user_id: int,
    state: MemoryState,
    next_review_date: datetime,
    interval_days: float,
):
    """Persist updated FSRS state to the database."""
    db_state = db.query(CardMemoryState).filter_by(card_id=card_id).first()
    if not db_state:
        db_state = CardMemoryState(card_id=card_id, user_id=user_id)
        db.add(db_state)

    db_state.stability = state.stability
    db_state.difficulty = state.difficulty
    db_state.retrievability = state.retrievability
    db_state.next_review_date = next_review_date
    db_state.review_count = (db_state.review_count or 0) + 1
    db_state.last_reviewed_at = datetime.utcnow()
    db.commit()


def init_card_memory(db: Session, card_id: int, user_id: int):
    """Create a fresh memory state for a newly saved card."""
    existing = db.query(CardMemoryState).filter_by(card_id=card_id).first()
    if existing:
        return
    state = _scheduler.init_memory_state()
    db_state = CardMemoryState(
        card_id=card_id,
        user_id=user_id,
        stability=state.stability,
        difficulty=state.difficulty,
        retrievability=state.retrievability,
        next_review_date=None,  # None = due immediately (new card)
        review_count=0,
    )
    db.add(db_state)
    db.commit()


def _build_card_dict(card: Card, ms: CardMemoryState, now: datetime) -> Dict:
    """Build a card dict from a Card + CardMemoryState."""
    elapsed = 0.0
    if ms.last_reviewed_at:
        elapsed = (now - ms.last_reviewed_at).total_seconds() / 86400

    retrievability = (
        _scheduler.calculate_retrievability(ms.stability, elapsed)
        if ms.stability > 0
        else 0.0
    )

    return {
        "card_id": card.id,
        "card_type": card.card_type,
        "front": card.front,
        "hint": card.hint,
        "back": card.back,
        "options": card.options,
        "correct_option": card.correct_option,
        "explanation": card.explanation,
        "subject": card.subject,
        "topic": card.topic,
        "concept": card.concept,
        "retrievability": round(retrievability, 3),
        "review_count": ms.review_count or 0,
    }


def get_due_cards(db: Session, user_id: int, as_of: datetime = None) -> List[Dict]:
    """
    Return cards due for review.
    Separate limits: up to NEW_CARDS_PER_DAY new cards + up to REVIEW_CARDS_LIMIT reviews.
    Reviews are prioritized over new cards (most overdue first).
    """
    now = as_of or datetime.utcnow()

    # New cards (never reviewed — next_review_date is NULL)
    new_states = (
        db.query(CardMemoryState)
        .filter(
            CardMemoryState.user_id == user_id,
            CardMemoryState.next_review_date == None,  # noqa: E711
        )
        .all()
    )

    # Overdue review cards (already seen at least once)
    due_states = (
        db.query(CardMemoryState)
        .filter(
            CardMemoryState.user_id == user_id,
            CardMemoryState.next_review_date <= now,
            CardMemoryState.next_review_date != None,  # noqa: E711
        )
        .order_by(CardMemoryState.next_review_date.asc())
        .all()
    )

    # Apply separate limits: reviews first (no cap practically), then new cards capped
    capped_reviews = due_states[:REVIEW_CARDS_LIMIT]
    capped_new = new_states[:NEW_CARDS_PER_DAY]

    # Reviews first, then new cards
    all_states = capped_reviews + capped_new

    result = []
    for ms in all_states:
        card = db.query(Card).filter_by(id=ms.card_id).first()
        if not card:
            continue
        result.append(_build_card_dict(card, ms, now))

    return result


def get_sprint_cards(db: Session, user_id: int, threshold: float = 0.7) -> List[Dict]:
    """
    Exam Sprint mode: return ALL cards with retrievability below threshold,
    even if they aren't due yet. Sorted by worst retention first.
    This lets students revise at-risk cards before an exam.
    """
    now = datetime.utcnow()

    # Get all memory states for this user (excluding never-reviewed)
    all_states = (
        db.query(CardMemoryState)
        .filter(
            CardMemoryState.user_id == user_id,
            CardMemoryState.last_reviewed_at != None,  # noqa: E711
        )
        .all()
    )

    at_risk = []
    for ms in all_states:
        elapsed = (now - ms.last_reviewed_at).total_seconds() / 86400 if ms.last_reviewed_at else 0
        r = _scheduler.calculate_retrievability(ms.stability, elapsed) if ms.stability > 0 else 0.0

        if r < threshold:
            card = db.query(Card).filter_by(id=ms.card_id).first()
            if card:
                card_dict = _build_card_dict(card, ms, now)
                at_risk.append((r, card_dict))

    # Sort by worst retention first
    at_risk.sort(key=lambda x: x[0])

    return [card_dict for _, card_dict in at_risk[:REVIEW_CARDS_LIMIT]]


def process_review(
    db: Session,
    card_id: int,
    user_id: int,
    rating: str,
    response_time_ms: int = 5000,
) -> Dict:
    """
    Process a review rating for a card.
    Updates FSRS state in DB, logs the review.
    Returns next_review_date and updated stats.
    """
    ms = db.query(CardMemoryState).filter_by(card_id=card_id).first()
    if not ms:
        # Safety: create fresh state if missing
        init_card_memory(db, card_id, user_id)
        ms = db.query(CardMemoryState).filter_by(card_id=card_id).first()

    now = datetime.utcnow()
    elapsed_days = 0.0
    if ms.last_reviewed_at:
        elapsed_days = (now - ms.last_reviewed_at).total_seconds() / 86400

    state = _load_memory_state(ms)

    # confidence is always 3 (middle) — we infer difficulty from rating instead
    new_state = _scheduler.update_states(
        state, elapsed_days, rating, response_time_ms, confidence=3
    )
    interval_days, next_date = _scheduler.schedule_next_review(new_state)

    _save_memory_state(db, card_id, user_id, new_state, next_date, interval_days)

    # Log the review
    log = ReviewLog(
        card_id=card_id,
        user_id=user_id,
        rating=rating,
        response_time_ms=response_time_ms,
        stability_after=new_state.stability,
        difficulty_after=new_state.difficulty,
        interval_days=interval_days,
        reviewed_at=now,
    )
    db.add(log)
    db.commit()

    return {
        "card_id": card_id,
        "next_review_date": next_date,
        "interval_days": round(interval_days, 1),
        "stability": round(new_state.stability, 3),
        "message": _interval_message(interval_days),
    }


def _interval_message(days: float) -> str:
    if days < 1.5:
        return "See you tomorrow."
    if days < 7:
        return f"Next review in {int(days)} days."
    if days < 30:
        return f"Next review in {int(days)} days. Memory is solidifying."
    return f"Next review in {int(days)} days. Strong memory!"


