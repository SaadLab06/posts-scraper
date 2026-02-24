# Pitfalls Research

**Project:** Local Instagram Reel Content Analysis Dashboard
**Domain:** Instagram scraping + local ML transcription + AI script analysis
**Researched:** 2026-02-24
**Overall Confidence:** HIGH (multiple independent sources confirm each pitfall)

---

## Instagram Download Pitfalls

### CRITICAL: Session Cookies Expire Every ~4 Hours

**What goes wrong:** Instagram's `sessionid` cookie expires after approximately 4 hours. yt-dlp relies on this cookie for authenticated access. Any pipeline built assuming "set credentials once and forget" will silently start failing mid-session or the next day.

**Why it happens:** Instagram actively rotates session tokens as part of its anti-scraping defense. There is no persistent, stable API access path outside the official Graph API.

**Consequences:** Downloads return "Requested content is not available, rate-limit reached or login required" with no clear signal to the user that credentials expired rather than that the URL is bad.

**Prevention:**
- Use `--cookies-from-browser firefox` (or Chrome) in yt-dlp to pull fresh cookies from a currently active browser session. This is the most reliable method.
- Build explicit error detection: parse yt-dlp stderr for "login required" or "rate-limit" and surface a "Please re-authenticate" prompt in the dashboard.
- Never store a static cookies.txt file and assume it works long-term.

**Detection:** yt-dlp exit code is non-zero; stderr contains "login required" or "rate-limit reached".

---

### CRITICAL: URL Format Instability

**What goes wrong:** Instagram has historically changed reel URL formats (`/p/`, `/reel/`, `/reels/`). yt-dlp's extractor has had multiple issues where one URL format was unsupported or fell through to a generic extractor that returned nothing useful. Issue #6689 (2022) showed `/reels/` was fully unsupported until a PR fixed it. Issue #9538 (2023) showed `/reels/` falling back to a generic extractor.

**Why it happens:** Instagram periodically restructures its URL scheme. yt-dlp must update its regex patterns to match. Between Instagram changing and yt-dlp releasing a fix, all downloads can fail.

**Consequences:** Silent failures where yt-dlp says "Unsupported URL" or downloads the wrong thing.

**Prevention:**
- Pin yt-dlp version and automate updates (`pip install -U yt-dlp` or check GitHub releases).
- Accept all known Instagram URL formats in the input layer and normalize them before passing to yt-dlp.
- Known formats to accept: `instagram.com/p/{id}/`, `instagram.com/reel/{id}/`, `instagram.com/reels/{id}/`.
- Validate URL format before download attempt; reject anything unexpected with a clear error message rather than letting yt-dlp produce a confusing failure.

**Detection:** yt-dlp returns "Unsupported URL" in stderr.

---

### MODERATE: Account Ban Risk from Heavy Automated Scraping

**What goes wrong:** Instagram's Terms of Use explicitly prohibit "accessing or collecting information in unauthorized ways." Using yt-dlp or instaloader triggers rate-limiting and, with high-frequency use, account suspension or permanent ban.

**Why it happens:** Instagram detects automated patterns: too many requests in a short window, requests from non-browser user agents, cookie reuse at unusual times.

**Consequences:** Temporary block ("Action Blocked" warning), temporary ban on downloads, or in repeat/severe cases, permanent account termination. Meta has obtained >$200,000 in damages in at least one scraping lawsuit.

**Prevention (for a solo personal-use tool):**
- Space out downloads: never batch multiple downloads simultaneously; do them sequentially with a small delay (2-5 seconds between requests).
- Only download reels from public accounts (no login required for public content reduces risk).
- For this personal-use case (analyzing competitor content for a solo creator), risk is very low — but do not build batch-download features that could trigger rate-limiting.
- Do not log in with a primary business Instagram account; use a secondary/burner account for authentication if authentication is required.

---

### MODERATE: Reels from Private Accounts Cannot Be Downloaded

**What goes wrong:** Any reel from a private account, or from a public account that has disabled the download option, will return an error even with valid credentials unless the scraper account follows the private account.

**Consequences:** Users paste a URL, get an error, and do not understand why. If the dashboard does not handle this gracefully, it creates confusion.

**Prevention:**
- Detect this specific error in yt-dlp output and surface a human-readable message: "This reel is from a private account or downloads are disabled by the creator."
- Do not attempt workarounds for private content — they are unreliable and increase legal risk.

---

### MODERATE: instaloader vs yt-dlp Quality Trade-off

**What goes wrong:** instaloader downloads 720x1280 max quality even when logged in. yt-dlp with cookies can reach 1080x1920 (vp9). For a content analysis tool, video quality may not matter, but this is a common confusion that leads to choosing the wrong tool.

**Consequences:** If a user switches from yt-dlp to instaloader expecting the same results, audio quality may differ (audio is extracted from the video stream).

**Prevention:**
- Use yt-dlp as the primary downloader for reliability and quality.
- Keep instaloader as a documented fallback only.
- Extract audio only (`-x --audio-format wav`) to avoid needing to store full video files.

---

### MINOR: Video-Only Downloads with No Audio Track

**What goes wrong:** Instagram (like YouTube) often serves video and audio as separate streams. Without ffmpeg present and configured, yt-dlp cannot merge them, and the resulting file has no audio. Running Whisper against a silent or missing audio track either produces an empty transcript or a hallucinated one.

**Consequences:** Silent failures — a transcript is produced but is meaningless, and the user may not notice.

**Prevention:**
- Always verify ffmpeg is available before accepting any download job.
- After download, verify the audio stream exists: `ffprobe -i file.mp4 -show_streams` and check for a stream with `codec_type: audio`.
- Use yt-dlp with `-f "bv*+ba/b"` format selector to always merge best video + best audio.
- If audio stream is missing, surface an error to the user rather than proceeding to transcription.

---

## Whisper/Transcription Pitfalls

### CRITICAL: Hallucinations on Short Audio, Silence, and Background Music

**What goes wrong:** Whisper generates plausible-sounding but entirely fabricated text when:
- The audio segment is mostly silence (common in reels with long intro music before speech)
- Background music is louder than the voice
- The audio ends abruptly in the middle of a chunk

Whisper-large-v3 was observed hallucinating "so" in 55.2% of audios it misinterpreted as non-speech sounds. Roughly 1% of all Whisper transcriptions contain hallucinated content; 38% of those contain harmful or misleading content.

**Why it happens:** Whisper was trained on subtitled content, including subtitle artifacts like "Subtitles by..." at end-of-video silence. It has a tendency to fill silence with text rather than output nothing.

**Consequences:** The script analysis AI receives fabricated text as ground truth and produces a script breakdown of content that was never said. The user sees a plausible-looking but completely wrong analysis.

**Prevention:**
- Run Voice Activity Detection (VAD) as pre-processing to strip silent/music-only segments before feeding audio to Whisper. The `webrtcvad` library or `silero-vad` are good options.
- Use `condition_on_previous_text=False` in the Whisper API call to prevent context bleed-through that amplifies hallucinations.
- Set a minimum confidence threshold and flag low-confidence transcripts.
- After transcription, check if output is suspiciously short (fewer than 10 words for a 30+ second clip) — likely a hallucination or silence.

**Detection:** Output word count is implausibly low, or output contains repeated phrases, subtitling artifacts, or "Thank you for watching."

---

### CRITICAL: Model Size vs. Speed vs. Quality on CPU (No GPU)

**What goes wrong:** On a Windows 11 laptop without a CUDA-capable GPU (or with an AMD GPU that has no PyTorch support), all Whisper inference runs on CPU. Model performance on CPU:

| Model | VRAM (GPU) | Approx. CPU Time (60s audio) | Quality |
|-------|-----------|-------------------------------|---------|
| tiny | 1 GB | ~15 seconds | Poor |
| base | 1 GB | ~30 seconds | Acceptable |
| small | 2 GB | ~60-90 seconds | Good |
| medium | 5 GB | ~3-5 minutes | Very good |
| large-v3 | 10 GB | 10-20 minutes | Excellent |
| turbo | 6 GB | ~2-4 minutes (GPU), slow on CPU | Very good |

For a 60-second Instagram reel, `large-v3` on CPU can take 10-20 minutes. This is unusable.

**Why it happens:** The default `pip install openai-whisper` installs PyTorch CPU-only. Even with a NVIDIA GPU, users must install the CUDA-specific torch build separately.

**Prevention:**
- Use `faster-whisper` (CTranslate2 backend) instead of `openai-whisper`. It is 4x faster on GPU, and on CPU with int8 quantization, it is roughly 4x faster than the original — making `small` or `medium` viable on CPU.
- Recommended default model for this project: `faster-whisper` with `small` or `medium` and `int8` compute type for CPU, `float16` for CUDA GPU.
- Document the GPU path separately: install `torch` with the correct CUDA index URL, not plain `pip install torch`.
- Detect whether CUDA is available at startup and show a clear dashboard status: "GPU acceleration: ON/OFF."

---

### MODERATE: PyTorch CUDA Version Mismatch on Windows

**What goes wrong:** The default `pip install torch` installs a CPU-only build. Users who want GPU acceleration must install a CUDA-specific build that matches their installed NVIDIA driver's CUDA version. Mismatches cause cryptic errors: "Torch not compiled with CUDA enabled" or `torch.cuda.is_available()` returning `False` even on a machine with an NVIDIA GPU.

**Why it happens:** There is no auto-detection during pip install. The user must know their CUDA version (`nvidia-smi` shows it) and install the matching torch wheel.

**Consequences:** User believes GPU acceleration is working (no error at install time), runs transcription, gets CPU-speed performance, or runtime crashes.

**Prevention:**
- Use `faster-whisper` which avoids this problem — it uses CTranslate2, not PyTorch, and has better cross-platform CUDA support.
- If using `openai-whisper`, provide explicit install instructions: check `nvidia-smi` for CUDA version, then use the correct `--index-url`.
- Add a startup check: `python -c "import torch; print(torch.cuda.is_available())"` and surface the result in the dashboard.

---

### MODERATE: Whisper Accuracy on Reel-Specific Audio Characteristics

**What goes wrong:** Instagram reels commonly feature:
- Heavy background music behind the voiceover
- Fast speech with text-on-screen not reflected in audio
- Non-native English accents
- Sound effects

Accuracy degrades significantly with concurrent music. Standard Whisper does not separate speech from music before transcription.

**Consequences:** Word error rate increases. Hook/CTA detection becomes unreliable if the transcribed text is garbled.

**Prevention:**
- For best accuracy with music-heavy reels, run audio through a vocal separator like `demucs` (Facebook's model, available as `python -m demucs`) before transcription. This is optional but improves accuracy significantly.
- Set user expectations in the UI: "Accuracy may be lower for reels with loud background music."
- Use `medium` or `large` model rather than `small` for music-heavy content — larger models are more robust to noise.

---

### MINOR: Whisper Output Encoding Problems on Windows

**What goes wrong:** Whisper writes transcript files to disk. On Windows with certain Python/terminal configurations, non-ASCII characters (emojis, non-Latin scripts, special punctuation common in social media) can cause `UnicodeEncodeError` when writing output files or when the transcript is passed to the LLM API.

**Prevention:**
- Always write files with explicit `encoding="utf-8"` in Python's `open()` call.
- Set `PYTHONIOENCODING=utf-8` in the environment before running any subprocess.
- Handle `UnicodeDecodeError` when reading back files.

---

## Windows Environment Pitfalls

### CRITICAL: ffmpeg Not on PATH

**What goes wrong:** Both yt-dlp (for merging video/audio streams) and Whisper (via openai-whisper, for audio loading) require ffmpeg to be installed and accessible via `PATH`. The Windows installer for ffmpeg does not add it to PATH automatically. Users copy the binary to a directory but forget to add that directory to the system PATH, resulting in `FileNotFoundError: [WinError 2] The system cannot find the file specified`.

**Why it happens:** Windows has no package manager adding binaries to PATH by default. The error from yt-dlp is also misleading — it says it needs ffmpeg but does not tell you where it looked.

**Consequences:** yt-dlp downloads video-only files. Whisper fails to load audio. The pipeline breaks silently at two independent points.

**Prevention:**
- Add a startup check before any processing: `shutil.which("ffmpeg")`. If None, surface a clear "ffmpeg not found" error with a link to installation instructions.
- Recommend `winget install Gyan.FFmpeg` (Windows Package Manager) which handles PATH automatically.
- Alternatively, bundle a pre-built ffmpeg binary in the project's `bin/` directory and add it to `PATH` programmatically via `os.environ["PATH"]` at runtime. This eliminates user configuration entirely.

**Detection:** `shutil.which("ffmpeg") is None` at startup.

---

### CRITICAL: Python Package Version Conflicts (torch + whisper + yt-dlp)

**What goes wrong:** openai-whisper, faster-whisper, and PyTorch have specific interdependencies. On Windows, pip does not always resolve conflicts correctly when mixing these with other ML libraries. Common failure: installing a newer PyTorch version breaks the openai-whisper audio loading path because `torchaudio` version no longer matches.

**Why it happens:** PyTorch ecosystem moves fast. openai-whisper pins specific torchaudio versions. pip's dependency resolver can select incompatible versions.

**Consequences:** Import errors at runtime. `ModuleNotFoundError` for torchaudio or `AttributeError` on torch internals.

**Prevention:**
- Use a dedicated Python virtual environment for this project (`python -m venv .venv`). Never install into the global Python installation.
- Prefer `faster-whisper` over `openai-whisper`: it has no PyTorch dependency (uses CTranslate2), eliminating the largest source of conflicts.
- Pin all dependency versions in `requirements.txt` with exact versions, not ranges.
- Document the exact install order: ffmpeg first, then Python packages.

---

### MODERATE: Windows Long Path Issues

**What goes wrong:** Windows has a default 260-character path limit (`MAX_PATH`). Instagram reel filenames generated by yt-dlp can be long (they often include the username + post ID + title truncation). Combined with a deep project directory, this can cause `FileNotFoundError` or `OSError` even though the file "exists."

**Consequences:** Downloads appear to succeed but files cannot be opened or read by subsequent steps.

**Prevention:**
- Enable long path support in Windows: `Group Policy > Computer Configuration > Local Computer Policy > Administrative Templates > System > Filesystem > Enable Win32 long paths`. Or via registry: `HKLM\SYSTEM\CurrentControlSet\Control\FileSystem\LongPathsEnabled = 1`.
- Configure yt-dlp output template to use short filenames: `-o "%(id)s.%(ext)s"` (just the post ID).
- Store all downloads in a short base path (e.g., `C:\reel_data\` rather than a deeply nested user folder).

---

### MODERATE: Windows Defender / Antivirus Blocking Downloads

**What goes wrong:** Windows Defender can quarantine or flag yt-dlp (a downloaded executable) or the files it produces. Some AV software also interferes with Python subprocesses making network requests.

**Consequences:** yt-dlp silently disappears from disk, or downloads are deleted after writing.

**Prevention:**
- Add the project directory and yt-dlp binary path to Windows Defender exclusions.
- Document this in project setup instructions.
- Consider using yt-dlp as a Python library (`yt_dlp.YoutubeDL`) instead of a subprocess to reduce the executable footprint.

---

### MINOR: Python subprocess on Windows — Shell Quoting Differences

**What goes wrong:** Invoking yt-dlp via Python's `subprocess` module uses different quoting rules on Windows versus Unix. Arguments with spaces or special characters in paths can break silently.

**Prevention:**
- Always use `subprocess.run(["yt-dlp", "--arg", "value", ...], ...)` with a list, never a string with shell=True.
- Use `pathlib.Path` to construct all file paths, then convert to string with `str(path)` only at the subprocess boundary.
- Prefer the yt-dlp Python API over subprocess entirely.

---

## Script Analysis Pitfalls

### CRITICAL: No Reliable Ground Truth for "Hook / Middle / CTA" Sections

**What goes wrong:** "Hook," "middle," and "CTA" are not standardized labels with crisp definitions. Different content creators define the hook as the first sentence, first 3 seconds, or the question that creates curiosity. LLMs will produce plausible-looking segmentation, but without a validation mechanism, there is no way to know if the segmentation is correct.

**Why it happens:** The task is inherently ambiguous. A script that opens with "Have you ever wondered..." could be classified as hook or as intro depending on the prompt framing.

**Consequences:** Users build mental models based on incorrect section boundaries. If the system is used for competitive analysis, wrong segmentation leads to wrong strategic conclusions.

**Prevention:**
- Define the labels explicitly in the prompt with examples: "The hook is the first 1-3 sentences designed to stop the viewer from scrolling. The CTA is the final explicit ask (follow, comment, buy, etc.). Everything else is middle."
- Return timestamps alongside section labels (requires word-level timestamps from Whisper, which is supported via `word_timestamps=True`).
- Show the raw transcript alongside the labeled sections so users can validate manually.
- Do not over-engineer: treat section labels as heuristics, not ground truth. Communicate this clearly in the UI.

---

### MODERATE: LLM Output Format Inconsistency

**What goes wrong:** LLMs (GPT-4o, Claude, etc.) do not reliably return the same JSON schema every invocation, especially when the transcript is unusual (very short, contains emojis, is in a non-English language, or is all music with no speech).

**Consequences:** JSON parsing fails in the backend. The dashboard throws an unhandled exception. Or, worse, the backend silently accepts malformed output and stores garbage in the database.

**Prevention:**
- Use structured output / function calling / response format with JSON schema enforcement (OpenAI's `response_format: {"type": "json_schema", ...}` or Anthropic's tool use).
- Always wrap JSON parsing in try/except and return a graceful fallback: `{"hook": null, "middle": null, "cta": null, "error": "Could not parse output"}`.
- Validate that the LLM's returned section text is actually a substring of the original transcript (prevents pure hallucination from being stored).

---

### MODERATE: LLM Hallucinating Section Content Not in the Transcript

**What goes wrong:** The LLM sometimes "fills in" what it thinks a good hook should say, rather than extracting what was actually said. This is particularly likely when the transcript has gaps (hallucinated Whisper output) or is very short (under 30 words).

**Prevention:**
- In the prompt, explicitly instruct: "Only use text that appears verbatim in the transcript below. Do not add, infer, or summarize."
- Cross-validate: after receiving the LLM response, check that each section's text appears as a substring in the original transcript. If it does not, flag the section as unverified.

---

### MINOR: Very Short Reels Produce Meaningless Section Labels

**What goes wrong:** A 7-second reel with one sentence gets labeled hook + CTA simultaneously. A 15-second reel may genuinely have no "middle." The structured output looks complete but is semantically meaningless for a reel that is too short to have three distinct sections.

**Prevention:**
- Add a minimum transcript length check before running section analysis (e.g., fewer than 20 words = skip section analysis, label as "too short to analyze").
- In the UI, show the full transcript even when section analysis is skipped so the user can still read the content.

---

## Pipeline Reliability Pitfalls

### CRITICAL: Cascading Silent Failures

**What goes wrong:** Step 1 (download) produces a file. Step 2 (audio extraction) produces a file. Step 3 (transcription) produces a file. Step 4 (LLM analysis) produces a result. Any step can produce a corrupt or empty output that the next step accepts without error. The user sees a completed pipeline with a meaningless result.

Example cascade: yt-dlp downloads a video with no audio track (silent failure) -> ffmpeg extracts a silent audio file (no error) -> Whisper transcribes silence to "Thank you for watching" (hallucination) -> LLM produces a "hook" and "CTA" from fabricated text -> User sees a completed analysis.

**Prevention:**
- Add explicit validation gates between every pipeline step:
  1. After download: verify file size > 100KB (not empty), verify audio stream present.
  2. After audio extraction: verify audio file is not silent (RMS energy check).
  3. After transcription: verify word count is plausible for reel duration (at least 1 word per 5 seconds).
  4. After LLM analysis: verify section text is a substring of transcript.
- Fail loudly at each gate rather than passing empty/corrupt data downstream.

---

### MODERATE: Long Transcription Blocking the Web Server

**What goes wrong:** FastAPI's `BackgroundTasks` runs within the same server process. A large Whisper model transcribing a 90-second reel on CPU may take 5-15 minutes. During this time, if the request is not properly handled asynchronously, the server thread blocks and the dashboard becomes unresponsive.

**Why it happens:** Whisper inference is CPU-bound and releases neither the GIL nor async control. Running it directly in an async FastAPI endpoint blocks the event loop.

**Prevention:**
- Run Whisper in a separate process using `concurrent.futures.ProcessPoolExecutor` or as a subprocess.
- Use a simple task queue pattern: store task status in a SQLite table (pending/running/done/error), return the task ID immediately to the frontend, and poll for status.
- FastAPI's `BackgroundTasks` is insufficient for this workload — use `ProcessPoolExecutor` instead.

---

### MODERATE: No Job Persistence Across Server Restart

**What goes wrong:** If the user starts a transcription job and then the Python server restarts (crash, Windows Update reboot, manual restart), the in-memory job state is lost. The user sees a job that was "running" but has no result and no error.

**Prevention:**
- Persist job state to SQLite from the moment a job is created.
- On server startup, check for any jobs in "running" state and mark them as "interrupted" so the user knows they need to be re-submitted.

---

### MINOR: Disk Space Accumulation

**What goes wrong:** Every downloaded reel video is kept on disk. A solo creator analyzing hundreds of reels over months can accumulate gigabytes of video files they no longer need.

**Prevention:**
- After successful audio extraction and transcription, delete the original video file by default.
- Provide a "Keep video" option for users who want it.
- Add a dashboard storage usage indicator.

---

## Prevention Strategies

### Setup-Time Checks (run on dashboard startup)
1. `shutil.which("ffmpeg")` — fail fast if missing
2. `shutil.which("ffprobe")` — fail fast if missing
3. `import faster_whisper` — verify installation
4. Whisper model download check — verify the selected model file exists in the cache
5. CUDA availability — surface GPU status to user
6. Disk space — warn if less than 2GB free
7. SQLite database initialization — create tables if first run

### Error Classification (surface to user, not just logs)
| Error Type | User-Facing Message |
|---|---|
| yt-dlp rate-limit/login | "Instagram requires re-authentication. Refresh your browser cookies." |
| Unsupported URL | "This URL format is not recognized. Paste the full reel URL from Instagram." |
| Private account | "This reel is from a private account and cannot be downloaded." |
| No audio track | "The downloaded video has no audio. Check if this reel has a voiceover." |
| Whisper empty output | "No speech detected in this reel. It may be music-only or silent." |
| LLM parse failure | "Script analysis could not be completed. View raw transcript instead." |

### Dependency Strategy
- Use `faster-whisper` (not `openai-whisper`) to avoid PyTorch/CUDA complexity
- Use yt-dlp Python API (not subprocess) to avoid PATH and quoting issues
- Bundle ffmpeg binary in `bin/` directory and add to PATH programmatically
- Use a single `requirements.txt` with pinned versions in a dedicated `.venv`
- Use SQLite for job persistence (zero infrastructure)

### Testing Against Real Instagram URLs
The following should be part of manual testing during development:
- A public reel URL (`/reel/` format)
- A public reel URL (`/p/` format)
- A reel with heavy background music
- A reel shorter than 15 seconds
- A reel from a private account (expect graceful error)
- A URL that is not an Instagram reel (expect graceful error)

---

## Sources

- [yt-dlp Instagram reels fail to download - Issue #11151](https://github.com/yt-dlp/yt-dlp/issues/11151)
- [yt-dlp /reels/ URLs unsupported - Issue #6689](https://github.com/yt-dlp/yt-dlp/issues/6689)
- [yt-dlp Instagram Reels URL falls back to generic extractor - Issue #9538](https://github.com/yt-dlp/yt-dlp/issues/9538)
- [yt-dlp Problem in downloading reels from Instagram - Issue #14241](https://github.com/yt-dlp/yt-dlp/issues/14241)
- [Whisper hallucinations discussion - openai/whisper #679](https://github.com/openai/whisper/discussions/679)
- [Whisper hallucination on no-speech audio - openai/whisper #1606](https://github.com/openai/whisper/discussions/1606)
- [OpenAI Whisper hallucination issues - TechCrunch (Oct 2024)](https://techcrunch.com/2024/10/26/openais-whisper-transcription-tool-has-hallucination-issues-researchers-say/)
- [Whisper memory requirements discussion - openai/whisper #5](https://github.com/openai/whisper/discussions/5)
- [faster-whisper GitHub - SYSTRAN/faster-whisper](https://github.com/SYSTRAN/faster-whisper)
- [Choosing Whisper variants - modal.com](https://modal.com/blog/choosing-whisper-variants)
- [ffmpeg FileNotFoundError WinError 2 - mequanent.wordpress.com](https://mequanent.wordpress.com/2025/05/30/how-to-resolve-filenotfounderror-winerror-2-in-ffmpeg/)
- [ffmpeg-python Windows 10 issue #528](https://github.com/kkroening/ffmpeg-python/issues/528)
- [Instagram scraping legal risks 2025 - sociavault.com](https://sociavault.com/blog/instagram-scraping-legal-2025)
- [Instagram Terms of Use - help.instagram.com](https://help.instagram.com/termsofuse)
- [FastAPI background tasks pitfalls - leapcell.io](https://leapcell.io/blog/understanding-pitfalls-of-async-task-management-in-fastapi-requests)
- [PyTorch CUDA mismatch fix - beaithink.com](https://beaithink.com/solved-how-to-fix-torch-not-compiled-with-cuda-enabled-torch-cuda-is_available-false/)
- [Audio pre-processing for Whisper - medium.com](https://medium.com/@developerjo0517/audio-pre-processings-for-better-results-in-the-transcription-pipeline-bab1e8f63334)
