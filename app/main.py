"""
FastAPI application entry point.
Wires together all foundation modules with a lifespan startup sequence.
"""

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.database import init_database, close_database
from app.health import (
    check_ffmpeg,
    check_cuda,
    check_ollama,
    check_whisper_model,
    run_startup_checks,
    router as health_router,
)
from app.config import OLLAMA_MODEL, WHISPER_MODEL, WHISPER_DEVICE, WHISPER_COMPUTE_TYPE
from app.routers.reels import router as reels_router

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("app")


@asynccontextmanager
async def lifespan(app: FastAPI):
    # ─── Startup ──────────────────────────────────────────────────────────────
    logger.info("Starting up...")

    # 1. Initialize database (create tables, reset interrupted jobs)
    await init_database()
    logger.info("Database initialized")

    # 2. Check FFmpeg
    ffmpeg_result = check_ffmpeg()
    logger.info(f"FFmpeg: {ffmpeg_result['status']}")

    # 3. Check CUDA
    cuda_result = check_cuda()
    logger.info(f"CUDA: {cuda_result['status']}")

    # 4. Check Ollama server and model
    ollama_result = await check_ollama(OLLAMA_MODEL)
    logger.info(f"Ollama: {ollama_result['status']}")

    # 5. Load Whisper model (may download on first run — blocks until ready)
    logger.info(
        f"Loading whisper model '{WHISPER_MODEL}' on {WHISPER_DEVICE}..."
        " (first run downloads ~1.5GB)"
    )
    whisper_result = check_whisper_model(WHISPER_MODEL, WHISPER_DEVICE, WHISPER_COMPUTE_TYPE)
    logger.info(
        f"Whisper: {whisper_result['status']} (device: {whisper_result.get('device', 'unknown')})"
    )

    # 6. Cache all results for /health endpoint
    run_startup_checks(ffmpeg_result, cuda_result, ollama_result, whisper_result)

    logger.info("All startup checks passed. Server ready.")
    yield

    # ─── Shutdown ─────────────────────────────────────────────────────────────
    await close_database()
    logger.info("Shutdown complete.")


app = FastAPI(
    title="Reels Script Analyzer",
    description="Reverse-engineer competitors' reel scripts into hook/middle/CTA sections",
    version="0.1.0",
    lifespan=lifespan,
)

# Include routers
app.include_router(health_router)
app.include_router(reels_router)


@app.get("/")
async def root():
    return {"message": "Reels Script Analyzer", "docs": "/docs"}


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("app.main:app", host="0.0.0.0", port=8000, reload=True)
