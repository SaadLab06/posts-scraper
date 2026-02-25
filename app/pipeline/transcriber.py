"""
Transcriber module — wraps faster-whisper with hallucination and no-speech guards.

Uses the cached WhisperModel instance from app.health (loaded once at startup).
Blocking GPU transcription is wrapped in asyncio.to_thread() to avoid blocking
the event loop.
"""

import asyncio
import logging
from dataclasses import dataclass

logger = logging.getLogger("app.transcriber")


class TranscriptionError(Exception):
    """Raised when transcription fails in a non-recoverable way."""

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.human_message = message


@dataclass
class TranscriptionResult:
    """Result of transcribing an audio file."""

    transcript: str
    word_count: int
    duration: float
    no_speech: bool
    hallucinated: bool


def _check_hallucination(word_count: int, duration_seconds: float) -> bool:
    """
    Return True if the transcript appears to be hallucinated.

    Hallucination detection uses a word-count / audio-duration ratio.
    Normal speech is 100-180 WPM; >300 WPM is almost certainly hallucination.
    """
    if duration_seconds < 1.0:
        return True
    words_per_minute = (word_count / duration_seconds) * 60
    return words_per_minute > 300


def _check_no_speech(word_count: int, duration_seconds: float) -> bool:
    """
    Return True if the audio appears to be music or silence with no speech.

    Very few words over a substantial audio duration indicates no speech content.
    """
    if duration_seconds < 1.0:
        return True
    words_per_minute = (word_count / duration_seconds) * 60
    return words_per_minute < 5 and duration_seconds > 5.0


def _transcribe_sync(audio_path: str) -> tuple[str, int, float]:
    """
    Synchronous transcription — call via asyncio.to_thread().

    Imports the cached WhisperModel from app.health (loaded once at startup).
    CRITICAL: The segments generator must be consumed immediately with list()
    to force transcription to run inside this thread (see RESEARCH.md Pitfall 2).
    """
    from app.health import whisper_model  # cached module-level instance

    segments, info = whisper_model.transcribe(
        audio_path,
        vad_filter=True,
        condition_on_previous_text=False,
        word_timestamps=True,
        no_speech_threshold=0.6,
        compression_ratio_threshold=2.4,
    )
    # CRITICAL: consume generator immediately — transcription runs here
    segment_list = list(segments)
    transcript = " ".join(s.text.strip() for s in segment_list).strip()
    word_count = len(transcript.split()) if transcript else 0
    return transcript, word_count, info.duration


async def transcribe_audio(audio_path: str) -> TranscriptionResult:
    """
    Async wrapper around _transcribe_sync.

    Applies hallucination and no-speech guards on the result.
    Discards hallucinated transcripts (sets transcript to empty string).
    """
    try:
        transcript, word_count, duration = await asyncio.to_thread(
            _transcribe_sync, audio_path
        )
    except Exception as e:
        raise TranscriptionError(f"Transcription failed: {e}") from e

    hallucinated = _check_hallucination(word_count, duration)
    no_speech = _check_no_speech(word_count, duration)

    if hallucinated:
        logger.warning(
            "Hallucinated transcript detected for %s (word_count=%d, duration=%.1fs) — discarding",
            audio_path,
            word_count,
            duration,
        )
        transcript = ""
        word_count = 0

    return TranscriptionResult(
        transcript=transcript,
        word_count=word_count,
        duration=duration,
        no_speech=no_speech,
        hallucinated=hallucinated,
    )
