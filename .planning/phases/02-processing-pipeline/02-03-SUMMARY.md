---
phase: 02-processing-pipeline
plan: "03"
subsystem: pipeline
tags: [fastapi, asyncio, semaphore, background-tasks, sqlite, pipeline-orchestration]

# Dependency graph
requires:
  - phase: 02-processing-pipeline
    plan: 01
    provides: download_audio, validate_instagram_url, normalize_instagram_url, DownloadError
  - phase: 02-processing-pipeline
    plan: 02
    provides: transcribe_audio (TranscriptionResult), analyze_transcript (AnalysisResult)
provides:
  - app/pipeline/runner.py — run_pipeline, _update_status, _cleanup_temp_files, _semaphore
  - app/routers/reels.py — POST /reels, GET /reels/{reel_id}, GET /reels
  - app/routers/__init__.py — routers package marker
  - app/main.py — updated to include reels_router
affects: [frontend-polling, end-to-end-testing, phase-03]

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "asyncio.Semaphore(2) at module level for shared concurrency control across BackgroundTasks calls"
    - "Dynamic SET clause built from filtered kwargs dict (only _ALLOWED_KWARGS accepted)"
    - "audio_path.unlink(missing_ok=True) immediately after transcription — no cleanup needed on success"
    - "BackgroundTasks.add_task(run_pipeline, reel_id, url) fires non-blocking pipeline after commit"
    - "Duplicate URL check before insert — returns existing reel with duplicate=True flag"
    - "async with db.execute() context manager for cursor resource management"

key-files:
  created:
    - app/pipeline/runner.py
    - app/routers/__init__.py
    - app/routers/reels.py
  modified:
    - app/main.py

key-decisions:
  - "get_db() called directly (plain async fn) in background task — not injected as FastAPI dependency"
  - "Dynamic kwargs filtering via _ALLOWED_KWARGS frozenset — prevents SQL injection via column names"
  - "No-speech reels complete as done (not failed) with error_msg flag — per locked decision"
  - "Partial analysis reels complete as done with explanation in error_msg — transcript preserved"
  - "Hallucinated transcripts set status to failed — transcript data not preserved (empty)"
  - "Duplicate URL normalized before lookup — /p/ and /reels/ variants resolve to same canonical URL"

patterns-established:
  - "Pattern: fire-and-forget pipeline via BackgroundTasks.add_task after DB commit"
  - "Pattern: commit DB row first, then add background task — avoids race where pipeline runs before row exists"

requirements-completed: [FR-1, FR-7, NFR-3]

# Metrics
duration: 2min
completed: 2026-02-25
---

# Phase 02 Plan 03: Pipeline Runner and Reels API Endpoints Summary

**Pipeline orchestrator with asyncio.Semaphore(2) concurrency control, stage-boundary status updates in SQLite, and FastAPI POST/GET endpoints that trigger and query background processing**

## Performance

- **Duration:** ~2 min
- **Started:** 2026-02-25T06:39:23Z
- **Completed:** 2026-02-25T06:41:13Z
- **Tasks:** 2
- **Files modified:** 4 (3 created, 1 modified)

## Accomplishments

- `app/pipeline/runner.py` — async pipeline orchestrator: `run_pipeline()` sequences download -> transcribe -> analyze -> done with `asyncio.Semaphore(2)` limiting concurrent runs; `_update_status()` dynamically builds SET clause for stage boundary writes; `_cleanup_temp_files()` removes orphaned temp files on failure; audio file deleted immediately after transcription
- `app/routers/reels.py` — three endpoints: `POST /reels` (validates URL, normalizes, deduplicates, inserts, fires background pipeline, returns 202); `GET /reels/{reel_id}` (returns row as dict or 404); `GET /reels` (returns all rows newest-first)
- `app/routers/__init__.py` — package marker
- `app/main.py` — `reels_router` included after `health_router`

## Task Commits

Each task was committed atomically:

1. **Task 1: Create pipeline runner with semaphore-gated stage sequencing** - `7a64f85` (feat)
2. **Task 2: Create reels API endpoints and wire into FastAPI app** - `40c04b7` (feat)

## Files Created/Modified

- `app/pipeline/runner.py` — Pipeline orchestrator with semaphore, stage sequencing, dynamic status updates, cleanup
- `app/routers/__init__.py` — Empty routers package marker
- `app/routers/reels.py` — POST /reels, GET /reels/{reel_id}, GET /reels endpoints
- `app/main.py` — Added reels_router import and include_router call

## Decisions Made

- `get_db()` called directly in `run_pipeline` background task (plain async function, not FastAPI DI generator) — safe per locked decision in STATE.md
- Dynamic kwargs filtering in `_update_status` uses `_ALLOWED_KWARGS = frozenset(...)` — prevents arbitrary column names reaching the SQL SET clause
- `audio_path.unlink(missing_ok=True)` placed between transcribe and analyze stages — even on analyze failure, audio is already gone
- DB `commit()` called before `background_tasks.add_task()` — ensures row exists before pipeline tries to update it
- Duplicate URL check uses the normalized URL — so `instagram.com/p/ABC` and `instagram.com/reel/ABC` both resolve to the same canonical form

## Deviations from Plan

None - plan executed exactly as written.

## Issues Encountered

None - all verifications passed on first run.

## User Setup Required

End-to-end testing requires:
- Ollama running with `ollama serve` + `ollama pull gemma2:9b`
- Brave browser with an active Instagram session (for yt-dlp cookie auth)
- FFmpeg installed and on PATH

## Next Phase Readiness

- Full end-to-end flow is wired: `POST /reels` -> background pipeline -> SQLite status updates -> `GET /reels/{id}` polling
- Phase 2 processing pipeline is complete
- Phase 3 (if any) can consume the complete pipeline and API layer
- `GET /reels` and `GET /reels/{id}` ready for frontend polling integration

## Self-Check: PASSED

- FOUND: `app/pipeline/runner.py`
- FOUND: `app/routers/__init__.py`
- FOUND: `app/routers/reels.py`
- FOUND: `app/main.py` (modified)
- FOUND: `.planning/phases/02-processing-pipeline/02-03-SUMMARY.md`
- FOUND: task commit `7a64f85`
- FOUND: task commit `40c04b7`

---
*Phase: 02-processing-pipeline*
*Completed: 2026-02-25*
