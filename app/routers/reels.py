"""
Reels API endpoints.

Provides:
  - POST /reels  — submit a reel URL for background processing (202 Accepted)
  - GET  /reels  — list all reels, newest first
  - GET  /reels/{reel_id} — get a single reel's current status and data
"""

from fastapi import APIRouter, BackgroundTasks, HTTPException
from pydantic import BaseModel

from app.database import get_db
from app.pipeline.downloader import validate_instagram_url, normalize_instagram_url
from app.pipeline.runner import run_pipeline

router = APIRouter(prefix="/reels", tags=["reels"])


class ReelSubmission(BaseModel):
    """Request body for POST /reels."""

    url: str


@router.post("", status_code=202)
async def submit_reel(submission: ReelSubmission, background_tasks: BackgroundTasks):
    """Submit an Instagram reel URL for processing.

    Returns 202 Accepted with the new reel ID and queued status.
    Returns 200 with existing reel data if the URL was already submitted.
    Returns 400 if the URL is not a valid Instagram reel URL.
    """
    # Validate URL format
    if not validate_instagram_url(submission.url):
        raise HTTPException(
            status_code=400,
            detail=(
                "Invalid Instagram reel URL. "
                "Expected format: https://www.instagram.com/reel/SHORTCODE/"
            ),
        )

    # Normalize URL to canonical form (strips query params, unifies /p/ /reels/ to /reel/)
    url = normalize_instagram_url(submission.url)

    db = await get_db()

    # Check for duplicate — return existing reel instead of creating a new one
    async with db.execute("SELECT id, status FROM reels WHERE url = ?", (url,)) as cursor:
        existing = await cursor.fetchone()

    if existing is not None:
        return {"id": existing["id"], "status": existing["status"], "duplicate": True}

    # Insert new reel row with 'queued' status
    async with db.execute(
        "INSERT INTO reels (url, status) VALUES (?, 'queued')", (url,)
    ) as cursor:
        reel_id = cursor.lastrowid

    await db.commit()

    # Fire background pipeline — non-blocking, returns immediately
    background_tasks.add_task(run_pipeline, reel_id, url)

    return {"id": reel_id, "status": "queued"}


@router.get("/{reel_id}")
async def get_reel(reel_id: int):
    """Return current status and data for a single reel.

    Returns 404 if the reel ID does not exist.
    """
    db = await get_db()

    async with db.execute("SELECT * FROM reels WHERE id = ?", (reel_id,)) as cursor:
        row = await cursor.fetchone()

    if row is None:
        raise HTTPException(status_code=404, detail="Reel not found")

    return dict(row)


@router.get("")
async def list_reels():
    """Return all reels ordered by most recently created first."""
    db = await get_db()

    async with db.execute("SELECT * FROM reels ORDER BY created_at DESC") as cursor:
        rows = await cursor.fetchall()

    return {"reels": [dict(row) for row in rows]}
