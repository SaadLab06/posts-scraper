---
phase: 02-processing-pipeline
verified: 2026-02-25T00:00:00Z
status: passed
score: 15/15 must-haves verified
re_verification: false
gaps: []
human_verification:
  - test: "Submit a real Instagram reel URL via POST /reels and poll GET /reels/{id}"
    expected: "Status transitions through downloading -> transcribing -> analyzing -> done; final result has hook/middle/cta populated in SQLite"
    why_human: "Requires live Brave browser session with Instagram auth, Ollama running with gemma2:9b, FFmpeg on PATH, and CUDA GPU — cannot mock end-to-end externally"
  - test: "Submit a music-only or silent reel"
    expected: "Status set to done (not failed), no_speech flag readable via GET /reels/{id} with error_msg 'No speech detected in audio'"
    why_human: "Requires real audio file with no speech content to trigger the WPM guard"
  - test: "Submit an Instagram URL that triggers a login-required or rate-limit yt-dlp error"
    expected: "Status set to failed with error_msg containing 'Instagram session expired or rate limited. Open Instagram in Brave browser and try again.'"
    why_human: "Requires triggering a real yt-dlp error — cannot simulate without network call"
---

# Phase 2: Processing Pipeline Verification Report

**Phase Goal:** End-to-end pipeline that accepts an Instagram URL, downloads audio, transcribes it, analyzes the script, and writes results to SQLite.

**Verified:** 2026-02-25
**Status:** PASSED
**Re-verification:** No — initial verification

---

## Goal Achievement

### Observable Truths

| # | Truth | Status | Evidence |
|---|-------|--------|----------|
| 1 | Instagram reel URL is validated and normalized before download | VERIFIED | `validate_instagram_url()` and `normalize_instagram_url()` in `downloader.py`; assertions pass for /p/, /reel/, /reels/ variants |
| 2 | Audio is downloaded from Instagram using Brave cookies | VERIFIED | `cookiesfrombrowser=("brave", None, None, None)` 4-tuple confirmed at line 136 of `downloader.py`; `yt_dlp.YoutubeDL` called inside `_download_sync` via `asyncio.to_thread` |
| 3 | Rate-limit and login-required errors produce human-readable messages | VERIFIED | `classify_download_error()` maps "login required"/"rate-limit" -> human message; `DownloadError.human_message` attribute confirmed |
| 4 | Download retries on transient failures | VERIFIED | `retries: 3`, `extractor_retries: 3` in yt-dlp opts; yt-dlp handles internal retry logic (exponential backoff delegated to yt-dlp internals) |
| 5 | Audio is transcribed with faster-whisper using GPU acceleration and VAD filtering | VERIFIED | `transcriber.py` calls `whisper_model.transcribe()` with `vad_filter=True`, `condition_on_previous_text=False`, `word_timestamps=True` |
| 6 | Hallucinated transcripts are detected and discarded | VERIFIED | `_check_hallucination()` triggers at >300 WPM; `transcribe_audio()` sets `transcript=""` and `word_count=0` when hallucinated; source inspection confirmed |
| 7 | Music-only or no-speech reels are marked done with no-speech flag | VERIFIED | `_check_no_speech()` triggers at <5 WPM over >5s; `analyze_transcript()` fast-paths with `no_speech=True` return; runner sets status "done" (not "failed") |
| 8 | Transcript is broken into Hook/Middle/CTA via Ollama structured JSON output | VERIFIED | `_call_ollama()` uses `ollama.AsyncClient().chat()` with `format=ScriptBreakdown.model_json_schema()` and `temperature=0` |
| 9 | Each section text is a verbatim substring of the original transcript | VERIFIED | `_validate_sections()` checks `section_text not in transcript`; assertion with paraphrased section returns False |
| 10 | Short reels under 20 words skip LLM and label everything as Hook | VERIFIED | `word_count < 20` short-circuits in `analyze_transcript()` returning `hook=transcript`; no Ollama call made |
| 11 | Validation failure retries LLM once then falls back to partial | VERIFIED | Second `_call_ollama()` call in `analyzer.py`; both `ValidationError` and cross-validation failure are handled identically |
| 12 | POST /reels accepts a URL and returns immediately with reel ID and queued status | VERIFIED | `submit_reel()` returns `{"id": reel_id, "status": "queued"}` with HTTP 202; routes confirmed as `POST /reels` |
| 13 | Pipeline runs in background: download -> transcribe -> analyze -> done | VERIFIED | `background_tasks.add_task(run_pipeline, reel_id, url)` in `reels.py`; `run_pipeline()` sequences all 4 stages with `_update_status()` at each boundary |
| 14 | At most 2 reels process concurrently | VERIFIED | `_semaphore = asyncio.Semaphore(2)` at module level; `async with _semaphore:` wraps entire `run_pipeline()` body; `_semaphore._value == 2` confirmed via import |
| 15 | Duplicate URL submission returns existing reel | VERIFIED | `SELECT id, status FROM reels WHERE url = ?` before insert; returns `{"id": ..., "status": ..., "duplicate": True}` |

**Score:** 15/15 truths verified

---

## Required Artifacts

| Artifact | Expected | Status | Details |
|----------|----------|--------|---------|
| `app/pipeline/__init__.py` | Pipeline package marker | VERIFIED | Exists (1-line empty file); Python recognizes `app.pipeline` as package |
| `app/pipeline/downloader.py` | URL validation, normalization, audio download, error classification | VERIFIED | 168 lines; exports `validate_instagram_url`, `normalize_instagram_url`, `download_audio`, `classify_download_error`, `DownloadError` |
| `app/pipeline/transcriber.py` | Async transcription with hallucination and no-speech detection | VERIFIED | 119 lines; exports `transcribe_audio`, `TranscriptionResult`, `TranscriptionError`, `_check_hallucination`, `_check_no_speech` |
| `app/pipeline/analyzer.py` | Ollama script breakdown with cross-validation and short-reel handling | VERIFIED | 163 lines; exports `analyze_transcript`, `ScriptBreakdown`, `AnalysisResult`, `AnalysisError`, `_validate_sections`, `ANALYZE_PROMPT` |
| `app/pipeline/runner.py` | Pipeline orchestrator with semaphore, stage sequencing, cleanup | VERIFIED | 165 lines; exports `run_pipeline`, `_update_status`, `_cleanup_temp_files`, `_semaphore` |
| `app/routers/__init__.py` | Routers package marker | VERIFIED | Exists (empty file); `app.routers` package importable |
| `app/routers/reels.py` | POST /reels and GET /reels/{id} endpoints | VERIFIED | 96 lines; exports `router`; all three endpoints confirmed in route list |
| `app/main.py` | Updated FastAPI app with reels router included | VERIFIED | `app.include_router(reels_router)` at line 81; routes `/reels`, `/reels/{reel_id}` confirmed |

---

## Key Link Verification

| From | To | Via | Status | Details |
|------|----|-----|--------|---------|
| `downloader.py` | `yt_dlp.YoutubeDL` | `cookiesfrombrowser` 4-tuple | WIRED | Line 136: `"cookiesfrombrowser": ("brave", None, None, None)` — correct 4-tuple form |
| `downloader.py` | `asyncio.to_thread` | Wraps blocking yt-dlp call | WIRED | Line 152: `await asyncio.to_thread(_download_sync, url, output_template)` |
| `transcriber.py` | `app.health.whisper_model` | Import inside `_transcribe_sync` | WIRED | Line 68: `from app.health import whisper_model` — import-inside-function pattern avoids circular import |
| `transcriber.py` | `asyncio.to_thread` | Wraps blocking GPU transcription | WIRED | Line 93: `await asyncio.to_thread(_transcribe_sync, audio_path)` |
| `analyzer.py` | `ollama.AsyncClient` | Native async LLM inference | WIRED | Line 79: `await ollama.AsyncClient().chat(...)` |
| `analyzer.py` | `ScriptBreakdown.model_json_schema` | Pydantic schema for Ollama format | WIRED | Line 82: `format=ScriptBreakdown.model_json_schema()` |
| `runner.py` | `app/pipeline/downloader.py` | `download_audio` import | WIRED | Line 17: `from app.pipeline.downloader import download_audio, DownloadError` |
| `runner.py` | `app/pipeline/transcriber.py` | `transcribe_audio` import | WIRED | Line 18: `from app.pipeline.transcriber import transcribe_audio` |
| `runner.py` | `app/pipeline/analyzer.py` | `analyze_transcript` import | WIRED | Line 19: `from app.pipeline.analyzer import analyze_transcript` |
| `runner.py` | `app/database.py` | `get_db()` direct call + UPDATE reels | WIRED | Line 63: `db = await get_db()`; line 61: dynamic `UPDATE reels SET ... WHERE id = ?`; `db.commit()` called |
| `reels.py` | `app/pipeline/runner.py` | `BackgroundTasks.add_task(run_pipeline)` | WIRED | Line 65: `background_tasks.add_task(run_pipeline, reel_id, url)` |
| `main.py` | `app/routers/reels.py` | `app.include_router(reels_router)` | WIRED | Line 81: `app.include_router(reels_router)`; routes confirmed in live app |

---

## Requirements Coverage

| Requirement | Source Plan(s) | Description | Status | Evidence |
|-------------|---------------|-------------|--------|----------|
| FR-1 | 02-01, 02-03 | URL input and processing: validate, normalize, show status | SATISFIED | `validate_instagram_url()`, `normalize_instagram_url()` in `downloader.py`; status state machine (`queued -> downloading -> transcribing -> analyzing -> done/failed`) in `runner.py`; `POST /reels` returns 400 for invalid URLs |
| FR-2 | 02-01 | Video download: yt-dlp, Brave cookies, audio only, retries, delete after transcription | SATISFIED | `download_audio()` with `cookiesfrombrowser=("brave", None, None, None)`, `format="bestaudio/best"`, `retries=3`, `extractor_retries=3`; `audio_path.unlink(missing_ok=True)` in `runner.py` after transcription |
| FR-3 | 02-02 | Audio transcription: faster-whisper, GPU, VAD, word timestamps, hallucination guard | SATISFIED | `transcriber.py` calls `whisper_model.transcribe()` with `vad_filter=True`, `condition_on_previous_text=False`, `word_timestamps=True`; WPM-based guards tested and passing |
| FR-4 | 02-02 | Script breakdown: Ollama LLM, Hook/Middle/CTA, structured JSON, cross-validation, short reels | SATISFIED | `analyzer.py` uses `ollama.AsyncClient` with `ScriptBreakdown.model_json_schema()` format; `_validate_sections()` enforces verbatim substring; `word_count < 20` short-circuits LLM |
| FR-7 | 02-03 | Persistence: SQLite, status state machine, interrupted job recovery | SATISFIED | `runner.py` calls `_update_status()` at each stage boundary; `database.py` `RESET_INTERRUPTED_SQL` marks in-progress jobs as failed on startup; `reels` table schema matches full state machine |
| NFR-3 | 02-01, 02-03 | Error handling: per-stage catching, human-readable messages, login-required detection, failed_stage stored | SATISFIED | `classify_download_error()` maps yt-dlp errors to human messages; `DownloadError.human_message` and `.failed_stage` propagated to `_update_status()`; `TranscriptionError.human_message` and `AnalysisError.human_message` follow same pattern |

**Orphaned requirements check:** No requirements marked as Phase 2 in REQUIREMENTS.md that are absent from plan frontmatter. FR-5, FR-6 (Phase 3) and NFR-1, NFR-2 (Phase 1/Phase 3) are correctly assigned to other phases.

---

## Anti-Patterns Found

No anti-patterns detected across all phase 2 files.

| File | Pattern | Severity | Notes |
|------|---------|----------|-------|
| — | No TODO/FIXME/PLACEHOLDER found | — | Clean across all 7 files |
| — | No stub return values (null, {}, []) | — | All functions have real implementations |
| — | No console.log-only handlers | — | Python; no equivalent stub patterns found |

---

## Implementation Notes

**FR-2 Exponential Backoff:** The requirement states "retry logic (3 retries, exponential backoff)". The implementation uses `retries: 3` and `extractor_retries: 3` in yt-dlp options, which satisfies the retry count. Exponential backoff between retries is handled internally by yt-dlp's `RetryManager`. This is correct by design — the RESEARCH.md established that yt-dlp's native retry mechanism is the appropriate integration point. No custom backoff code is needed and none is missing.

**`from app.health import whisper_model` — import inside function:** The import is placed inside `_transcribe_sync()` rather than at module level. This is a deliberate design decision documented in SUMMARY-02-02 to avoid circular import risk and make the dependency explicit. The import resolves correctly because `app.health` is initialized at server startup before any pipeline calls occur.

**`.env` file:** Contains `OLLAMA_MODEL=gemma2:9b` as required by the locked Gemma 2 9B decision. File is gitignored per project convention. `app/config.py` reads it via `python-dotenv`.

---

## Human Verification Required

### 1. End-to-End Pipeline Run

**Test:** Start the server (`python -m app.main`), submit a real Instagram reel URL via `curl -X POST http://localhost:8000/reels -H "Content-Type: application/json" -d '{"url":"https://www.instagram.com/reel/SHORTCODE/"}'`, then poll `GET /reels/{id}` every few seconds.

**Expected:** Status transitions `queued -> downloading -> transcribing -> analyzing -> done`. Final GET response contains non-empty `hook`, `middle`, `cta` and full `transcript` fields.

**Why human:** Requires live Brave browser with active Instagram session, Ollama server running with `gemma2:9b` pulled, FFmpeg on PATH, and CUDA GPU available — none of these external dependencies can be mocked in a code-only verification.

### 2. Music-Only Reel No-Speech Path

**Test:** Submit a reel URL that contains only music or ambient sound with no speech.

**Expected:** Status set to `done` (not `failed`). `GET /reels/{id}` returns `error_msg: "No speech detected in audio"` with empty hook/middle/cta but preserved (empty) transcript.

**Why human:** Requires a real audio file that triggers the `words_per_minute < 5 and duration_seconds > 5.0` no-speech guard.

### 3. Login-Required Error Message

**Test:** Submit a reel URL while logged out of Instagram in Brave browser (or after cookie expiry).

**Expected:** Status set to `failed`. `error_msg` contains `"Instagram session expired or rate limited. Open Instagram in Brave browser and try again."` and `failed_stage` is `"downloading"`.

**Why human:** Requires triggering a real yt-dlp authentication error — cannot simulate without a live network call to Instagram.

---

## Summary

All 15 observable truths are verified against the actual codebase. All 8 required artifacts exist, are substantive (non-stub), and are correctly wired. All 12 key links are confirmed present with correct patterns. All 6 requirements (FR-1, FR-2, FR-3, FR-4, FR-7, NFR-3) are satisfied by the implementation.

The phase goal — "End-to-end pipeline that accepts an Instagram URL, downloads audio, transcribes it, analyzes the script, and writes results to SQLite" — is architecturally complete. The `POST /reels` -> background `run_pipeline()` -> SQLite status updates -> `GET /reels/{id}` flow is fully wired and importable. Three human verification tests are flagged for external dependency validation (live Instagram session, Ollama, GPU) which cannot be verified programmatically.

---

_Verified: 2026-02-25_
_Verifier: Claude (gsd-verifier)_
