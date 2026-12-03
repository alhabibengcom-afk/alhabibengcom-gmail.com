"""حفظ المشروع في ملف SQLite واحد على الجهاز (من غير نت ولا سيرفر).

كل نسخة محفوظة بتتسجل كإصدار، فتقدر ترجع لأي نسخة قديمة.
"""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime

SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS versions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    saved_at TEXT NOT NULL,
    note TEXT,
    project_json TEXT NOT NULL
);
"""
FORMAT_VERSION = "1"


def _connect(path: str) -> sqlite3.Connection:
    con = sqlite3.connect(path)
    con.executescript(SCHEMA)
    con.execute("INSERT OR IGNORE INTO meta VALUES ('format_version', ?)", (FORMAT_VERSION,))
    return con


def save_project(path: str, project: dict, note: str = "") -> int:
    """يحفظ نسخة جديدة من المشروع ويرجع رقمها."""
    with _connect(path) as con:
        cur = con.execute("INSERT INTO versions (saved_at, note, project_json) VALUES (?, ?, ?)",
                          (datetime.now().isoformat(timespec="seconds"), note,
                           json.dumps(project, ensure_ascii=False)))
        return int(cur.lastrowid)


def load_project(path: str, version: int | None = None) -> dict:
    """يرجع آخر نسخة، أو نسخة معينة لو اتحدد رقمها."""
    with _connect(path) as con:
        if version is None:
            row = con.execute("SELECT project_json FROM versions ORDER BY id DESC LIMIT 1").fetchone()
        else:
            row = con.execute("SELECT project_json FROM versions WHERE id = ?", (version,)).fetchone()
    if row is None:
        raise ValueError(f"مفيش نسخة محفوظة في {path}" + (f" برقم {version}" if version else ""))
    return json.loads(row[0])


def list_versions(path: str) -> list[tuple[int, str, str]]:
    with _connect(path) as con:
        return con.execute("SELECT id, saved_at, COALESCE(note, '') FROM versions ORDER BY id").fetchall()
