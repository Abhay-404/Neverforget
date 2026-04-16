"""
Streak Service — updates and reads user streak data on every review.
"""
from datetime import date, timedelta
from sqlalchemy.orm import Session
from models import UserStreak


def get_or_create_streak(db: Session, user_id: int) -> UserStreak:
    """Get streak record for user, creating one if it doesn't exist."""
    streak = db.query(UserStreak).filter_by(user_id=user_id).first()
    if not streak:
        streak = UserStreak(user_id=user_id)
        db.add(streak)
        db.flush()
    return streak


def record_review_activity(db: Session, user_id: int) -> UserStreak:
    """
    Call this after every card review. Updates streak counters.
    Handles: same-day reviews, next-day continuation, gap = streak reset.
    """
    streak = get_or_create_streak(db, user_id)
    today = date.today()

    # Already counted today — just bump reviews_today
    if streak.last_review_date == today:
        streak.reviews_today += 1
        return streak

    # First review ever or continuing/resetting streak
    if streak.last_review_date is None:
        # Brand new user
        streak.current_streak = 1
        streak.total_review_days = 1
    elif streak.last_review_date == today - timedelta(days=1):
        # Consecutive day — extend streak
        streak.current_streak += 1
        streak.total_review_days += 1
    else:
        # Gap — reset streak
        streak.current_streak = 1
        streak.total_review_days += 1

    # Update longest streak if current is better
    if streak.current_streak > streak.longest_streak:
        streak.longest_streak = streak.current_streak

    streak.last_review_date = today
    streak.reviews_today = 1
    streak.today_date = today

    return streak


def get_streak_info(db: Session, user_id: int) -> dict:
    """Read streak data for dashboard. Adjusts if today has no reviews yet."""
    streak = get_or_create_streak(db, user_id)
    today = date.today()

    current = streak.current_streak
    reviews_today = streak.reviews_today

    # If last review was before yesterday, streak is broken (but not yet recorded)
    if streak.last_review_date and streak.last_review_date < today - timedelta(days=1):
        current = 0

    # If today_date is stale, reset reviews_today for display
    if streak.today_date != today:
        reviews_today = 0

    return {
        "current_streak": current,
        "longest_streak": streak.longest_streak,
        "total_review_days": streak.total_review_days,
        "reviews_today": reviews_today,
    }
