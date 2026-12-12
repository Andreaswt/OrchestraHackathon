"""SQLite, plain sqlite3: brands, their projects (campaigns), ideas and chat messages. JSON columns hold lists and
nested objects (words, rules, tests, render, steps). Shapes are exactly CONTRACT.md's."""

from __future__ import annotations

import json
import os
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from render import DEFAULT_DURATION

# A new file name: the v1 database (data/app.db) has other tables and is left alone.
PATH = Path(os.environ.get("DB_PATH", Path(__file__).parent / "data" / "reel-room.db"))

DEFAULT_RULES: dict[str, Any] = {"seeds": "brand+wild", "ideas_per_batch": 12, "render_above": 70, "max_renders": 5,
                                 "video_duration": DEFAULT_DURATION, "test_videos": True, "post_above": 75, "weekly": False}

SCHEMA = """
CREATE TABLE IF NOT EXISTS brands (
  id TEXT PRIMARY KEY, name TEXT NOT NULL, url TEXT, brief TEXT NOT NULL, words TEXT NOT NULL, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS projects (
  id TEXT PRIMARY KEY, brand_id TEXT NOT NULL REFERENCES brands(id), name TEXT NOT NULL, angle TEXT NOT NULL,
  rules TEXT NOT NULL, stage TEXT, next_batch_at TEXT, error TEXT, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS ideas (
  id TEXT PRIMARY KEY, project_id TEXT NOT NULL REFERENCES projects(id), hook TEXT NOT NULL, concept TEXT NOT NULL,
  caption TEXT NOT NULL, word TEXT, seed TEXT, script_test TEXT, render TEXT, video_test TEXT, decision TEXT,
  created_at TEXT NOT NULL, batch_id TEXT);
CREATE TABLE IF NOT EXISTS messages (
  id TEXT PRIMARY KEY, project_id TEXT NOT NULL REFERENCES projects(id), role TEXT NOT NULL, text TEXT NOT NULL,
  steps TEXT NOT NULL, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS draft_briefs (
  project_id TEXT PRIMARY KEY REFERENCES projects(id), message_id TEXT NOT NULL REFERENCES messages(id),
  brief TEXT NOT NULL, count INTEGER, approved INTEGER NOT NULL DEFAULT 0);
CREATE INDEX IF NOT EXISTS projects_brand ON projects(brand_id);
CREATE INDEX IF NOT EXISTS ideas_project ON ideas(project_id);
CREATE INDEX IF NOT EXISTS messages_project ON messages(project_id);
"""


def connect() -> sqlite3.Connection:
    conn = sqlite3.connect(PATH, timeout=10)
    conn.row_factory = sqlite3.Row
    return conn


def init() -> None:
    """Create the tables, and clean up after a restart: a running batch or render died with the old process."""
    PATH.parent.mkdir(parents=True, exist_ok=True)
    with connect() as conn:
        conn.executescript(SCHEMA)
        if "approved" not in {row["name"] for row in conn.execute("PRAGMA table_info(draft_briefs)")}:
            conn.execute("ALTER TABLE draft_briefs ADD COLUMN approved INTEGER NOT NULL DEFAULT 0")
        conn.execute("UPDATE projects SET error=NULL WHERE error=?", ("Rendered successfully, but the LLM estimate failed.",))
        idea_columns = {r["name"] for r in conn.execute("PRAGMA table_info(ideas)")}
        if "batch_id" not in idea_columns:
            conn.execute("ALTER TABLE ideas ADD COLUMN batch_id TEXT")
        if "history" not in idea_columns:
            conn.execute("ALTER TABLE ideas ADD COLUMN history TEXT NOT NULL DEFAULT '[]'")
            conn.execute("ALTER TABLE ideas ADD COLUMN change_note TEXT NOT NULL DEFAULT ''")
        conn.execute("""UPDATE projects SET stage = NULL,
                        error = 'Draft work was interrupted.' WHERE stage IS NOT NULL""")
        conn.execute("""UPDATE ideas SET render = json_set(render, '$.status', 'failed',
                        '$.error', 'Render didn’t finish.')
                        WHERE json_extract(render, '$.status') = 'running'""")


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


def new_id() -> str:
    return uuid.uuid4().hex[:12]


def _json(value: str | None) -> Any:
    return json.loads(value) if value else None


# ------------------------------------------------------------------ brands and projects

def _project(row: sqlite3.Row) -> dict[str, Any]:
    return {"id": row["id"], "brand_id": row["brand_id"], "name": row["name"], "angle": row["angle"],
            "rules": {**DEFAULT_RULES, **json.loads(row["rules"])}, "stage": row["stage"],
            "next_batch_at": row["next_batch_at"], "error": row["error"], "created_at": row["created_at"]}


def create_brand(name: str, url: str | None, brief: str, words: list[str]) -> str:
    bid = new_id()
    with connect() as conn:
        conn.execute("INSERT INTO brands (id, name, url, brief, words, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                     (bid, name, url, brief, json.dumps(words), now()))
    return bid


def get_brand(bid: str) -> dict[str, Any] | None:
    with connect() as conn:
        row = conn.execute("SELECT * FROM brands WHERE id = ?", (bid,)).fetchone()
        if not row:
            return None
        projects = conn.execute("SELECT * FROM projects WHERE brand_id = ? ORDER BY created_at DESC", (bid,))
        return {"id": row["id"], "name": row["name"], "url": row["url"], "brief": row["brief"],
                "words": json.loads(row["words"]), "projects": [_project(p) for p in projects],
                "created_at": row["created_at"]}


def list_brands() -> list[dict[str, Any]]:
    with connect() as conn:
        ids = [r["id"] for r in conn.execute("SELECT id FROM brands ORDER BY created_at DESC")]
    return [b for b in map(get_brand, ids) if b]


def create_project(bid: str, name: str, angle: str) -> dict[str, Any]:
    pid = new_id()
    with connect() as conn:
        conn.execute("INSERT INTO projects (id, brand_id, name, angle, rules, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                     (pid, bid, name, angle, json.dumps(DEFAULT_RULES), now()))
    return get_project(pid)  # type: ignore[return-value]


def get_project(pid: str) -> dict[str, Any] | None:
    with connect() as conn:
        row = conn.execute("SELECT * FROM projects WHERE id = ?", (pid,)).fetchone()
    return _project(row) if row else None


def list_projects() -> list[dict[str, Any]]:
    with connect() as conn:
        return [_project(r) for r in conn.execute("SELECT * FROM projects")]


def update_project(pid: str, **fields: Any) -> dict[str, Any] | None:
    """Set name, angle, rules (the whole dict), stage, next_batch_at or error."""
    allowed = ("name", "angle", "rules", "stage", "next_batch_at", "error")
    sets = {k: json.dumps(v) if k == "rules" else v for k, v in fields.items() if k in allowed}
    if sets:
        with connect() as conn:
            conn.execute(f"UPDATE projects SET {', '.join(f'{k} = ?' for k in sets)} WHERE id = ?",
                         (*sets.values(), pid))
    return get_project(pid)


def start_batch(pid: str, brief_id: str | None = None) -> bool:
    """Move an idle project to stage "ideas" and clear its last error. False if a batch is already running, so two
    clicks (or the weekly loop and a click) can't start two."""
    with connect() as conn:
        conn.execute("BEGIN IMMEDIATE")
        if brief_id and not conn.execute(
            "SELECT 1 FROM draft_briefs WHERE project_id=? AND message_id=? AND approved=0", (pid, brief_id)
        ).fetchone():
            return False
        if not conn.execute("UPDATE projects SET stage = 'ideas', error = NULL WHERE id = ? AND stage IS NULL",
                            (pid,)).rowcount:
            return False
        if brief_id:
            conn.execute("UPDATE draft_briefs SET approved=1 WHERE project_id=? AND message_id=? AND approved=0", (pid, brief_id))
        return True


# ------------------------------------------------------------------ ideas

def version(idea: dict, change: str = "") -> dict:
    render = idea["render"] or {}
    return {"hook": idea["hook"], "prompt": idea["concept"], "caption": idea["caption"], "change": change,
            "script": (idea["script_test"] or {}).get("score"), "score": (idea["video_test"] or {}).get("score"),
            "url": render.get("video_url"), "duration": render.get("duration"), "feedback": idea["video_test"] or idea["script_test"]}


def _idea(row: sqlite3.Row) -> dict[str, Any]:
    idea = {"id": row["id"], "project_id": row["project_id"], "hook": row["hook"], "concept": row["concept"],
            "caption": row["caption"], "word": row["word"], "script_test": _json(row["script_test"]),
            "render": _json(row["render"]), "video_test": _json(row["video_test"]), "decision": row["decision"],
            "created_at": row["created_at"]}
    if row["batch_id"]:
        idea["batch_id"] = row["batch_id"]
    if row["decision"] == "automatic":
        idea.update(autoReady=True, decision="post_ready")
    if history := _json(row["history"]):
        idea["revisions"] = history + [version(idea, row["change_note"])]
    return idea


def save_revision(original: dict, rewrite: dict, test: dict, *, decision: str | None = "sent_back") -> bool:
    history = original.get("revisions") or [version(original)]
    with connect() as conn:
        return conn.execute("""UPDATE ideas SET history=?, change_note=?, hook=?, concept=?, caption=?,
            script_test=?, render=NULL, video_test=NULL, decision=?
            WHERE id=? AND hook=? AND json_array_length(history)=?
            AND COALESCE(json_extract(render,'$.status'),'') != 'running' AND render IS ?""",
            (json.dumps(history), rewrite["change"], rewrite["hook"], rewrite["concept"], rewrite["caption"],
             json.dumps(test), decision, original["id"], original["hook"], len(history)-1,
             json.dumps(original["render"]) if original["render"] else None)).rowcount == 1


def save_estimate(iid: str, test: dict, threshold: int, *, video_url: str | None = None) -> None:
    with connect() as conn:
        conn.execute("""UPDATE ideas SET video_test=?, decision=CASE WHEN decision IS NULL AND ? >= ?
                        THEN 'automatic' ELSE decision END WHERE id=?
                        AND (? IS NULL OR json_extract(render, '$.video_url')=?)""",
                     (json.dumps(test), test["score"], threshold, iid, video_url, video_url))


def add_ideas(pid: str, drafts: list[dict[str, Any]], *, batch_id: str | None = None) -> list[dict[str, Any]]:
    if not drafts:
        return []
    rows = [(new_id(), pid, draft["hook"], draft["concept"], draft["caption"],
             draft.get("word"), draft.get("seed"), now(), batch_id) for draft in drafts]
    with connect() as conn:
        conn.executemany("""INSERT INTO ideas (id, project_id, hook, concept, caption, word, seed, created_at, batch_id)
                            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""", rows)
        saved = [conn.execute("SELECT * FROM ideas WHERE id = ?", (row[0],)).fetchone() for row in rows]
    return [_idea(row) for row in saved]


def add_idea(pid: str, idea: dict[str, Any]) -> dict[str, Any]:
    return add_ideas(pid, [idea])[0]



def list_ideas(pid: str) -> list[dict[str, Any]]:
    with connect() as conn:
        rows = conn.execute("SELECT * FROM ideas WHERE project_id = ? ORDER BY created_at DESC, rowid DESC", (pid,))
        return [_idea(r) for r in rows]


def idea_memory(bid: str) -> list[dict[str, Any]]:
    """Every earlier idea of the brand, all campaigns, as the harness's memory: hook, concept, seed."""
    with connect() as conn:
        rows = conn.execute("""SELECT i.hook, i.concept, i.seed FROM ideas i JOIN projects p ON p.id = i.project_id
                               WHERE p.brand_id = ? ORDER BY i.rowid""", (bid,))
        return [dict(r) for r in rows]


def get_idea(iid: str) -> dict[str, Any] | None:
    with connect() as conn:
        row = conn.execute("SELECT * FROM ideas WHERE id = ?", (iid,)).fetchone()
    return _idea(row) if row else None


def update_idea(iid: str, **fields: Any) -> dict[str, Any] | None:
    """Set script_test, render, video_test (dicts, stored as JSON) or decision."""
    allowed = ("script_test", "render", "video_test", "decision")
    sets = {k: json.dumps(v) if isinstance(v, dict) else v for k, v in fields.items() if k in allowed}
    with connect() as conn:
        conn.execute(f"UPDATE ideas SET {', '.join(f'{k} = ?' for k in sets)} WHERE id = ?", (*sets.values(), iid))
    return get_idea(iid)


def start_render(iid: str, expected_version: int | None = None, *, rerender: bool = False, duration: int | None = None) -> bool:
    """Claim one render and archive a finished clip before replacing it."""
    with connect() as conn:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute("SELECT * FROM ideas WHERE id = ?", (iid,)).fetchone()
        if not row:
            return False
        history = _json(row["history"])
        if expected_version is not None and expected_version != len(history) + 1:
            return False
        project = conn.execute("SELECT stage, rules FROM projects WHERE id = ?", (row["project_id"],)).fetchone()
        if (rerender or expected_version is not None) and project["stage"]:
            return False
        status = (_json(row["render"]) or {}).get("status")
        if status == "running" or (status == "done" and not rerender):
            return False
        change = row["change_note"]
        if status == "done":
            history.append(version(_idea(row), change))
            change = "Re-rendered from the same script."
        if duration is None:
            duration = json.loads(project["rules"]).get("video_duration", DEFAULT_DURATION)
        running = json.dumps({"status": "running", "video_url": None, "error": None, "duration": duration, "phase": "queued"})
        conn.execute("""UPDATE ideas SET render=?, video_test=NULL, decision=NULL,
                     history=?, change_note=? WHERE id=?""",
                     (running, json.dumps(history), change, iid))
        return True


# ------------------------------------------------------------------ messages

def _message(row: sqlite3.Row) -> dict[str, Any]:
    return {"id": row["id"], "role": row["role"], "text": row["text"], "steps": json.loads(row["steps"]),
            "created_at": row["created_at"]}


def add_message(pid: str, role: str, text: str, steps: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    mid = new_id()
    with connect() as conn:
        conn.execute("INSERT INTO messages (id, project_id, role, text, steps, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                     (mid, pid, role, text, json.dumps(steps or []), now()))
    return get_message(mid)  # type: ignore[return-value]


def get_message(mid: str) -> dict[str, Any] | None:
    with connect() as conn:
        row = conn.execute("SELECT * FROM messages WHERE id = ?", (mid,)).fetchone()
    return _message(row) if row else None


def list_messages(pid: str) -> list[dict[str, Any]]:
    with connect() as conn:
        rows = conn.execute("SELECT * FROM messages WHERE project_id = ? ORDER BY created_at, rowid", (pid,))
        messages = [_message(row) for row in rows]
        brief = conn.execute("SELECT * FROM draft_briefs WHERE project_id=? AND approved=0", (pid,)).fetchone()
    if brief:
        for message in messages:
            if message["id"] == brief["message_id"]:
                message["draft_brief"] = {"count": brief["count"]}
    return messages


def get_draft_brief(pid: str, *, include_approved: bool = False) -> dict[str, Any] | None:
    with connect() as conn:
        row = conn.execute("SELECT * FROM draft_briefs WHERE project_id=? AND (approved=0 OR ?)",
                           (pid, include_approved)).fetchone()
    return dict(row) if row else None


def save_draft_brief(pid: str, text: str, brief: str, count: int | None, *,
                     duration: int | None = None, steps: list[dict[str, Any]] | None = None) -> list[dict[str, Any]]:
    user = {"id": new_id(), "role": "user", "text": text, "steps": [], "created_at": now()}
    title = f"**Brief for {count} {'draft' if count == 1 else 'drafts'}**" if count else "**Draft brief**"
    with connect() as conn:
        if duration is not None:
            updated = conn.execute("UPDATE projects SET rules=json_set(rules, '$.video_duration', ?) "
                                   "WHERE id=? AND stage IS NULL", (duration, pid))
            if not updated.rowcount:
                raise ValueError("Wait for the current draft job to finish before changing the video length.")
        rules = conn.execute("SELECT rules FROM projects WHERE id=?", (pid,)).fetchone()["rules"]
        seconds = json.loads(rules).get("video_duration", DEFAULT_DURATION)
        unit = "second" if seconds == 1 else "seconds"
        reply = {"id": new_id(), "role": "assistant", "text": f"{title}\n\n**{seconds} {unit} per video**\n\n{brief}",
                 "steps": steps or [], "created_at": now(), "draft_brief": {"count": count}}
        conn.executemany("INSERT INTO messages (id, project_id, role, text, steps, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                         [(m["id"], pid, m["role"], m["text"], json.dumps(m["steps"]), m["created_at"]) for m in (user, reply)])
        conn.execute("INSERT OR REPLACE INTO draft_briefs (project_id,message_id,brief,count) VALUES (?, ?, ?, ?)", (pid, reply["id"], brief, count))
    return [user, reply]


def update_message(mid: str, text: str | None = None, steps: list[dict[str, Any]] | None = None) -> None:
    with connect() as conn:
        if text is not None:
            conn.execute("UPDATE messages SET text = ? WHERE id = ?", (text, mid))
        if steps is not None:
            conn.execute("UPDATE messages SET steps = ? WHERE id = ?", (json.dumps(steps), mid))
