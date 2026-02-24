"""
Health check functions for verifying all runtime dependencies at startup.
Each critical dependency check exits with a clear error message on failure.
"""

import sys
import shutil
from typing import Optional

import httpx
import ollama
from fastapi import APIRouter
from fastapi.responses import JSONResponse

from app.config import OLLAMA_MODEL, WHISPER_MODEL, WHISPER_DEVICE, WHISPER_COMPUTE_TYPE

# Module-level cache: populated by run_startup_checks(), read by /health endpoint
_startup_status: dict = {}

# Cached WhisperModel instance — set by check_whisper_model(), reused in Phase 2
try:
    from faster_whisper import WhisperModel
    whisper_model: Optional["WhisperModel"] = None
except ImportError:
    WhisperModel = None  # type: ignore
    whisper_model = None


def check_ffmpeg() -> dict:
    """Check FFmpeg is available on PATH. Fatal if not found."""
    path = shutil.which("ffmpeg")
    if path:
        return {"status": "ok", "path": path}
    print("FATAL: ffmpeg not found on PATH. Install from https://ffmpeg.org/download.html")
    sys.exit(1)


def check_cuda() -> dict:
    """Check CUDA availability via ctranslate2. Non-fatal (can fall back to CPU)."""
    try:
        import ctranslate2
        types = ctranslate2.get_supported_compute_types("cuda")
        if types:
            return {"status": "ok", "compute_types": list(types)}
        return {"status": "unavailable", "detail": "No CUDA compute types supported"}
    except Exception as e:
        return {"status": "unavailable", "detail": str(e)}


async def check_ollama(model: str) -> dict:
    """
    Check Ollama server is running and the requested model is available.
    Fatal if server is unreachable or model not pulled.
    """
    # 1. Ping the Ollama HTTP server
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            response = await client.get("http://localhost:11434")
            response.raise_for_status()
    except Exception:
        print("FATAL: Ollama server not running. Start with: ollama serve")
        sys.exit(1)

    # 2. Check the requested model is present
    try:
        result = ollama.list()
        # result.models is a list of Model objects with a 'model' attribute
        model_names = [m.model for m in result.models] if hasattr(result, "models") else []
        if not any(model in name for name in model_names):
            print(f"FATAL: Ollama model '{model}' not pulled. Run: ollama pull {model}")
            sys.exit(1)
    except SystemExit:
        raise
    except Exception as e:
        print(f"FATAL: Could not list Ollama models: {e}")
        sys.exit(1)

    return {"status": "ok", "model": model}


def check_whisper_model(model: str, device: str, compute_type: str) -> dict:
    """
    Load the faster-whisper model. Falls back to CPU if CUDA fails.
    Fatal if model cannot be loaded on any device.
    Stores loaded instance in module-level whisper_model for reuse.
    """
    global whisper_model

    if WhisperModel is None:
        print("FATAL: faster-whisper is not installed.")
        sys.exit(1)

    # Primary attempt (may use CUDA)
    try:
        wm = WhisperModel(model, device=device, compute_type=compute_type)
        whisper_model = wm
        return {"status": "ok", "model": model, "device": device}
    except Exception as e:
        primary_error = e
        # Only attempt CPU fallback if the primary device was CUDA
        if device == "cuda":
            try:
                wm = WhisperModel(model, device="cpu", compute_type="int8")
                whisper_model = wm
                return {
                    "status": "ok",
                    "model": model,
                    "device": "cpu",
                    "note": "CUDA failed, fell back to CPU",
                }
            except Exception:
                pass

        print(f"FATAL: Could not load whisper model '{model}': {primary_error}")
        sys.exit(1)


def run_startup_checks(
    ffmpeg_result: dict,
    cuda_result: dict,
    ollama_result: dict,
    whisper_result: dict,
) -> None:
    """Cache all startup check results for the /health endpoint."""
    global _startup_status
    _startup_status = {
        "ffmpeg": ffmpeg_result,
        "cuda": cuda_result,
        "ollama": ollama_result,
        "whisper_model": whisper_result,
    }


# ─── API Router ───────────────────────────────────────────────────────────────

router = APIRouter()


@router.get("/health")
async def health_check():
    """Return JSON status of all runtime dependencies."""
    checks = _startup_status

    # Overall status: ok only if every check reports ok
    overall = "ok" if all(v.get("status") == "ok" for v in checks.values()) else "degraded"

    return JSONResponse(
        content={"status": overall, "checks": checks},
        status_code=200 if overall == "ok" else 503,
    )
