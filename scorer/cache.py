import hashlib
import json
import sqlite3
from pathlib import Path
from typing import Optional

DEFAULT_DB_PATH = Path(__file__).parent / "cache.db"


def _connect(db_path: Path) -> sqlite3.Connection:
    conn = sqlite3.connect(db_path)
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS scores (
            hash TEXT PRIMARY KEY,
            result TEXT NOT NULL
        )
        """
    )
    return conn


def make_hash(resume_text: str, description: str) -> str:
    payload = (resume_text + "\x00" + description).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def get_cached(hash_: str, db_path: Path = DEFAULT_DB_PATH) -> Optional[dict]:
    conn = _connect(db_path)
    try:
        row = conn.execute(
            "SELECT result FROM scores WHERE hash = ?", (hash_,)
        ).fetchone()
    finally:
        conn.close()
    if row is None:
        return None
    return json.loads(row[0])


def set_cached(hash_: str, result: dict, db_path: Path = DEFAULT_DB_PATH) -> None:
    conn = _connect(db_path)
    try:
        conn.execute(
            "INSERT OR REPLACE INTO scores (hash, result) VALUES (?, ?)",
            (hash_, json.dumps(result)),
        )
        conn.commit()
    finally:
        conn.close()
