# Phase 2: Processing Pipeline - Research

**Researched:** 2026-02-25
**Domain:** Audio download (yt-dlp), transcription (faster-whisper), LLM analysis (Ollama), async pipeline orchestration (FastAPI BackgroundTasks + asyncio)
**Confidence:** HIGH (core stack verified via official docs and GitHub source)

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions

#### Transcription tuning
- Use faster-whisper `medium` model with GPU acceleration
- Hallucination detection via word-count vs audio duration ratio (not VAD-based speech time)
- Music-only / no-speech reels: mark as `done` with a "no speech detected" flag (not `failed`)
- Background music behind speech: trust Whisper's built-in noise robustness, no special pre-processing
- VAD pre-processing enabled for silence stripping (per requirements)
- `condition_on_previous_text=False` to reduce hallucinations (per requirements)

#### Script analysis
- Use Gemma 2 9B via Ollama for Hook / Middle / CTA breakdown
- Strict substring cross-validation: each section's text must appear verbatim in the transcript
- On validation failure: retry LLM once, then store raw transcript without section breakdown (mark analysis as `partial`)
- Short reels (< 20 words): skip LLM analysis, label entire transcript as "Hook" (best-effort single section)
- Use Ollama structured JSON output for section extraction

#### Pipeline orchestration
- Up to 2 concurrent reel processing (one downloading while another transcribes/analyzes)
- Status updates at stage-level plus optional progress hints (e.g., "transcribing: 45% complete")
- On failure: clean up everything (delete temp files, set status to `failed` with error message, clean slate for retry)
- `POST /reels` returns immediately with reel ID + `queued` status (non-blocking, client polls for updates)
- Status state machine: `queued -> downloading -> transcribing -> analyzing -> done | failed`

### Claude's Discretion
- Download retry strategy details (exponential backoff timing, max retries)
- Exact word-count/duration thresholds for hallucination detection
- Concurrency implementation (asyncio semaphore, task queue, etc.)
- Progress hint calculation method for transcription stage
- Temp file location and naming strategy
- Ollama prompt engineering for section breakdown

### Deferred Ideas (OUT OF SCOPE)
None -- discussion stayed within phase scope
</user_constraints>

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|-----------------|
| FR-1 | Accept Instagram reel URL, validate format, normalize variants, show processing status | URL validation regex + immediate API response + aiosqlite status writes |
| FR-2 | Download audio via yt-dlp + Brave cookies, audio-only, retry on rate limit, delete after transcription | yt-dlp `YoutubeDL` Python API with `cookiesfrombrowser` tuple, `FFmpegExtractAudio` postprocessor, retry config |
| FR-3 | Transcribe with faster-whisper, CUDA, medium model, word timestamps, VAD, hallucination guard, `condition_on_previous_text=False` | `WhisperModel.transcribe()` params verified; `TranscriptionInfo.duration` available for word-ratio check |
| FR-4 | Analyze transcript with Ollama structured JSON, Hook/Middle/CTA, cross-validate sections as substrings | Ollama `format=Schema.model_json_schema()` with Pydantic; `AsyncClient` available |
| FR-7 | SQLite persistence, status state machine, interrupted jobs reset on startup | Already implemented in Phase 1 (`database.py`, `models.py`); aiosqlite UPDATE pattern needed |
| NFR-3 | Per-stage error catching, human-readable messages, "login required" detection | yt-dlp `DownloadError` exception; error string matching for Instagram auth errors |
</phase_requirements>

---

## Summary

This phase wires three synchronous-heavy libraries (yt-dlp, faster-whisper, Ollama) into a FastAPI async pipeline. The core challenge is that all three libraries are **blocking** — yt-dlp does network I/O in threads, faster-whisper does GPU compute synchronously, and the Ollama Python client can be used via its `AsyncClient`. The standard pattern is `asyncio.to_thread()` for yt-dlp and faster-whisper (ThreadPoolExecutor only — yt-dlp contains file handle objects that cannot cross process boundaries), and `AsyncClient` for Ollama.

Concurrency is controlled via `asyncio.Semaphore(2)` held at pipeline level. FastAPI `BackgroundTasks` fires the coroutine; the coroutine itself awaits the semaphore before starting work. Status updates are written to SQLite via aiosqlite at each stage boundary — this is the poll-friendly pattern already built in Phase 1.

The biggest non-obvious hazard is the yt-dlp `cookiesfrombrowser` API parameter: it **must** be a 4-tuple `('brave', None, None, None)`, not a string — passing a string causes a silent TypeError that explodes it into characters.

**Primary recommendation:** Use `asyncio.to_thread()` for yt-dlp and faster-whisper blocking calls, `ollama.AsyncClient` for LLM analysis, `asyncio.Semaphore(2)` for concurrency control, and write status to aiosqlite before and after each stage.

---

## Standard Stack

### Core
| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| yt-dlp | 2026.02.04+ (latest) | Instagram audio download + cookie auth | Only maintained youtube-dl fork; native Instagram extractor; `--cookies-from-browser brave` support |
| faster-whisper | latest (GitHub SYSTRAN/faster-whisper) | GPU-accelerated transcription | 4x faster than openai/whisper, CTranslate2 backend, already loaded in `health.py` |
| ollama (Python) | 0.4+ | LLM inference with structured output | Already chosen; `AsyncClient` for async; native Pydantic schema support via `format=` |
| pydantic | v2 | Structured output schema definition + validation | Used for `model_json_schema()` to Ollama `format=`; `model_validate_json()` for response parsing |
| aiosqlite | existing | Status writes at each pipeline stage | Already established in Phase 1 -- shared `_db` connection with WAL mode |

### Supporting
| Library | Version | Purpose | When to Use |
|---------|---------|---------|-------------|
| asyncio.Semaphore | stdlib | Limit concurrent pipeline runs to 2 | Wrap entire pipeline coroutine body |
| asyncio.to_thread | stdlib (3.9+) | Run blocking yt-dlp / faster-whisper in thread | Every blocking call that cannot use AsyncClient |
| pathlib.Path / tempfile | stdlib | Temp audio file management | Naming, cleanup on failure |
| re | stdlib | Instagram URL validation and normalization | `/p/`, `/reel/`, `/reels/` pattern matching |

### Alternatives Considered
| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| `asyncio.to_thread` | `loop.run_in_executor(ThreadPoolExecutor)` | `to_thread` is simpler and idiomatic Python 3.9+; `run_in_executor` gives more control but adds boilerplate |
| `asyncio.to_thread` | `loop.run_in_executor(ProcessPoolExecutor)` | ProcessPoolExecutor cannot be used with yt-dlp -- the `YoutubeDL` object contains file handles that cannot be passed across process boundaries |
| `ollama.AsyncClient` | `asyncio.to_thread` + `ollama.chat()` | `AsyncClient` is native async; preferred for I/O-bound LLM calls |
| FastAPI `BackgroundTasks` | Celery / ARQ | BackgroundTasks is sufficient for single-process single-user tool; Celery adds Redis dependency |
| Pydantic schema | raw dict JSON schema | Pydantic gives validation and type checking after response; dict gives no guard |

**Installation (all already in requirements.txt from Phase 1):**
```bash
pip install yt-dlp faster-whisper ollama pydantic
```

---

## Architecture Patterns

### Recommended Project Structure
```
app/
├── main.py           # FastAPI app + lifespan (Phase 1 complete)
├── database.py       # aiosqlite shared connection (Phase 1 complete)
├── models.py         # Reel dataclass + STATUS_* constants (Phase 1 complete)
├── health.py         # /health endpoint + cached whisper_model (Phase 1 complete)
├── config.py         # Env vars (Phase 1 complete)
├── routers/
│   └── reels.py      # POST /reels endpoint + GET /reels/:id
└── pipeline/
    ├── __init__.py
    ├── runner.py     # Pipeline orchestrator: semaphore + stage sequencing
    ├── downloader.py # yt-dlp wrapper: download audio, handle errors
    ├── transcriber.py # faster-whisper wrapper: transcribe, hallucination guard
    └── analyzer.py   # Ollama wrapper: structured breakdown, cross-validation
```

### Pattern 1: Blocking Library in Async Context

**What:** Wrap synchronous blocking calls (yt-dlp, faster-whisper) in `asyncio.to_thread()` so they run in the default ThreadPoolExecutor without blocking the event loop.

**When to use:** Any call that does CPU or synchronous I/O -- yt-dlp's `extract_info()` and faster-whisper's `model.transcribe()`.

**Example:**
```python
# Source: FastAPI docs + Python 3.9 asyncio.to_thread docs
import asyncio

async def run_download(url: str, output_path: str) -> None:
    # yt-dlp is synchronous -- runs in thread pool
    await asyncio.to_thread(_download_sync, url, output_path)

def _download_sync(url: str, output_path: str) -> None:
    # YoutubeDL MUST be instantiated inside the thread function, not outside
    ydl_opts = {
        'format': 'bestaudio/best',
        'outtmpl': output_path,
        'cookiesfrombrowser': ('brave', None, None, None),  # 4-tuple, NOT string
        'postprocessors': [{'key': 'FFmpegExtractAudio', 'preferredcodec': 'm4a'}],
        'retries': 3,
        'quiet': True,
        'no_warnings': False,
    }
    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        ydl.download([url])
```

### Pattern 2: Semaphore-Gated Pipeline Coroutine

**What:** An `asyncio.Semaphore(2)` limits concurrent pipeline runs. The semaphore is acquired before the first stage and released when the pipeline finishes (success or failure). Status is written to DB at every stage boundary.

**When to use:** The `run_pipeline()` coroutine called from BackgroundTasks.

**Example:**
```python
# Source: asyncio docs + FastAPI background task pattern
import asyncio

_semaphore = asyncio.Semaphore(2)

async def run_pipeline(reel_id: int, url: str) -> None:
    async with _semaphore:
        try:
            await update_status(reel_id, "downloading")
            audio_path = await download_audio(url, reel_id)

            await update_status(reel_id, "transcribing")
            transcript, word_count, duration = await transcribe_audio(audio_path)
            audio_path.unlink(missing_ok=True)  # delete immediately after transcription

            await update_status(reel_id, "analyzing")
            hook, middle, cta = await analyze_transcript(transcript, word_count)

            await update_status(reel_id, "done", hook=hook, middle=middle, cta=cta, transcript=transcript)

        except Exception as e:
            await update_status(reel_id, "failed", error_msg=human_readable(e))
            cleanup_temp_files(reel_id)
```

### Pattern 3: Ollama AsyncClient with Pydantic Structured Output

**What:** Use `ollama.AsyncClient().chat()` with `format=Schema.model_json_schema()` to get type-safe JSON from the LLM.

**When to use:** All LLM inference calls -- this is native async and avoids threading.

**Example:**
```python
# Source: https://ollama.com/blog/structured-outputs + ollama-python README
from ollama import AsyncClient
from pydantic import BaseModel

class ScriptBreakdown(BaseModel):
    hook: str
    middle: str
    cta: str

async def analyze_transcript(transcript: str) -> ScriptBreakdown:
    response = await AsyncClient().chat(
        model='gemma2:9b',
        messages=[{
            'role': 'user',
            'content': f"Analyze this reel transcript and break it into hook, middle, and CTA sections.\n\nTranscript:\n{transcript}"
        }],
        format=ScriptBreakdown.model_json_schema(),
        options={'temperature': 0},  # deterministic for schema compliance
    )
    return ScriptBreakdown.model_validate_json(response.message.content)
```

### Pattern 4: faster-whisper Transcription with Hallucination Guard

**What:** Consume the segment generator with `list()` to force full transcription, then check word count against audio duration for hallucination detection.

**When to use:** All transcription calls. The generator does NOT run until iterated -- calling `list()` forces it.

**Example:**
```python
# Source: https://github.com/SYSTRAN/faster-whisper (README + transcribe.py)
from app.health import whisper_model  # cached module-level instance from Phase 1

def _transcribe_sync(audio_path: str) -> tuple[str, int, float]:
    segments, info = whisper_model.transcribe(
        audio_path,
        vad_filter=True,
        condition_on_previous_text=False,
        word_timestamps=True,
        no_speech_threshold=0.6,
        compression_ratio_threshold=2.4,
    )
    # CRITICAL: must consume generator -- transcription runs here
    segment_list = list(segments)
    transcript = " ".join(s.text.strip() for s in segment_list).strip()
    word_count = len(transcript.split()) if transcript else 0
    return transcript, word_count, info.duration

async def transcribe_audio(audio_path: str) -> tuple[str, int, float]:
    return await asyncio.to_thread(_transcribe_sync, audio_path)
```

**Hallucination guard (Claude's discretion -- recommended thresholds):**
```python
def check_hallucination(word_count: int, duration_seconds: float) -> bool:
    """Return True if transcript appears hallucinated."""
    if duration_seconds < 1.0:
        return True
    words_per_minute = (word_count / duration_seconds) * 60
    # Normal speech: 100-180 WPM. >300 WPM is almost certainly hallucination.
    return words_per_minute > 300

def check_no_speech(word_count: int, duration_seconds: float) -> bool:
    """Return True if audio appears to be music/silence with no speech."""
    if duration_seconds < 1.0:
        return True
    words_per_minute = (word_count / duration_seconds) * 60
    # < 5 WPM on audio > 5s is likely no speech
    return words_per_minute < 5 and duration_seconds > 5.0
```

### Anti-Patterns to Avoid

- **Passing `cookiesfrombrowser` as a string:** `'cookiesfrombrowser': 'brave'` causes a silent TypeError -- yt-dlp unpacks the string into characters. Always use a 4-tuple: `('brave', None, None, None)`.
- **Instantiating YoutubeDL outside thread:** The `YoutubeDL` object contains open file handles. Must be created inside the function called by `asyncio.to_thread`.
- **Calling yt-dlp with a process pool:** `YoutubeDL` contains objects that cannot be passed across process boundaries. Use ThreadPoolExecutor (default `to_thread` executor) only.
- **Not consuming the segments generator:** `segments, info = model.transcribe(...)` -- `segments` is a lazy generator. `info.duration` is immediately available but segment text is NOT until you iterate. Always call `list(segments)` before using transcript text.
- **BackgroundTasks sequential by default:** Multiple `background_tasks.add_task()` calls on different requests run sequentially in Starlette. Use `asyncio.Semaphore` and fire actual async coroutines inside the background task to get true concurrency.

---

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| Instagram cookie authentication | Custom cookie extractor from Brave profile | `yt-dlp` with `cookiesfrombrowser=('brave', None, None, None)` | Cookie decryption varies by OS/browser version; yt-dlp handles AES, DPAPI, keyring |
| Retry with exponential backoff | Custom retry loop with `time.sleep` | yt-dlp `retries` + `extractor_retries` config keys | yt-dlp has built-in retry with configurable sleep functions per error type |
| Audio format extraction | FFmpeg subprocess directly | yt-dlp `FFmpegExtractAudio` postprocessor | yt-dlp manages FFmpeg invocation, temp file cleanup, and format fallback |
| VAD silence stripping | Custom audio preprocessing | faster-whisper `vad_filter=True` (Silero VAD built-in) | Silero VAD processes 30s chunks in < 1ms; handles edge cases in speech detection |
| JSON schema enforcement on LLM | Prompt-parsing with regex | Ollama `format=Schema.model_json_schema()` | Grammar-based constraint built into Ollama inference; regex fails on multi-line/nested |
| Pydantic validation of LLM response | Manual JSON parsing | `Schema.model_validate_json(response.message.content)` | Catches schema violations with typed errors; free re-validation on retry |

**Key insight:** Each of yt-dlp, faster-whisper, and Ollama have solved the hardest problems in their domain (auth, VAD, grammar-constrained generation). The pipeline's job is to sequence them, handle failures, and update DB state -- not to re-implement their core functionality.

---

## Common Pitfalls

### Pitfall 1: `cookiesfrombrowser` String vs Tuple
**What goes wrong:** `yt_dlp.DownloadError` or silent auth failure -- yt-dlp treats the string `'brave'` as an iterable and tries to unpack each character.
**Why it happens:** The Python API option `cookiesfrombrowser` expects a 4-tuple `(browser, keyring, profile, container)`. The CLI parser converts `--cookies-from-browser brave` to this tuple internally. When using the Python API directly, you must provide the tuple yourself.
**How to avoid:** Always use `'cookiesfrombrowser': ('brave', None, None, None)`.
**Warning signs:** `TypeError: cannot unpack non-sequence str` or cookies not being read (gets login-required error even though user is logged in to Brave).

### Pitfall 2: Consuming faster-whisper Generator Lazily
**What goes wrong:** `info.duration` works fine, but `transcript` is empty or processing blocks unexpectedly.
**Why it happens:** `model.transcribe()` returns `(generator, TranscriptionInfo)`. The generator does not run transcription until iterated. If you access `info.duration_after_vad` and then lazily iterate segments, transcription happens at an unexpected time.
**How to avoid:** Immediately call `segment_list = list(segments)` right after `model.transcribe()`. This forces full transcription synchronously within the `to_thread()` call.
**Warning signs:** Empty transcript string; no GPU activity after `transcribe()` call returns.

### Pitfall 3: Blocking the Event Loop with faster-whisper
**What goes wrong:** FastAPI stops responding to all requests during transcription. Status poll requests from Phase 3 HTMX timeout.
**Why it happens:** `model.transcribe()` is synchronous and CPU/GPU intensive. If called directly in an `async def` function, it blocks the entire asyncio event loop.
**How to avoid:** Wrap in `asyncio.to_thread(model.transcribe, audio_path, ...)`. Do NOT call `model.transcribe()` directly inside an `async def`.
**Warning signs:** Server unresponsive for 10-60 seconds during transcription; all concurrent requests queue up.

### Pitfall 4: yt-dlp Cannot Cross Process Boundaries
**What goes wrong:** Error when trying to run yt-dlp downloads in a process pool for true parallelism.
**Why it happens:** `YoutubeDL` holds open file handles (stdout/stderr wrappers) that cannot be transferred across process boundaries.
**How to avoid:** Use `asyncio.to_thread()` (ThreadPoolExecutor) and create `YoutubeDL` inside the worker function. For download + transcription parallelism, use `asyncio.Semaphore` with `asyncio.create_task`.
**Warning signs:** Immediate error on first download attempt when using ProcessPoolExecutor.

### Pitfall 5: Instagram Auth Errors Not Distinguished From Rate Limits
**What goes wrong:** User sees "download failed" with no actionable guidance. The error from Instagram is "Requested content is not available, rate-limit reached or login required" -- a single error message for two different problems.
**Why it happens:** Instagram returns the same HTTP response for both rate limiting and unauthenticated requests. yt-dlp raises `DownloadError` with this string for both cases.
**How to avoid:** Inspect the `DownloadError` message string. If it contains "login required" or "rate-limit", produce human-readable guidance: "Instagram session expired -- open Instagram in Brave and try again." Store as `error_msg` in DB.
**Warning signs:** Repeated failures on different URLs; log shows "login required" in error message.

### Pitfall 6: Ollama Structured Output Schema Non-Compliance
**What goes wrong:** `ValidationError` when calling `ScriptBreakdown.model_validate_json(response.message.content)` because Gemma 2 9B occasionally adds prose despite schema constraint.
**Why it happens:** Structured output (grammar-constrained) is more reliable than pure prompting but not 100% guaranteed. Low temperature helps but does not eliminate this risk entirely.
**How to avoid:** Set `temperature=0` in Ollama options. Include explicit JSON-only instruction in prompt. On `ValidationError`, retry once. After second failure, mark analysis as `partial` and store raw transcript.
**Warning signs:** `ValidationError: 1 validation error for ScriptBreakdown`; JSON with extra keys or missing required fields.

### Pitfall 7: CUDA Version Mismatch with ctranslate2
**What goes wrong:** `faster-whisper` fails to load with CUDA; falls back to CPU silently (or crashes).
**Why it happens:** Latest ctranslate2 requires CUDA 12 + cuDNN 9. Older NVIDIA setups with CUDA 11 or cuDNN 8 will fail.
**How to avoid:** Phase 1 already handles this with graceful CPU fallback in `check_whisper_model()`. The Phase 2 transcriber should reuse the cached `whisper_model` from `health.py` -- if it loaded with CUDA, transcription uses GPU; if it fell back to CPU, it still works (just slower).
**Warning signs:** `check_cuda()` returns `status: unavailable`; transcription takes 5-10x longer than expected.

---

## Code Examples

### yt-dlp Audio Download (Python API)
```python
# Source: github.com/yt-dlp/yt-dlp YoutubeDL.py + issues/10196 (cookiesfrombrowser tuple format)
import yt_dlp

def _download_audio_sync(url: str, output_path: str) -> None:
    """Synchronous download -- call via asyncio.to_thread()."""
    ydl_opts = {
        'format': 'bestaudio/best',
        'outtmpl': output_path,
        'cookiesfrombrowser': ('brave', None, None, None),  # 4-tuple required
        'postprocessors': [{
            'key': 'FFmpegExtractAudio',
            'preferredcodec': 'm4a',
        }],
        'retries': 3,
        'extractor_retries': 3,
        'quiet': True,
        'no_warnings': False,
    }
    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        ydl.download([url])

async def download_audio(url: str, output_path: str) -> None:
    await asyncio.to_thread(_download_audio_sync, url, output_path)
```

### faster-whisper Transcription with VAD
```python
# Source: github.com/SYSTRAN/faster-whisper README + transcribe.py signature
from app.health import whisper_model  # reuse Phase 1 cached model

def _transcribe_sync(audio_path: str) -> tuple[str, int, float]:
    """Synchronous transcription -- call via asyncio.to_thread()."""
    segments, info = whisper_model.transcribe(
        audio_path,
        vad_filter=True,
        condition_on_previous_text=False,
        word_timestamps=True,
        no_speech_threshold=0.6,
        compression_ratio_threshold=2.4,
    )
    # MUST consume generator to force transcription
    segment_list = list(segments)
    transcript = " ".join(s.text.strip() for s in segment_list).strip()
    word_count = len(transcript.split()) if transcript else 0
    return transcript, word_count, info.duration

async def transcribe_audio(audio_path: str) -> tuple[str, int, float]:
    return await asyncio.to_thread(_transcribe_sync, audio_path)
```

### Ollama Structured Breakdown
```python
# Source: https://ollama.com/blog/structured-outputs + ollama-python README
from ollama import AsyncClient
from pydantic import BaseModel

class ScriptBreakdown(BaseModel):
    hook: str
    middle: str
    cta: str

ANALYZE_PROMPT = """\
You are analyzing a social media reel transcript. Break it into exactly three sections:
- hook: The opening lines that grab attention (first 1-3 sentences)
- middle: The main content/value delivery
- cta: The call-to-action at the end

Return ONLY JSON matching the schema. Each section text MUST be taken verbatim from the transcript.

Transcript:
{transcript}
"""

async def analyze_script(transcript: str, model: str = 'gemma2:9b') -> ScriptBreakdown:
    response = await AsyncClient().chat(
        model=model,
        messages=[{'role': 'user', 'content': ANALYZE_PROMPT.format(transcript=transcript)}],
        format=ScriptBreakdown.model_json_schema(),
        options={'temperature': 0},
    )
    return ScriptBreakdown.model_validate_json(response.message.content)
```

### POST /reels Endpoint with BackgroundTasks
```python
# Source: FastAPI docs https://fastapi.tiangolo.com/tutorial/background-tasks/
from fastapi import APIRouter, BackgroundTasks
from pydantic import BaseModel
import asyncio

router = APIRouter()
_semaphore = asyncio.Semaphore(2)

class ReelSubmission(BaseModel):
    url: str

@router.post("/reels", status_code=202)
async def submit_reel(submission: ReelSubmission, background_tasks: BackgroundTasks):
    url = normalize_instagram_url(submission.url)
    reel_id = await create_reel(url)
    background_tasks.add_task(run_pipeline_with_semaphore, reel_id, url)
    return {"id": reel_id, "status": "queued"}

async def run_pipeline_with_semaphore(reel_id: int, url: str) -> None:
    async with _semaphore:
        await run_pipeline(reel_id, url)
```

### Substring Cross-Validation
```python
# Per locked decision: each section must be verbatim substring of transcript
def validate_sections(breakdown: ScriptBreakdown, transcript: str) -> bool:
    """Return True if all non-empty sections appear verbatim in transcript."""
    for section_text in [breakdown.hook, breakdown.middle, breakdown.cta]:
        if section_text and section_text not in transcript:
            return False
    return True
```

### Human-Readable Error Classification
```python
# Source: yt-dlp issues/11166 (Instagram error patterns)
def classify_download_error(error: Exception) -> tuple[str, str]:
    """Returns (human_message, failed_stage)."""
    msg = str(error).lower()
    if "login required" in msg or "rate-limit" in msg:
        return (
            "Instagram session expired or rate limited. Open Instagram in Brave browser and try again.",
            "downloading"
        )
    if "not available" in msg or "private" in msg:
        return ("This reel is private or unavailable.", "downloading")
    if "ffmpeg" in msg:
        return ("Audio extraction failed. Check FFmpeg installation.", "downloading")
    return (f"Download failed: {str(error)[:200]}", "downloading")
```

---

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| `openai/whisper` (PyTorch) | `faster-whisper` (CTranslate2) | 2023 | 4x faster, lower memory, avoids PyTorch dependency conflicts |
| Polling Ollama REST API with `requests` | `ollama.AsyncClient().chat()` | 2024 Q4 | Native async; no thread pool needed for LLM calls |
| Manual JSON schema in prompt | `format=Schema.model_json_schema()` grammar constraint | Dec 2024 (Ollama 0.4) | Server-enforced JSON; much more reliable than prompt-only |
| Subprocess `yt-dlp` CLI calls | `yt_dlp.YoutubeDL()` Python API | Established | In-process; no shell injection; progress hooks available |
| `loop.run_in_executor(None, fn)` | `asyncio.to_thread(fn)` | Python 3.9 (2020) | Cleaner API; same behavior; idiomatic in 2025+ |

**Deprecated/outdated:**
- `youtube-dl`: Abandoned/unmaintained. Use yt-dlp.
- `openai/whisper`: Slower, has dependency conflicts with ctranslate2. Use faster-whisper.
- Ollama `format='json'` (string): Forces JSON output but does NOT enforce schema. Use `format=Schema.model_json_schema()` for structured outputs.
- `condition_on_previous_text=True` (faster-whisper default): Increases hallucination risk. The locked decision to set it `False` is correct per official recommendations.

---

## Open Questions

1. **Gemma 2 9B substring validation failure rate**
   - What we know: Ollama structured output with `temperature=0` is generally reliable; Gemma 2 9B supports JSON schema constraint
   - What's unclear: How often Gemma 2 9B produces sections that are paraphrases (not verbatim substrings) of the transcript even with schema constraint
   - Recommendation: The locked decision (retry once, then `partial`) is the right safety net. Accept this and monitor in practice.

2. **yt-dlp Brave cookie freshness on Windows**
   - What we know: `cookiesfrombrowser=('brave', None, None, None)` reads from the default Brave profile on Windows (`%LOCALAPPDATA%\BraveSoftware\Brave-Browser\User Data\Default`)
   - What's unclear: Whether Brave must be closed for yt-dlp to read cookies (Chrome/Brave lock the cookie SQLite database while the browser is open)
   - Recommendation: Document in error messages that Brave may need to be closed if cookie read fails. This is an OS-level SQLite locking behavior -- not fixable in code.

3. **faster-whisper thread safety for concurrent calls**
   - What we know: `whisper_model` is a module-level singleton shared across requests; faster-whisper does not document thread safety explicitly
   - What's unclear: Whether concurrent `model.transcribe()` calls on the same `WhisperModel` instance cause issues
   - Recommendation: With `Semaphore(2)` and typical pipeline structure (one download + one transcribe at a time), the transcription stage runs at most once concurrently. This is safe for Phase 2. If concurrency increases later, add a transcription-specific `Semaphore(1)`.

---

## Sources

### Primary (HIGH confidence)
- `github.com/SYSTRAN/faster-whisper` README + `transcribe.py` -- transcribe() parameter signatures, VAD behavior, generator consumption pattern, TranscriptionInfo fields
- `ollama.com/blog/structured-outputs` + `deepwiki.com/ollama/ollama-python/4.4-structured-outputs` -- Pydantic format parameter, AsyncClient, model_json_schema() workflow
- `github.com/yt-dlp/yt-dlp issues/10196` -- cookiesfrombrowser 4-tuple format requirement (verified with source code link in issue)
- FastAPI official docs `fastapi.tiangolo.com/tutorial/background-tasks/` -- BackgroundTasks add_task pattern

### Secondary (MEDIUM confidence)
- `github.com/yt-dlp/yt-dlp issues/11166` + `issues/14241` -- Instagram auth error strings and behavior (multiple corroborating reports)
- `github.com/yt-dlp/yt-dlp issues/9487` -- yt-dlp ThreadPoolExecutor requirement (confirmed by issue reporter with working example)
- `deepwiki.com/yt-dlp/yt-dlp/5.5-browser-integration-and-cookie-system` -- cookiesfrombrowser tuple structure (4-element: browser, keyring, profile, container)
- Sentry blog `fastapi-difference-between-run-in-executor-and-run-in-threadpool` -- asyncio.to_thread vs run_in_executor differences

### Tertiary (LOW confidence)
- WPM thresholds for hallucination detection (100-300 WPM range) -- based on speech research cited indirectly; no official faster-whisper documentation for specific thresholds; treat as starting point for empirical tuning
- Gemma 2 9B structured output compliance rate -- no benchmarks found; LOW confidence on real-world validation failure rate

---

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH -- all libraries verified via official GitHub repos and docs
- Architecture: HIGH -- patterns verified via FastAPI docs, asyncio docs, yt-dlp issues
- Pitfalls: HIGH for cookiesfrombrowser/generator/blocking issues (verified in official issues); MEDIUM for Ollama validation failure rate
- WPM thresholds: LOW -- informed estimate, needs empirical tuning

**Research date:** 2026-02-25
**Valid until:** 2026-03-25 (yt-dlp updates frequently; Instagram extractor may change; check for breaking changes before planning)
