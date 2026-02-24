# Project State — Reels Script Analyzer

## Project Reference

**Core value:** Reverse-engineer competitors' reel scripts (hook/middle/CTA) to write your own.
**Current focus:** Phase 1 complete (both plans done). Ready for Phase 2 — API endpoints.

## Current Position

- **Phase:** 1 of 4 — foundation-and-environment (complete)
- **Plan:** 2 of 2 complete (01-02-SUMMARY.md created)
- **Status:** Phase 1 done. Next: Phase 2 — API endpoints for job submission and status polling.

## Progress

`[██░░░░░░░░] 20%`

## Recent Decisions

| Decision | Date | Context |
|----------|------|---------|
| Ollama over OpenAI API | 2026-02-24 | Fully local, no API key |
| NVIDIA GPU available | 2026-02-24 | Enables medium Whisper model |
| Brave browser for IG cookies | 2026-02-24 | User's primary browser |
| Delete audio after transcription | 2026-02-24 | Save disk space |
| faster-whisper over openai/whisper | 2026-02-24 | 4x faster, no PyTorch conflicts |
| aiosqlite with raw SQL (no ORM) | 2026-02-24 | Single table app, ORM adds unnecessary complexity |
| Shared module-level _db connection with busy_timeout=5000 | 2026-02-24 | Prevents database locked errors under concurrent access |
| Status constants as plain strings not enum | 2026-02-24 | Simpler SQLite TEXT column serialization |
| sys.exit(1) with FATAL print for critical dep failures | 2026-02-24 | Fail-fast per NFR-1, clear operator UX |
| CUDA check non-fatal, whisper falls back to cpu/int8 | 2026-02-24 | Server still runs without GPU |
| whisper_model cached at module level in health.py | 2026-02-24 | Phase 2 reuses loaded model at zero cost |

## Pending Todos

(None)

## Blockers/Concerns

- Ollama not yet installed on this machine — server will exit with FATAL message until `ollama serve` + `ollama pull llama3.2`

## Session Continuity

Last session: 2026-02-24
Stopped at: Completed 01-02-PLAN.md — FastAPI app with lifespan startup checks and /health endpoint
Resume file: .planning/phases/02-api-endpoints/ (Phase 2, when ready)
