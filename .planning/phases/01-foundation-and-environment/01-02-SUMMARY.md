---
phase: 01-foundation-and-environment
plan: 02
subsystem: api
tags: [fastapi, uvicorn, httpx, ollama, faster-whisper, ctranslate2, health-check, lifespan]

# Dependency graph
requires:
  - phase: 01-01-foundation-and-environment
    provides: app/config.py, app/database.py, app/models.py — config constants and async database module
provides:
  - FastAPI app entry point with lifespan startup sequence
  - /health endpoint returning JSON status of all 4 dependencies
  - Individual check functions for ffmpeg, cuda, ollama, whisper_model
  - Cached WhisperModel instance at app.health.whisper_model for Phase 2 reuse
affects: [02-api-endpoints, all subsequent phases]

# Tech tracking
tech-stack:
  added:
    - httpx (async HTTP client for Ollama ping)
  patterns:
    - "lifespan async context manager (not deprecated @app.on_event) for startup/shutdown"
    - "Module-level _startup_status dict caches check results for /health endpoint"
    - "sys.exit(1) with FATAL print for critical dependency failures (ffmpeg, ollama, whisper)"
    - "Non-fatal CUDA check: falls back to cpu/int8 if CUDA unavailable"
    - "Module-level whisper_model instance set at startup, reused without reloading"

key-files:
  created:
    - app/health.py
    - app/main.py
  modified: []

key-decisions:
  - "sys.exit(1) on missing critical deps (ffmpeg, ollama, whisper) — fail-fast per NFR-1"
  - "CUDA check is non-fatal, whisper falls back cpu/int8 automatically"
  - "whisper_model instance cached at module level in health.py for zero-cost reuse in Phase 2"
  - "httpx.AsyncClient for Ollama ping (already in fastapi[standard] transitive deps)"

patterns-established:
  - "Pattern: lifespan context manager for startup/shutdown — import from app.main"
  - "Pattern: from app.health import whisper_model — access cached model anywhere"
  - "Pattern: GET /health returns {status, checks} — consistent health format"

requirements-completed: [NFR-1]

# Metrics
duration: 3min
completed: 2026-02-24
---

# Phase 1 Plan 2: FastAPI App with Lifespan and Health Endpoint Summary

**FastAPI app with lifespan startup checks for ffmpeg, CUDA, Ollama model, and faster-whisper; /health endpoint returns JSON dependency status; server fails fast with FATAL messages on missing critical deps**

## Performance

- **Duration:** ~3 min
- **Started:** 2026-02-24T21:37:13Z
- **Completed:** 2026-02-24T21:40:15Z
- **Tasks:** 2
- **Files modified:** 2 created

## Accomplishments
- Created `app/health.py` with 4 check functions (ffmpeg, cuda, ollama, whisper_model), startup status cache, and `/health` GET endpoint
- Created `app/main.py` FastAPI app using lifespan context manager — runs all startup checks in sequence before serving requests
- Server fails immediately with human-readable FATAL messages for missing ffmpeg, unreachable Ollama, or unloaded Ollama model
- CUDA check is non-fatal: automatically falls back to CPU/int8 if CUDA unavailable
- WhisperModel instance cached at `app.health.whisper_model` for reuse in Phase 2 without reloading

## Task Commits

Each task was committed atomically:

1. **Task 1: Create health check functions and /health endpoint** - `aaaaa9d` (feat)
2. **Task 2: Create FastAPI app with lifespan and wire everything together** - `93ccdf9` (feat)

**Plan metadata:** _(docs commit to follow)_

## Files Created/Modified
- `app/health.py` - 4 check functions (check_ffmpeg, check_cuda, check_ollama, check_whisper_model), run_startup_checks(), /health endpoint, module-level whisper_model and _startup_status
- `app/main.py` - FastAPI app with lifespan, imports all app modules, registers health_router, / and /health routes, if __name__ uvicorn block

## Decisions Made
- Used `sys.exit(1)` + print("FATAL: ...") instead of raising exceptions — clearer UX for operators who see the console, per NFR-1 fail-fast requirement
- CUDA check returns non-fatal `{"status": "unavailable"}` — user can still run on CPU
- Whisper model cached at module level in `health.py` — Phase 2 can `from app.health import whisper_model` with zero overhead
- `httpx.AsyncClient` for Ollama ping — already available as a transitive dep of `fastapi[standard]`

## Deviations from Plan

None - plan executed exactly as written.

## Issues Encountered

None. All imports verified cleanly. Ollama not currently installed on this machine — the server correctly exits with FATAL message when Ollama is unavailable, which is the intended behavior per NFR-1. This is a user setup prerequisite, not a code issue.

## User Setup Required

Before running the server, the following must be available:

1. **Ollama** - Install from https://ollama.com/ and run `ollama serve`, then pull the model:
   ```
   ollama pull llama3.2
   ```
2. **FFmpeg** - Already installed at `C:\Users\LENOVO\AppData\Local\Microsoft\WinGet\Packages\...`
3. **CUDA** - Available (ctranslate2 detected CUDA compute types)

Once Ollama is running with the model pulled, start the server:
```
python -m app.main
```
Then verify: `curl http://localhost:8000/health`

## Self-Check: PASSED

## Next Phase Readiness
- `app/health.py` and `app/main.py` both import cleanly from venv Python
- All routes verified: `/health`, `/`, `/docs`, `/openapi.json`, `/redoc`
- `check_ffmpeg()` returns `{"status": "ok", "path": "..."}` on this machine
- FATAL error messages verified for Ollama not running
- WhisperModel instance will be available at `app.health.whisper_model` post-startup for Phase 2
- Ready for Phase 2: API endpoints for job submission and status polling

---
*Phase: 01-foundation-and-environment*
*Completed: 2026-02-24*
