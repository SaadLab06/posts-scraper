# Project Research Summary

**Project:** Reels Script Analyzer
**Domain:** Local content analysis pipeline — Instagram reel download, transcription, and AI-powered script segmentation dashboard
**Researched:** 2026-02-24
**Confidence:** HIGH (stack and pitfalls), MEDIUM-HIGH (features and architecture)

---

## Executive Summary

The Reels Script Analyzer is a local-only, single-user Python web application that accepts Instagram reel URLs, downloads audio, transcribes it with Whisper, and uses an LLM to segment the transcript into Hook / Middle / CTA sections for a creator to study. Research across all four domains converges on a single clear architecture: a FastAPI monolith with Jinja2 + HTMX frontend, faster-whisper for transcription, OpenAI gpt-4o-mini for analysis, yt-dlp for download, and SQLite for persistence. There is no meaningful disagreement across research files about the stack — every researcher arrived at the same core components independently.

The recommended approach is to build a linear 4-stage processing pipeline (download → audio extract → transcribe → analyze) running as a FastAPI BackgroundTask in a thread pool, with status persisted to SQLite at every stage transition. The frontend polls for status every 3 seconds via HTMX. The entire system runs from a single `uvicorn` command with no external services required beyond FFmpeg on PATH and an OpenAI API key. This is the simplest architecture that delivers full functionality for the stated use case.

The biggest risks are not architectural — they are environmental. Instagram's session cookie rotation (every ~4 hours) means download authentication will break regularly and must be surfaced clearly to the user. Whisper hallucinations on silent audio or music-heavy reels can silently corrupt the entire analysis pipeline. FFmpeg not being on Windows PATH is the most common setup failure. All three risks have known, buildable solutions: browser-cookie authentication, VAD pre-processing and validation gates between pipeline stages, and a startup dependency check that fails fast before any job is accepted.

---

## Key Findings

### Recommended Stack

Research is unambiguous here. FastAPI is the only viable backend framework because it handles async I/O natively and ships BackgroundTasks — critical for a pipeline where transcription blocks the thread for 30–120 seconds. Flask would freeze the server during transcription. The `faster-whisper` library (CTranslate2 backend) is 4x faster than `openai/whisper` on CPU, which is decisive for a Windows laptop environment with no guaranteed GPU. Raw `sqlite3` is preferred over SQLAlchemy because the schema is simple and the tool will never leave SQLite.

**Core technologies:**
- **FastAPI + Uvicorn**: Backend framework — async-native, BackgroundTasks built-in, no Flask blocking
- **faster-whisper (small model, int8)**: Transcription — 4x faster than openai/whisper on CPU, no PyTorch/CUDA dependency
- **yt-dlp (Python API + browser cookies)**: Download — handles Instagram auth via live browser session, no stored credentials
- **OpenAI gpt-4o-mini**: Script analysis — structured JSON output, sub-cent cost per reel, saves RAM for Whisper
- **Jinja2 + HTMX**: Frontend — no build step, no npm, no Node.js; HTMX handles live status polling
- **SQLite (raw sqlite3)**: Persistence — zero-config, single-file, sufficient for sole-user local library
- **FFmpeg (external)**: Audio extraction — required by yt-dlp; must be on PATH or bundled in `bin/`

**Critical version note:** Use `faster-whisper`, NOT `openai-whisper`. The PyTorch dependency in openai-whisper causes frequent Windows CUDA/version conflicts that faster-whisper avoids entirely.

### Expected Features

Research defines a clear MVP boundary. The must-have set is small and well-scoped; everything beyond it should be deferred until validated by actual use.

**Must have (MVP):**
- URL paste input (single URL) with basic validation
- Multi-step processing status display on the card (Downloading / Transcribing / Analyzing / Done) — user waits 1–3 minutes; blank screen is unacceptable
- Dashboard card list (newest first) with hook text preview
- Detail view with color-coded Hook / Middle / CTA blocks (amber / blue / green)
- Per-section copy-to-clipboard button — this is the primary creator action
- Full raw transcript shown below sections (safety net when AI boundaries are wrong)
- Error state with retry button and human-readable error message
- Persistence across sessions (SQLite)

**Should have (post-validation):**
- Notes field per reel (creator's own analysis layer)
- Full-text search across all transcripts
- Tags per reel for lightweight categorization
- User-editable section boundaries (for when AI segmentation is wrong)
- Batch URL paste

**Defer to v2+:**
- Side-by-side reel comparison (only useful once a library is established)
- Hook library view (needs 20+ reels to be meaningful)
- Video playback (format complexity, not needed for script study)
- Charts and visualizations
- Export to markdown / Notion integration
- Auto-tagging by niche

**Explicit anti-features (never build):**
- Username crawling / bulk scraping — triggers Instagram bot detection
- Script writing / generation — this is analysis only
- Engagement metrics — requires official Instagram Graph API

### Architecture Approach

The system is a Python monolith. One FastAPI process serves both the HTML dashboard and the REST endpoints. The pipeline runs as a synchronous function in a BackgroundTask thread pool — synchronous because Whisper is CPU-bound and must not run in an asyncio coroutine. SQLite is the sole state store; no Redis, no Celery, no message broker. Audio files (MP3) are kept; video files are never stored (yt-dlp extracts audio directly). The pipeline writes status to SQLite at every stage boundary so the frontend always has something to show.

**Major components:**
1. **FastAPI app (`app/main.py`)** — HTTP routes, template rendering, job submission endpoint
2. **Pipeline runner (`app/pipeline/`)** — `downloader.py`, `transcriber.py`, `analyzer.py`; each stage is an independent module with explicit input/output contract and per-stage error handling
3. **Database layer (`app/db.py`)** — raw sqlite3 wrapper; `reels` table with status state machine
4. **Templates + static (`app/templates/`, `app/static/`)** — Jinja2 HTML, HTMX for polling, vanilla CSS
5. **Startup checks** — ffmpeg presence, Whisper model availability, API key validation, CUDA status; fail fast before accepting any job

**Status state machine:**
`queued → downloading → audio_extracted → transcribing → transcribed → analyzing → done`
with `failed` as a terminal state at any stage, storing the failed stage name for UX display.

### Critical Pitfalls

Research identifies 8 CRITICAL pitfalls. These are not theoretical — they are confirmed failure modes from yt-dlp GitHub issues, Whisper discussions, and Windows-specific deployment experience.

1. **Instagram session cookies expire every ~4 hours** — Use `--cookies-from-browser chrome` so yt-dlp reads the live browser session. Detect "login required" in yt-dlp output and surface "Please refresh your Instagram browser session" to the user. Never store a static cookies.txt.

2. **Whisper hallucinations on silence/music-only audio** — Run Voice Activity Detection (VAD via `silero-vad` or `webrtcvad`) before transcription to strip non-speech segments. Set `condition_on_previous_text=False`. After transcription, validate word count is plausible for reel duration (flag if fewer than 1 word per 5 seconds).

3. **Cascading silent failures in the pipeline** — Every stage must validate its output before passing to the next. After download: verify file size > 100KB and audio stream present. After extraction: verify audio is not silent. After transcription: verify word count. After LLM: verify section text is a substring of the transcript. Fail loudly at each gate.

4. **FFmpeg not on Windows PATH** — Check `shutil.which("ffmpeg")` at startup and refuse to start if missing. Recommend `winget install Gyan.FFmpeg` or bundle `ffmpeg.exe` in the project's `bin/` directory and prepend to `os.environ["PATH"]` at runtime.

5. **Python package version conflicts (torch + whisper on Windows)** — Use `faster-whisper` (no PyTorch dependency). Mandate a dedicated `.venv`. Pin all versions in `requirements.txt`. Document install order explicitly.

6. **LLM hallucinating section content not in the transcript** — Instruct in the prompt: "Only use text that appears verbatim in the transcript." Cross-validate post-response: each section's text must be a substring of the original transcript; flag sections that fail this check.

7. **No job persistence across server restart** — Persist all job state to SQLite from creation. On startup, find any jobs in `running` state and mark them `interrupted` so the user knows to resubmit.

8. **URL format instability** — Accept and normalize all Instagram URL formats (`/p/`, `/reel/`, `/reels/`) before passing to yt-dlp. Always run `pip install -U yt-dlp` at setup; pin to a tested version in requirements.

---

## Implications for Roadmap

Research strongly suggests a 4-phase structure that mirrors the dependency chain: environment first, pipeline second, dashboard third, polish fourth. No phase should begin without its predecessor being complete — the pipeline is not testable without a working environment, and the dashboard is meaningless without a working pipeline.

### Phase 1: Foundation and Environment
**Rationale:** Five of the eight critical pitfalls are setup-time failures (FFmpeg, packages, PATH, venv, version conflicts). These must be resolved before any pipeline code is written. A broken environment produces false failures in all subsequent phases.
**Delivers:** Working project skeleton with FastAPI running, SQLite initialized, all dependencies installed and verified, startup health checks passing, and FFmpeg confirmed on PATH.
**Addresses:** Pitfalls — FFmpeg not on PATH, Python package conflicts, CUDA mismatch.
**Includes:**
- Project scaffold (`app/`, `media/`, `data/`, `requirements.txt`, `.venv`)
- FastAPI app with single `/health` endpoint
- SQLite initialization with `reels` table schema
- Startup dependency checks (ffmpeg, faster-whisper, OpenAI key, disk space)
- README with exact setup steps (winget ffmpeg, venv creation, requirements install order)

### Phase 2: Processing Pipeline
**Rationale:** This is the core of the system. Until the pipeline runs end-to-end for a single URL, nothing else is worth building. The pipeline must be tested in isolation before any UI is added.
**Delivers:** A working CLI or test script that accepts an Instagram URL, downloads audio, transcribes it, analyzes it with GPT-4o-mini, and writes the result to SQLite.
**Addresses:** Pitfalls — cookie expiry, hallucinations, cascading silent failures, LLM format inconsistency.
**Includes:**
- `downloader.py`: yt-dlp with browser cookie auth, retry logic (3 retries, exponential backoff), all Instagram URL format normalization
- `transcriber.py`: faster-whisper (small/int8), VAD pre-processing, word_timestamps=True, post-transcription word count validation
- `analyzer.py`: gpt-4o-mini with Pydantic structured output (ScriptBreakdown model), substring cross-validation, graceful fallback on parse failure
- `pipeline_runner.py`: status state machine, per-stage error catching, PipelineError with stage attribute
- Startup: ffmpeg check, API key presence check, "interrupted" job cleanup on restart

### Phase 3: Dashboard and Detail View
**Rationale:** With a working pipeline, the frontend can be built against real data rather than mocks. HTMX polling is trivial to add to a working status field in SQLite.
**Delivers:** Full browser UI — URL submission form, dashboard card list with status, detail view with color-coded sections, per-section copy buttons.
**Addresses:** Features — all MVP must-haves from FEATURES.md.
**Includes:**
- POST `/reels` — submits URL, creates DB row, fires BackgroundTask
- GET `/` — dashboard with reel cards (newest first)
- GET `/reels/{id}` — detail view
- GET `/reels/{id}/status` — polling endpoint (returns HTML fragment for HTMX swap)
- Card states: queued / downloading / transcribing / analyzing / done / failed
- Color-coded Hook (amber) / Middle (blue) / CTA (green) blocks with timestamps
- Per-section copy button + full transcript copy
- Error card with retry button and human-readable error message
- Empty state for first-visit

### Phase 4: Reliability and Polish
**Rationale:** After the full system works end-to-end, harden the rough edges that real usage will expose.
**Delivers:** Reliable operation over days of use: auth refresh guidance, notes field, search, edge case handling.
**Addresses:** Pitfalls — job persistence across restart, cookie expiry UX, short reel handling.
**Includes:**
- Notes field per reel (textarea, saved on blur via HTMX POST)
- Full-text search across transcripts (SQLite FTS or LIKE query)
- Authentication refresh prompt when yt-dlp reports login required
- Short reel detection (< 20 words → skip section analysis, show raw transcript with note)
- Disk space indicator in dashboard header
- GPU/CPU status indicator in dashboard header
- "Interrupted" job state handling on startup

### Phase Ordering Rationale

- Phase 1 before Phase 2: Five critical pitfalls are environment-level. Writing pipeline code before the environment is stable wastes time debugging false failures.
- Phase 2 before Phase 3: The pipeline must produce real data before the UI is meaningful. Building the dashboard against mocked data creates rework when real pipeline output differs (timestamps, word counts, edge cases).
- Phase 3 before Phase 4: Polish and secondary features (notes, search) have no value until the core loop (submit URL → see breakdown) is proven to work reliably.
- Ollama fallback is not in any phase: It is a configuration option that can be added in Phase 2 with a config flag (`ANALYZER_BACKEND=ollama`), but building the installer/auto-detection logic is explicitly deferred to v2.

### Research Flags

Phases likely needing deeper research during planning:
- **Phase 2 (Pipeline):** Instagram download is the most fragile component. The cookie auth approach (`--cookies-from-browser`) needs to be tested against the actual Windows environment before implementation. VAD library selection (silero-vad vs webrtcvad) needs a quick spike to confirm Windows compatibility.
- **Phase 2 (Transcription):** The faster-whisper `small` model recommendation is based on CPU benchmarks from external sources. Actual performance on the target Windows 11 machine should be measured in a spike before committing to `small` vs `medium` as the default.

Phases with standard patterns (skip deeper research):
- **Phase 1 (Foundation):** FastAPI setup, SQLite init, venv creation — all well-documented, no unknowns.
- **Phase 3 (Dashboard):** Jinja2 + HTMX polling pattern is well-documented in FastAPI ecosystem. No novel patterns needed.
- **Phase 4 (Polish):** Notes field, search, error messaging — all standard CRUD patterns.

---

## Open Questions for User

These decisions cannot be resolved from research alone and require user input before or during Phase 1:

1. **OpenAI API key:** Does the user have one? If not, should Ollama be the default instead of a fallback? This changes the Phase 2 implementation priority.

2. **GPU availability:** Does the target Windows 11 machine have an NVIDIA GPU with CUDA support? If yes, `medium` model becomes viable and transcription is significantly faster. If CPU-only, `small` is the recommended default.

3. **Browser for Instagram auth:** Is Chrome or Firefox the primary browser with an active Instagram session? yt-dlp needs to know which browser to read cookies from (`--cookies-from-browser chrome` vs `firefox`).

4. **Audio file retention:** Should audio MP3 files be kept after transcription (allows re-transcription without re-downloading) or deleted to save disk space? Research recommends keeping them; user preference may differ.

5. **Ollama as fallback:** Is offline/private operation important enough to spend implementation time on the Ollama config path in Phase 2, or is OpenAI-only sufficient for MVP?

---

## Confidence Assessment

| Area | Confidence | Notes |
|------|------------|-------|
| Stack | HIGH | All major choices have multiple confirming sources; faster-whisper vs openai-whisper is unambiguous given Windows CPU context |
| Features | MEDIUM-HIGH | MVP boundary is clear and well-reasoned; post-MVP prioritization is research synthesis without a direct comparable product to validate against |
| Architecture | MEDIUM-HIGH | Monolith + BackgroundTasks is well-documented; one tension exists (PITFALLS.md warns BackgroundTasks may be insufficient for Whisper; ARCHITECTURE.md recommends it for v1 — see gap below) |
| Pitfalls | HIGH | All critical pitfalls confirmed across multiple independent sources (yt-dlp issues, Whisper GitHub discussions, Windows-specific reports) |

**Overall confidence:** HIGH for implementation decisions; MEDIUM for feature prioritization beyond MVP.

### Gaps to Address

- **BackgroundTasks vs ProcessPoolExecutor tension:** ARCHITECTURE.md recommends `FastAPI BackgroundTasks` for v1. PITFALLS.md warns that Whisper on CPU can block the server thread and recommends `ProcessPoolExecutor`. Resolution: use BackgroundTasks in Phase 2 and measure actual server responsiveness. If the dashboard becomes unresponsive during transcription, upgrade to ProcessPoolExecutor in Phase 4. This should not block implementation.

- **VAD library selection:** PITFALLS.md recommends `silero-vad` or `webrtcvad` for hallucination prevention but does not evaluate Windows compatibility or installation complexity. A quick Phase 2 spike is needed to confirm one of these works cleanly before committing.

- **faster-whisper model size on actual hardware:** The `small` recommendation is based on benchmark data. Actual performance on the target machine (unknown CPU, unknown RAM) should be verified in Phase 2 before locking in a default.

- **Instagram cookie auth reliability:** The `--cookies-from-browser chrome` approach is the recommended solution but is explicitly noted as fragile. Real-world testing against Instagram URLs is required early in Phase 2 before building UI around it.

---

## Sources

### Primary (HIGH confidence)
- [faster-whisper GitHub — SYSTRAN](https://github.com/SYSTRAN/faster-whisper) — transcription library selection and CPU performance benchmarks
- [yt-dlp GitHub](https://github.com/yt-dlp/yt-dlp) — download tool selection, Instagram URL issues (#11151, #6689, #9538)
- [FastAPI documentation — BackgroundTasks](https://fastapi.tiangolo.com/tutorial/background-tasks/) — processing model
- [OpenAI structured outputs](https://openai.com/index/introducing-structured-outputs-in-the-api/) — LLM analysis approach
- [openai/whisper hallucination discussions (#679, #1606)](https://github.com/openai/whisper/discussions/679) — transcription pitfalls
- [TechCrunch — Whisper hallucination issues (Oct 2024)](https://techcrunch.com/2024/10/26/openais-whisper-transcription-tool-has-hallucination-issues-researchers-say/) — pitfall severity

### Secondary (MEDIUM confidence)
- [FastAPI + HTMX real-time dashboards — TestDriven.io](https://testdriven.io/blog/fastapi-htmx/) — frontend pattern
- [Choosing Whisper variants — Modal blog](https://modal.com/blog/choosing-whisper-variants) — model size guidance
- [Hook-Body-CTA framework — WinAds](https://winads.app/blog/ugc-script-structure-the-hook-body-cta-framework-that-prints-money/) — feature domain knowledge
- [Interactive transcript UX — Mux](https://www.mux.com/blog/interactive-video-transcript) — detail view patterns
- [UI patterns for async workflows — LogRocket](https://blog.logrocket.com/ui-patterns-for-async-workflows-background-jobs-and-data-pipelines) — processing UX
- [Table vs cards UX — uxpatterns.dev](https://uxpatterns.dev/pattern-guide/table-vs-list-vs-cards) — dashboard layout
- [FastAPI background task pitfalls — leapcell.io](https://leapcell.io/blog/understanding-pitfalls-of-async-task-management-in-fastapi-requests) — processing model risks
- [Ollama structured outputs (Dec 2024)](https://ollama.com/blog/structured-outputs) — LLM fallback option

### Tertiary (needs validation during implementation)
- VAD library Windows compatibility — not directly sourced; needs spike
- faster-whisper CPU performance on Windows 11 — benchmarks from Modal blog, not measured on target hardware
- Instagram cookie rotation frequency (~4 hours) — reported in yt-dlp community threads, not officially documented by Meta

---
*Research completed: 2026-02-24*
*Ready for roadmap: yes*
