# Architecture Research

**Project:** Reels Script Analyzer
**Researched:** 2026-02-24
**Confidence:** MEDIUM-HIGH (patterns are well-established; Instagram download reliability is a known variable)

---

## System Overview

This is a **local processing pipeline** with a web-based read interface. The shape is: user submits a URL → backend queues a job → pipeline runs (download → audio extract → transcribe → AI analyze) → results persist to SQLite → dashboard displays results.

The system has two distinct concerns that must not be conflated:

1. **Pipeline**: Python-heavy, CPU-bound, can take 30–120 seconds per reel
2. **Dashboard**: HTML/JS read-mostly interface, almost no server load

### Recommended Architecture: Python Monolith

Use a **single FastAPI application** serving both the REST API and static frontend files. No separate frontend build process, no separate worker process for a v1.

**Why monolith over split:**
- Single user, local-only deployment — no scaling pressure
- No network boundary to manage between frontend and backend
- Jinja2 server-rendered templates + HTMX or vanilla JS is sufficient for a read-mostly dashboard
- Splitting into separate React SPA + FastAPI API adds tooling complexity (Node.js, npm, build step, CORS) with zero benefit at this scale

**Project layout:**

```
posts_scraper/
├── app/
│   ├── main.py           # FastAPI app, routes
│   ├── models.py         # SQLAlchemy / SQLite models
│   ├── pipeline/
│   │   ├── downloader.py # yt-dlp wrapper
│   │   ├── transcriber.py# Whisper wrapper
│   │   └── analyzer.py   # LLM/script breakdown
│   ├── static/           # CSS, JS
│   └── templates/        # Jinja2 HTML templates
├── media/
│   ├── videos/           # downloaded .mp4 files
│   └── audio/            # extracted .mp3/.wav files
├── data/
│   └── reels.db          # SQLite database
└── requirements.txt
```

---

## Pipeline Design (download → audio → transcribe → analyze)

The pipeline is a **linear 4-stage sequence**. Each stage has a clear input/output contract and writes its output to the database before passing to the next stage. This makes each stage independently resumable.

```
Stage 1: DOWNLOAD
  Input:  Instagram reel URL (string)
  Action: yt-dlp downloads video to media/videos/{reel_id}.mp4
  Output: local file path saved to DB; status → "downloaded"

Stage 2: AUDIO EXTRACT
  Input:  media/videos/{reel_id}.mp4
  Action: ffmpeg (via yt-dlp post-processor or moviepy) extracts audio
  Output: media/audio/{reel_id}.mp3; status → "audio_extracted"

Stage 3: TRANSCRIBE
  Input:  media/audio/{reel_id}.mp3
  Action: whisper.load_model("base").transcribe(audio_path)
  Output: transcript text + word-level timestamps saved to DB; status → "transcribed"

Stage 4: ANALYZE
  Input:  transcript text
  Action: LLM call with structured output prompt (hook/middle/CTA labels)
  Output: JSON script_sections saved to DB; status → "analyzed"
```

**Key discipline:** Each stage updates `status` in the database immediately on success or failure. This gives the UI something to show and enables retry from any failed stage without rerunning earlier stages.

**Stage 2 note:** yt-dlp can extract audio directly in one step using `--extract-audio` and `--audio-format mp3`, collapsing stages 1 and 2 into a single yt-dlp call. Do this for simplicity — skip saving the raw video unless you anticipate needing it. This saves disk space for a tool with no video playback requirement.

---

## Processing Model (sync vs async)

**Recommendation: FastAPI BackgroundTasks for v1. Thread-based worker, not asyncio.**

### Why not Celery + Redis

Celery requires a separate message broker (Redis or RabbitMQ) running as a separate process. For a single-user local tool with no concurrency requirement (one user, one reel at a time is fine), this is infrastructure overhead with no payoff.

### Why not asyncio for the pipeline

Whisper is a CPU-bound operation. Python's asyncio is designed for I/O-bound work. Running Whisper in an asyncio coroutine would block the entire event loop. The correct primitive for CPU-bound work in a Python async app is `loop.run_in_executor()` with a `ThreadPoolExecutor`. This is functional but adds boilerplate.

### The correct v1 approach: FastAPI BackgroundTasks + threading.Thread

```python
from fastapi import BackgroundTasks

@app.post("/reels")
async def submit_reel(url: str, background_tasks: BackgroundTasks):
    reel_id = create_reel_record(url, status="queued")
    background_tasks.add_task(run_pipeline, reel_id, url)
    return {"id": reel_id, "status": "queued"}

def run_pipeline(reel_id: str, url: str):
    # This runs in a thread managed by FastAPI/Starlette
    # It is synchronous Python — fine for Whisper
    try:
        download(reel_id, url)
        transcribe(reel_id)
        analyze(reel_id)
    except PipelineError as e:
        update_status(reel_id, "failed", error=str(e))
```

FastAPI's `BackgroundTasks` run in a thread pool via Starlette's internals. Since the pipeline function is synchronous (no `async def`), it correctly runs in a thread — not blocking the event loop. This is the appropriate pattern confirmed in FastAPI docs.

**Concurrency limit:** For v1, process one reel at a time. A thread pool size of 1 is fine. If the user submits 5 URLs, they queue up sequentially. This avoids out-of-memory errors from multiple simultaneous Whisper models.

### Status polling for the frontend

Use **simple HTTP polling**, not WebSockets or SSE. The frontend polls `GET /reels/{id}/status` every 3 seconds. This is trivially simple to implement and perfectly adequate for a single-user local tool where the user is watching one or a few reels process.

SSE is worth adding only if you want a real-time progress bar during transcription. That is a v2 concern.

---

## File/Media Storage Strategy

**Store audio files, skip video files (unless you need them).**

yt-dlp can download and extract audio in one operation:

```python
ydl_opts = {
    "format": "bestaudio/best",
    "outtmpl": f"media/audio/{reel_id}.%(ext)s",
    "postprocessors": [{
        "key": "FFmpegExtractAudio",
        "preferredcodec": "mp3",
        "preferredquality": "192",
    }],
}
```

This produces `media/audio/{reel_id}.mp3` directly, with no intermediate video file. Whisper accepts .mp3 directly.

**File naming:** Use the database-generated `reel_id` (UUID or auto-increment integer) as the filename, not the Instagram URL slug. Instagram URLs are long, contain special characters, and change over time. A stable internal ID is cleaner.

**SQLite stores paths, not blobs.** Store `audio_path` as a relative path string like `media/audio/42.mp3`. Do not store binary audio data in SQLite — this would make the DB unnecessarily large and slow.

**File lifecycle:**
- Audio files: keep permanently (they are the source of truth for re-transcription)
- Downloaded video files: delete after audio extraction (or don't download at all per above)
- Transcripts and analyses: stored in SQLite as text; no separate files needed

**Storage estimate:** A 60-second Instagram reel at 192kbps MP3 ≈ 1.4 MB. 1000 reels ≈ 1.4 GB. Acceptable for local storage.

**Directory structure:**

```
media/
  audio/
    1.mp3
    2.mp3
    ...
data/
  reels.db       ← SQLite: all metadata, transcripts, script sections
```

---

## Script Analysis Approach (LLM vs rules)

**Recommendation: OpenAI API (gpt-4o-mini) with structured output as the default. Ollama as an optional local fallback.**

### Option A: Rule-based / heuristic NLP

**Verdict: NOT recommended for this use case.**

Script section boundaries are semantic, not syntactic. "Hook" is not defined by keywords — a hook can be a question, a bold claim, a story opening, or a visual hook described in speech. Regex and keyword matching will produce unreliable, brittle results. This approach also fails for non-English reels.

The only viable rule-based approach is position-based heuristics (first 15% = hook, last 10% = CTA) which is crude and often wrong.

### Option B: OpenAI API (gpt-4o-mini) — Recommended Default

**Cost:** gpt-4o-mini at $0.15/1M input tokens. A 60-second reel transcript is ~200 tokens. Analysis prompt adds ~300 tokens. Total ~500 tokens per reel = ~$0.000075 per reel. 1000 reels = $0.075. Negligible.

**Quality:** GPT-4o-mini reliably understands script structure and can return structured JSON. Use the structured output / function calling API to guarantee valid JSON response.

**Implementation:**

```python
from openai import OpenAI
from pydantic import BaseModel

class ScriptSection(BaseModel):
    label: str  # "hook" | "middle" | "cta"
    text: str
    rationale: str

class ScriptBreakdown(BaseModel):
    sections: list[ScriptSection]

client = OpenAI()

def analyze_transcript(transcript: str) -> ScriptBreakdown:
    response = client.beta.chat.completions.parse(
        model="gpt-4o-mini",
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": transcript}
        ],
        response_format=ScriptBreakdown,
    )
    return response.choices[0].message.parsed
```

**Requires:** `OPENAI_API_KEY` environment variable. One external dependency, but already standard for this type of tool.

### Option C: Ollama (local LLM, no API cost)

**Verdict: Valid alternative if user wants zero external API calls.**

Ollama now supports structured outputs via JSON schema constraints (announced Dec 2024). Use `llama3.2` or `mistral` models with `format=ScriptBreakdown.model_json_schema()`.

**Tradeoffs:**
- No API costs or network dependency
- Requires ~4–8 GB RAM for a capable model (llama3.2:3b needs ~2 GB, quality is lower; llama3.1:8b needs ~5 GB, quality is good)
- Noticeably slower than API call on CPU; GPU helps significantly
- Quality on structured labeling tasks is slightly below GPT-4o-mini

**Decision:** Build the analyzer with an abstracted interface. Default to OpenAI API. Support Ollama as a config-switchable backend. This gives the user flexibility without duplicating logic.

```python
# config.py
ANALYZER_BACKEND = "openai"  # or "ollama"
OPENAI_MODEL = "gpt-4o-mini"
OLLAMA_MODEL = "llama3.2"
OLLAMA_BASE_URL = "http://localhost:11434"
```

---

## Error Handling Patterns

Each pipeline stage has distinct failure modes. Handle them explicitly.

### Stage 1: Download failures

Instagram is the most fragile stage. Known failure modes (confirmed in yt-dlp GitHub issues):

| Error | Cause | Handling |
|-------|-------|----------|
| "Requested content is not available" | Rate limit, private account, deleted reel, or login required | Fail with clear message: "Could not download — reel may be private, deleted, or rate-limited" |
| "Login required" | Instagram requires authentication | Surface message to user; optionally support cookie-based auth |
| HTTP 429 / rate limit | Too many downloads in short time | Retry with exponential backoff (max 3 retries, 5/15/30 second delays) |
| Network timeout | Connection issue | Retry once after 5 seconds |
| Invalid URL | User pasted wrong URL | Validate URL format before queuing (regex check for instagram.com/reel/) |

```python
import yt_dlp, time

def download_reel(reel_id: str, url: str, retries: int = 3):
    for attempt in range(retries):
        try:
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                ydl.download([url])
            return
        except yt_dlp.utils.DownloadError as e:
            if "rate" in str(e).lower() or "429" in str(e):
                wait = 5 * (2 ** attempt)  # 5, 10, 20 seconds
                time.sleep(wait)
                continue
            raise PipelineError(f"Download failed: {e}") from e
    raise PipelineError("Download failed after retries — rate limited or unavailable")
```

### Stage 2: Audio extraction failures

yt-dlp handles audio extraction internally via ffmpeg. Main failure: ffmpeg not installed. Detect at startup:

```python
import shutil
if not shutil.which("ffmpeg"):
    raise RuntimeError("ffmpeg not found. Install ffmpeg and add to PATH.")
```

### Stage 3: Transcription failures

Whisper failures are rare but possible:

| Error | Cause | Handling |
|-------|-------|----------|
| CUDA OOM | GPU out of memory | Catch `torch.cuda.OutOfMemoryError`, retry on CPU with `device="cpu"` |
| Audio file corrupt/empty | Bad download | Validate file size > 10KB before transcribing |
| Unsupported audio format | Codec issue | Catch and log; suggest re-download |

```python
def transcribe(audio_path: str, model_name: str = "base"):
    model = whisper.load_model(model_name, device="cuda" if torch.cuda.is_available() else "cpu")
    try:
        result = model.transcribe(audio_path)
        return result["text"]
    except torch.cuda.OutOfMemoryError:
        model = whisper.load_model(model_name, device="cpu")
        result = model.transcribe(audio_path)
        return result["text"]
```

### Stage 4: Analysis failures

LLM calls can fail due to network issues, API key problems, or malformed responses:

| Error | Cause | Handling |
|-------|-------|----------|
| API key missing/invalid | Config error | Fail fast at startup with clear message |
| Network timeout | API unavailable | Retry once after 10 seconds |
| Parsing error | Malformed structured output | Log raw response; save partial result; mark status as "analysis_failed" |

### General error model

Use a custom `PipelineError` exception with a `stage` attribute. The top-level pipeline runner catches it and updates the DB:

```python
class PipelineError(Exception):
    def __init__(self, message: str, stage: str = "unknown"):
        super().__init__(message)
        self.stage = stage

# In the pipeline runner:
except PipelineError as e:
    db.update(reel_id, status="failed", error_stage=e.stage, error_message=str(e))
```

**Do not surface tracebacks to the UI.** Show a friendly message: "Failed during [stage]: [reason]." The full traceback goes to a log file.

### Status machine

```
queued → downloading → audio_extracted → transcribing → transcribed → analyzing → done
                ↓               ↓                 ↓                 ↓
             failed           failed            failed            failed
             (stage=download) (stage=audio)    (stage=transcribe) (stage=analyze)
```

Storing the failed stage allows the UI to show "Failed during transcription" and potentially offer a "Retry from transcription" button in v2.

---

## Key Architecture Decisions

| Decision | Recommendation | Rationale |
|----------|----------------|-----------|
| Backend framework | FastAPI | Native async + background tasks; auto-generated OpenAPI docs; better type safety than Flask |
| Frontend | Server-rendered Jinja2 templates + HTMX or vanilla JS fetch | No build tooling; no Node.js dependency; sufficient for read-mostly dashboard |
| Background processing | FastAPI BackgroundTasks (thread pool) | No external broker needed; Whisper is CPU-bound so threads are correct primitive |
| Concurrency | Sequential processing (max 1 active pipeline) | Prevents OOM from multiple Whisper models; single user doesn't need parallelism |
| Database | SQLite via SQLAlchemy | Zero-config, file-based, more than sufficient for local single-user storage |
| Media storage | Audio files only (MP3), named by DB ID | Saves disk; no video needed; stable internal IDs over URL slugs |
| Script analysis | OpenAI API (gpt-4o-mini) + Ollama fallback | Near-zero cost; high quality structured output; Ollama available for offline/private use |
| Real-time updates | HTTP polling every 3s | Dead simple; adequate for single user; SSE is a v2 upgrade path |
| Error strategy | Per-stage status in DB + retry logic for download | Enables clear UI feedback; allows future per-stage retry |
| Download tool | yt-dlp with audio-only extraction | Avoids saving video files; well-maintained; handles Instagram URL format |

### What to defer

- WebSockets / SSE for real-time progress (v2 — only needed if users find polling UX poor)
- Celery + Redis (never — overkill for this use case; add only if processing volume grows 100x)
- React/Vue frontend (v2+ — only if dashboard needs complex interactivity)
- Video storage (only if video playback becomes a requirement)
- Ollama auto-detection / model download (v2 — start with config flag; don't build installer logic)

---

## Sources

- FastAPI BackgroundTasks documentation: https://fastapi.tiangolo.com/tutorial/background-tasks/
- FastAPI vs Flask comparison (2025): https://strapi.io/blog/fastapi-vs-flask-python-framework-comparison
- FastAPI Background Tasks vs Celery analysis: https://medium.com/@komalbaparmar007/fastapi-background-tasks-vs-celery-vs-arq-picking-the-right-asynchronous-workhorse-b6e0478ecf4a
- Faster-Whisper + Celery reference architecture: https://github.com/nirnaim/faster-whisper-server
- yt-dlp + whisper CLI pattern: https://github.com/FlyingFathead/youwhisper-cli
- Ollama structured outputs (Dec 2024): https://ollama.com/blog/structured-outputs
- yt-dlp Instagram rate limit issues (ongoing): https://github.com/yt-dlp/yt-dlp/issues/11166
- SSE vs polling vs WebSockets for job status: https://potapov.me/en/make/websocket-sse-longpolling-realtime
- Monolith vs split architecture for small teams: https://bastakiss.com/blog/web-17/beyond-the-frontend-backend-split-when-a-monolithic-approach-makes-sense-610
- FastAPI + SQLite integration: https://fastapi.tiangolo.com/tutorial/sql-databases/
