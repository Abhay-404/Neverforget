from datetime import date, datetime, timedelta
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func
from sqlalchemy.orm import Session

from database import get_db
from models import User, Card, CardMemoryState, ReviewLog
from schemas import DashboardResponse, SubjectCoverage, UserCreate, UserOut
from services.ai_service import UPSC_SYLLABUS
from services.fsrs_service import _scheduler
from services.auth_service import get_current_user
from services.streak_service import get_streak_info

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


@router.post("/user", response_model=UserOut)
def update_user_settings(req: UserCreate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Update exam date / name for the logged-in user."""
    user.name = req.name
    user.exam_date = req.exam_date
    user.exam_name = req.exam_name
    db.commit()
    db.refresh(user)
    return user


@router.get("/user", response_model=UserOut)
def get_user(user: User = Depends(get_current_user)):
    return user


@router.get("/", response_model=DashboardResponse)
def get_dashboard(
    user: User = Depends(get_current_user),
    simulate_date: Optional[str] = Query(None, description="Simulate a future date (YYYY-MM-DD)"),
    db: Session = Depends(get_db),
):
    """Full dashboard data. Pass simulate_date=YYYY-MM-DD to preview a future date."""

    # Use simulated date or today
    if simulate_date:
        try:
            sim_date = date.fromisoformat(simulate_date)
            sim_now = datetime.combine(sim_date, datetime.min.time())
        except ValueError:
            sim_date = date.today()
            sim_now = datetime.utcnow()
    else:
        sim_date = date.today()
        sim_now = datetime.utcnow()

    # Days to exam
    days_to_exam: int | None = None
    if user.exam_date:
        delta = user.exam_date - sim_date
        days_to_exam = max(0, delta.days)

    # Overall retention stats
    stats = _get_retention_stats_at(db, user.id, sim_now)
    total_cards = stats["total_cards"]
    avg_retention = stats["avg_retention"]
    cards_at_risk = stats["cards_at_risk"]
    due_today = stats["due_today"] + stats["new_cards"]
    new_cards = stats["new_cards"]
    est_minutes = max(1, round(due_today * 1.1))

    # Streak from persistent table (fallback to computed for backward compat)
    streak_data = get_streak_info(db, user.id)
    streak = streak_data["current_streak"]
    # If persistent streak is 0 but logs exist, bootstrap from logs (one-time migration)
    if streak == 0 and not simulate_date:
        computed = _calculate_streak(db, user.id, sim_date)
        if computed > streak:
            streak = computed

    # Subject-wise coverage
    subject_coverage = _build_subject_coverage(db, user.id, sim_now)

    return DashboardResponse(
        user=UserOut(
            id=user.id,
            name=user.name,
            exam_date=user.exam_date,
            exam_name=user.exam_name or "UPSC Prelims",
        ),
        days_to_exam=days_to_exam,
        total_cards=total_cards,
        due_today=due_today,
        new_cards=new_cards,
        cards_at_risk=cards_at_risk,
        retention_rate=round(avg_retention * 100, 1),
        streak_days=streak,
        longest_streak=streak_data["longest_streak"],
        total_review_days=streak_data["total_review_days"],
        reviews_today=streak_data["reviews_today"],
        estimated_session_minutes=est_minutes,
        subject_coverage=subject_coverage,
    )


def _get_retention_stats_at(db: Session, user_id: int, now: datetime) -> dict:
    """Compute retention stats as if the current time is `now`."""
    states = db.query(CardMemoryState).filter_by(user_id=user_id).all()

    if not states:
        return {"total_cards": 0, "avg_retention": 0.0, "cards_at_risk": 0, "due_today": 0, "new_cards": 0}

    retentions = []
    at_risk = 0
    due_today = 0
    new_cards = 0

    for ms in states:
        elapsed = 0.0
        if ms.last_reviewed_at:
            elapsed = (now - ms.last_reviewed_at).total_seconds() / 86400

        r = _scheduler.calculate_retrievability(ms.stability, elapsed) if ms.stability > 0 else 0.0
        retentions.append(r)

        if ms.next_review_date is None:
            new_cards += 1
        else:
            if ms.next_review_date <= now:
                due_today += 1
            # Only flag as at-risk if card is overdue AND retrievability is low
            if ms.next_review_date <= now and r < 0.6:
                at_risk += 1

    avg = sum(retentions) / len(retentions) if retentions else 0.0
    return {
        "total_cards": len(states),
        "avg_retention": round(avg, 3),
        "cards_at_risk": at_risk,
        "due_today": due_today,
        "new_cards": new_cards,
    }


def _build_subject_coverage(db: Session, user_id: int, now: datetime = None) -> List[SubjectCoverage]:
    if now is None:
        now = datetime.utcnow()
    coverage = []

    for subject in UPSC_SYLLABUS:
        cards = db.query(Card).filter_by(user_id=user_id, subject=subject).all()
        if not cards:
            coverage.append(SubjectCoverage(
                subject=subject,
                total_cards=0,
                retention_pct=0.0,
                status="critical",
            ))
            continue

        retentions = []
        for card in cards:
            ms = card.memory_state
            if not ms:
                retentions.append(0.0)
                continue
            elapsed = 0.0
            if ms.last_reviewed_at:
                elapsed = (now - ms.last_reviewed_at).total_seconds() / 86400
            r = (
                _scheduler.calculate_retrievability(ms.stability, elapsed)
                if ms.stability > 0
                else 0.0
            )
            retentions.append(r)

        avg_r = sum(retentions) / len(retentions) if retentions else 0.0
        pct = round(avg_r * 100, 1)

        if pct >= 80:
            status = "strong"
        elif pct >= 60:
            status = "on_track"
        elif pct >= 40:
            status = "behind"
        else:
            status = "critical"

        coverage.append(SubjectCoverage(
            subject=subject,
            total_cards=len(cards),
            retention_pct=pct,
            status=status,
        ))

    return coverage


def _calculate_streak(db: Session, user_id: int, as_of: date = None) -> int:
    """Count consecutive calendar days with at least one review."""
    logs = (
        db.query(func.date(ReviewLog.reviewed_at).label("review_date"))
        .filter_by(user_id=user_id)
        .distinct()
        .order_by(func.date(ReviewLog.reviewed_at).desc())
        .all()
    )

    if not logs:
        return 0

    streak = 0
    check = as_of or date.today()
    for (log_date,) in logs:
        if isinstance(log_date, str):
            log_date = date.fromisoformat(log_date)
        if log_date == check:
            streak += 1
            check -= timedelta(days=1)
        else:
            break

    return streak
