"""
Analyzer module — wraps Ollama with Pydantic structured output, cross-validation,
and graceful fallbacks for edge cases (short reels, no-speech, validation failure).

Uses ollama.AsyncClient for native async LLM inference (no threading needed).
"""

import logging
from dataclasses import dataclass

import ollama
from pydantic import BaseModel, ValidationError

from app.config import OLLAMA_MODEL

logger = logging.getLogger("app.analyzer")


class AnalysisError(Exception):
    """Raised when analysis fails in a non-recoverable way (e.g., Ollama server down)."""

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.human_message = message


class ScriptBreakdown(BaseModel):
    """Pydantic model for Ollama's grammar-constrained structured JSON output."""

    hook: str
    middle: str
    cta: str


@dataclass
class AnalysisResult:
    """Result of analyzing a transcript for Hook/Middle/CTA sections."""

    hook: str
    middle: str
    cta: str
    is_partial: bool
    is_short_reel: bool
    no_speech: bool


ANALYZE_PROMPT = """\
You are analyzing a social media reel transcript. Break it into exactly three sections:
- hook: The opening lines that grab attention (first 1-3 sentences)
- middle: The main content/value delivery
- cta: The call-to-action at the end (last 1-2 sentences)

CRITICAL: Each section's text MUST be taken VERBATIM from the transcript. Do not paraphrase, reword, or add text.

Transcript:
{transcript}"""


def _validate_sections(breakdown: ScriptBreakdown, transcript: str) -> bool:
    """
    Cross-validation: return True if all non-empty sections appear verbatim in the transcript.

    Per locked decision: each section's text must be a substring of the original transcript.
    Paraphrased or reworded sections fail validation.
    """
    for section_text in [breakdown.hook, breakdown.middle, breakdown.cta]:
        if section_text and section_text not in transcript:
            return False
    return True


async def _call_ollama(transcript: str) -> ScriptBreakdown:
    """
    Single Ollama LLM call with grammar-constrained JSON output.

    Uses native AsyncClient — no asyncio.to_thread needed.
    Temperature=0 for deterministic output (reduces schema non-compliance risk).
    """
    response = await ollama.AsyncClient().chat(
        model=OLLAMA_MODEL,
        messages=[{"role": "user", "content": ANALYZE_PROMPT.format(transcript=transcript)}],
        format=ScriptBreakdown.model_json_schema(),
        options={"temperature": 0},
    )
    return ScriptBreakdown.model_validate_json(response.message.content)


async def analyze_transcript(
    transcript: str, word_count: int, no_speech: bool
) -> AnalysisResult:
    """
    Main entry point for transcript analysis.

    Handles three cases:
    - No-speech: returns empty analysis with no_speech=True (no LLM call)
    - Short reel (<20 words): labels entire transcript as Hook, skips LLM
    - Normal: calls Ollama, cross-validates, retries once on failure, then partial
    """
    # No-speech case: music or silence — no analysis needed
    if no_speech:
        return AnalysisResult(
            hook="",
            middle="",
            cta="",
            is_partial=False,
            is_short_reel=False,
            no_speech=True,
        )

    # Short reel case: skip LLM, label everything as Hook
    if word_count < 20:
        return AnalysisResult(
            hook=transcript,
            middle="",
            cta="",
            is_partial=False,
            is_short_reel=True,
            no_speech=False,
        )

    # Normal case: call Ollama, cross-validate, retry on failure
    try:
        breakdown = await _call_ollama(transcript)
        if _validate_sections(breakdown, transcript):
            return AnalysisResult(
                hook=breakdown.hook,
                middle=breakdown.middle,
                cta=breakdown.cta,
                is_partial=False,
                is_short_reel=False,
                no_speech=False,
            )
        # Validation failed on first attempt — retry once
        logger.warning("Cross-validation failed on first attempt, retrying LLM call")
    except ValidationError:
        logger.warning("Pydantic ValidationError on first attempt, retrying LLM call")

    # Second attempt
    try:
        breakdown = await _call_ollama(transcript)
        if _validate_sections(breakdown, transcript):
            return AnalysisResult(
                hook=breakdown.hook,
                middle=breakdown.middle,
                cta=breakdown.cta,
                is_partial=False,
                is_short_reel=False,
                no_speech=False,
            )
        logger.warning("Cross-validation failed on second attempt — marking as partial")
    except ValidationError:
        logger.warning("Pydantic ValidationError on second attempt — marking as partial")

    # Both attempts failed — return partial (raw transcript stored by pipeline runner)
    return AnalysisResult(
        hook="",
        middle="",
        cta="",
        is_partial=True,
        is_short_reel=False,
        no_speech=False,
    )
