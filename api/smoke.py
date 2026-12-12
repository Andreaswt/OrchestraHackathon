"""Smoke test of the real path against a running API, cheaply: a brand from briefs/creia.md (or a URL), one batch
of 4 ideas with rendering off (max_renders 0 costs nothing on fal). Needs the API running with OPENAI_API_KEY
(and FIRECRAWL_API_KEY for --url).

    uv run smoke.py                 # brand from briefs/creia.md
    uv run smoke.py --url           # brand from https://creia.com (Firecrawl + LLM brief)
    uv run smoke.py --api http://localhost:8100 --renders 1    # one real render (about $0.18)
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path
from typing import Any

import httpx

BRIEF = Path(__file__).parent / "briefs" / "creia.md"
CREIA_URL = "https://creia.com"


class SmokeFailed(RuntimeError):
    pass


def call(client: httpx.Client, method: str, path: str, **kw: Any) -> Any:
    r = client.request(method, path, **kw)
    if r.status_code >= 400:
        detail = r.json().get("detail") if "json" in r.headers.get("content-type", "") else r.text
        raise SmokeFailed(f"{method} {path} -> HTTP {r.status_code}: {detail}")
    return r.json()


def run(client: httpx.Client, url: str | None = None, count: int = 4, renders: int = 0, timeout: float = 600,
        poll: float = 2, out=print) -> list[dict]:
    t0 = time.time()
    if url:
        out(f"1/3 drafting a brand from {url} ...")
        draft = call(client, "POST", "/drafts", json={"text": url})["draft"]
        out(f"    {draft['summary']}\n    {len(draft['words'])} seed words: {', '.join(draft['words'][:12])} ...")
    else:
        out(f"1/3 creating a brand from {BRIEF.name} ...")
        draft = {"name": "Creia (smoke)", "url": None, "brief": BRIEF.read_text(), "words": [], "summary": ""}
    brand = call(client, "POST", "/brands", json={"draft": draft, "project_name": "Smoke test"})
    pid = brand["projects"][0]["id"]
    call(client, "PATCH", f"/projects/{pid}", json={"rules": {"ideas_per_batch": count, "max_renders": renders}})

    out(f"2/3 batch: {count} ideas, script test, {renders} render(s) ...")
    call(client, "POST", f"/projects/{pid}/batch")
    end, seen = time.time() + timeout, ""
    while True:
        project = call(client, "GET", f"/projects/{pid}")
        steps = call(client, "GET", f"/projects/{pid}/messages")[-1]["steps"]
        line = " | ".join(("x " if s["done"] else ". ") + s["label"] for s in steps)
        if line != seen:
            out(f"    {line}")
            seen = line
        if project["stage"] is None:
            break
        if time.time() > end:
            raise SmokeFailed(f"still at stage {project['stage']} after {timeout:.0f}s")
        time.sleep(poll)
    if project["error"]:
        raise SmokeFailed(f"the batch ended with an error: {project['error']}")

    out("3/3 results")
    ideas = call(client, "GET", f"/projects/{pid}/ideas")
    if not ideas:
        raise SmokeFailed("no ideas came back")
    for i in ideas:
        t = i["script_test"] or {}
        out(f"\n[{t.get('score', '–'):>3} {t.get('source', 'untested')}] word: {i['word']}\n  {i['hook']}\n  {i['concept']}")
        for r in t.get("reactions", []):
            out(f"    {r['persona']} ({r['verdict']}): {r['text']}")
        if i["render"]:
            out(f"  render: {i['render']['status']} {i['render']['video_url'] or i['render']['error'] or ''}")
        if i["video_test"]:
            out(f"  video test: {i['video_test']['score']}")
    out(f"\nOK: {len(ideas)} ideas, {sum(1 for i in ideas if i['script_test'])} scored, project {pid}, "
        f"{time.time() - t0:.0f}s")
    return ideas


def main() -> None:
    ap = argparse.ArgumentParser(description="Smoke test the running API.")
    ap.add_argument("--url", nargs="?", const=CREIA_URL, help=f"draft the brand from a URL (default {CREIA_URL})")
    ap.add_argument("--api", default="http://localhost:8123")
    ap.add_argument("--count", type=int, default=4)
    ap.add_argument("--renders", type=int, default=0, help="max renders (each costs about $0.18 on fal)")
    args = ap.parse_args()
    try:
        with httpx.Client(base_url=args.api, timeout=300) as client:
            run(client, args.url, args.count, args.renders)
    except httpx.ConnectError:
        sys.exit(f"FAILED: no API at {args.api}. Start it: cd api && uv run uvicorn main:app --port 8123")
    except SmokeFailed as e:
        sys.exit(f"FAILED: {e}")


if __name__ == "__main__":
    main()
