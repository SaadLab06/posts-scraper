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

- **Scraping approach**: User pastes direct reel URLs. No need to crawl profiles or fight Instagram's bot detection. Libraries like `yt-dlp` or `instaloader` can download from direct URLs.
- **Transcription**: OpenAI Whisper (https://github.com/openai/whisper) — runs locally, no API costs. Handles multiple languages.
- **Script breakdown**: An LLM (or rule-based NLP) analyzes the transcript to identify hook (attention-grabbing opening), middle (value/content), and CTA (call to action / closing).
- **Local stack**: Runs on Windows 11. Python likely needed for Whisper. Dashboard can be a web app served locally.

## Constraints

- **Transcription**: Must use OpenAI Whisper (github.com/openai/whisper) — user's explicit choice
- **Runtime**: Local only — must run on user's Windows 11 machine
- **Instagram access**: URL-based download only — no API keys, no login required if possible

## Key Decisions

| Decision | Rationale | Outcome |
|----------|-----------|---------|
| Whisper for transcription | User's explicit choice — local, free, high quality | — Pending |
| URL paste instead of username scraping | Avoids Instagram anti-bot complexity, user is okay with this | — Pending |
| Local-only deployment | User's preference for now, simplifies architecture | — Pending |

---
*Last updated: 2025-02-24 after initialization*
