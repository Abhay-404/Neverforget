"""
AI Service — classifies content into UPSC syllabus and generates study cards.
Uses Gemini for all generation. Does NOT depend on the old app.py.
"""
import os
import json
import re
from typing import List, Dict, Optional
import google.generativeai as genai
from dotenv import load_dotenv

load_dotenv()
genai.configure(api_key=os.getenv("GEMINI_API_KEY"))

# ── UPSC Syllabus Tree (hardcoded — never let AI invent subjects/topics) ──────
UPSC_SYLLABUS: Dict[str, List[str]] = {
    "History & Culture": [
        "Ancient India",
        "Medieval India",
        "Modern India (1757-1947)",
        "World History",
        "Art & Culture",
    ],
    "Geography": [
        "Physical Geography",
        "Indian Geography",
        "World Geography",
        "Economic Geography",
    ],
    "Polity & Governance": [
        "Constitution & Amendments",
        "Parliament & State Legislature",
        "Judiciary",
        "Federalism",
        "Panchayati Raj",
        "Rights & Issues",
    ],
    "Economy": [
        "Indian Economy Basics",
        "Banking & Finance",
        "Agriculture",
        "Poverty & Planning",
        "International Trade",
    ],
    "Environment & Ecology": [
        "Biodiversity",
        "Climate Change",
        "Conservation & Protected Areas",
        "Environmental Laws & Agreements",
    ],
    "Science & Technology": [
        "Space Technology",
        "Defence Technology",
        "Biotechnology",
        "IT & Computers",
    ],
    "Current Affairs": [
        "Government Schemes",
        "National Events",
        "International Events",
        "Awards & Persons",
    ],
}

_SYLLABUS_JSON = json.dumps(UPSC_SYLLABUS, indent=2)

# ── Generation config ─────────────────────────────────────────────────────────
_JSON_CONFIG = {
    "temperature": 0.2,
    "top_p": 0.95,
    "max_output_tokens": 8192,
    "response_mime_type": "application/json",
}

# ── Prompts ───────────────────────────────────────────────────────────────────
_CLASSIFY_PROMPT = f"""You are a UPSC content classifier.

UPSC SYLLABUS TREE (use ONLY these exact values):
{_SYLLABUS_JSON}

Given the content text, return a JSON object with:
- "subject": one of the exact subject names above
- "topic": one of the exact topic names under that subject
- "concept": a 3-6 word label describing the specific idea in this content

Respond ONLY with the JSON object, nothing else.
"""

def _build_card_gen_prompt(num_flashcards: int, num_mcqs: int, existing_questions: list[str] = None) -> str:
    """Build the card generation system prompt with dynamic counts and dedup."""
    dedup_section = ""
    if existing_questions:
        questions_list = "\n".join(f"- {q}" for q in existing_questions)
        dedup_section = (
            f"\n\nIMPORTANT — These questions already exist. Do NOT repeat or rephrase them. "
            f"Generate completely NEW questions covering DIFFERENT aspects of the content:\n{questions_list}\n"
        )

    return f"""You are a UPSC study card generator. Given content, subject, and topic,
generate high-quality UPSC-level study cards for active recall.

Generate:
- {num_flashcards} flashcards with front (question), hint, back (concise answer 2-3 sentences)
- {num_mcqs} MCQs in UPSC exam pattern with 4 options, correct_option (A/B/C/D), and explanation
{dedup_section}
Rules:
- Be factually accurate. UPSC students depend on this.
- Questions should require analytical thinking, not just recall.
- MCQ options should be plausible distractors.
- Back/explanation should be substantive.
- Cover different aspects and angles of the content. Avoid redundancy.

Respond ONLY with this JSON structure:
{{
  "flashcards": [
    {{"front": "...", "hint": "...", "back": "..."}}
  ],
  "mcqs": [
    {{
      "question": "...",
      "options": {{"A": "...", "B": "...", "C": "...", "D": "..."}},
      "correct_option": "A",
      "explanation": "..."
    }}
  ]
}}
"""


def _scale_card_counts(text_length: int) -> tuple[int, int]:
    """Return (num_flashcards, num_mcqs) based on content length."""
    if text_length < 800:
        return 3, 2
    elif text_length < 2000:
        return 5, 3
    elif text_length < 4000:
        return 8, 5
    else:
        return 12, 6


def _clean_json(text: str) -> str:
    """Strip markdown code fences if model wraps response in them."""
    text = text.strip()
    text = re.sub(r"^```(?:json)?\s*", "", text)
    text = re.sub(r"\s*```$", "", text)
    return text.strip()


def classify_content(text: str) -> Dict[str, str]:
    """
    Classify raw text into UPSC subject/topic/concept.
    Returns {"subject": ..., "topic": ..., "concept": ...}
    Falls back to "Current Affairs > National Events" on failure.
    """
    model = genai.GenerativeModel(
        model_name="gemini-3-flash-preview",
        generation_config=_JSON_CONFIG,
        system_instruction=_CLASSIFY_PROMPT,
    )
    try:
        response = model.generate_content(f"Content:\n{text[:3000]}")
        result = json.loads(_clean_json(response.text))

        # Validate against syllabus tree
        subject = result.get("subject", "")
        topic = result.get("topic", "")
        concept = result.get("concept", "General Concepts")

        if subject not in UPSC_SYLLABUS:
            subject = "Current Affairs"
        if topic not in UPSC_SYLLABUS[subject]:
            topic = UPSC_SYLLABUS[subject][0]

        return {"subject": subject, "topic": topic, "concept": concept}
    except Exception as e:
        print(f"[AI] classify_content failed: {e}")
        return {
            "subject": "Current Affairs",
            "topic": "National Events",
            "concept": "Unclassified Content",
        }


def generate_cards(
    text: str, subject: str, topic: str, concept: str,
    existing_questions: list[str] = None,
) -> Dict[str, list]:
    """
    Generate flashcards and MCQs from content text.
    Card count scales with content length.
    Pass existing_questions to avoid duplicates when generating more.
    Returns {"flashcards": [...], "mcqs": [...]}
    """
    num_fc, num_mcq = _scale_card_counts(len(text))
    system_prompt = _build_card_gen_prompt(num_fc, num_mcq, existing_questions)

    model = genai.GenerativeModel(
        model_name="gemini-3-flash-preview",
        generation_config=_JSON_CONFIG,
        system_instruction=system_prompt,
    )
    prompt = (
        f"Subject: {subject}\n"
        f"Topic: {topic}\n"
        f"Concept: {concept}\n\n"
        f"Content:\n{text[:6000]}"
    )
    try:
        response = model.generate_content(prompt)
        result = json.loads(_clean_json(response.text))
        return {
            "flashcards": result.get("flashcards", []),
            "mcqs": result.get("mcqs", []),
        }
    except Exception as e:
        print(f"[AI] generate_cards failed: {e}")
        raise RuntimeError(f"Card generation failed: {e}")


def scrape_url(url: str) -> str:
    """Fetch a webpage and return clean text content."""
    import requests
    from bs4 import BeautifulSoup

    headers = {"User-Agent": "Mozilla/5.0 (compatible; NeverForget/1.0)"}
    resp = requests.get(url, headers=headers, timeout=15)
    resp.raise_for_status()

    soup = BeautifulSoup(resp.text, "html.parser")

    # Remove boilerplate tags
    for tag in soup(["script", "style", "nav", "header", "footer", "aside", "form"]):
        tag.decompose()

    text = soup.get_text(separator="\n")
    # Collapse excessive whitespace
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    return "\n".join(lines)[:6000]


def _extract_video_id(url: str) -> str:
    """Extract video ID from various YouTube URL formats."""
    patterns = [
        r'(?:v=|/v/|youtu\.be/)([a-zA-Z0-9_-]{11})',
        r'(?:embed/)([a-zA-Z0-9_-]{11})',
        r'(?:live/)([a-zA-Z0-9_-]{11})',
    ]
    for p in patterns:
        m = re.search(p, url)
        if m:
            return m.group(1)
    raise ValueError(f"Could not extract video ID from: {url}")


def _get_youtube_transcript(video_id: str) -> Optional[str]:
    """Try to get transcript using youtube-transcript-api v1.2+. Returns None if unavailable."""
    try:
        from youtube_transcript_api import YouTubeTranscriptApi

        ytt = YouTubeTranscriptApi()

        # Most UPSC lectures are in Hindi; try Hindi first, then English
        # Also try fetching any available transcript via list() as fallback
        try:
            transcript = ytt.fetch(video_id, languages=["hi", "en", "hi-Latn"])
        except Exception:
            # If specific languages fail, try whatever is available
            tlist = ytt.list(video_id)
            first_available = None
            for t in tlist:
                first_available = t
                break
            if first_available is None:
                return None
            transcript = ytt.fetch(video_id, languages=[first_available.language_code])

        text = " ".join(snippet.text for snippet in transcript)
        return text[:6000]
    except Exception as e:
        print(f"[AI] Transcript fetch failed: {e}")
        return None


def _get_youtube_metadata(video_id: str) -> Dict[str, str]:
    """Get video title and description from YouTube."""
    import requests as _requests

    title, description = "", ""

    # Get title via oEmbed
    try:
        oembed = _requests.get(
            f"https://www.youtube.com/oembed?url=https://www.youtube.com/watch?v={video_id}&format=json",
            timeout=10,
        ).json()
        title = oembed.get("title", "")
    except Exception:
        pass

    # Get description from page HTML
    try:
        resp = _requests.get(
            f"https://www.youtube.com/watch?v={video_id}",
            headers={"User-Agent": "Mozilla/5.0 (compatible; NeverForget/1.0)"},
            timeout=10,
        )
        m = re.search(r'var ytInitialPlayerResponse = ({.*?});', resp.text)
        if m:
            data = json.loads(m.group(1))
            description = data.get("videoDetails", {}).get("shortDescription", "")
    except Exception:
        pass

    return {"title": title, "description": description[:2000]}


def _download_youtube_audio(video_id: str) -> Optional[str]:
    """
    Download audio from YouTube video using yt-dlp.
    Returns path to the audio file, or None on failure.
    Uses lowest quality mp3 to minimize file size.
    """
    import tempfile
    import subprocess

    try:
        tmp_dir = tempfile.mkdtemp()
        output_path = os.path.join(tmp_dir, "audio.mp3")

        cmd = [
            "yt-dlp",
            "--extract-audio",
            "--audio-format", "mp3",
            "--audio-quality", "9",  # lowest quality (smaller file, still understandable)
            "--no-playlist",
            "--output", os.path.join(tmp_dir, "audio.%(ext)s"),
            f"https://www.youtube.com/watch?v={video_id}",
        ]

        result = subprocess.run(cmd, capture_output=True, text=True, timeout=300)

        if result.returncode == 0 and os.path.exists(output_path):
            size_mb = os.path.getsize(output_path) / (1024 * 1024)
            print(f"[AI] Downloaded audio: {size_mb:.1f} MB")

            # If file is too large (>20MB), trim it with ffmpeg to first 30 min
            if size_mb > 20:
                trimmed_path = os.path.join(tmp_dir, "audio_trimmed.mp3")
                trim_cmd = [
                    "ffmpeg", "-i", output_path,
                    "-t", "1800",  # 30 minutes
                    "-acodec", "libmp3lame", "-ab", "32k",
                    "-y", trimmed_path,
                ]
                trim_result = subprocess.run(trim_cmd, capture_output=True, text=True, timeout=60)
                if trim_result.returncode == 0 and os.path.exists(trimmed_path):
                    os.unlink(output_path)
                    os.rename(trimmed_path, output_path)
                    new_size = os.path.getsize(output_path) / (1024 * 1024)
                    print(f"[AI] Trimmed audio to: {new_size:.1f} MB")

            return output_path
        else:
            print(f"[AI] yt-dlp failed: {result.stderr[:500]}")
            return None
    except Exception as e:
        print(f"[AI] Audio download failed: {e}")
        return None


def _transcribe_with_gemini(audio_path: str, video_title: str = "") -> str:
    """Upload audio to Gemini File API and transcribe it."""
    import time

    print(f"[AI] Uploading audio to Gemini...")
    audio_file = genai.upload_file(audio_path, mime_type="audio/mp3")

    # Wait for file to be processed
    while audio_file.state.name == "PROCESSING":
        time.sleep(2)
        audio_file = genai.get_file(audio_file.name)

    if audio_file.state.name != "ACTIVE":
        raise RuntimeError(f"Audio file processing failed: {audio_file.state.name}")

    model = genai.GenerativeModel(model_name="gemini-3-flash-preview")

    prompt = (
        f"This is audio from a UPSC lecture video titled: \"{video_title}\"\n\n"
        "Listen to the audio and provide a detailed summary of ALL the key concepts, "
        "facts, dates, names, and important points discussed. "
        "Be thorough — students will use this to create revision flashcards. "
        "Write in clear English even if the audio is in Hindi or mixed language."
    )

    response = model.generate_content([prompt, audio_file])

    # Clean up uploaded file
    try:
        genai.delete_file(audio_file.name)
    except Exception:
        pass

    # Clean up local file
    try:
        os.unlink(audio_path)
        os.rmdir(os.path.dirname(audio_path))
    except Exception:
        pass

    return response.text


def process_youtube_video(url: str) -> Dict:
    """
    Process a YouTube video for card generation.
    Priority: transcript > audio transcription via Gemini > metadata fallback.
    """
    video_id = _extract_video_id(url)
    metadata = _get_youtube_metadata(video_id)
    video_title = metadata.get("title", "")

    # 1. Try transcript (fastest, most accurate)
    transcript = _get_youtube_transcript(video_id)
    content_source = "transcript"
    used_audio = False

    if transcript:
        print(f"[AI] YouTube {video_id}: using transcript, {len(transcript)} chars")
        content_text = f"Video Title: {video_title}\n\nTranscript:\n{transcript}"
    else:
        # 2. Try downloading audio and sending to Gemini
        print(f"[AI] YouTube {video_id}: no transcript, trying audio download...")
        audio_path = _download_youtube_audio(video_id)

        if audio_path:
            print(f"[AI] YouTube {video_id}: transcribing audio with Gemini...")
            content_text = _transcribe_with_gemini(audio_path, video_title)
            content_text = f"Video Title: {video_title}\n\nContent Summary:\n{content_text}"
            print(f"[AI] YouTube {video_id}: audio transcription done, {len(content_text)} chars")
            content_source = "audio"
            used_audio = True
        elif metadata["title"] or metadata["description"]:
            # 3. Last resort: metadata only
            print(f"[AI] YouTube {video_id}: using metadata fallback")
            content_text = (
                f"Video Title: {video_title}\n\n"
                f"Video Description:\n{metadata['description']}"
            )
            content_source = "metadata"
        else:
            raise RuntimeError("Could not extract any content from this YouTube video.")

    # Classify and generate cards
    classification = classify_content(content_text)
    subject = classification["subject"]
    topic = classification["topic"]
    concept = classification["concept"]

    raw_cards = generate_cards(content_text, subject, topic, concept)

    return {
        "subject": subject,
        "topic": topic,
        "concept": concept,
        "flashcards": raw_cards.get("flashcards", []),
        "mcqs": raw_cards.get("mcqs", []),
        "video_id": video_id,
        "video_title": video_title,
        "content_source": content_source,
    }
