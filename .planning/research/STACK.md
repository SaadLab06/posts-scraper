# Technology Stack

**Project:** Reels Script Analyzer
**Researched:** 2026-02-24
**Overall confidence:** HIGH (core stack), MEDIUM (LLM analysis approach)

---

## Recommended Stack

| Layer | Technology | Version |
|-------|-----------|---------|
| Backend framework | FastAPI | latest (0.115+) |
| ASGI server | Uvicorn | latest |
| Transcription | faster-whisper | latest (wraps Whisper) |
| Video download | yt-dlp (with cookies) | latest |
| Audio extraction | yt-dlp built-in (FFmpeg) | — |
| Script analysis | OpenAI gpt-4o-mini via API | — |
| Frontend | Jinja2 templates + HTMX + vanilla CSS | — |
| Database | SQLite via raw `sqlite3` module | — |
| Task model | FastAPI BackgroundTasks + in-memory state | — |

---

## Backend Framework

**Recommendation: FastAPI**

FastAPI is the correct choice here over Flask for two concrete reasons:

1. **Async-native.** The pipeline is I/O-heavy: download, transcribe, call OpenAI. FastAPI's ASGI model lets these run without blocking the server process. Flask is WSGI-synchronous — a single in-flight transcription would freeze the entire Flask process.

2. **Background task support built-in.** `BackgroundTasks` ships with FastAPI. For this solo-user local tool, a dedicated queue (Celery, RQ) adds Redis as a dependency and is not warranted. FastAPI's built-in mechanism is sufficient.

Django is excluded because it carries a full ORM, admin, auth, and migrations system — all unnecessary overhead for a single-page local tool.

**Install:**
```bash
pip install fastapi uvicorn[standard]
```

**Run:**
```bash
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

---

## Transcription

**Recommendation: faster-whisper (NOT the original openai/whisper)**

The project mandates Whisper. `faster-whisper` is a drop-in reimplementation using CTranslate2 that is 4x faster on CPU and uses less memory — critical for a Windows 11 laptop where transcription can take minutes on the original library.

- Same model weights, same accuracy
- Does NOT require FFmpeg installed separately (bundles PyAV)
- Python 3.9+ required
- Supports `small`, `medium`, `turbo` models

**Model recommendation: `small` for speed; `turbo` if GPU is available**

On CPU (typical Windows laptop), the `small` model strikes the best balance. `turbo` requires ~6 GB VRAM.

```python
from faster_whisper import WhisperModel

model = WhisperModel("small", device="cpu", compute_type="int8")
segments, info = model.transcribe("audio.mp3")
transcript = " ".join(seg.text for seg in segments)
```

**Install:**
```bash
pip install faster-whisper
```

**Source:** [faster-whisper GitHub](https://github.com/SYSTRAN/faster-whisper)

---

## Video Download

**Recommendation: yt-dlp with `--cookies-from-browser`**

As of 2025, Instagram requires authentication for virtually all reel downloads, including public ones. Both yt-dlp and instaloader hit this wall. The practical resolution:

- Use `yt-dlp` (higher quality, up to 1080x1920) over instaloader (caps at 720x1280)
- Authenticate via `--cookies-from-browser chrome` (or firefox) — this reads the browser's existing Instagram session without requiring the user to store credentials in plaintext

**This means:** the user must be logged into Instagram in their default browser. That is an acceptable constraint for a solo local tool.

yt-dlp can also extract audio directly in the download step (using `FFmpegExtractAudio` postprocessor), collapsing two pipeline steps into one.

```python
import yt_dlp

ydl_opts = {
    "format": "bestaudio/best",
    "outtmpl": "%(id)s.%(ext)s",
    "cookiesfrombrowser": ("chrome",),
    "postprocessors": [{
        "key": "FFmpegExtractAudio",
        "preferredcodec": "mp3",
    }],
}

with yt_dlp.YoutubeDL(ydl_opts) as ydl:
    ydl.download([reel_url])
```

**Note:** FFmpeg must be installed and on PATH for audio extraction. On Windows, download from https://ffmpeg.org/download.html and add to PATH.

**Install:**
```bash
pip install yt-dlp
```

**Source:** [yt-dlp GitHub](https://github.com/yt-dlp/yt-dlp)

---

## Script Analysis (LLM)

**Recommendation: OpenAI gpt-4o-mini with structured JSON output**

Two viable approaches:
1. OpenAI API (gpt-4o-mini) — requires internet + API key, costs ~$0.15/M input tokens
2. Ollama (local) — free, private, but requires ~4–8 GB RAM overhead and model download

**Recommended: OpenAI gpt-4o-mini.** Rationale:

- For a local analysis tool, an internet call for a small structured JSON response (transcript in → JSON out) is not a meaningful constraint
- gpt-4o-mini supports native structured outputs (`response_format: json_schema`) — no parsing hacks needed
- A typical reel transcript is ~300–800 tokens. At $0.15/M input and $0.60/M output, cost per analysis is under $0.001 (less than a tenth of a cent)
- No local GPU RAM consumed; frees resources for Whisper transcription

Ollama is a valid alternative if the user has no OpenAI key or is strictly offline. Flag this as a configuration option in the app (env var `OPENAI_API_KEY` present → use OpenAI; absent → fallback to Ollama with `llama3.2` or `mistral`).

**Example prompt structure:**
```python
from openai import OpenAI
import json

client = OpenAI()

response = client.chat.completions.create(
    model="gpt-4o-mini",
    response_format={"type": "json_object"},
    messages=[
        {"role": "system", "content": (
            "You are a social media script analyst. "
            "Given a reel transcript, identify and return JSON with: "
            "hook (attention-grabbing opening, usually first 3-5 seconds), "
            "middle (main content/value), "
            "cta (call to action or closing). "
            "Be concise. Return only the JSON."
        )},
        {"role": "user", "content": f"Transcript:\n{transcript}"}
    ]
)

breakdown = json.loads(response.choices[0].message.content)
```

**Install:**
```bash
pip install openai
```

---

## Frontend

**Recommendation: Jinja2 templates + HTMX + minimal vanilla CSS**

This is a local, single-user dashboard. The frontend job is:
- A form to paste URLs and submit
- A list of processed reels with status
- A detail view for transcript + breakdown

React or Next.js would add a build system, node_modules, a separate dev server, and CORS configuration — all overhead for functionality achievable with server-rendered HTML.

**HTMX** lets the dashboard update the job list without a full page reload, without any JavaScript written by hand. A single `hx-get` attribute on the reel list polls for updates while a job is processing. This is appropriate for this use case.

**Jinja2** is FastAPI's built-in template engine (via `Jinja2Templates`). No separate frontend server is needed — FastAPI serves HTML fragments and full pages from the same process.

**Stack:**
- `fastapi` serves Jinja2 templates at page routes
- HTMX CDN (no npm, no build step) handles dynamic updates
- Vanilla CSS or a single-file CSS reset (e.g., PicoCSS) for baseline styling

```bash
pip install jinja2
```

HTMX via CDN in the base template:
```html
<script src="https://unpkg.com/htmx.org@2.0.3"></script>
```

---

## Database

**Recommendation: SQLite via Python's built-in `sqlite3` module**

For a solo local tool with no concurrent writers, SQLite is the correct choice. No server, no setup, no migration toolchain needed.

**Use raw `sqlite3`, not SQLAlchemy.** SQLAlchemy adds abstraction worth paying for when you might switch databases or need ORM features. This project will never leave SQLite, and the schema is simple (one `reels` table). Raw `sqlite3` is faster and zero-dependency.

```python
import sqlite3

def init_db(db_path: str):
    conn = sqlite3.connect(db_path)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS reels (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            url TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'pending',
            transcript TEXT,
            hook TEXT,
            middle TEXT,
            cta TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    conn.commit()
    conn.close()
```

Database file: `reels.db` in the project root. Backed up by copying one file.

---

## Pipeline Architecture

The pipeline is a linear async chain: each stage hands off to the next.

```
[User pastes URL]
      |
      v
POST /analyze
      |
      v
[Create DB row: status=pending]
      |
      v
[FastAPI BackgroundTask starts]
      |
      +---> 1. yt-dlp download + audio extract  → tmp/{id}.mp3
      |
      +---> 2. faster-whisper transcribe         → transcript string
      |
      +---> 3. OpenAI gpt-4o-mini analyze        → {hook, middle, cta}
      |
      +---> 4. Write to DB: status=done
      |
[Frontend polls GET /reels/{id}/status via HTMX hx-get every 3s]
      |
      v
[Status becomes done → HTMX swaps in result card]
```

**Progress tracking** without Celery: store `status` field in the DB (`pending` → `transcribing` → `analyzing` → `done` | `error`). The background task updates this field at each stage. The frontend polls a lightweight `/reels/{id}/status` endpoint that returns a JSON or HTML fragment. This is sufficient for a single-user tool.

**Temp files:** Store downloaded audio in a `tmp/` directory. Clean up after transcription completes (delete the mp3).

---

## Key Libraries — Full Install

```bash
# Core framework
pip install fastapi uvicorn[standard] jinja2

# Transcription
pip install faster-whisper

# Video download
pip install yt-dlp

# LLM analysis
pip install openai

# (Optional) Ollama fallback
pip install ollama
```

**External dependency (manual install):**
- FFmpeg: https://ffmpeg.org/download.html — required for audio extraction via yt-dlp. Must be on Windows PATH.

---

## Trade-offs Considered

| Decision | Chosen | Rejected | Why |
|----------|--------|----------|-----|
| Backend framework | FastAPI | Flask | Async required for non-blocking pipeline; BackgroundTasks built-in |
| Backend framework | FastAPI | Django | Django is over-engineered for a local single-page tool |
| Whisper implementation | faster-whisper | openai/whisper | 4x faster CPU performance, less memory, no separate FFmpeg needed |
| Frontend | Jinja2 + HTMX | React/Next.js | No build step, no npm, adequate for dashboard needs |
| Database | SQLite (raw sqlite3) | PostgreSQL, SQLAlchemy | No server needed, schema is simple, raw is faster |
| Script analysis | OpenAI API | Ollama local | Simpler setup, sub-cent cost, saves RAM for Whisper |
| Task queue | BackgroundTasks + DB polling | Celery + Redis | Redis is an unnecessary dependency for a single-user local tool |
| Video downloader | yt-dlp | instaloader | Higher resolution (1080p vs 720p); better maintained extractor |

---

## Sources

- [FastAPI vs Flask 2025 — PyCharm Blog](https://blog.jetbrains.com/pycharm/2025/02/django-flask-fastapi/)
- [FastAPI Background Tasks](https://fastapi.tiangolo.com/tutorial/background-tasks/)
- [FastAPI + HTMX real-time dashboards — TestDriven.io](https://testdriven.io/blog/fastapi-htmx/)
- [faster-whisper GitHub (SYSTRAN)](https://github.com/SYSTRAN/faster-whisper)
- [openai/whisper GitHub](https://github.com/openai/whisper)
- [yt-dlp GitHub](https://github.com/yt-dlp/yt-dlp)
- [Instagram reel login requirement — yt-dlp issues](https://github.com/yt-dlp/yt-dlp/issues/11151)
- [Ollama structured outputs](https://ollama.com/blog/structured-outputs)
- [OpenAI structured outputs](https://openai.com/index/introducing-structured-outputs-in-the-api/)
- [GPT-4o-mini pricing 2026](https://pricepertoken.com/pricing-page/model/openai-gpt-4o-mini)
- [Choosing Whisper variants — Modal blog](https://modal.com/blog/choosing-whisper-variants)
