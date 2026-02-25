"""
Pipeline runner — orchestrates download -> transcribe -> analyze stages.

Provides:
  - run_pipeline(): async orchestrator, called from BackgroundTasks
  - _update_status(): writes status and optional column updates to SQLite
  - _cleanup_temp_files(): removes temp files matching reel_{reel_id}.*
  - _semaphore: asyncio.Semaphore(2) — limits concurrent pipeline runs to 2
"""

import asyncio
import logging
import pathlib
import tempfile

from app.database import get_db
from app.pipeline.downloader import download_audio, DownloadError
from app.pipeline.transcriber import transcribe_audio
from app.pipeline.analyzer import analyze_transcript

logger = logging.getLogger("app.pipeline.runner")

# ---------------------------------------------------------------------------
# Concurrency control
# Per locked decision: at most 2 reels process concurrently.
# ---------------------------------------------------------------------------
_semaphore = asyncio.Semaphore(2)

# ---------------------------------------------------------------------------
# Allowed column names for dynamic UPDATE
# ---------------------------------------------------------------------------
_ALLOWED_KWARGS = frozenset(
    {"hook", "middle", "cta", "transcript", "error_msg", "failed_stage"}
)


async def _update_status(reel_id: int, status: str, **kwargs) -> None:
    """Update reel status in SQLite, optionally updating additional columns.

    Args:
        reel_id: Database row ID of the reel.
        status:  New status string (e.g. 'downloading', 'transcribing', 'done', 'failed').
        **kwargs: Additional column updates. Only known columns are allowed:
                  hook, middle, cta, transcript, error_msg, failed_stage.

    Builds a dynamic SET clause so callers do not need to pass None for
    unused columns — only columns with values are included.
    """
    # Filter kwargs to only allowed column names (safety guard)
    extra_columns = {k: v for k, v in kwargs.items() if k in _ALLOWED_KWARGS}

    # Build SET clause: always update status + updated_at, then any extras
    set_parts = ["status = ?", "updated_at = datetime('now')"]
    params: list = [status]

    for col, val in extra_columns.items():
        set_parts.append(f"{col} = ?")
        params.append(val)

    params.append(reel_id)
    sql = f"UPDATE reels SET {', '.join(set_parts)} WHERE id = ?"

    db = await get_db()
    await db.execute(sql, params)
    await db.commit()

    logger.info("Reel %d: status -> %s", reel_id, status)


def _cleanup_temp_files(reel_id: int) -> None:
    """Remove all temp files matching reel_{reel_id}.* in the system temp dir.

    Uses unlink(missing_ok=True) so missing files are silently ignored.
    Called on pipeline failure to avoid orphaned temp files.
    """
    tmp_dir = pathlib.Path(tempfile.gettempdir())
    for temp_file in tmp_dir.glob(f"reel_{reel_id}.*"):
        temp_file.unlink(missing_ok=True)
        logger.debug("Cleaned up temp file: %s", temp_file)


async def run_pipeline(reel_id: int, url: str) -> None:
    """Main pipeline orchestrator — called from FastAPI BackgroundTasks.

    Acquires a semaphore slot (max 2 concurrent runs) then sequences:
      Stage 1: Download audio via yt-dlp
      Stage 2: Transcribe audio via faster-whisper, delete audio file immediately
      Stage 3: Analyze transcript via Ollama
      Stage 4: Mark done with final results

    Status is written to SQLite at each stage boundary so the API can report
    live progress to polling clients.

    On any failure: sets status to 'failed' with a human-readable error_msg
    and cleans up temp files.
    """
    async with _semaphore:
        try:
            # ─── Stage 1: Download ─────────────────────────────────────────
            await _update_status(reel_id, "downloading")
            try:
                audio_path = await download_audio(url, reel_id)
            except DownloadError as e:
                await _update_status(
                    reel_id,
                    "failed",
                    error_msg=e.human_message,
                    failed_stage=e.failed_stage,
                )
                _cleanup_temp_files(reel_id)
                return

            # ─── Stage 2: Transcribe ───────────────────────────────────────
            await _update_status(reel_id, "transcribing")
            result = await transcribe_audio(str(audio_path))

            # Delete audio file immediately after transcription (saves disk space)
            audio_path.unlink(missing_ok=True)
            logger.debug("Deleted audio file after transcription: %s", audio_path)

            if result.hallucinated:
                await _update_status(
                    reel_id,
                    "failed",
                    error_msg="Transcription produced hallucinated output. Try a different reel.",
                    failed_stage="transcribing",
                )
                return

            # ─── Stage 3: Analyze ──────────────────────────────────────────
            await _update_status(reel_id, "analyzing")
            analysis = await analyze_transcript(
                result.transcript, result.word_count, result.no_speech
            )

            # ─── Stage 4: Complete ─────────────────────────────────────────
            final_kwargs: dict = {
                "transcript": result.transcript,
                "hook": analysis.hook,
                "middle": analysis.middle,
                "cta": analysis.cta,
            }

            if analysis.no_speech:
                # Music/silence detected — mark done, not failed (locked decision)
                final_kwargs["error_msg"] = "No speech detected in audio"

            if analysis.is_partial:
                final_kwargs["error_msg"] = (
                    "Analysis could not break down sections. Raw transcript preserved."
                )

            await _update_status(reel_id, "done", **final_kwargs)

        except Exception as e:
            # Catch-all for unexpected errors (network blip, bug, etc.)
            logger.exception("Unexpected error in pipeline for reel %d", reel_id)
            await _update_status(
                reel_id,
                "failed",
                error_msg=f"Unexpected error: {str(e)[:200]}",
                failed_stage="unknown",
            )
            _cleanup_temp_files(reel_id)
