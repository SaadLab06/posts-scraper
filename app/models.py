from dataclasses import dataclass
from typing import Optional

STATUS_QUEUED = "queued"
STATUS_DOWNLOADING = "downloading"
STATUS_TRANSCRIBING = "transcribing"
STATUS_ANALYZING = "analyzing"
STATUS_DONE = "done"
STATUS_FAILED = "failed"

# Used for interrupted job detection on startup
ACTIVE_STATUSES = (STATUS_DOWNLOADING, STATUS_TRANSCRIBING, STATUS_ANALYZING)


@dataclass
class Reel:
    id: Optional[int] = None
    url: str = ""
    status: str = STATUS_QUEUED
    hook: Optional[str] = None
    middle: Optional[str] = None
    cta: Optional[str] = None
    transcript: Optional[str] = None
    error_msg: Optional[str] = None
    failed_stage: Optional[str] = None
    created_at: Optional[str] = None
    updated_at: Optional[str] = None
