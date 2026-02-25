# Phase 2: Processing Pipeline - Context

**Gathered:** 2026-02-25
**Status:** Ready for planning

<domain>
## Phase Boundary

End-to-end pipeline that accepts an Instagram reel URL, downloads audio, transcribes it with faster-whisper, analyzes the script with Ollama, and writes results to SQLite. Delivers a working `POST /reels` endpoint. UI/dashboard is Phase 3; reliability/polish is Phase 4.

</domain>

<decisions>
## Implementation Decisions

### Transcription tuning
- Use faster-whisper `medium` model with GPU acceleration
- Hallucination detection via word-count vs audio duration ratio (not VAD-based speech time)
- Music-only / no-speech reels: mark as `done` with a "no speech detected" flag (not `failed`)
- Background music behind speech: trust Whisper's built-in noise robustness, no special pre-processing
- VAD pre-processing enabled for silence stripping (per requirements)
- `condition_on_previous_text=False` to reduce hallucinations (per requirements)

### Script analysis
- Use Gemma 2 9B via Ollama for Hook / Middle / CTA breakdown
- Strict substring cross-validation: each section's text must appear verbatim in the transcript
- On validation failure: retry LLM once, then store raw transcript without section breakdown (mark analysis as `partial`)
- Short reels (< 20 words): skip LLM analysis, label entire transcript as "Hook" (best-effort single section)
- Use Ollama structured JSON output for section extraction

### Pipeline orchestration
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

</decisions>

<specifics>
## Specific Ideas

- "No speech" reels should still complete successfully (status `done`) so they show up in the dashboard rather than appearing broken
- Short reels labeled as single "Hook" section avoids confusing empty Middle/CTA blocks
- Immediate API response + polling pattern aligns with the HTMX polling design in Phase 3
- Stage + progress hints give richer UX without requiring WebSocket complexity

</specifics>

<deferred>
## Deferred Ideas

None -- discussion stayed within phase scope

</deferred>

---

*Phase: 02-processing-pipeline*
*Context gathered: 2026-02-25*
