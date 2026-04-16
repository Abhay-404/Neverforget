import os
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from fastapi.middleware.cors import CORSMiddleware

from database import engine
from models import Base
from routers import auth, ingest, session, dashboard, cards

# Create all tables on startup
Base.metadata.create_all(bind=engine)

app = FastAPI(
    title="NeverForget — UPSC Revision OS",
    description="Spaced repetition revision system for UPSC students",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# API routes
app.include_router(auth.router)
app.include_router(ingest.router)
app.include_router(session.router)
app.include_router(dashboard.router)
app.include_router(cards.router)

# Serve frontend static files
static_dir = os.path.join(os.path.dirname(__file__), "static")
if os.path.exists(static_dir):
    app.mount("/static", StaticFiles(directory=static_dir), name="static")


@app.get("/")
def root():
    index = os.path.join(static_dir, "index.html")
    if os.path.exists(index):
        return FileResponse(index)
    return {"message": "NeverForget API is running. Visit /docs for API reference."}


@app.get("/add")
def add_page():
    return FileResponse(os.path.join(static_dir, "ingest.html"))


@app.get("/study")
def study_page():
    return FileResponse(os.path.join(static_dir, "session.html"))


@app.get("/cards")
def cards_page():
    return FileResponse(os.path.join(static_dir, "cards.html"))


@app.get("/login")
def login_page():
    return FileResponse(os.path.join(static_dir, "login.html"))
