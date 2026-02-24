import aiosqlite
from app.config import DB_PATH

_db: aiosqlite.Connection | None = None

CREATE_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS reels (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    url         TEXT NOT NULL UNIQUE,
    status      TEXT NOT NULL DEFAULT 'queued',
    hook        TEXT,
    middle      TEXT,
    cta         TEXT,
    transcript  TEXT,
    error_msg   TEXT,
    failed_stage TEXT,
    created_at  TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at  TEXT NOT NULL DEFAULT (datetime('now'))
);
"""

RESET_INTERRUPTED_SQL = """
UPDATE reels
SET status = 'failed', error_msg = 'Interrupted by server restart', updated_at = datetime('now')
WHERE status NOT IN ('done', 'failed', 'queued');
"""


async def init_database() -> None:
    """Initialize the database: create tables and reset interrupted jobs."""
    global _db
    _db = await aiosqlite.connect(DB_PATH)
    _db.row_factory = aiosqlite.Row
    await _db.execute("PRAGMA journal_mode=WAL")
    await _db.execute("PRAGMA synchronous=NORMAL")
    await _db.execute("PRAGMA busy_timeout=5000")
    await _db.execute(CREATE_TABLE_SQL)
    await _db.execute(RESET_INTERRUPTED_SQL)
    await _db.commit()


async def get_db() -> aiosqlite.Connection:
    """Return the shared database connection."""
    if _db is None:
        raise RuntimeError("Database not initialized. Call init_database() first.")
    return _db


async def close_database() -> None:
    """Close the database connection."""
    global _db
    if _db is not None:
        await _db.close()
        _db = None
