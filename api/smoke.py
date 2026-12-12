"""Smoke test of the real path against a running API, cheaply: one project, 4 ideas, one audience test.
No render (that costs money). Needs the API running with OPENROUTER_API_KEY (and FIRECRAWL_API_KEY for --url).

    uv run smoke.py                 # project from briefs/creia.md
    uv run smoke.py --url           # project from https://creia.com (Firecrawl + LLM brief)
    uv run smoke.py --url https://example.com --api http://localhost:8000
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


def wait_for(client: httpx.Client, pid: str, flag: str, timeout: float, poll: float) -> dict:
    end = time.time() + timeout
    while time.time() < end:
        project = call(client, "GET", f"/projects/{pid}")
        if not project[flag]:
            if project["error"]:
                raise SmokeFailed(f"{flag} ended with an error: {project['error']}")
            return project
        time.sleep(poll)
    raise SmokeFailed(f"still {flag} after {timeout:.0f}s")


def run(client: httpx.Client, url: str | None = None, count: int = 4, timeout: float = 300,
        poll: float = 2, out=print) -> list[dict]:
    t0 = time.time()
    body = {"name": "Creia (smoke)", "url": url} if url else {"name": "Creia (smoke)", "brief": BRIEF.read_text()}
    out(f"1/3 creating project from {url or BRIEF.name} ...")
    project = call(client, "POST", "/projects", json=body)
    if url:
        out(f"    brief written from the site, {len(project['words'])} seed words: {', '.join(project['words'][:12])} ...")

    out(f"2/3 generating {count} ideas ...")
    call(client, "POST", f"/projects/{project['id']}/generate", json={"count": count})
    wait_for(client, project["id"], "generating", timeout, poll)

    out("3/3 audience test ...")
    call(client, "POST", f"/projects/{project['id']}/audience")
    wait_for(client, project["id"], "testing", timeout, poll)

    ideas = call(client, "GET", f"/projects/{project['id']}/ideas")
    if not ideas:
        raise SmokeFailed("no ideas came back")
    for i in ideas:
        a = i["audience"] or {}
        out(f"\n[{a.get('score', '–'):>3} {a.get('verdict', 'untested'):<4} {a.get('source', '')}] "
            f"word: {i['word']}\n  {i['hook']}\n  {i['concept']}")
        for q in a.get("quotes", []):
            out(f"    {q['persona']}: {q['text']}")
    out(f"\nOK: {len(ideas)} ideas, {sum(1 for i in ideas if i['audience'])} scored, project {project['id']}, "
        f"{time.time() - t0:.0f}s")
    return ideas


def main() -> None:
    ap = argparse.ArgumentParser(description="Smoke test the running API (no render).")
    ap.add_argument("--url", nargs="?", const=CREIA_URL, help=f"create the project from a URL (default {CREIA_URL})")
    ap.add_argument("--api", default="http://localhost:8000")
    ap.add_argument("--count", type=int, default=4)
    args = ap.parse_args()
    try:
        with httpx.Client(base_url=args.api, timeout=120) as client:
            run(client, args.url, args.count)
    except httpx.ConnectError:
        sys.exit(f"FAILED: no API at {args.api}. Start it: cd api && uv run uvicorn main:app --port 8000")
    except SmokeFailed as e:
        sys.exit(f"FAILED: {e}")


if __name__ == "__main__":
    main()
