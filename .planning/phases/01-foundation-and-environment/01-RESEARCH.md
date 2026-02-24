# Phase 1: Foundation and Environment - Research

**Researched:** 2026-02-24
**Domain:** FastAPI project scaffold, SQLite schema initialization, startup health checks, dependency verification (FFmpeg, faster-whisper, Ollama, CUDA)
**Confidence:** HIGH

---

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|-----------------|
| NFR-1 | Verify FFmpeg on PATH, faster-whisper model available, Ollama running and model pulled, CUDA availability — fail fast with clear error messages | FastAPI lifespan context manager runs all checks before accepting traffic; `shutil.which()` for FFmpeg; `ctranslate2` device probe for CUDA; `ollama.list()` + HTTP ping for Ollama; WhisperModel load for model presence |
| FR-7 | Store all reel data in SQLite; track processing state machine `queued → downloading → transcribing → analyzing → done | failed`; on startup mark interrupted jobs as `failed` | `aiosqlite` with WAL mode; CREATE TABLE with status TEXT column; startup SQL `UPDATE reels SET status='failed' WHERE status NOT IN ('done','failed')` |
</phase_requirements>

---

## Summary

Phase 1 establishes the runnable skeleton: a FastAPI app that starts, initializes SQLite, runs startup dependency checks, then serves `GET /health` confirming everything is ready. The work splits cleanly into two plans — (1) project scaffold: directory layout, virtual environment, `requirements.txt`, FFmpeg verification; (2) FastAPI app with lifespan startup checks, SQLite schema creation, and the `/health` endpoint.

The recommended approach uses FastAPI 0.133.0 with the `lifespan` async context manager (the current pattern — `@app.on_event` is deprecated). Startup checks run sequentially before the `yield`: create SQLite tables, reset interrupted jobs, probe FFmpeg, probe CUDA via ctranslate2, ping Ollama server, and verify the target Ollama model exists. If any check fails the process exits with a clear message. `aiosqlite` provides async SQLite access with WAL mode enabled for concurrent reads.

faster-whisper 1.2.1 requires CUDA 12 + cuDNN 9 for GPU acceleration (ctranslate2 ≥ 4.5.0). On Windows, CUDA libraries are obtained from Purfview's pre-packaged builds rather than via `pip install nvidia-*` (which uses Linux paths). The Ollama Python client (0.6.1) talks to a local server on port 11434; server liveness is checked via HTTP GET, model existence via `ollama.list()`.

**Primary recommendation:** Scaffold with `app/` package, use `lifespan` context manager for all startup work, use `aiosqlite` directly (no ORM — this is a single-table app), and fail fast in startup rather than lazily at request time.

---

## Standard Stack

### Core

| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| fastapi | 0.133.0 | Web framework + automatic OpenAPI docs | Current release (2026-02-24); Python ≥ 3.10 required |
| uvicorn[standard] | latest (bundled with fastapi[standard]) | ASGI server | Default FastAPI server; `[standard]` adds performance extras |
| aiosqlite | latest (0.20.x) | Async SQLite access | Official asyncio bridge; zero ORM overhead; perfect for single-table apps |
| faster-whisper | 1.2.1 | Whisper transcription via CTranslate2 | 4× faster than openai/whisper; no PyTorch dependency; chosen in STATE.md |
| ollama | 0.6.1 | Ollama Python client | Official client; sync + async; 0.6.1 released Nov 2025 |
| yt-dlp | latest | Video/audio download (Phase 2) | Installed now to verify it's available |

### Supporting

| Library | Version | Purpose | When to Use |
|---------|---------|---------|-------------|
| python-dotenv | latest | Load `.env` config | Keep model names / paths configurable without code changes |
| httpx | latest (bundled via fastapi[standard]) | HTTP client for Ollama health ping | Already bundled; cleaner than requests for async code |
| ctranslate2 | ≥ 4.5.0 (pulled in by faster-whisper) | CTranslate2 backend | Needed for CUDA 12 + cuDNN 9; version is controlled via faster-whisper |

### Alternatives Considered

| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| aiosqlite (raw SQL) | SQLAlchemy + aiosqlite | ORM adds migration complexity; unnecessary for one table |
| aiosqlite (raw SQL) | SQLModel | Nice but adds Pydantic coupling; overkill for this schema |
| faster-whisper | openai-whisper | PyTorch conflicts; 4× slower; rejected in STATE.md |
| ollama Python client | httpx direct to port 11434 | Client handles error types, model listing; use the client |

**Installation:**
```bash
pip install "fastapi[standard]" aiosqlite faster-whisper ollama yt-dlp python-dotenv
```

> **Windows GPU note:** `nvidia-cublas-cu12` and `nvidia-cudnn-cu12` pip packages use Linux library paths. On Windows, download pre-compiled cuBLAS + cuDNN 9 from Purfview's repository and add to PATH, or install via CUDA Toolkit installer. Do not rely on pip NVIDIA packages on Windows.

---

## Architecture Patterns

### Recommended Project Structure

```
posts_scraper/
├── app/
│   ├── __init__.py
│   ├── main.py          # FastAPI app factory + lifespan + routes import
│   ├── config.py        # Settings via python-dotenv / env vars
│   ├── database.py      # aiosqlite connection helper + schema init
│   ├── health.py        # /health endpoint + individual check functions
│   ├── models.py        # Python dataclasses for Reel, HealthStatus (no ORM)
│   └── routers/
│       └── __init__.py  # (populated in later phases)
├── requirements.txt
├── .env                 # OLLAMA_MODEL=llama3.2, WHISPER_MODEL=medium, DB_PATH=reels.db
├── .env.example
└── .gitignore
```

### Pattern 1: FastAPI Lifespan Context Manager

**What:** All startup/shutdown logic in one `async with` block. Code before `yield` = startup; code after `yield` = shutdown.

**When to use:** Any resource initialization that must complete before the app accepts requests. This is the CURRENT pattern — `@app.on_event("startup")` is deprecated.

**Example:**
```python
# app/main.py
# Source: https://fastapi.tiangolo.com/advanced/events/
from contextlib import asynccontextmanager
from fastapi import FastAPI

@asynccontextmanager
async def lifespan(app: FastAPI):
    # --- Startup: runs before first request ---
    await init_database()         # create tables, reset interrupted jobs
    check_ffmpeg()                # raises SystemExit if missing
    check_cuda()                  # logs warning if unavailable
    await check_ollama()          # raises SystemExit if server/model missing
    load_whisper_model()          # download + load model (blocks until ready)
    yield
    # --- Shutdown: runs after last request ---
    await close_database()

app = FastAPI(lifespan=lifespan)
```

### Pattern 2: Fail-Fast Startup Checks

**What:** Each dependency check is a standalone function that raises `SystemExit` (or logs critical + exits) with a human-readable message on failure.

**When to use:** All NFR-1 checks — FFmpeg, CUDA, Ollama, Whisper model.

**Example:**
```python
# app/health.py
import shutil, sys

def check_ffmpeg() -> dict:
    """Returns status dict; exits process if ffmpeg missing."""
    path = shutil.which("ffmpeg")
    if path is None:
        print("FATAL: ffmpeg not found on PATH. Install from https://ffmpeg.org/download.html")
        sys.exit(1)
    return {"status": "ok", "path": path}

def check_cuda() -> dict:
    """Probe ctranslate2 for CUDA device — no PyTorch needed."""
    try:
        import ctranslate2
        devices = ctranslate2.get_supported_compute_types("cuda")
        return {"status": "ok", "compute_types": list(devices)}
    except Exception as e:
        # CUDA unavailable is a WARNING not fatal (can fall back to CPU)
        return {"status": "unavailable", "detail": str(e)}

async def check_ollama(model: str) -> dict:
    """Ping Ollama server and verify model exists."""
    import httpx, ollama
    try:
        async with httpx.AsyncClient() as client:
            r = await client.get("http://localhost:11434", timeout=3.0)
            r.raise_for_status()
    except Exception:
        print("FATAL: Ollama server not running. Start with: ollama serve")
        sys.exit(1)
    # Check model exists
    listed = ollama.list()
    names = [m.model for m in listed.models]
    if not any(model in name for name in names):
        print(f"FATAL: Ollama model '{model}' not pulled. Run: ollama pull {model}")
        sys.exit(1)
    return {"status": "ok", "model": model}
```

### Pattern 3: aiosqlite Schema Initialization

**What:** Create tables if not exist + reset interrupted jobs in the same startup transaction.

**When to use:** First thing in lifespan before any other checks; idempotent.

**Example:**
```python
# app/database.py
# Source: https://aiosqlite.omnilib.dev/en/stable/api.html
import aiosqlite

DB_PATH = "reels.db"

CREATE_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS reels (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    url         TEXT NOT NULL UNIQUE,
    status      TEXT NOT NULL DEFAULT 'queued',
    hook        TEXT,
    middle      TEXT,
    cta         TEXT,
    transcript  TEXT,
    error_msg   TEXT,
    failed_stage TEXT,
    created_at  TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at  TEXT NOT NULL DEFAULT (datetime('now'))
);
"""

RESET_INTERRUPTED_SQL = """
UPDATE reels
SET status = 'failed', error_msg = 'Interrupted by server restart', updated_at = datetime('now')
WHERE status NOT IN ('done', 'failed', 'queued');
"""

async def init_database():
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("PRAGMA journal_mode=WAL")
        await db.execute("PRAGMA synchronous=NORMAL")
        await db.execute(CREATE_TABLE_SQL)
        await db.execute(RESET_INTERRUPTED_SQL)
        await db.commit()
```

### Pattern 4: /health Endpoint

**What:** Returns JSON with status of each dependency. Returns HTTP 200 if all critical deps OK, HTTP 503 if any critical dep is down.

**When to use:** Always expose `/health` — it's the primary success criterion for Phase 1.

**Example:**
```python
# app/health.py (endpoint section)
from fastapi import APIRouter
from fastapi.responses import JSONResponse

router = APIRouter()

@router.get("/health")
async def health_check():
    checks = {
        "ffmpeg": check_ffmpeg_status(),   # non-blocking status read (cached at startup)
        "cuda": check_cuda_status(),
        "ollama": await check_ollama_status(),
        "whisper_model": check_whisper_model_status(),
    }
    all_ok = all(v["status"] == "ok" for v in checks.values())
    return JSONResponse(
        content={"status": "ok" if all_ok else "degraded", "checks": checks},
        status_code=200 if all_ok else 503,
    )
```

### Anti-Patterns to Avoid

- **`@app.on_event("startup")`:** Deprecated since FastAPI 0.93. Use `lifespan` context manager.
- **Blocking I/O in async startup without executor:** `WhisperModel()` load is CPU-blocking; wrap in `asyncio.get_event_loop().run_in_executor(None, load_fn)` or accept the brief startup block (acceptable for a local tool).
- **SQLAlchemy for a one-table SQLite app:** Adds migrations, session complexity, and import overhead with no benefit.
- **Checking CUDA via `torch.cuda.is_available()`:** PyTorch is not a dependency of this project. Use `ctranslate2.get_supported_compute_types("cuda")` instead.
- **Lazy dependency checks (at request time):** NFR-1 requires fail-fast. All checks MUST run at startup, not on first use.

---

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| Async SQLite access | Custom thread pool wrapper | `aiosqlite` | Already wraps sqlite3 with asyncio correctly; handles thread isolation |
| Ollama HTTP calls | Raw httpx requests to port 11434 | `ollama` Python client | Client handles `ResponseError`, model listing, streaming — all needed in later phases |
| FFmpeg PATH detection | `os.path.exists()` loop over PATH dirs | `shutil.which("ffmpeg")` | stdlib function, handles Windows extensions (.exe), cross-platform |
| ASGI server | Custom server | `uvicorn[standard]` | bundled with `fastapi[standard]`; no extra config needed |
| Browser cookie extraction | Custom SQLite Brave cookie reader | `yt-dlp --cookies-from-browser brave` | yt-dlp handles Brave's encryption (DPAPI on Windows), profile detection, Netscape format conversion |

**Key insight:** This phase is almost entirely wiring existing tools together. The only custom code is the startup check functions and the SQL schema.

---

## Common Pitfalls

### Pitfall 1: Windows CUDA Library Setup

**What goes wrong:** `pip install nvidia-cublas-cu12 nvidia-cudnn-cu12` works on Linux (sets LD_LIBRARY_PATH), but on Windows these packages install shared libraries without updating the Windows DLL search path. faster-whisper/ctranslate2 fails at runtime with a DLL not found error even though the pip packages installed.

**Why it happens:** The Linux pip packages drop `.so` files into site-packages. Windows needs `.dll` files on `PATH` or in the application directory.

**How to avoid:** On Windows, install CUDA libraries via CUDA Toolkit from NVIDIA or download Purfview's pre-compiled cuBLAS + cuDNN 9 DLLs and add to system PATH. Verify with `python -c "from faster_whisper import WhisperModel; m = WhisperModel('tiny', device='cuda')"` before proceeding.

**Warning signs:** `OSError: CUBLAS_STATUS_NOT_INITIALIZED` or `Could not load library cudnn_cnn_infer64_9.dll` at WhisperModel init.

### Pitfall 2: faster-whisper Model Download at Startup Blocks Server

**What goes wrong:** `WhisperModel("medium", device="cuda")` on first run downloads ~1.5 GB from Hugging Face Hub synchronously. If called inside an async function without executor, it blocks the event loop for the full download duration.

**Why it happens:** faster-whisper's model loading is synchronous (no async interface). The download happens inside `WhisperModel.__init__`.

**How to avoid:** Call `WhisperModel(...)` before `yield` in `lifespan` — startup blocking is acceptable. Document that first startup takes 2-5 minutes. Cache is `~/.cache/huggingface/hub/` on Windows (via HuggingFace Hub library). On subsequent starts it loads from cache in seconds.

**Warning signs:** Server appears unresponsive for minutes on first start.

### Pitfall 3: Ollama ResponseError vs. Connection Error

**What goes wrong:** Code catches `ollama.ResponseError` but Ollama server isn't running, so it raises `httpx.ConnectError` (or similar) — a different exception type. The health check passes the wrong branch.

**Why it happens:** `ollama.ResponseError` is for valid HTTP responses with error status. Connection refused raises at the transport layer.

**How to avoid:** Use two separate exception handlers: catch connection errors first (server not running), then `ollama.ResponseError` for API errors. Or use a direct HTTP ping via httpx first, then use the ollama client for model listing.

### Pitfall 4: `lifespan` vs. `@app.on_event` Mutual Exclusion

**What goes wrong:** Developer adds `@app.on_event("startup")` handler thinking it supplements lifespan. FastAPI silently ignores it when `lifespan` is set.

**Why it happens:** FastAPI documentation states: "If you provide a `lifespan` parameter, `startup` and `shutdown` event handlers will no longer be called."

**How to avoid:** Use ONLY `lifespan`. Never mix patterns in the same app.

### Pitfall 5: SQLite WAL Mode and Concurrent Writers

**What goes wrong:** Multiple background tasks try to write simultaneously, causing `database is locked` errors.

**Why it happens:** SQLite WAL allows multiple readers + one writer, but `aiosqlite` uses one thread per connection. If two coroutines open separate connections and write concurrently, SQLite serializes them with a short timeout — which may expire.

**How to avoid:** Use a single shared `aiosqlite` connection (or connection pool) with WAL mode. Set `PRAGMA busy_timeout = 5000` to wait 5 seconds before raising on lock. For Phase 1 this isn't an issue (no background workers), but set it up correctly now.

### Pitfall 6: `reels` Table Status Reset on Restart

**What goes wrong:** On restart, jobs in `downloading`, `transcribing`, or `analyzing` state are left orphaned — the UI shows them as "in progress" forever.

**Why it happens:** Server crash mid-pipeline leaves status != done and != failed.

**How to avoid:** The `RESET_INTERRUPTED_SQL` pattern above — run this in `init_database()` before `yield`. Only `queued`, `done`, `failed` are valid persistent states across restarts.

---

## Code Examples

Verified patterns from official sources:

### FastAPI Lifespan (current pattern)
```python
# Source: https://fastapi.tiangolo.com/advanced/events/
from contextlib import asynccontextmanager
from fastapi import FastAPI

@asynccontextmanager
async def lifespan(app: FastAPI):
    # startup
    yield
    # shutdown

app = FastAPI(lifespan=lifespan)
```

### aiosqlite Table Creation
```python
# Source: https://aiosqlite.omnilib.dev/en/stable/api.html
import aiosqlite

async with aiosqlite.connect("reels.db") as db:
    await db.execute("PRAGMA journal_mode=WAL")
    await db.execute("PRAGMA busy_timeout=5000")
    await db.execute("""
        CREATE TABLE IF NOT EXISTS reels (
            id           INTEGER PRIMARY KEY AUTOINCREMENT,
            url          TEXT NOT NULL UNIQUE,
            status       TEXT NOT NULL DEFAULT 'queued',
            hook         TEXT,
            middle       TEXT,
            cta          TEXT,
            transcript   TEXT,
            error_msg    TEXT,
            failed_stage TEXT,
            created_at   TEXT NOT NULL DEFAULT (datetime('now')),
            updated_at   TEXT NOT NULL DEFAULT (datetime('now'))
        )
    """)
    await db.commit()
```

### faster-whisper Model Load (GPU)
```python
# Source: https://github.com/SYSTRAN/faster-whisper (README)
from faster_whisper import WhisperModel

# device="cuda" for GPU, compute_type="float16" for GPU efficiency
model = WhisperModel("medium", device="cuda", compute_type="float16")
# Falls back gracefully:
# model = WhisperModel("medium", device="cpu", compute_type="int8")
```

### Ollama List + Model Check
```python
# Source: https://github.com/ollama/ollama-python (README)
import ollama

response = ollama.list()
model_names = [m.model for m in response.models]
# model_names example: ['llama3.2:latest', 'qwen2.5:7b']

# Check specific model:
target = "llama3.2"
available = any(target in name for name in model_names)
```

### FFmpeg PATH Check
```python
# Source: Python stdlib docs (shutil.which)
import shutil, sys

ffmpeg_path = shutil.which("ffmpeg")
if ffmpeg_path is None:
    print("ERROR: ffmpeg not found on PATH")
    sys.exit(1)
```

### CUDA Check via ctranslate2 (no PyTorch)
```python
# Source: ctranslate2 / faster-whisper issues #1086, #1401
import ctranslate2

try:
    types = ctranslate2.get_supported_compute_types("cuda")
    cuda_ok = len(types) > 0
except Exception:
    cuda_ok = False
```

### Health Endpoint Response Schema
```json
{
  "status": "ok",
  "checks": {
    "ffmpeg": {"status": "ok", "path": "C:\\ffmpeg\\bin\\ffmpeg.exe"},
    "cuda": {"status": "ok", "compute_types": ["float16", "float32", "int8"]},
    "ollama": {"status": "ok", "model": "llama3.2"},
    "whisper_model": {"status": "ok", "model": "medium", "device": "cuda"}
  }
}
```

---

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| `@app.on_event("startup")` | `lifespan` async context manager | FastAPI 0.93 (2023) | Old way still works but deprecated; lifespan is idiomatic |
| `openai-whisper` + PyTorch | `faster-whisper` + CTranslate2 | 2023 | No PyTorch, 4× faster, lower VRAM |
| `sqlite3` sync in async app | `aiosqlite` | 2019 | Prevents event loop blocking on DB calls |
| Direct HTTP to Ollama REST | `ollama` Python client | 2024 | Client manages connection, error types, streaming |
| `pip install nvidia-*` on Windows | Purfview DLL bundles or CUDA Toolkit | Ongoing | Linux pip packages do not set Windows DLL path |

**Deprecated/outdated:**
- `@app.on_event("startup")` / `@app.on_event("shutdown")`: Works but deprecated; emit DeprecationWarning in recent FastAPI.
- `ctranslate2 < 4.5.0`: Use for CUDA 11 / cuDNN 8 only; current faster-whisper 1.2.1 pulls in ctranslate2 ≥ 4.5.0 (CUDA 12 + cuDNN 9 required).

---

## Open Questions

1. **Which Ollama model is configured?**
   - What we know: STATE.md says "Ollama over OpenAI API" and "fully local" but doesn't specify the model name.
   - What's unclear: `llama3.2`, `qwen2.5`, or another model? This affects the pull command and JSON output format.
   - Recommendation: Make model name an env var (`OLLAMA_MODEL=llama3.2` in `.env`); default to `llama3.2` as a reasonable starting point. The planner can add a note asking the user to confirm.

2. **CUDA version on the user's machine**
   - What we know: STATE.md says "NVIDIA GPU available." CUDA version not specified.
   - What's unclear: Whether CUDA 12 + cuDNN 9 are already installed (required by faster-whisper 1.2.1 / ctranslate2 ≥ 4.5.0).
   - Recommendation: Plan should include a verification step (`nvidia-smi`, check CUDA version) and clear instructions for installing cuDNN 9 from Purfview on Windows. The startup CUDA check will catch this at runtime.

3. **faster-whisper model cache path on Windows**
   - What we know: Models download automatically from HuggingFace Hub on first `WhisperModel()` call. Cache is in HuggingFace Hub cache (`~/.cache/huggingface/hub/` or `%USERPROFILE%\.cache\huggingface\hub\` on Windows).
   - What's unclear: Exact path confirmed. The official PyPI page does not document Windows path.
   - Recommendation: Let faster-whisper use its default cache. If user wants a custom path, set `HF_HOME` env var. No action needed in Phase 1.

---

## Sources

### Primary (HIGH confidence)
- FastAPI official docs — https://fastapi.tiangolo.com/advanced/events/ — lifespan context manager pattern, deprecation of `@app.on_event`
- PyPI fastapi — https://pypi.org/project/fastapi/ — version 0.133.0, Python ≥ 3.10 requirement
- PyPI faster-whisper — https://pypi.org/project/faster-whisper/ — version 1.2.1, CUDA 12 + cuDNN 9 requirement
- PyPI ollama — https://pypi.org/project/ollama/ — version 0.6.1, API methods
- aiosqlite official docs — https://aiosqlite.omnilib.dev/en/stable/api.html — async context manager patterns
- GitHub ollama-python — https://github.com/ollama/ollama-python — `ollama.list()`, `AsyncClient`, `ResponseError`
- GitHub SYSTRAN/faster-whisper — https://github.com/SYSTRAN/faster-whisper — WhisperModel usage, VAD filter

### Secondary (MEDIUM confidence)
- Python stdlib shutil.which docs — https://docs.python.org/3/library/shutil.html — FFmpeg PATH detection on Windows
- faster-whisper issues #1086, #1401 — CUDA compile flags, `ctranslate2.get_supported_compute_types()` pattern (verified against ctranslate2 source behavior)
- zhanymkanov/fastapi-best-practices — https://github.com/zhanymkanov/fastapi-best-practices — project structure patterns

### Tertiary (LOW confidence)
- Windows CUDA DLL installation via Purfview — referenced in faster-whisper README and multiple community sources; specific DLL path behavior not verified against official NVIDIA Windows docs.

---

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH — versions pulled from PyPI directly (fastapi 0.133.0, faster-whisper 1.2.1, ollama 0.6.1)
- Architecture: HIGH — lifespan pattern from official FastAPI docs; aiosqlite from official docs
- Pitfalls: MEDIUM — Windows CUDA DLL issue from community + faster-whisper issues; ctranslate2 behavior from GitHub issues; aiosqlite WAL from official SQLite docs
- CUDA check without PyTorch: MEDIUM — `ctranslate2.get_supported_compute_types` referenced in faster-whisper issues, not in official ctranslate2 docs directly fetched

**Research date:** 2026-02-24
**Valid until:** 2026-03-24 (30 days — stable libraries; faster-whisper releases infrequently)
