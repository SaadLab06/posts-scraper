---
phase: 02-processing-pipeline
plan: "02"
subsystem: pipeline
tags: [faster-whisper, ollama, pydantic, asyncio, transcription, llm]

# Dependency graph
requires:
  - phase: 01-foundation-and-environment
    provides: Cached whisper_model singleton in app.health; app.config with OLLAMA_MODEL; venv with all dependencies installed

provides:
  - app/pipeline/transcriber.py — async transcription with hallucination and no-speech detection
  - app/pipeline/analyzer.py — Ollama structured script breakdown with cross-validation and fallbacks
  - app/pipeline/__init__.py — pipeline package marker

affects: [02-03-pipeline-runner, api-endpoints, frontend-polling]

# Tech tracking
tech-stack:
  added: []
  patterns:
    - asyncio.to_thread wrapping synchronous GPU compute (faster-whisper)
    - ollama.AsyncClient for native async LLM inference (no threading needed)
    - Pydantic model_json_schema() for grammar-constrained Ollama structured output
    - Word-count/duration ratio for hallucination and no-speech detection
    - Verbatim substring cross-validation for LLM output quality guard
    - Retry-once-then-partial fallback pattern for recoverable LLM failures

key-files:
  created:
    - app/pipeline/__init__.py
    - app/pipeline/transcriber.py
    - app/pipeline/analyzer.py
  modified:
    - .env (OLLAMA_MODEL updated to gemma2:9b — gitignored, updated locally)

key-decisions:
  - "faster-whisper generator consumed with list(segments) immediately inside _transcribe_sync (inside asyncio.to_thread) to avoid lazy evaluation pitfall"
  - "Hallucination threshold: >300 WPM triggers discard (normal speech 100-180 WPM)"
  - "No-speech threshold: <5 WPM over >5s audio marks reel as no-speech done"
  - "Short reels (<20 words) skip Ollama entirely and label full transcript as Hook"
  - "Cross-validation requires each section to be verbatim substring of transcript"
  - "On validation failure: retry Ollama once, then return partial result (empty sections, is_partial=True)"
  - "OLLAMA_MODEL=gemma2:9b in .env (locked Gemma 2 9B decision from CONTEXT.md)"

patterns-established:
  - "Async pipeline pattern: wrap blocking GPU work in asyncio.to_thread; use AsyncClient for I/O-bound LLM calls"
  - "Guard pattern: fast short-circuit returns before expensive operations (no_speech, short reel)"
  - "Retry-then-partial: attempt LLM twice, fall back gracefully to is_partial=True rather than hard failure"

requirements-completed: [FR-3, FR-4]

# Metrics
duration: 2min
completed: 2026-02-25
---

# Phase 02 Plan 02: Transcriber and Analyzer Modules Summary

**faster-whisper async transcriber with WPM-based hallucination/no-speech guards, plus Ollama Gemma 2 9B analyzer with Pydantic structured output, verbatim cross-validation, and retry-then-partial fallback**

## Performance

- **Duration:** 2 min
- **Started:** 2026-02-25T07:12:39Z
- **Completed:** 2026-02-25T07:14:36Z
- **Tasks:** 2
- **Files modified:** 3 (+ 1 local .env change)

## Accomplishments

- `app/pipeline/transcriber.py` — async faster-whisper wrapper with hallucination detection (>300 WPM) and no-speech detection (<5 WPM over >5s), discards hallucinated transcripts, wraps blocking GPU call in asyncio.to_thread
- `app/pipeline/analyzer.py` — Ollama async analyzer with ScriptBreakdown Pydantic model, verbatim substring cross-validation, short-reel fast path, no-speech fast path, retry-once-then-partial fallback
- `app/pipeline/__init__.py` — package marker for pipeline module
- `.env` updated locally: OLLAMA_MODEL changed from llama3.2 to gemma2:9b (locked decision, gitignored)

## Task Commits

Each task was committed atomically:

1. **Task 1: Create transcriber module with hallucination and no-speech guards** - `163635f` (feat)
2. **Task 2: Create analyzer module with Ollama structured output and cross-validation** - `46a210b` (feat)

**Plan metadata:** (docs commit to follow)

## Files Created/Modified

- `app/pipeline/__init__.py` — Pipeline package marker
- `app/pipeline/transcriber.py` — Async transcription with TranscriptionResult dataclass, hallucination/no-speech guards, asyncio.to_thread wrapper, TranscriptionError
- `app/pipeline/analyzer.py` — ScriptBreakdown Pydantic model, AnalysisResult dataclass, ANALYZE_PROMPT, cross-validation, _call_ollama (AsyncClient), analyze_transcript with all edge cases, AnalysisError
- `.env` — OLLAMA_MODEL updated to gemma2:9b (gitignored, updated locally only)

## Decisions Made

- Used import-inside-function pattern for `from app.health import whisper_model` in `_transcribe_sync` — this is called via `asyncio.to_thread` and the module-level import would also work, but inline import makes the dependency crystal clear and avoids circular import risk
- `TranscriptionError` and `AnalysisError` both get `human_message` attribute — consistent interface for the pipeline runner (Plan 03) to extract user-facing error messages
- `ValidationError` from `model_validate_json` treated identically to cross-validation failure (retry once, then partial) — both are recoverable LLM quality issues

## Deviations from Plan

None - plan executed exactly as written.

(Note: `.env` is gitignored by project convention. The update to `OLLAMA_MODEL=gemma2:9b` was applied to the local `.env` file but cannot be committed. This is expected and correct behavior — the plan acknowledged `.env` as a modified file but `.gitignore` takes precedence.)

## Issues Encountered

- First verification run used system Python (C:\Python314) which lacks `ollama` package; re-ran with venv Python (`.venv/Scripts/python.exe`) — all assertions passed. Not a code issue.

## User Setup Required

None - no external service configuration required for the modules themselves. Ollama server must be running with `gemma2:9b` pulled for `analyze_transcript` to work (already documented as blocker in STATE.md).

## Next Phase Readiness

- Both modules expose clean async interfaces ready for the pipeline runner (Plan 03)
- `transcribe_audio(audio_path: str) -> TranscriptionResult` — ready to consume
- `analyze_transcript(transcript, word_count, no_speech) -> AnalysisResult` — ready to consume
- Pipeline runner (Plan 03) needs to: sequence download → transcribe → analyze, update SQLite status at each stage, handle errors via human_message attributes
- Blocker: Ollama must be running with `ollama serve` + `ollama pull gemma2:9b` before end-to-end testing

---
*Phase: 02-processing-pipeline*
*Completed: 2026-02-25*

## Self-Check: PASSED

| Item | Status |
|------|--------|
| app/pipeline/transcriber.py | FOUND |
| app/pipeline/analyzer.py | FOUND |
| app/pipeline/__init__.py | FOUND |
| 02-02-SUMMARY.md | FOUND |
| Commit 163635f (Task 1) | FOUND |
| Commit 46a210b (Task 2) | FOUND |
