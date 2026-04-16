from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from database import get_db
from models import Note, Card, User
from schemas import (
    IngestTextRequest, IngestURLRequest, IngestYouTubeRequest,
    IngestPreviewResponse, CardPreview, GenerateMoreRequest,
    SaveCardsRequest, SaveCardsResponse,
)
from services.ai_service import (
    classify_content, generate_cards,
    scrape_url, process_youtube_video,
)
from services.fsrs_service import init_card_memory
from services.auth_service import get_current_user

router = APIRouter(prefix="/ingest", tags=["ingest"])


def _build_preview(text: str, source_type: str) -> IngestPreviewResponse:
    classification = classify_content(text)
    subject = classification["subject"]
    topic = classification["topic"]
    concept = classification["concept"]

    raw_cards = generate_cards(text, subject, topic, concept)

    previews: list[CardPreview] = []

    for fc in raw_cards.get("flashcards", []):
        previews.append(CardPreview(
            card_type="flashcard",
            front=fc.get("front", ""),
            hint=fc.get("hint"),
            back=fc.get("back", ""),
        ))

    for mcq in raw_cards.get("mcqs", []):
        previews.append(CardPreview(
            card_type="mcq",
            front=mcq.get("question", ""),
            back=mcq.get("options", {}).get(mcq.get("correct_option", "A"), ""),
            options=mcq.get("options"),
            correct_option=mcq.get("correct_option"),
            explanation=mcq.get("explanation"),
        ))

    return IngestPreviewResponse(
        subject=subject,
        topic=topic,
        concept=concept,
        source_type=source_type,
        cards=previews,
    )


@router.post("/text/preview", response_model=IngestPreviewResponse)
def preview_text(req: IngestTextRequest, user: User = Depends(get_current_user)):
    if len(req.content.strip()) < 20:
        raise HTTPException(400, "Content too short. Paste at least a few sentences.")
    return _build_preview(req.content, "text")


@router.post("/url/preview", response_model=IngestPreviewResponse)
def preview_url(req: IngestURLRequest, user: User = Depends(get_current_user)):
    try:
        text = scrape_url(req.url)
    except Exception as e:
        raise HTTPException(400, f"Could not fetch URL: {e}")
    return _build_preview(text, "url")


@router.post("/youtube/preview", response_model=IngestPreviewResponse)
def preview_youtube(req: IngestYouTubeRequest, user: User = Depends(get_current_user)):
    try:
        result = process_youtube_video(req.url)
    except Exception as e:
        raise HTTPException(400, f"Could not process YouTube video: {e}")

    previews: list[CardPreview] = []

    for fc in result.get("flashcards", []):
        previews.append(CardPreview(
            card_type="flashcard",
            front=fc.get("front", ""),
            hint=fc.get("hint"),
            back=fc.get("back", ""),
        ))

    for mcq in result.get("mcqs", []):
        previews.append(CardPreview(
            card_type="mcq",
            front=mcq.get("question", ""),
            back=mcq.get("options", {}).get(mcq.get("correct_option", "A"), ""),
            options=mcq.get("options"),
            correct_option=mcq.get("correct_option"),
            explanation=mcq.get("explanation"),
        ))

    video_id = result.get("video_id")
    return IngestPreviewResponse(
        subject=result["subject"],
        topic=result["topic"],
        concept=result["concept"],
        source_type="youtube",
        cards=previews,
        video_id=video_id,
        video_title=result.get("video_title"),
        video_thumbnail=f"https://i.ytimg.com/vi/{video_id}/hqdefault.jpg" if video_id else None,
        content_source=result.get("content_source"),
    )


@router.post("/generate-more", response_model=IngestPreviewResponse)
def generate_more_cards(req: GenerateMoreRequest, user: User = Depends(get_current_user)):
    """Generate additional cards from the same content, avoiding duplicates."""
    if len(req.content.strip()) < 20:
        raise HTTPException(400, "Content too short.")

    raw_cards = generate_cards(
        req.content, req.subject, req.topic, req.concept,
        existing_questions=req.existing_questions,
    )

    previews: list[CardPreview] = []
    for fc in raw_cards.get("flashcards", []):
        previews.append(CardPreview(
            card_type="flashcard",
            front=fc.get("front", ""),
            hint=fc.get("hint"),
            back=fc.get("back", ""),
        ))
    for mcq in raw_cards.get("mcqs", []):
        previews.append(CardPreview(
            card_type="mcq",
            front=mcq.get("question", ""),
            back=mcq.get("options", {}).get(mcq.get("correct_option", "A"), ""),
            options=mcq.get("options"),
            correct_option=mcq.get("correct_option"),
            explanation=mcq.get("explanation"),
        ))

    return IngestPreviewResponse(
        subject=req.subject,
        topic=req.topic,
        concept=req.concept,
        source_type="more",
        cards=previews,
    )


@router.post("/save", response_model=SaveCardsResponse)
def save_cards(req: SaveCardsRequest, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if not req.cards:
        raise HTTPException(400, "No cards to save.")

    note = Note(
        user_id=user.id,
        subject=req.subject,
        topic=req.topic,
        concept=req.concept,
        raw_content=req.raw_content,
        source_type=req.source_type,
        source_url=req.source_url,
    )
    db.add(note)
    db.flush()

    saved = 0
    for c in req.cards:
        card = Card(
            note_id=note.id,
            user_id=user.id,
            card_type=c.card_type,
            front=c.front,
            hint=c.hint,
            back=c.back,
            options=c.options,
            correct_option=c.correct_option,
            explanation=c.explanation,
            subject=req.subject,
            topic=req.topic,
            concept=req.concept,
            ai_generated=True,
            verified=False,
        )
        db.add(card)
        db.flush()
        init_card_memory(db, card.id, user.id)
        saved += 1

    db.commit()

    return SaveCardsResponse(
        note_id=note.id,
        cards_saved=saved,
        message=f"{saved} cards saved and scheduled for revision.",
    )
