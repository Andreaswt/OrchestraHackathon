"""End-to-end through the HTTP API, with the network faked at its three boundaries only:
helpers.chat (Groq), httpx.post in website (Firecrawl) and render.fal_run (fal)."""

from __future__ import annotations

import itertools
import json
import random
import re
import time
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

import harness
import helpers
import main
import render
import website

BRIEF = (Path(harness.__file__).parent / "briefs" / "corner.md").read_text()

TOPICS = ["a night bus driver's thermos", "a rainy queue at a cash machine", "a pigeon stealing a croissant",
          "an exam timetable stuck on a fridge", "a football kit drying on a radiator", "a first date at a bus stop",
          "a grandmother learning to text", "a dog waiting outside the shop", "a power cut during a storm",
          "a broken umbrella in the wind", "a festival wristband in the wash", "a lost glove on a railing",
          "a kettle boiling at 6am", "a cat on a car bonnet", "a bike puncture on a hill",
          "a choir rehearsing in a church hall", "a moving van with a sofa stuck", "a snowman melting by noon",
          "a chess game in the park", "a magician at a birthday party", "fishing at dawn on a canal",
          "a tattoo appointment nerves", "a karaoke duet going wrong", "a library card from 1998",
          "a lighthouse keeper's radio", "a marathon runner's blisters", "a seagull at the seaside chips",
          "a lost passport at the airport", "a tomato plant on a balcony", "a vinyl record shop closing"]


class FakeGroq:
    """Answers each prompt the way the real models would, in shape."""

    def __init__(self) -> None:
        self.topics = itertools.cycle(TOPICS)
        self.calls: list[str] = []

    def __call__(self, model: str, messages: list[dict], temperature: float, response_format: dict | None = None) -> str:
        prompt, system = messages[-1]["content"], messages[0]["content"] if len(messages) > 1 else ""
        self.calls.append(model)
        if "Simulate a completion API" in system:
            return f"ple story about {next(self.topics)} told in one shot."
        if "Turn each seed below" in prompt:
            n = len(re.findall(r"^\[\d+\] seed:", prompt, re.M))
            posts = []
            for i in range(n):
                topic = next(self.topics)
                posts.append({"i": i, "hook": f"Nobody expected {topic}",
                              "concept": f"One continuous shot following {topic}, ending at the shop counter.",
                              "caption": f"{topic} #corner"})
            return json.dumps({"posts": posts})
        if "demanding creative director" in prompt:
            n = len(re.findall(r"^\[\d+\] Hook:", prompt, re.M))
            return json.dumps({"checks": [{"i": i, "on_brief": True, "violates": False, "garbled": False,
                                           "weird": False, "why": "fine"} for i in range(n)]})
        if "Build a panel" in prompt:
            time.sleep(0.3)   # long enough that a second audience request lands while this one runs
            return json.dumps({"personas": [{"name": f"P{i}, 2{i}", "about": "Scrolls on the bus."} for i in range(5)]})
        if "This reel comes up" in prompt:
            return json.dumps({"reactions": [{"persona": f"P{i}, 2{i}", "watches_to_end": i < 4, "would_share": False,
                                              "reaction": f"Reaction {i}."} for i in range(5)]})
        if "Write a creative brief" in prompt:
            return json.dumps({"brief": "# Brief: Creia\n\n**Client:** Creia ...",
                               "words": ["Sachet", "gym bag", "sachet", "kettle"] + [f"thing{i}" for i in range(40)]})
        raise AssertionError(f"unexpected prompt: {prompt[:200]}")


class FakeResponse:
    def __init__(self, status: int, body: dict) -> None:
        self.status_code, self._body, self.headers = status, body, {"content-type": "application/json"}

    def json(self) -> dict:
        return self._body


@pytest.fixture
def client() -> TestClient:
    with TestClient(main.app) as c:
        yield c


@pytest.fixture
def groq(monkeypatch: pytest.MonkeyPatch) -> FakeGroq:
    fake = FakeGroq()
    monkeypatch.setenv("GROQ_API_KEY", "test")
    monkeypatch.setattr(helpers, "chat", fake)
    return fake


def wait(check, timeout: float = 60) -> Any:
    end = time.time() + timeout
    while time.time() < end:
        if result := check():
            return result
        time.sleep(0.1)
    raise AssertionError("timed out")


def new_project(client: TestClient) -> dict:
    r = client.post("/projects", json={"name": "Corner", "brief": BRIEF})
    assert r.status_code == 201, r.text
    return r.json()


# ------------------------------------------------------------------ no keys

def test_missing_keys_say_which(client: TestClient) -> None:
    project = new_project(client)   # a typed brief needs no key
    r = client.post(f"/projects/{project['id']}/generate", json={"count": 3})
    assert r.status_code == 503 and "GROQ_API_KEY" in r.json()["detail"]
    r = client.post("/projects", json={"name": "Creia", "url": "creia.com"})
    assert r.status_code == 503 and "FIRECRAWL_API_KEY" in r.json()["detail"]
    assert client.get(f"/projects/{project['id']}").json()["generating"] is False


def test_projects_crud_and_errors(client: TestClient) -> None:
    project = new_project(client)
    assert set(project) == {"id", "name", "brief", "url", "words", "generating", "testing", "error", "created_at"}
    assert project["url"] is None and project["words"] == [] and project["generating"] is False
    assert project["testing"] is False and project["error"] is None
    assert client.get("/projects").json()[0]["id"] == project["id"]   # newest first
    assert client.get("/projects/nope").json() == {"detail": "No project with id nope."}
    r = client.post("/projects", json={"name": "x", "brief": "b", "url": "u"})
    assert r.status_code == 422 and isinstance(r.json()["detail"], str)
    r = client.post("/projects", json={"brief": "b"})
    assert r.status_code == 422 and isinstance(r.json()["detail"], str)


# ------------------------------------------------------------------ the whole flow

def test_generate_audience_approve_render(client: TestClient, groq: FakeGroq,
                                          monkeypatch: pytest.MonkeyPatch) -> None:
    project = new_project(client)
    r = client.post(f"/projects/{project['id']}/generate", json={"count": 4})
    assert r.status_code == 202 and r.json()["generating"] is True
    assert client.post(f"/projects/{project['id']}/generate", json={}).status_code == 409   # one job at a time
    wait(lambda: not client.get(f"/projects/{project['id']}").json()["generating"])

    ideas = client.get(f"/projects/{project['id']}/ideas").json()
    assert len(ideas) == 4
    idea = ideas[0]
    assert set(idea) == {"id", "project_id", "hook", "concept", "caption", "word", "status", "audience", "render",
                         "created_at"}
    assert idea["status"] == "new" and idea["audience"] is None and idea["render"] is None
    assert all(i["word"] for i in ideas)
    assert ideas[0]["created_at"] >= ideas[-1]["created_at"]   # newest first
    assert set(groq.calls) == {harness.MODELS["explore"], harness.MODELS["write"], harness.MODELS["gate"]}

    # a second batch remembers the first: no repeats of earlier hooks
    client.post(f"/projects/{project['id']}/generate", json={"count": 3})
    wait(lambda: not client.get(f"/projects/{project['id']}").json()["generating"])
    hooks = [i["hook"] for i in client.get(f"/projects/{project['id']}/ideas").json()]
    assert len(hooks) == 7 and len(set(hooks)) == 7

    r = client.post(f"/projects/{project['id']}/audience")
    assert r.status_code == 202 and r.json()["testing"] is True and r.json()["id"] == project["id"]
    assert client.post(f"/projects/{project['id']}/audience").status_code == 409   # one test at a time
    finished = wait(lambda: (lambda p: p if not p["testing"] else None)(
        client.get(f"/projects/{project['id']}").json()))
    assert finished["error"] is None
    scored = client.get(f"/projects/{project['id']}/ideas").json()
    assert all(i["audience"] for i in scored)
    a = scored[0]["audience"]
    assert a["score"] == 80 and a["verdict"] == "pass" and a["source"] == "llm" and 2 <= len(a["quotes"]) <= 4
    r = client.post(f"/projects/{project['id']}/audience")   # everything already scored: nothing to start
    assert r.status_code == 202 and r.json()["testing"] is False

    # render: only approved ideas, only once at a time, FAL_KEY required
    iid = scored[0]["id"]
    assert client.post(f"/ideas/{iid}/render").status_code == 409
    assert client.patch(f"/ideas/{iid}", json={"status": "approved"}).json()["status"] == "approved"
    r = client.post(f"/ideas/{iid}/render")
    assert r.status_code == 503 and "FAL_KEY" in r.json()["detail"]

    calls: list[str] = []

    def fake_fal(prompt: str) -> dict:
        calls.append(prompt)
        time.sleep(0.3)
        return {"video": {"url": "https://fal.media/x.mp4", "content_type": "video/mp4"}}

    monkeypatch.setenv("FAL_KEY", "test")
    monkeypatch.setattr(render, "fal_run", fake_fal)
    r = client.post(f"/ideas/{iid}/render")
    assert r.status_code == 200 and r.json()["render"] == {"status": "running", "video_url": None, "error": None}
    assert client.post(f"/ideas/{iid}/render").status_code == 409   # double click doesn't pay twice
    done = wait(lambda: (lambda i: i if i["render"]["status"] != "running" else None)(main.db.get_idea(iid)))
    assert done["render"] == {"status": "done", "video_url": "https://fal.media/x.mp4", "error": None}
    assert calls == [scored[0]["concept"]]

    # a failed render is reported, not swallowed
    monkeypatch.setattr(render, "fal_run", lambda prompt: {"detail": "content policy"})
    client.post(f"/ideas/{iid}/render")
    failed = wait(lambda: (lambda i: i if i["render"]["status"] == "failed" else None)(main.db.get_idea(iid)))
    assert "no video URL" in failed["render"]["error"]

    assert client.patch(f"/ideas/{iid}", json={"status": "maybe"}).status_code == 422


# ------------------------------------------------------------------ URL projects

def test_project_from_url(client: TestClient, groq: FakeGroq, monkeypatch: pytest.MonkeyPatch) -> None:
    scraped: list[str] = []

    def fake_post(url: str, **kw: Any) -> FakeResponse:
        assert url == "https://api.firecrawl.dev/v2/scrape" and kw["headers"]["Authorization"] == "Bearer fc"
        page = kw["json"]["url"]
        scraped.append(page)
        if page.endswith("/broken"):
            return FakeResponse(500, {"success": False, "error": "timeout"})
        links = ["https://creia.com/shop", "https://www.creia.com/about#team", "https://creia.com/broken",
                 "https://creia.com/blog/post-1", "https://creia.com/account/login", "https://instagram.com/creia",
                 "https://creia.com/shop?sort=price", "https://creia.com/faq", "https://creia.com/blog/a/b"]
        return FakeResponse(200, {"success": True, "data": {"markdown": f"Page {page}", "links": links}})

    monkeypatch.setenv("FIRECRAWL_API_KEY", "fc")
    monkeypatch.setattr(website.httpx, "post", fake_post)
    r = client.post("/projects", json={"name": "Creia", "url": "creia.com"})
    assert r.status_code == 201, r.text
    p = r.json()
    assert p["url"] == "https://creia.com" and p["brief"].startswith("# Brief: Creia")
    assert p["words"][:3] == ["sachet", "gym bag", "kettle"] and len(p["words"]) == 43   # lowercased, deduped
    assert scraped[0] == "https://creia.com"
    assert sorted(scraped[1:]) == ["https://creia.com/broken", "https://creia.com/faq", "https://creia.com/shop",
                                   "https://www.creia.com/about"]

    monkeypatch.setattr(website.httpx, "post", lambda url, **kw: FakeResponse(403, {"success": False,
                                                                                   "error": "blocked"}))
    r = client.post("/projects", json={"name": "X", "url": "https://blocked.example"})
    assert r.status_code == 502 and "blocked" in r.json()["detail"]


# ------------------------------------------------------------------ harness details

def test_word_mix_is_about_70_30() -> None:
    rng = random.Random(1)
    words = ["sachet", "kettle"]
    picks = [harness.pick_word(rng, words) for _ in range(2000)]
    share = sum(w in words for w in picks) / len(picks)
    assert 0.66 < share < 0.74
    assert all(harness.pick_word(rng, []) in harness.NOUNS for _ in range(50))
    assert "suicide" not in harness.NOUNS and len(harness.NOUNS) > 1900 and all(w.islower() for w in harness.NOUNS)


def test_memory_drops_repeats(groq: FakeGroq, monkeypatch: pytest.MonkeyPatch) -> None:
    """The writer keeps returning the same idea: memory lets one through, then stops."""
    def same(model: str, messages: list[dict], temperature: float, response_format: dict | None = None) -> str:
        prompt = messages[-1]["content"]
        if "Turn each seed below" in prompt:
            return json.dumps({"posts": [{"i": 0, "hook": "Same hook", "concept": "Same concept every time.",
                                          "caption": "c"}]})
        return groq(model, messages, temperature, response_format)

    monkeypatch.setattr(helpers, "chat", same)
    ideas = list(harness.generate(BRIEF, [], [], count=3, rng=random.Random(0)))
    assert [i["hook"] for i in ideas] == ["Same hook"]


# ------------------------------------------------------------------ job state: testing, error, restart

def done(client: TestClient, pid: str) -> dict:
    return wait(lambda: (lambda p: p if not p["generating"] and not p["testing"] else None)(
        client.get(f"/projects/{pid}").json()))


def test_failed_jobs_show_an_error_and_a_new_job_clears_it(client: TestClient, groq: FakeGroq,
                                                            monkeypatch: pytest.MonkeyPatch) -> None:
    pid = new_project(client)["id"]

    class Unauthorized(Exception):
        status_code = 401

    def broken_writer(model: str, messages: list[dict], temperature: float, response_format: dict | None = None) -> str:
        if "Turn each seed below" in messages[-1]["content"]:
            raise Unauthorized("Error code: 401 - {'error': {'message': 'User not found.'}}")
        return groq(model, messages, temperature, response_format)

    monkeypatch.setattr(helpers, "chat", broken_writer)
    client.post(f"/projects/{pid}/generate", json={"count": 2})
    p = done(client, pid)
    assert p["error"] == "Generating ideas failed: Groq rejected GROQ_API_KEY. Check the key in api/.env."

    monkeypatch.setattr(helpers, "chat", groq)
    r = client.post(f"/projects/{pid}/generate", json={"count": 2})
    assert r.json()["error"] is None and r.json()["generating"] is True   # a new job clears the old error
    assert done(client, pid)["error"] is None

    # the audience test: the panel can't be built -> the whole job fails
    def no_panel(model: str, messages: list[dict], temperature: float, response_format: dict | None = None) -> str:
        if "Build a panel" in messages[-1]["content"]:
            return json.dumps({"personas": []})
        return groq(model, messages, temperature, response_format)

    monkeypatch.setattr(helpers, "chat", no_panel)
    assert client.post(f"/projects/{pid}/audience").json()["testing"] is True
    p = done(client, pid)
    assert p["error"] == "The audience test failed: The persona model returned 0 people, not 5."

    # one idea failing: the others are still scored, and the error says how many and how to retry
    first = client.get(f"/projects/{pid}/ideas").json()[0]

    def one_bad(model: str, messages: list[dict], temperature: float, response_format: dict | None = None) -> str:
        if first["hook"] in messages[-1]["content"]:
            raise RuntimeError("timeout")
        return groq(model, messages, temperature, response_format)

    monkeypatch.setattr(helpers, "chat", one_bad)
    client.post(f"/projects/{pid}/audience")
    p = done(client, pid)
    assert p["error"] == "Couldn't score 1 of 2 ideas (timeout). Run the audience test again to retry them."
    ideas = client.get(f"/projects/{pid}/ideas").json()
    assert [i["audience"] is None for i in ideas] == [i["id"] == first["id"] for i in ideas]


def test_too_few_ideas_is_reported(client: TestClient, groq: FakeGroq,
                                   monkeypatch: pytest.MonkeyPatch) -> None:
    pid = new_project(client)["id"]
    monkeypatch.setattr(harness, "generate", lambda *a: iter([{"hook": "h", "concept": "c", "caption": "x"}]))
    client.post(f"/projects/{pid}/generate", json={"count": 3})
    assert done(client, pid)["error"].startswith("Made 1 of 3 ideas")


def test_restart_resets_running_flags(client: TestClient) -> None:
    pid = new_project(client)["id"]
    assert main.db.start_job(pid, "generating") and main.db.start_job(pid, "testing")
    assert not main.db.start_job(pid, "testing")   # already running
    main.db.init()
    p = client.get(f"/projects/{pid}").json()
    assert p["generating"] is False and p["testing"] is False


def test_old_database_gets_new_columns(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import sqlite3
    path = tmp_path / "old.db"
    with sqlite3.connect(path) as conn:
        conn.execute("""CREATE TABLE projects (id TEXT PRIMARY KEY, name TEXT NOT NULL, brief TEXT NOT NULL, url TEXT,
                        words TEXT NOT NULL, generating INTEGER NOT NULL DEFAULT 0, created_at TEXT NOT NULL)""")
        conn.execute("INSERT INTO projects VALUES ('p1', 'Old', 'b', NULL, '[]', 1, '2026-01-01')")
    monkeypatch.setattr(main.db, "PATH", path)
    main.db.init()
    assert main.db.get_project("p1") == {"id": "p1", "name": "Old", "brief": "b", "url": None, "words": [],
                                         "generating": False, "testing": False, "error": None,
                                         "created_at": "2026-01-01"}
