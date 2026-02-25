# Project State — Reels Script Analyzer

## Project Reference

**Core value:** Reverse-engineer competitors' reel scripts (hook/middle/CTA) to write your own.
**Current focus:** Phase 2 — processing pipeline. Plan 02 (transcriber + analyzer) complete.

## Current Position

- **Phase:** 2 of 4 — processing-pipeline (in progress)
- **Plan:** 2 of 3 complete (02-02-SUMMARY.md created)
- **Status:** In progress

## Progress

`[████░░░░░░] 40%`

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
| faster-whisper generator consumed immediately with list(segments) | 2026-02-25 | Avoids lazy evaluation pitfall inside asyncio.to_thread |
| Hallucination threshold >300 WPM triggers transcript discard | 2026-02-25 | Normal speech 100-180 WPM; >300 is hallucination |
| No-speech threshold <5 WPM over >5s marks reel as no-speech done | 2026-02-25 | Music/silence detection without external classifier |
| Short reels (<20 words) skip Ollama, label full transcript as Hook | 2026-02-25 | LLM breakdown meaningless for very short reels |
| Cross-validation requires verbatim substring match for each section | 2026-02-25 | Rejects paraphrased LLM output |
| Retry-once-then-partial for Ollama validation failure | 2026-02-25 | Graceful degradation; stores raw transcript on second failure |
| OLLAMA_MODEL=gemma2:9b in .env | 2026-02-25 | Locked Gemma 2 9B decision from CONTEXT.md |

## Pending Todos

(None)

## Blockers/Concerns

- Ollama must be running with `ollama serve` + `ollama pull gemma2:9b` before end-to-end pipeline testing
- Plan 02-03 (pipeline runner) needed to wire transcriber + analyzer into full pipeline

## Session Continuity

Last session: 2026-02-25
Stopped at: Completed 02-02-PLAN.md — transcriber and analyzer modules for processing pipeline
Resume file: .planning/phases/02-processing-pipeline/02-03-PLAN.md (Plan 03 — pipeline runner)
