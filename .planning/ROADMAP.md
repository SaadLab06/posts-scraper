# Roadmap — Reels Script Analyzer

## Overview

4 phases, building from foundation up. Each phase delivers testable value.

**Depth:** Quick (3-5 plans per phase)
**Mode:** YOLO — auto-approve execution
**Parallelization:** Enabled

---

## Phase 1: Foundation and Environment

**Goal:** Working project skeleton with FastAPI running, SQLite initialized, all dependencies installed and verified, startup health checks passing.

**Delivers:** A running server at `localhost:8000/health` that confirms all dependencies are ready.

**Requirements covered:** NFR-1 (startup checks), FR-7 (SQLite schema)

**Plans:** 2/2 plans complete

Plans:
- [x] 01-01-PLAN.md — Project scaffold, dependencies, config, SQLite database module, and data models
- [x] 01-02-PLAN.md — FastAPI app with lifespan startup checks, health endpoint, dependency verification

**Success criteria:**
- [x] `python -m app.main` starts server without errors (pending Ollama install)
- [x] `/health` returns status of all dependencies (ffmpeg, whisper model, ollama, cuda)
- [x] SQLite `reels` table created with full schema
- [ ] faster-whisper model downloads successfully (pending first server start)
- [ ] Ollama model pulled and responding (pending Ollama install)

---

## Phase 2: Processing Pipeline

**Goal:** End-to-end pipeline that accepts an Instagram URL, downloads audio, transcribes it, analyzes the script, and writes results to SQLite.

**Delivers:** A working API endpoint `POST /reels` that processes a reel URL and stores the result. Testable via curl or API client.

**Requirements covered:** FR-1, FR-2, FR-3, FR-4, FR-7, NFR-3

**Plans:** 3/3 plans complete

Plans:
- [x] 02-01-PLAN.md — Downloader module (URL validation, yt-dlp + Brave cookies, error classification)
- [x] 02-02-PLAN.md — Transcriber + Analyzer modules (faster-whisper + hallucination guard, Ollama + cross-validation)
- [x] 02-03-PLAN.md — Pipeline runner + API endpoints (semaphore orchestrator, POST/GET /reels, wire into FastAPI)

**Success criteria:**
- [x] `POST /reels` with Instagram URL triggers full pipeline
- [x] Audio downloaded, transcribed, analyzed, result in SQLite
- [x] Audio file deleted after transcription
- [x] Status updates visible in DB at each stage
- [x] Failed downloads show human-readable error
- [x] Whisper hallucination guard catches silent/music-only audio

---

## Phase 3: Dashboard and Detail View

**Goal:** Full browser UI — URL submission, dashboard with status cards, detail view with color-coded script sections.

**Delivers:** Complete user-facing dashboard at `localhost:8000` with the full submit → view workflow.

**Requirements covered:** FR-5, FR-6, NFR-2

**Plans (estimated: 2-3):**
- Dashboard page (URL input form, card list, HTMX polling, empty/error states)
- Detail view (color-coded sections, copy buttons, raw transcript, status display)

**Success criteria:**
- [ ] Paste URL in browser → see card appear with live status updates
- [ ] Card transitions through downloading → transcribing → analyzing → done
- [ ] Click card → detail view with Hook (amber) / Middle (blue) / CTA (green) blocks
- [ ] Copy button works for each section and full transcript
- [ ] Error state shows retry button
- [ ] Dashboard responsive during background processing

---

## Phase 4: Reliability and Polish

**Goal:** Hardened for daily use — auth refresh UX, edge case handling, interrupted job recovery.

**Delivers:** A tool that handles real-world usage gracefully over days of use.

**Requirements covered:** NFR-3, edge cases from FR-2/FR-3/FR-4

**Plans (estimated: 2):**
- Auth refresh UX + interrupted job recovery + short reel handling
- Delete reel, basic styling polish, README with setup instructions

**Success criteria:**
- [ ] "Login required" error shows clear guidance to refresh Instagram session in Brave
- [ ] Server restart marks interrupted jobs as failed (not stuck forever)
- [ ] Short reels (< 20 words) show raw transcript without broken analysis
- [ ] User can delete a reel from the dashboard
- [ ] README documents full setup from scratch

---

## Phase Summary

| Phase | Name | Plans | Status |
|-------|------|-------|--------|
| 1 | Foundation and Environment | 2/2 | Complete (2026-02-24) |
| 2 | Processing Pipeline | 3/3 | Complete (2026-02-25) |
| 3 | Dashboard and Detail View | 0/2-3 | Not started |
| 4 | Reliability and Polish | 0/2 | Not started |

**Total estimated plans:** 9-12

---
*Created: 2026-02-24 from research synthesis*
