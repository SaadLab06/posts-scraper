# Reels Script Analyzer

## What This Is

A local web dashboard for competitive content analysis. You paste Instagram reel URLs, the system downloads the video, transcribes the audio using OpenAI Whisper, and an AI breaks the transcript into labeled script sections (hook, middle, CTA). Built for a solo content creator studying what makes competitors' reels work, so they can write better scripts.

## Core Value

Turning competitors' reel videos into structured, study-able scripts — broken into hook, middle, and CTA — so you can reverse-engineer what works and write your own.

## Requirements

### Validated

(None yet — ship to validate)

### Active

- [ ] Paste one or more Instagram reel URLs and have the system process them
- [ ] Download reel video from Instagram URL
- [ ] Transcribe reel audio using OpenAI Whisper (local)
- [ ] AI-powered script breakdown into labeled sections: hook, middle, CTA
- [ ] Dashboard view showing all processed reels with their transcripts and breakdowns
- [ ] View individual reel detail: full transcript + labeled script sections
- [ ] Persist processed reels so they're available across sessions

### Out of Scope

- Auto-discovery of reels from a username — paste URLs manually instead (avoids Instagram anti-scraping)
- Deployment / hosting — local-only for now
- Mobile app — web dashboard accessed locally
- Script generation / AI writing — this is analysis only, you write your own scripts
- Multi-user / auth — single user, local tool

## Context

- **Scraping approach**: User pastes direct reel URLs. yt-dlp downloads with Brave browser cookies for Instagram auth.
- **Transcription**: faster-whisper (CTranslate2 backend) — 4x faster than openai/whisper, NVIDIA GPU available for medium/large models.
- **Script breakdown**: Ollama with local LLM (e.g. llama3.2:3b) — fully local, no API costs.
- **Frontend**: Jinja2 + HTMX — no build step, no npm. HTMX handles live status polling.
- **Local stack**: FastAPI + Uvicorn on Windows 11 with NVIDIA GPU. SQLite for persistence.
- **Audio files**: Deleted after transcription to save disk space.

## Constraints

- **Transcription**: Must use Whisper-based transcription (faster-whisper) — user's explicit choice
- **Runtime**: Local only — must run on user's Windows 11 machine with NVIDIA GPU
- **Instagram access**: URL-based download only via yt-dlp with Brave browser cookies
- **LLM**: Local only via Ollama — no external API keys
- **Storage**: Audio files deleted after transcription; only transcripts and analysis persisted

## Key Decisions

| Decision | Rationale | Outcome |
|----------|-----------|---------|
| faster-whisper over openai/whisper | 4x faster on CPU, avoids PyTorch/CUDA conflicts, same accuracy | Confirmed |
| Ollama over OpenAI API | User prefers fully local, no API key needed | Confirmed |
| NVIDIA GPU available | Enables medium/large Whisper models for better accuracy | Confirmed |
| Brave browser for Instagram cookies | User's primary browser with active Instagram session | Confirmed |
| Delete audio after transcription | Save disk space, user preference | Confirmed |
| URL paste instead of username scraping | Avoids Instagram anti-bot complexity | Confirmed |
| Local-only deployment | User's preference for now, simplifies architecture | Confirmed |
| FastAPI + Jinja2 + HTMX | No build step, async-native, BackgroundTasks built-in | Research consensus |
| SQLite (raw sqlite3) | Simple schema, single-user, zero-config | Research consensus |

---
*Last updated: 2026-02-24 after research*
