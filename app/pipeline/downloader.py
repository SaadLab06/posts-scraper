"""
downloader.py — Instagram reel audio downloader.

Provides:
  - validate_instagram_url(): check URL matches Instagram reel patterns
  - normalize_instagram_url(): canonical form https://www.instagram.com/reel/{shortcode}/
  - download_audio(): async download via yt-dlp with Brave cookie auth
  - classify_download_error(): human-readable error classification
  - DownloadError: custom exception with human_message and failed_stage
"""

import asyncio
import pathlib
import re
import tempfile

import yt_dlp

# ---------------------------------------------------------------------------
# Instagram URL patterns
# Matches /p/, /reel/, /reels/ variants with optional trailing slash and query
# ---------------------------------------------------------------------------
_INSTAGRAM_REEL_RE = re.compile(
    r"https?://(www\.)?instagram\.com/(p|reel|reels)/([A-Za-z0-9_-]+)"
)


def validate_instagram_url(url: str) -> bool:
    """Return True if *url* is a recognisable Instagram reel / post URL.

    Accepts /p/, /reel/, /reels/ path variants. Query params and trailing
    slashes are fine.  Anything that does not start with
    instagram.com/(p|reel|reels)/ returns False.
    """
    return bool(_INSTAGRAM_REEL_RE.match(url))


def normalize_instagram_url(url: str) -> str:
    """Return the canonical reel URL for any Instagram variant.

    Converts /p/ and /reels/ paths to /reel/, strips query params and
    fragments, and ensures a trailing slash:
        https://www.instagram.com/reel/{shortcode}/

    Raises ValueError if *url* is not a valid Instagram reel URL.
    """
    match = _INSTAGRAM_REEL_RE.match(url)
    if not match:
        raise ValueError(f"Not a valid Instagram reel URL: {url!r}")
    shortcode = match.group(3)
    return f"https://www.instagram.com/reel/{shortcode}/"


# ---------------------------------------------------------------------------
# Custom exception
# ---------------------------------------------------------------------------

class DownloadError(Exception):
    """Raised when audio download fails.

    Attributes:
        human_message: User-facing explanation of what went wrong.
        failed_stage:  Pipeline stage label ("downloading").
    """

    def __init__(self, human_message: str, failed_stage: str = "downloading") -> None:
        super().__init__(human_message)
        self.human_message = human_message
        self.failed_stage = failed_stage


# ---------------------------------------------------------------------------
# Error classification
# ---------------------------------------------------------------------------

def classify_download_error(error: Exception) -> tuple[str, str]:
    """Map a yt-dlp (or other) exception to a human-readable message.

    Returns:
        (human_message, failed_stage) tuple where failed_stage is always
        "downloading" for errors that originate in this module.
    """
    msg = str(error).lower()

    if "login required" in msg or "rate-limit" in msg:
        return (
            "Instagram session expired or rate limited. Open Instagram in Brave browser and try again.",
            "downloading",
        )

    if "not available" in msg or "private" in msg:
        return ("This reel is private or unavailable.", "downloading")

    if "ffmpeg" in msg:
        return ("Audio extraction failed. Check FFmpeg installation.", "downloading")

    return (f"Download failed: {str(error)[:200]}", "downloading")


# ---------------------------------------------------------------------------
# Audio download
# ---------------------------------------------------------------------------

async def download_audio(url: str, reel_id: int) -> pathlib.Path:
    """Download audio from an Instagram reel and return the local file path.

    The file is written to the system temp directory as ``reel_{reel_id}.m4a``
    (yt-dlp appends the extension via the FFmpegExtractAudio postprocessor).

    Args:
        url:     Validated/normalised Instagram reel URL.
        reel_id: Database ID of the reel — used to name the temp file.

    Returns:
        pathlib.Path pointing to the downloaded audio file.

    Raises:
        DownloadError: with a human-readable message if download fails.
    """
    tmp_dir = pathlib.Path(tempfile.gettempdir())
    # yt-dlp will append the codec extension (e.g. .m4a) to this template
    output_template = str(tmp_dir / f"reel_{reel_id}")

    def _download_sync(url: str, output_template: str) -> None:
        """Synchronous yt-dlp wrapper — must run inside asyncio.to_thread().

        YoutubeDL MUST be instantiated inside this function (not outside) to
        avoid file-handle issues when the object is passed to a thread.
        See RESEARCH.md Pitfall 4.
        """
        ydl_opts = {
            "format": "bestaudio/best",
            "outtmpl": output_template,
            # 4-TUPLE is required — passing a string silently breaks cookie auth
            # (yt-dlp unpacks it as characters). See RESEARCH.md Pitfall 1.
            "cookiesfrombrowser": ("brave", None, None, None),
            "postprocessors": [
                {
                    "key": "FFmpegExtractAudio",
                    "preferredcodec": "m4a",
                }
            ],
            "retries": 3,
            "extractor_retries": 3,
            "quiet": True,
            "no_warnings": False,
        }
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            ydl.download([url])

    try:
        await asyncio.to_thread(_download_sync, url, output_template)
    except Exception as exc:
        human_msg, stage = classify_download_error(exc)
        raise DownloadError(human_msg, stage) from exc

    # yt-dlp appends the codec extension — find the actual file.
    # Pattern: reel_{reel_id}.* inside the temp directory.
    matches = list(tmp_dir.glob(f"reel_{reel_id}.*"))
    if not matches:
        raise DownloadError(
            "Audio file not found after download — yt-dlp may have failed silently.",
            "downloading",
        )

    # Return the first (and normally only) match
    return matches[0]
