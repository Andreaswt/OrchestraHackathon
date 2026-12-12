"""SQLite, plain sqlite3, two tables. JSON columns hold words, audience and render."""

from __future__ import annotations

import json
import os
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

PATH = Path(os.environ.get("DB_PATH", Path(__file__).parent / "data" / "app.db"))

SCHEMA = """
CREATE TABLE IF NOT EXISTS projects (
  id TEXT PRIMARY KEY, name TEXT NOT NULL, brief TEXT NOT NULL, url TEXT, words TEXT NOT NULL,
  generating INTEGER NOT NULL DEFAULT 0, testing INTEGER NOT NULL DEFAULT 0, error TEXT,
  created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS ideas (
  id TEXT PRIMARY KEY, project_id TEXT NOT NULL REFERENCES projects(id), hook TEXT NOT NULL,
  concept TEXT NOT NULL, caption TEXT NOT NULL, word TEXT, seed TEXT, status TEXT NOT NULL DEFAULT 'new',
  audience TEXT, render TEXT, created_at TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS ideas_project ON ideas(project_id);
"""


def connect() -> sqlite3.Connection:
    conn = sqlite3.connect(PATH, timeout=10)
    conn.row_factory = sqlite3.Row
    return conn


def init() -> None:
    PATH.parent.mkdir(parents=True, exist_ok=True)
    with connect() as conn:
        conn.executescript(SCHEMA)
        columns = {row["name"] for row in conn.execute("PRAGMA table_info(projects)")}
        for column in ("testing INTEGER NOT NULL DEFAULT 0", "error TEXT"):   # DBs made before these existed
            if column.split()[0] not in columns:
                conn.execute(f"ALTER TABLE projects ADD COLUMN {column}")
        conn.execute("UPDATE projects SET generating = 0, testing = 0")   # a restart killed any running job
        conn.execute("""UPDATE ideas SET render = json_set(render, '$.status', 'failed',
                        '$.error', 'The API restarted while this was rendering. Render again.')
                        WHERE json_extract(render, '$.status') = 'running'""")


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


def new_id() -> str:
    return uuid.uuid4().hex[:12]


def _project(row: sqlite3.Row) -> dict[str, Any]:
    return {"id": row["id"], "name": row["name"], "brief": row["brief"], "url": row["url"],
            "words": json.loads(row["words"]), "generating": bool(row["generating"]), "testing": bool(row["testing"]), "error": row["error"],
            "created_at": row["created_at"]}


def _idea(row: sqlite3.Row) -> dict[str, Any]:
    return {"id": row["id"], "project_id": row["project_id"], "hook": row["hook"], "concept": row["concept"],
            "caption": row["caption"], "word": row["word"], "status": row["status"],
            "audience": json.loads(row["audience"]) if row["audience"] else None,
            "render": json.loads(row["render"]) if row["render"] else None, "created_at": row["created_at"]}


def create_project(name: str, brief: str, url: str | None, words: list[str]) -> dict[str, Any]:
    pid = new_id()
    with connect() as conn:
        conn.execute("INSERT INTO projects (id, name, brief, url, words, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                     (pid, name, brief, url, json.dumps(words), now()))
    return get_project(pid)  # type: ignore[return-value]


def list_projects() -> list[dict[str, Any]]:
    with connect() as conn:
        return [_project(r) for r in conn.execute("SELECT * FROM projects ORDER BY created_at DESC")]


def get_project(pid: str) -> dict[str, Any] | None:
    with connect() as conn:
        row = conn.execute("SELECT * FROM projects WHERE id = ?", (pid,)).fetchone()
    return _project(row) if row else None


JOBS = ("generating", "testing")


def start_job(pid: str, job: str) -> bool:
    """Set the job's flag and clear the last error, unless that job is already running. True if this call
    started it."""
    assert job in JOBS
    with connect() as conn:
        return conn.execute(f"UPDATE projects SET {job} = 1, error = NULL WHERE id = ? AND {job} = 0",
                            (pid,)).rowcount == 1


def end_job(pid: str, job: str, error: str | None = None) -> None:
    """Clear the job's flag; record its failure, if any."""
    assert job in JOBS
    with connect() as conn:
        conn.execute(f"UPDATE projects SET {job} = 0, error = COALESCE(?, error) WHERE id = ?", (error, pid))


def add_idea(pid: str, idea: dict[str, Any]) -> dict[str, Any]:
    iid = new_id()
    with connect() as conn:
        conn.execute("""INSERT INTO ideas (id, project_id, hook, concept, caption, word, seed, created_at)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                     (iid, pid, idea["hook"], idea["concept"], idea["caption"], idea.get("word"),
                      idea.get("seed"), now()))
    return get_idea(iid)  # type: ignore[return-value]


def list_ideas(pid: str) -> list[dict[str, Any]]:
    with connect() as conn:
        rows = conn.execute("SELECT * FROM ideas WHERE project_id = ? ORDER BY created_at DESC, rowid DESC", (pid,))
        return [_idea(r) for r in rows]


def idea_memory(pid: str) -> list[dict[str, Any]]:
    """Earlier ideas as the harness's memory: hook, concept, seed."""
    with connect() as conn:
        rows = conn.execute("SELECT hook, concept, seed FROM ideas WHERE project_id = ? ORDER BY rowid", (pid,))
        return [dict(r) for r in rows]


def get_idea(iid: str) -> dict[str, Any] | None:
    with connect() as conn:
        row = conn.execute("SELECT * FROM ideas WHERE id = ?", (iid,)).fetchone()
    return _idea(row) if row else None


def start_render(iid: str) -> bool:
    """Mark an approved idea as rendering, unless it already is. True if this call started it (so a double
    click can't pay for two clips)."""
    running = json.dumps({"status": "running", "video_url": None, "error": None})
    with connect() as conn:
        return conn.execute("""UPDATE ideas SET render = ? WHERE id = ? AND status = 'approved'
                               AND (render IS NULL OR json_extract(render, '$.status') != 'running')""",
                            (running, iid)).rowcount == 1


def update_idea(iid: str, **fields: Any) -> dict[str, Any] | None:
    """Set status, audience or render (dicts are stored as JSON)."""
    sets = {k: json.dumps(v) if isinstance(v, dict) else v for k, v in fields.items()
            if k in ("status", "audience", "render")}
    with connect() as conn:
        conn.execute(f"UPDATE ideas SET {', '.join(f'{k} = ?' for k in sets)} WHERE id = ?", (*sets.values(), iid))
    return get_idea(iid)
