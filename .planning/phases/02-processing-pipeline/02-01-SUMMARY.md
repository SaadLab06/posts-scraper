---
phase: 02-processing-pipeline
plan: 01
subsystem: pipeline
tags: [yt-dlp, instagram, audio-download, url-validation, async, asyncio]

# Dependency graph
requires:
  - phase: 01-foundation-and-environment
    provides: Virtual environment with yt-dlp installed; app package structure
provides:
  - app/pipeline/ Python package
  - validate_instagram_url() — accepts /p/, /reel/, /reels/ variants
  - normalize_instagram_url() — canonical https://www.instagram.com/reel/{shortcode}/ form
  - download_audio() — async yt-dlp download with Brave cookie auth via asyncio.to_thread
  - classify_download_error() — human-readable login-required/rate-limit/private/ffmpeg/generic messages
  - DownloadError — custom exception with human_message and failed_stage attributes
affects: [02-02, 02-03, pipeline runner, routers/reels.py]

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "asyncio.to_thread wraps blocking yt-dlp call — YoutubeDL instantiated inside the thread function"
    - "cookiesfrombrowser as 4-tuple ('brave', None, None, None) — never a string"
    - "classify_download_error() maps exception string to human message before re-raising as DownloadError"
    - "glob(f'reel_{reel_id}.*') to find yt-dlp output after download (extension added by postprocessor)"

key-files:
  created:
    - app/pipeline/__init__.py
    - app/pipeline/downloader.py
  modified: []

key-decisions:
  - "YoutubeDL instantiated inside _download_sync (not outside) — avoids file-handle issues across thread boundary"
  - "4-tuple cookiesfrombrowser=('brave', None, None, None) enforced per RESEARCH Pitfall 1"
  - "DownloadError wraps all yt-dlp exceptions with human_message + failed_stage for pipeline error propagation"
  - "glob-based file discovery after download instead of hardcoded extension — handles codec-level output naming"

patterns-established:
  - "Pattern: blocking library call wrapped in asyncio.to_thread() with inner function that instantiates the object"
  - "Pattern: classify error → raise custom exception with human_message (pipeline consumer reads .human_message)"

requirements-completed: [FR-1, FR-2, NFR-3]

# Metrics
duration: 3min
completed: 2026-02-25
---

# Phase 2 Plan 1: Pipeline Package and Downloader Module Summary

**yt-dlp audio downloader with Instagram URL validation/normalization, Brave cookie auth via asyncio.to_thread, and human-readable error classification**

## Performance

- **Duration:** ~3 min
- **Started:** 2026-02-25T06:32:32Z
- **Completed:** 2026-02-25T06:35:39Z
- **Tasks:** 1
- **Files modified:** 2 created

## Accomplishments
- Created `app/pipeline/__init__.py` as package marker
- `validate_instagram_url()` correctly accepts /p/, /reel/, /reels/ variants and rejects non-Instagram URLs
- `normalize_instagram_url()` converts all variants to canonical `https://www.instagram.com/reel/{shortcode}/` form, stripping query params and fragments
- `download_audio()` is async via `asyncio.to_thread`, creates `YoutubeDL` inside the thread function, uses 4-tuple `cookiesfrombrowser`, returns `pathlib.Path`
- `classify_download_error()` produces human-readable messages for login-required, rate-limit, private, ffmpeg, and generic errors
- `DownloadError` custom exception carries `human_message` and `failed_stage` attributes for pipeline error handling

## Task Commits

Each task was committed atomically:

1. **Task 1: Create pipeline package and URL validation** - `f5387c1` (feat)

**Plan metadata:** `0072529` (docs: complete downloader module plan)

## Files Created/Modified
- `app/pipeline/__init__.py` - Package marker (empty)
- `app/pipeline/downloader.py` - URL validation, normalization, async download, error classification, DownloadError

## Decisions Made
- `YoutubeDL` instantiated inside `_download_sync` (not module-level or outside `to_thread`) — file handle objects cannot cross thread context safely per RESEARCH.md Pitfall 4
- `cookiesfrombrowser` set as `('brave', None, None, None)` 4-tuple — string form causes silent TypeError per RESEARCH.md Pitfall 1
- Used `pathlib.Path.glob(f"reel_{reel_id}.*")` to find the actual output file after download, since FFmpegExtractAudio postprocessor appends the codec extension dynamically
- `classify_download_error()` inspects lowercased error string for known Instagram error substrings before falling back to a generic truncated message

## Deviations from Plan

None - plan executed exactly as written.

## Issues Encountered

None — all imports verified, URL assertions passed, error classification tested. Note: venv is at `.venv/` (not `venv/`).

## User Setup Required

None - no external service configuration required for this plan. Brave browser cookies are read at download time by yt-dlp; no pre-configuration needed in code.

## Next Phase Readiness
- `app/pipeline/downloader.py` is importable; `download_audio()`, `validate_instagram_url()`, `normalize_instagram_url()`, `classify_download_error()`, and `DownloadError` are all exported
- Ready for Phase 2 Plan 2: transcriber module (faster-whisper integration)
- Ready for Phase 2 Plan 3: analyzer module (Ollama/Gemma 2 integration)
- Runner/orchestrator will call `download_audio()` as first stage, catching `DownloadError` for status updates

## Self-Check: PASSED

- FOUND: `app/pipeline/__init__.py`
- FOUND: `app/pipeline/downloader.py`
- FOUND: `.planning/phases/02-processing-pipeline/02-01-SUMMARY.md`
- FOUND: task commit `f5387c1`
- FOUND: docs commit `0072529`

---
*Phase: 02-processing-pipeline*
*Completed: 2026-02-25*
