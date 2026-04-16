from datetime import datetime, date as date_type
from sqlalchemy import (
    Column, Integer, String, Text, Float, Boolean,
    DateTime, Date, ForeignKey, JSON
)
from sqlalchemy.orm import relationship
from database import Base


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    email = Column(String, unique=True, nullable=False, index=True)
    password_hash = Column(String, nullable=False)
    name = Column(String, default="Student")
    exam_date = Column(Date, nullable=True)
    exam_name = Column(String, default="UPSC Prelims")
    created_at = Column(DateTime, default=datetime.utcnow)

    notes = relationship("Note", back_populates="user")
    cards = relationship("Card", back_populates="user")


class Note(Base):
    __tablename__ = "notes"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    subject = Column(String, nullable=False)   # from UPSC syllabus tree (fixed)
    topic = Column(String, nullable=False)     # from UPSC syllabus tree (fixed)
    concept = Column(String, nullable=False)   # AI-generated short label
    raw_content = Column(Text, nullable=False)
    source_type = Column(String, default="text")  # "text", "url", "youtube"
    source_url = Column(String, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    user = relationship("User", back_populates="notes")
    cards = relationship("Card", back_populates="note")


class Card(Base):
    __tablename__ = "cards"

    id = Column(Integer, primary_key=True, index=True)
    note_id = Column(Integer, ForeignKey("notes.id"), nullable=False)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    card_type = Column(String, nullable=False)   # "flashcard" or "mcq"

    # Flashcard fields
    front = Column(Text, nullable=False)         # question
    hint = Column(Text, nullable=True)           # hint (flashcards only)
    back = Column(Text, nullable=False)          # answer

    # MCQ fields
    options = Column(JSON, nullable=True)        # {"A": "...", "B": "...", "C": "...", "D": "..."}
    correct_option = Column(String, nullable=True)  # "A", "B", "C", or "D"
    explanation = Column(Text, nullable=True)

    # Classification
    subject = Column(String, nullable=False)
    topic = Column(String, nullable=False)
    concept = Column(String, nullable=False)

    ai_generated = Column(Boolean, default=True)
    verified = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.utcnow)

    user = relationship("User", back_populates="cards")
    note = relationship("Note", back_populates="cards")
    memory_state = relationship("CardMemoryState", back_populates="card", uselist=False)
    review_logs = relationship("ReviewLog", back_populates="card")


class CardMemoryState(Base):
    __tablename__ = "card_memory_states"

    id = Column(Integer, primary_key=True, index=True)
    card_id = Column(Integer, ForeignKey("cards.id"), unique=True, nullable=False)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    stability = Column(Float, default=0.0)
    difficulty = Column(Float, default=0.3)
    retrievability = Column(Float, default=0.0)
    next_review_date = Column(DateTime, nullable=True)  # None = due now (new card)
    review_count = Column(Integer, default=0)
    last_reviewed_at = Column(DateTime, nullable=True)

    card = relationship("Card", back_populates="memory_state")


class ReviewLog(Base):
    __tablename__ = "review_logs"

    id = Column(Integer, primary_key=True, index=True)
    card_id = Column(Integer, ForeignKey("cards.id"), nullable=False)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    rating = Column(String, nullable=False)       # "again", "hard", "good", "easy"
    response_time_ms = Column(Integer, default=5000)
    stability_after = Column(Float)
    difficulty_after = Column(Float)
    interval_days = Column(Float)
    reviewed_at = Column(DateTime, default=datetime.utcnow)

    card = relationship("Card", back_populates="review_logs")


class UserStreak(Base):
    __tablename__ = "user_streaks"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), unique=True, nullable=False)
    current_streak = Column(Integer, default=0)
    longest_streak = Column(Integer, default=0)
    last_review_date = Column(Date, nullable=True)       # last calendar date with a review
    total_review_days = Column(Integer, default=0)        # lifetime count of days studied
    reviews_today = Column(Integer, default=0)            # cards reviewed today
    today_date = Column(Date, nullable=True)              # tracks which "today" reviews_today refers to

    user = relationship("User")
