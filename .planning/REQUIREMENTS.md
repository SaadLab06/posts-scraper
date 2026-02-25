# Requirements — Reels Script Analyzer

## Success Criteria

The tool is successful when you can:
1. Paste an Instagram reel URL
2. Wait 1-3 minutes
3. See the transcript broken into hook / middle / CTA sections
4. Copy any section to use in your own script writing

## Functional Requirements

### FR-1: URL Input and Processing [COMPLETE - 02-03]
- Accept one or more Instagram reel URLs via a text input
- Validate URL format (must be Instagram reel URL)
- Normalize URL variants (`/p/`, `/reel/`, `/reels/`)
- Show processing status per reel (downloading → transcribing → analyzing → done)
- Support retry on failure

### FR-2: Video Download
- Download reel audio from Instagram using yt-dlp
- Authenticate via Brave browser cookies (`--cookies-from-browser brave`)
- Extract audio only (no video storage)
- Handle rate-limiting with retry logic (3 retries, exponential backoff)
- Delete audio file after successful transcription

### FR-3: Audio Transcription [COMPLETE - 02-02]
- Transcribe audio using faster-whisper (CTranslate2 backend)
- Use NVIDIA GPU acceleration (CUDA)
- Default to `medium` model (GPU available)
- Enable word-level timestamps
- Run VAD pre-processing to strip silence/music-only segments
- Validate transcription output (word count vs duration)
- Set `condition_on_previous_text=False` to reduce hallucinations

### FR-4: Script Breakdown [COMPLETE - 02-02]
- Analyze transcript using Ollama local LLM
- Break into labeled sections: Hook, Middle, CTA
- Use structured JSON output
- Cross-validate: section text must be substring of transcript
- Handle edge cases: very short reels (< 20 words) skip analysis

### FR-5: Dashboard View
- Show all processed reels as cards (newest first)
- Each card shows: hook preview text, processing status, timestamp
- Live status updates via HTMX polling (every 3 seconds during processing)
- Empty state for first visit
- Error state with retry button and readable error message

### FR-6: Detail View
- Full transcript display
- Color-coded script sections: Hook (amber), Middle (blue), CTA (green)
- Per-section copy-to-clipboard button
- Full transcript copy button
- Raw transcript shown below labeled sections (safety net)

### FR-7: Persistence [COMPLETE - 01-01]
- Store all reel data in SQLite
- Persist across sessions and server restarts
- Track processing status state machine: `queued → downloading → transcribing → analyzing → done | failed`
- On startup, mark interrupted jobs as `failed`

## Non-Functional Requirements

### NFR-1: Startup Health Checks
- Verify FFmpeg on PATH
- Verify faster-whisper model available
- Verify Ollama running and model pulled
- Verify CUDA availability
- Fail fast with clear error messages

### NFR-2: Performance
- Transcription: leverage GPU for < 60s processing on typical reel (30-90s)
- Dashboard: responsive during background processing (non-blocking)
- Polling: 3-second intervals, no WebSocket complexity

### NFR-3: Error Handling [COMPLETE - 02-03]
- Per-stage error catching in pipeline
- Human-readable error messages (not stack traces)
- "Instagram login required" detection → prompt user to refresh browser session
- Failed stage name stored for UX display

## Out of Scope (v1)

- Username crawling / bulk scraping
- Script writing / generation
- Video playback
- Multi-user / auth
- Deployment / hosting
- Side-by-side comparison
- Charts / visualizations
- Export to markdown / Notion
- Notes field per reel (post-MVP)
- Full-text search (post-MVP)
- Editable section boundaries (post-MVP)

---
*Derived from PROJECT.md and research synthesis*
