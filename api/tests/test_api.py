"""End-to-end through the HTTP API (CONTRACT.md v2), with the network faked at its boundaries only:
helpers.chat (OpenAI), agent.complete (OpenAI tool calling), httpx.post in website (Firecrawl), fal_client (fal)."""

from __future__ import annotations

import itertools
import json
import random
import re
import threading
import time
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import fal_client
import httpx
import openai
import pytest
from fastapi.testclient import TestClient

import agent
import db
import drafts
import harness
import helpers
import main
import pipeline
import render
import website

BRIEF = (Path(harness.__file__).parent / "briefs" / "creia.md").read_text()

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


class FakeLLM:
    """Answers each prompt the way the real models would, in shape."""

    def __init__(self) -> None:
        self.topics = itertools.cycle(TOPICS)
        self.calls: list[str] = []
        self.prompts: list[str] = []
        self.stops = itertools.cycle([4, 5, 2, 3])   # people of 5 who stop, per idea: scores 80, 100, 40, 60

    def __call__(self, model: str, messages: list[dict], temperature: float, response_format: dict | None = None) -> str:
        prompt, system = messages[-1]["content"], messages[0]["content"] if len(messages) > 1 else ""
        self.calls.append(model)
        self.prompts.append(prompt)
        if "Simulate a completion API" in system:
            return f"ple story about {next(self.topics)} told in one shot."
        if "Turn each seed below" in prompt:
            n = len(re.findall(r"^\[\d+\] seed:", prompt, re.M))
            posts = []
            for i in range(n):
                topic = next(self.topics)
                posts.append({"i": i, "hook": f"Nobody expected {topic}",
                              "concept": f"One continuous shot following {topic}, ending with a glass of lime.",
                              "caption": f"{topic} #creia"})
            return json.dumps({"posts": posts})
        if "demanding creative director" in prompt:
            n = len(re.findall(r"^\[\d+\] Hook:", prompt, re.M))
            return json.dumps({"checks": [{"i": i, "on_brief": True, "violates": False, "invents": False,
                                           "garbled": False, "weird": False, "why": "fine"} for i in range(n)]})
        if "Build a panel" in prompt:
            return json.dumps({"personas": [{"name": f"P{i}, 2{i}", "about": "Scrolls on the bus."} for i in range(5)]})
        if re.search(r"This finished \d+-second reel plays", prompt):
            verdicts = ["stops", "stops", "stops", "maybe", "scrolls"]   # (3 + 0.5) / 5 = 70
            return json.dumps({"reactions": [{"persona": f"P{i}, 2{i}", "verdict": v, "at": f"0:0{i + 1}",
                                              "reaction": f"Video reaction {i}."} for i, v in enumerate(verdicts)]})
        if "This reel comes up" in prompt:
            stops = next(self.stops)   # both audience.py shapes: v1 (watches_to_end) and the quality fix (verdict)
            return json.dumps({"reactions": [{"persona": f"P{i}, 2{i}", "watches_to_end": i < stops,
                                              "would_share": False, "verdict": "stops" if i < stops else "scrolls",
                                              "reaction": f"Reaction {i}."} for i in range(5)]})
        if "The owner of a small brand describes it" in prompt:
            return json.dumps({"name": "Ramen Club", "brief": "# Brief: Ramen Club\n\n**Client:** A ramen bar in Soho.",
                               "summary": "Ramen Club is **a late-night ramen bar in Soho**."})
        if "Write a short creative brief" in prompt:
            return json.dumps({"brief": "**Direction** Student life and product moments.", "count": 2})
        if "Write a creative brief" in prompt:
            return json.dumps({"brief": "# Brief: Creia\n\n**Client:** Creia ...",
                               "words": ["Sachet", "gym bag", "sachet", "kettle"] + [f"thing {chr(97+i//10)}{chr(97+i%10)}" for i in range(40)] + ["£2 a day"]})
        if "The owner adds" in prompt:
            return json.dumps({"name": "Creia", "brief": "# Brief: Creia\n\n**Audience:** night-shift workers.",
                               "summary": "Creia makes **creatine for the night shift**."})
        if "Give the brand's name" in prompt:
            return json.dumps({"name": "Creia", "summary": "Creia makes **single-serve creatine for life beyond the gym**."})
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
def fake_llm(monkeypatch: pytest.MonkeyPatch) -> FakeLLM:
    fake = FakeLLM()
    monkeypatch.setenv("OPENAI_API_KEY", "test")
    monkeypatch.setattr(helpers, "chat", fake)
    return fake


@pytest.fixture
def fal(monkeypatch: pytest.MonkeyPatch) -> list[tuple[str, int]]:
    calls: list[tuple[str, int]] = []

    def fake_subscribe(self, model: str, *, arguments: dict, client_timeout: int, on_queue_update=None) -> dict:
        assert arguments["aspect_ratio"] == "9:16"
        if arguments["duration"] == 1:
            assert model == "fal-ai/pixverse/v6/text-to-video"
            assert arguments["resolution"] == "720p" and arguments["generate_audio_switch"] is True
        else:
            assert model == "alibaba/wan-3.0/text-to-video"
            assert arguments["resolution"] == "1080p" and arguments["audio"] is True
            assert arguments["enable_thinking"] == (arguments["duration"] >= 10)
        calls.append((arguments["prompt"], arguments["duration"]))
        time.sleep(0.2)
        return {"video": {"url": f"https://fal.media/{len(calls)}.mp4", "content_type": "video/mp4"}}

    monkeypatch.setenv("FAL_KEY", "test")
    monkeypatch.setattr(fal_client.SyncClient, "subscribe", fake_subscribe)
    return calls


def wait(check, timeout: float = 60) -> Any:
    end = time.time() + timeout
    while time.time() < end:
        if result := check():
            return result
        time.sleep(0.05)
    raise AssertionError("timed out")


def new_brand(client: TestClient, **rules: Any) -> tuple[dict, dict]:
    draft = {"name": "Creia", "url": None, "brief": BRIEF, "words": ["sachet", "kettle", "lime"], "summary": "s"}
    r = client.post("/brands", json={"draft": draft, "project_name": "Exam season reels"})
    assert r.status_code == 201, r.text
    brand = r.json()
    project = brand["projects"][0]
    if rules:
        project = client.patch(f"/projects/{project['id']}", json={"rules": rules}).json()
    return brand, project


def idle(client: TestClient, pid: str) -> dict:
    return wait(lambda: (lambda p: p if p["stage"] is None else None)(client.get(f"/projects/{pid}").json()))


IDEA_KEYS = {"id", "project_id", "hook", "concept", "caption", "word", "script_test", "render", "video_test", "decision",
             "created_at", "batch_id"}


# ------------------------------------------------------------------ new project chat

def firecrawl(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    scraped: list[str] = []

    def fake_post(url: str, **kw: Any) -> FakeResponse:
        assert url == "https://api.firecrawl.dev/v2/scrape" and kw["headers"]["Authorization"] == "Bearer fc"
        page = kw["json"]["url"]
        scraped.append(page)
        if page.endswith("/broken"):
            return FakeResponse(500, {"success": False, "error": "timeout"})
        links = ["https://creia.com/shop", "https://www.creia.com/about#team", "https://creia.com/broken",
                 "https://creia.com/account/login", "https://instagram.com/creia", "https://creia.com/faq"]
        return FakeResponse(200, {"success": True, "data": {"markdown": f"Page {page}", "links": links}})

    monkeypatch.setenv("FIRECRAWL_API_KEY", "fc")
    monkeypatch.setattr(website.httpx, "post", fake_post)
    return scraped


def test_new_project_from_a_url_then_change_something(client: TestClient, fake_llm: FakeLLM,
                                                      monkeypatch: pytest.MonkeyPatch) -> None:
    scraped = firecrawl(monkeypatch)
    r = client.post("/drafts", json={"text": "creia.com"})
    assert r.status_code == 200, r.text
    reply, draft = r.json()["reply"], r.json()["draft"]
    assert scraped[0] == "https://creia.com" and len(scraped) == 5   # home + 4 links, one of them broken
    assert [s["label"] for s in reply["steps"]] == ["Read 4 pages of their site", "Pulled 43 seed words",
                                                    "Wrote a first brief"]
    assert all(s["done"] for s in reply["steps"]) and reply["role"] == "assistant"
    assert set(reply) == {"id", "role", "text", "steps", "created_at"}
    assert reply["text"] == ("Here's what I got. Creia makes **single-serve creatine for life beyond the gym**.\n\n"
                             "Shall I create the project?")
    assert set(draft) == {"name", "url", "brief", "words", "summary"}
    assert draft["name"] == "Creia" and draft["url"] == "https://creia.com" and draft["brief"].startswith("# Brief: Creia")
    assert draft["words"][:3] == ["sachet", "gym bag", "kettle"]

    # "Change something": the chat sends everything said so far
    r = client.post("/drafts", json={"text": "creia.com\n\nAim it at night-shift workers."})
    reply, changed = r.json()["reply"], r.json()["draft"]
    assert [s["label"] for s in reply["steps"]][2:] == ["Added your notes", "Wrote a first brief"]
    assert "night-shift" in changed["brief"] and "night-shift workers" in fake_llm.prompts[-1]

    r = client.post("/brands", json={"draft": changed, "project_name": "First reels"})
    assert r.status_code == 201
    brand = r.json()
    assert set(brand) == {"id", "name", "url", "brief", "words", "projects", "created_at"}
    project = brand["projects"][0]
    assert set(project) == {"id", "brand_id", "name", "angle", "rules", "stage", "next_batch_at", "error", "created_at"}
    assert project["rules"] == db.DEFAULT_RULES and project["stage"] is None and project["angle"] == ""
    assert client.get("/brands").json()[0]["id"] == brand["id"]

    r = client.post(f"/brands/{brand['id']}/projects", json={"name": "Commuter angle", "angle": "the commute"})
    assert r.status_code == 201 and r.json()["angle"] == "the commute"
    assert [p["name"] for p in client.get("/brands").json()[0]["projects"]] == ["Commuter angle", "First reels"]

    monkeypatch.setattr(website.httpx, "post", lambda url, **kw: FakeResponse(403, {"success": False, "error": "blocked"}))
    r = client.post("/drafts", json={"text": "https://blocked.example"})
    assert r.status_code == 502 and "blocked" in r.json()["detail"]


def test_new_project_from_a_description(client: TestClient, fake_llm: FakeLLM) -> None:
    r = client.post("/drafts", json={"text": "It's for Ramen Club, a ramen bar in Soho open till 2am."})
    reply, draft = r.json()["reply"], r.json()["draft"]
    assert draft == {"name": "Ramen Club", "url": None, "brief": "# Brief: Ramen Club\n\n**Client:** A ramen bar in Soho.",
                     "words": [], "summary": "Ramen Club is **a late-night ramen bar in Soho**."}
    assert [s["label"] for s in reply["steps"]] == ["Read what you told me", "Wrote a first brief"]
    assert "no health or medical claims, no before/after" in fake_llm.prompts[-1]
    assert client.post("/drafts", json={"text": "  "}).status_code == 422


def test_missing_keys_say_which(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    r = client.post("/drafts", json={"text": "a ramen bar"})
    assert r.status_code == 503 and "OPENAI_API_KEY" in r.json()["detail"]
    monkeypatch.setenv("OPENAI_API_KEY", "test")
    r = client.post("/drafts", json={"text": "creia.com"})
    assert r.status_code == 503 and "FIRECRAWL_API_KEY" in r.json()["detail"]
    monkeypatch.setenv("OPENAI_API_KEY", "")
    _, project = new_brand(client)
    r = client.post(f"/projects/{project['id']}/batch")
    assert r.status_code == 503 and "OPENAI_API_KEY" in r.json()["detail"]
    assert client.get(f"/projects/{project['id']}").json()["stage"] is None
    assert client.get(f"/projects/{project['id']}/messages").json() == []
    idea = db.add_idea(project["id"], {"hook": "h", "concept": "c", "caption": "x"})
    r = client.post(f"/ideas/{idea['id']}/render")
    assert r.status_code == 503 and "FAL_KEY" in r.json()["detail"]


def test_not_found_and_bad_requests(client: TestClient) -> None:
    assert client.get("/projects/nope").json() == {"detail": "No project with id nope."}
    assert client.post("/brands/nope/projects", json={"name": "x"}).status_code == 404
    _, project = new_brand(client)
    r = client.patch(f"/projects/{project['id']}", json={"rules": {"render_above": 120}})
    assert r.status_code == 422 and isinstance(r.json()["detail"], str)
    r = client.patch(f"/projects/{project['id']}", json={"rules": {"colour": "red"}})
    assert r.status_code == 422
    r = client.patch(f"/projects/{project['id']}", json={"name": "Summer", "rules": {"max_renders": 2}})
    assert r.json()["name"] == "Summer" and r.json()["rules"]["max_renders"] == 2
    assert r.json()["rules"]["render_above"] == 70   # untouched rules keep their values
    assert r.json()["rules"]["video_duration"] == 15
    for invalid in (0, 16, 4.5):
        assert client.patch(f"/projects/{project['id']}", json={"rules": {"video_duration": invalid}}).status_code == 422


# ------------------------------------------------------------------ the batch

def test_a_batch_runs_the_whole_loop(client: TestClient, fake_llm: FakeLLM, fal: list[tuple[str, int]]) -> None:
    _, project = new_brand(client, ideas_per_batch=4, max_renders=1, video_duration=12)
    pid = project["id"]
    r = client.post(f"/projects/{pid}/batch")
    assert r.status_code == 202 and r.json()["stage"] == "ideas" and r.json()["error"] is None
    assert client.post(f"/projects/{pid}/batch").status_code == 409   # one batch at a time
    stages = set()
    end = time.time() + 60
    while (p := client.get(f"/projects/{pid}").json())["stage"] and time.time() < end:
        stages.add(p["stage"])
        time.sleep(0.02)
    assert p["stage"] is None and p["error"] is None
    assert stages <= {"ideas", "script_test", "rendering", "video_test"} and "rendering" in stages

    ideas = client.get(f"/projects/{pid}/ideas").json()
    assert len(ideas) == 4 and set(ideas[0]) == IDEA_KEYS and all(i["word"] for i in ideas)
    assert len({i["batch_id"] for i in ideas}) == 1
    assert ideas[0]["created_at"] >= ideas[-1]["created_at"]   # newest first
    tests = [i["script_test"] for i in ideas]
    assert all(t["source"] == "simulated" and t["reactions"] for t in tests)
    assert all(r["verdict"] in ("stops", "maybe", "scrolls") and r["at"] is None for t in tests for r in t["reactions"])

    rendered = [i for i in ideas if i["render"]]
    assert len(rendered) == 1 and len(fal) == 1   # max_renders 1: only the strongest
    best = max(ideas, key=lambda i: i["script_test"]["score"])
    assert rendered[0]["id"] == best["id"] and best["script_test"]["score"] >= 70
    assert rendered[0]["render"] == {"status": "done", "video_url": "https://fal.media/1.mp4", "error": None, "duration": 12}
    video = rendered[0]["video_test"]
    assert video["score"] == 70 and video["source"] == "simulated" and video["reactions"][0]["at"] == "0:01"
    assert fal == [(render.prompt_for(best, 12), 12)]
    assert "12-second vertical social reel" in fal[0][0]
    assert any("**Video length:** 12 seconds" in prompt for prompt in fake_llm.prompts)

    messages = client.get(f"/projects/{pid}/messages").json()
    assert len(messages) == 1 and messages[0]["role"] == "assistant"
    passed = sum(1 for t in tests if t["score"] >= 70)
    first, *remaining = messages[0]["steps"]
    points = first.pop("draft_map")
    assert {point["hook"] for point in points} == {idea["hook"] for idea in ideas}
    assert len({(point["x"], point["y"]) for point in points}) == 4
    assert [first, *remaining] == [
        {"label": "Wrote 4 ideas from Creia's site and random words", "done": True},
        {"label": f"{passed} of 4 passed the audience test", "done": True},
        {"label": "Rendered 1 with fal", "done": True},
        {"label": "Tested 1 video: 0 ready to post", "done": True}]

    # the feed: decide on it
    r = client.patch(f"/ideas/{best['id']}", json={"decision": "post_ready"})
    assert r.json()["decision"] == "post_ready"
    assert client.patch(f"/ideas/{best['id']}", json={"decision": None}).json()["decision"] is None
    assert client.patch(f"/ideas/{best['id']}", json={"decision": "maybe"}).status_code == 422

    # a second batch remembers the first: no repeated hooks
    client.post(f"/projects/{pid}/batch")
    idle(client, pid)
    hooks = [i["hook"] for i in client.get(f"/projects/{pid}/ideas").json()]
    assert len(hooks) == 8 and len(set(hooks)) == 8


def test_rendering_off_or_nothing_strong_enough(client: TestClient, fake_llm: FakeLLM, fal: list[tuple[str, int]]) -> None:
    _, project = new_brand(client, ideas_per_batch=2, max_renders=0)
    client.post(f"/projects/{project['id']}/batch")
    assert idle(client, project["id"])["error"] is None
    assert client.get(f"/projects/{project['id']}/messages").json()[-1]["steps"][-1] == {
        "label": "Rendering is off (max 0 renders per batch)", "done": True}

    client.patch(f"/projects/{project['id']}", json={"rules": {"render_above": 100, "max_renders": 3}})
    fake_llm.stops = itertools.cycle([1])   # everything scores 20
    client.post(f"/projects/{project['id']}/batch")
    idle(client, project["id"])
    assert client.get(f"/projects/{project['id']}/messages").json()[-1]["steps"][-1] == {
        "label": "No drafts were selected for rendering", "done": True}
    assert fal == []


def test_failures_end_the_batch_with_a_plain_error(client: TestClient, fake_llm: FakeLLM,
                                                   monkeypatch: pytest.MonkeyPatch, fal: list[tuple[str, int]]) -> None:
    _, project = new_brand(client, ideas_per_batch=2, max_renders=1)
    pid = project["id"]

    class Unauthorized(Exception):
        status_code = 401

    def broken_writer(model: str, messages: list[dict], temperature: float, response_format: dict | None = None) -> str:
        if "Turn each seed below" in messages[-1]["content"]:
            raise Unauthorized("Error code: 401")
        return fake_llm(model, messages, temperature, response_format)

    monkeypatch.setattr(helpers, "chat", broken_writer)
    client.post(f"/projects/{pid}/batch")
    p = idle(client, pid)
    assert p["error"] == "OpenAI rejected OPENAI_API_KEY. Check the key in api/.env."
    message = client.get(f"/projects/{pid}/messages").json()[-1]
    assert message["steps"] == [] and message["text"].endswith("That stopped: OpenAI rejected OPENAI_API_KEY. Check the key in api/.env.")

    # a render fails: reported on the idea and the project, the batch still ends
    monkeypatch.setattr(helpers, "chat", fake_llm)
    monkeypatch.setattr(render, "fal_run", lambda prompt, duration, on_phase: {"detail": "content policy"})
    r = client.post(f"/projects/{pid}/batch")
    assert r.json()["error"] is None   # a new batch clears the old error
    p = idle(client, pid)
    assert p["error"].startswith("Every render failed: fal returned no video URL")
    failed = [i for i in client.get(f"/projects/{pid}/ideas").json() if i["render"]]
    assert failed[0]["render"]["status"] == "failed" and "no video URL" in failed[0]["render"]["error"]


def test_manual_render_then_video_test(client: TestClient, fake_llm: FakeLLM, fal: list[tuple[str, int]]) -> None:
    _, project = new_brand(client)
    idea = db.add_idea(project["id"], {"hook": "Last bus home", "concept": "A night bus.", "caption": "c"})
    r = client.post(f"/ideas/{idea['id']}/render")
    assert r.status_code == 200 and r.json()["render"] == {
        "status": "running", "video_url": None, "error": None, "duration": 15, "phase": "queued",
    }
    assert client.post(f"/ideas/{idea['id']}/render").status_code == 409   # a double click doesn't pay twice
    assert client.patch(f"/projects/{project['id']}", json={"rules": {"video_duration": 1}}).status_code == 200
    done = wait(lambda: (lambda i: i if i["video_test"] else None)(db.get_idea(idea["id"])))
    assert done["render"]["status"] == "done" and done["render"]["duration"] == 15 and done["video_test"]["score"] == 70
    assert fal == [(render.prompt_for(idea, 15), 15)]
    assert "12–15s" in fal[0][0]
    assert any("This finished 15-second reel plays" in prompt for prompt in fake_llm.prompts)
    assert client.post(f"/ideas/{idea['id']}/render?rerender=true").status_code == 200
    rerendered = wait(lambda: (lambda i: i if i["video_test"] else None)(db.get_idea(idea["id"])))
    assert rerendered["render"]["duration"] == 1 and rerendered["revisions"][0]["duration"] == 15
    assert fal[-1] == (render.prompt_for(idea, 1), 1)
    assert all(r["at"] is None or int(r["at"][2:]) <= 1 for r in rerendered["video_test"]["reactions"])


def test_render_status_tracks_fal_queue(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    advance = threading.Event()
    finish = threading.Event()

    def fake_subscribe(self, model, *, arguments, client_timeout, on_queue_update):
        on_queue_update(fal_client.Queued(position=1))
        assert advance.wait(10)
        on_queue_update(fal_client.InProgress(logs=None))
        assert finish.wait(10)
        on_queue_update(fal_client.Completed(logs=None, metrics={}))
        assert db.get_idea(iid)["render"]["phase"] == "finalizing"
        return {"video": {"url": "https://fal.media/status-check.mp4"}}

    monkeypatch.setenv("FAL_KEY", "test")
    monkeypatch.setattr(fal_client.SyncClient, "subscribe", fake_subscribe)
    _, project = new_brand(client, test_videos=False)
    pid = project["id"]
    iid = db.add_idea(pid, {"hook": "Last bus home", "concept": "A night bus.", "caption": "c"})["id"]

    def status():
        return client.get(f"/projects/{pid}/ideas").json()[0]["render"]

    try:
        assert client.post(f"/ideas/{iid}/render").json()["render"]["phase"] == "queued"
        advance.set()
        wait(lambda: status().get("phase") == "generating")
        finish.set()
        wait(lambda: status()["status"] == "done")
        assert "phase" not in status()
    finally:
        advance.set()
        finish.set()


# ------------------------------------------------------------------ chat agent

def test_openai_handles_briefs_and_chat(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    calls = []

    def sdk(*, base_url, api_key, **options):
        assert base_url == helpers.OPENAI_URL and api_key == "openai-test"

        def create(**request):
            calls.append(request)
            assert request["reasoning_effort"] == "none"
            if request.get("tools"):
                function = SimpleNamespace(name="set_rules", arguments='{"video_duration":8}')
                message = SimpleNamespace(content="Updated.", tool_calls=[SimpleNamespace(function=function)])
            else:
                assert request["response_format"]["json_schema"]["strict"]
                message = SimpleNamespace(content='{"name":"Ramen Club","brief":"A ramen bar.","summary":"Ramen Club."}')
            return SimpleNamespace(choices=[SimpleNamespace(message=message)], usage=None)

        return SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))

    monkeypatch.setenv("OPENAI_API_KEY", "openai-test")
    monkeypatch.setenv("GROQ_API_KEY", "unused-test-key")
    monkeypatch.setattr(openai, "OpenAI", sdk)
    response = client.post("/drafts", json={"text": "A ramen bar"})
    assert response.status_code == 200 and response.json()["draft"]["name"] == "Ramen Club"
    messages = [{"role": "user", "content": "Make videos eight seconds long"}]
    assert agent.complete(messages, agent.TOOLS) == ("Updated.", [("set_rules", {"video_duration": 8})])
    assert [request["model"] for request in calls] == [helpers.LLM_MODEL] * 2
    assert calls[-1]["messages"] == messages and calls[-1]["tools"] == agent.TOOLS


class FakeAgent:
    def __init__(self, *answers: tuple[str, list]) -> None:
        self.answers = list(answers)
        self.seen: list[list[dict]] = []

    def __call__(self, messages: list[dict], tools: list[dict]) -> tuple[str, list]:
        assert {t["function"]["name"] for t in tools} == {"start_batch", "set_rules", "find_images"}
        self.seen.append(messages)
        return self.answers.pop(0)


def test_chat_changes_rules_starts_a_batch_and_explains(client: TestClient, fake_llm: FakeLLM,
                                                        monkeypatch: pytest.MonkeyPatch) -> None:
    _, project = new_brand(client, ideas_per_batch=2, max_renders=0)
    pid = project["id"]
    fake = FakeAgent(
        ("Done. Only the really strong ones from now on, max 3 a batch.", [("set_rules", {"render_above": 80, "max_renders": 3})]),
        ("", [("start_batch", {})]),
        ("It scored highest: P0 said it felt real.", []),
        ("", [("set_rules", {"render_above": 300})]),
    )
    monkeypatch.setattr(agent, "complete", fake)

    r = client.post(f"/projects/{pid}/messages", json={"text": "Only render the really strong ones, max 3."})
    assert r.status_code == 200
    user, reply = r.json()
    assert user["role"] == "user" and user["text"] == "Only render the really strong ones, max 3."
    assert reply["text"] == "Done. Only the really strong ones from now on, max 3 a batch."
    assert reply["steps"] == [{"label": "Render threshold set to 80%", "done": True},
                              {"label": "Max 3 renders per batch", "done": True}]
    rules = client.get(f"/projects/{pid}").json()["rules"]
    assert rules["render_above"] == 80 and rules["max_renders"] == 3
    assert fake.seen[0][0]["role"] == "system" and '"render_above": 70' in fake.seen[0][0]["content"]
    assert fake.seen[0][-1] == {"role": "user", "content": "Only render the really strong ones, max 3."}

    client.patch(f"/projects/{pid}", json={"rules": {"max_renders": 0}})
    _, reply = client.post(f"/projects/{pid}/messages", json={"text": "Run this week's batch"}).json()
    assert reply["draft_brief"] == {"count": 2}
    assert client.get(f"/projects/{pid}/ideas").json() == []
    assert client.post(f"/projects/{pid}/brief/approve", json={"message_id": reply["id"]}).status_code == 202
    idle(client, pid)
    steps = client.get(f"/projects/{pid}/messages").json()[-1]["steps"]
    assert steps[0]["label"] == "Wrote 2 ideas from Creia's site and random words" and all(s["done"] for s in steps)

    _, reply = client.post(f"/projects/{pid}/messages", json={"text": "Why did the best one win?"}).json()
    system = fake.seen[2][0]["content"]
    best = max(client.get(f"/projects/{pid}/ideas").json(), key=lambda i: i["script_test"]["score"])
    assert best["hook"] in system and "P0, 20 (stops): Reaction 0." in system
    assert len(fake.seen[2]) == 1 + 5 + 1   # system, the 4 earlier messages, the new one

    _, reply = client.post(f"/projects/{pid}/messages", json={"text": "Render everything above 300"}).json()
    assert "out of range" in reply["text"] and client.get(f"/projects/{pid}").json()["rules"]["render_above"] == 80

    def down(messages: list[dict], tools: list[dict]) -> tuple[str, list]:
        raise RuntimeError("OpenAI is down")

    monkeypatch.setattr(agent, "complete", down)
    before = len(client.get(f"/projects/{pid}/messages").json())
    r = client.post(f"/projects/{pid}/messages", json={"text": "hello"})
    assert r.status_code == 502 and "OpenAI is down" in r.json()["detail"]
    assert len(client.get(f"/projects/{pid}/messages").json()) == before   # nothing half-saved


# ------------------------------------------------------------------ rules, weekly, restart

def test_weekly_batches(client: TestClient, fake_llm: FakeLLM) -> None:
    _, project = new_brand(client, ideas_per_batch=1, max_renders=0)
    pid = project["id"]
    p = client.patch(f"/projects/{pid}", json={"rules": {"weekly": True}}).json()
    due = datetime.fromisoformat(p["next_batch_at"])
    assert due.weekday() == 0 and (due.hour, due.minute) == (9, 0) and due > datetime.now().astimezone()

    assert pipeline.weekly_tick() == []   # not due yet
    started = pipeline.weekly_tick(due)
    assert started == [pid]
    p = client.get(f"/projects/{pid}").json()
    assert datetime.fromisoformat(p["next_batch_at"]) == pipeline.next_monday_9(due)
    assert client.get(f"/projects/{pid}/messages").json()[-1]["text"] == "It’s Monday at 9:00. I’m generating and testing this week’s drafts."
    idle(client, pid)
    assert client.patch(f"/projects/{pid}", json={"rules": {"weekly": False}}).json()["next_batch_at"] is None


def test_next_monday_9() -> None:
    tz = datetime.now().astimezone().tzinfo
    monday_8 = datetime(2026, 12, 14, 8, 0, tzinfo=tz)
    assert pipeline.next_monday_9(monday_8) == monday_8.replace(hour=9)
    assert pipeline.next_monday_9(monday_8.replace(hour=10)) == datetime(2026, 12, 21, 9, 0, tzinfo=tz)
    assert pipeline.next_monday_9(datetime(2026, 12, 12, 13, 0, tzinfo=tz)) == datetime(2026, 12, 14, 9, 0, tzinfo=tz)


def test_restart_ends_running_batches_and_renders(client: TestClient) -> None:
    _, project = new_brand(client)
    idea = db.add_idea(project["id"], {"hook": "h", "concept": "c", "caption": "x"})
    assert db.start_batch(project["id"]) and not db.start_batch(project["id"])
    assert db.start_render(idea["id"]) and not db.start_render(idea["id"])
    db.init()
    p = db.get_project(project["id"])
    assert p["stage"] is None and "interrupted" in p["error"]   # type: ignore[index]
    assert db.get_idea(idea["id"])["render"]["status"] == "failed"   # type: ignore[index]


def test_seed_words_follow_the_rule(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[tuple[list[str], float]] = []

    def fake_generate(brief: str, words: list[str], existing: list[dict], count: int) -> Any:
        seen.append((words, harness.PROJECT_WORD_SHARE))
        yield {"hook": "h", "concept": "c", "caption": "x"}

    monkeypatch.setattr(harness, "generate", fake_generate)
    share = harness.PROJECT_WORD_SHARE
    for seeds in ("brand+wild", "brand", "wild"):
        list(pipeline.write_ideas("b", ["sachet"], [], 1, seeds))
    assert seen == [(["sachet"], share), (["sachet"], 1.0), ([], share)]
    assert harness.PROJECT_WORD_SHARE == share


def test_audience_results_become_tests() -> None:
    v1 = {"score": 80, "verdict": "pass", "source": "llm", "quotes": [{"persona": "Maya, 22", "text": "Fun."}]}
    v2 = {**v1, "quotes": [{"persona": "Maya, 22", "text": "Fun.", "verdict": "maybe"}]}
    assert pipeline.as_test(v1) == {"score": 80, "source": "simulated",
                                    "reactions": [{"persona": "Maya, 22", "text": "Fun.", "verdict": "stops", "at": None}]}
    assert pipeline.as_test(v2)["reactions"][0]["verdict"] == "maybe"


# ------------------------------------------------------------------ harness details

def test_word_mix_is_about_70_30() -> None:
    rng = random.Random(1)
    words = ["sachet", "kettle"]
    picks = [harness.pick_word(rng, words) for _ in range(2000)]
    share = sum(w in words for w in picks) / len(picks)
    assert 0.66 < share < 0.74
    assert all(harness.pick_word(rng, []) in harness.NOUNS for _ in range(50))
    assert "suicide" not in harness.NOUNS and len(harness.NOUNS) > 1900 and all(w.islower() for w in harness.NOUNS)


def test_memory_drops_repeats(fake_llm: FakeLLM, monkeypatch: pytest.MonkeyPatch) -> None:
    """The writer keeps returning the same idea: memory lets one through, then stops."""
    def same(model: str, messages: list[dict], temperature: float, response_format: dict | None = None) -> str:
        if "Turn each seed below" in messages[-1]["content"]:
            return json.dumps({"posts": [{"i": 0, "hook": "Same hook", "concept": "Same concept every time.",
                                          "caption": "c"}]})
        return fake_llm(model, messages, temperature, response_format)

    monkeypatch.setattr(helpers, "chat", same)
    ideas = list(harness.generate(BRIEF, [], [], count=3, rng=random.Random(0)))
    assert [i["hook"] for i in ideas] == ["Same hook"]


def test_url_briefs_always_forbid_health_claims() -> None:
    with_line = website.with_must_not("# Brief\n**Must not:** be rude.\n\n---\n**Seed words:**\n- lime")
    assert with_line == "# Brief\n**Must not:** be rude; never " + website.ALWAYS_MUST_NOT
    without = website.with_must_not("# Brief\n**Client:** x")
    assert without.endswith("**Must not:** Make health or medical claims of any kind (body, sleep, focus, skin, mood, "
                            "hormones, weight), or show before/after.")


def test_url_brief_drops_facts_the_site_does_not_have() -> None:
    site = "Creia. Follow @drinkcreia. 30 sachets for £24. 77% better absorption."
    brief = ("**The account:** @creia (assumed) posts daily; real handle @drinkcreia. Costs £24, or £9.99 on sale, "
             "77% better, 50% off.")
    assert website.drop_unsupported(brief, site) == ("**The account:** the brand's account posts daily; real handle "
                                                     "@drinkcreia. Costs £24, or on sale, 77% better, off.")


def test_improve_keeps_render_and_rescores_without_fal(client: TestClient, fake_llm: FakeLLM,
                                                       monkeypatch: pytest.MonkeyPatch) -> None:
    _, p = new_brand(client)
    idea = db.add_idea(p["id"], {"hook": "Bus", "concept": "Night bus.", "caption": "c"})
    iid = idea["id"]
    db.update_idea(iid, render={"status": "done", "video_url": "https://fal.media/v1.mp4", "error": None})
    db.save_estimate(iid, {"score": 80, "reactions": [], "source": "simulated"}, 75)
    assert db.get_idea(iid)["autoReady"]
    assert client.post(f"/ideas/{iid}/render").status_code == 409
    monkeypatch.setattr(pipeline, "llm", lambda *a, **kw: dict(hook="Last bus", concept="At dawn.",
                                                               caption="Early.", change="Earlier light"))
    r = client.post(f"/ideas/{iid}/improve")
    assert r.status_code == 200, r.text
    saved = client.get(f"/projects/{p['id']}/ideas").json()[0]
    assert saved["decision"] == "sent_back" and saved["render"] is None
    first, latest = saved["revisions"]
    assert first["url"].endswith("v1.mp4") and first["score"] == 80
    assert latest["script"] == 80 and latest["change"] == "Earlier light"
    assert not db.save_revision(idea, dict(hook="bad", concept="c", change="x", caption="c"), {})


def test_tagged_reel_chat(client, fake_llm, monkeypatch):
    _, project = new_brand(client)
    pid = project["id"]
    idea = db.add_idea(pid, {"hook": "Bus", "concept": "Night bus.", "caption": "c"})
    path = f"/projects/{pid}/messages"
    body = dict(idea_id=idea["id"], text="Make it daytime", version=1, revise=True)
    prompts = []
    def rewrite(prompt, *args, **kwargs):
        prompts.append(prompt)
        return dict(hook="Day", concept="Sunrise", caption="Early", change="New light.")
    monkeypatch.setattr(pipeline, "llm", rewrite)
    assert client.post(path, json=dict(body, version=4)).status_code == 409
    assert "Saved v2" in client.post(path, json=body).json()[1]["text"]
    assert "Make it daytime" in prompts[0]
    def answer(messages, tools):
        assert "Night bus" in messages[0]["content"] and "Sunrise" not in messages[0]["content"]
        return "Night bus", []
    monkeypatch.setattr(agent, "complete", answer)
    assert client.post(path, json=dict(body, revise=False, text="What time?")).json()[1]["text"] == "Night bus"
    assert len(prompts) == 1


def test_bulk_render_across_projects(client, fal):
    ids = []
    for _ in range(2):
        _, project = new_brand(client, test_videos=False)
        ids.extend(db.add_idea(project["id"], dict(hook="Rain", concept="Street", caption="c"))["id"]
                   for _ in range(4))
    versions = dict.fromkeys(ids, 1)
    versions[ids[-1]] = 2
    def submit():
        return client.post("/renders", json={"versions": versions}).json()
    assert submit() == {"queued": ids[:-1], "skipped": ids[-1:]}
    assert not submit()["queued"]
    wait(lambda: all(db.get_idea(i)["render"]["status"] == "done" for i in ids[:-1]))
    assert not submit()["queued"] and len(fal) == 7


def test_rerender_preserves_previous_clip(client, fal):
    _, project = new_brand(client, test_videos=False)
    idea = db.add_idea(project["id"], dict(hook="Rain", concept="Street", caption="c"))
    iid = idea["id"]
    old_url = "https://example.com/previous.mp4"
    db.update_idea(iid, render={"status": "done", "video_url": old_url, "error": None},
                   decision="post_ready")
    payload = {"versions": {iid: 1}, "rerender": True}
    assert client.post("/renders", json=payload).json() == {"queued": [iid], "skipped": []}
    assert client.post("/renders", json=payload).json() == {"queued": [], "skipped": [iid]}
    wait(lambda: db.get_idea(iid)["render"]["status"] == "done")
    updated = db.get_idea(iid)
    assert updated["decision"] is None
    assert [r["url"] for r in updated["revisions"]] == [old_url, "https://fal.media/1.mp4"]
    assert len(fal) == 1


def test_chat_generates_requested_drafts_without_rendering(client, fake_llm, fal, monkeypatch):
    _, project = new_brand(client, ideas_per_batch=1, render_above=0, max_renders=5)
    path = f"/projects/{project['id']}"
    monkeypatch.setattr(agent, "complete", FakeAgent(
        ("I’ll generate three drafts and test them.", [("start_batch", {"count": 3})])
    ))
    reply = client.post(path + "/messages", json={"text": "Generate 3 drafts"}).json()[1]
    assert reply["draft_brief"] == {"count": 3}
    assert client.get(path + "/ideas").json() == []
    approve = path + "/brief/approve"
    assert client.post(approve, json={"message_id": reply["id"]}).status_code == 202
    assert client.post(approve, json={"message_id": reply["id"]}).status_code == 409
    assert not idle(client, project["id"])["error"]
    drafts = client.get(path + "/ideas").json()
    assert len(drafts) == 3 and all(draft["script_test"] and not draft["render"] for draft in drafts)
    assert fal == []


def test_refine_selected_drafts(client, fake_llm, fal, monkeypatch):
    _, project = new_brand(client)
    path = f"/projects/{project['id']}"
    ideas = [db.add_idea(project["id"], {"hook": f"Draft {i}", "concept": "Night scene", "caption": "c"})
             for i in range(3)]

    def revise(prompt, *args, **kwargs):
        assert "Set it in daylight" in prompt
        return dict(hook="New draft", concept="Daylight scene", caption="c", change="Changed the lighting.")

    monkeypatch.setattr(pipeline, "llm", revise)
    assert client.post(path + "/messages", json={
        "text": "Set it in daylight", "refine": {idea["id"]: 1 for idea in ideas[:2]}
    }).status_code == 200
    idle(client, project["id"])
    assert all(len(db.get_idea(idea["id"])["revisions"]) == 2 for idea in ideas[:2])
    assert not db.get_idea(ideas[-1]["id"]).get("revisions")
    assert fal == []


def test_stop_draft_generation_immediately(client, fake_llm, monkeypatch):
    from threading import Event

    _, project = new_brand(client)
    path = f"/projects/{project['id']}"
    waiting = Event()
    resume = Event()

    def generate(*args):
        yield {"hook": "First", "concept": "Rain", "caption": "c"}
        waiting.set()
        assert resume.wait(5)
        yield {"hook": "Second", "concept": "Sun", "caption": "c"}

    monkeypatch.setattr(pipeline, "write_ideas", generate)
    assert client.post(path + "/batch?drafts_only=true").status_code == 202
    try:
        assert waiting.wait(5)
        assert client.post(path + "/stop").json() == {"stopping": True}
        assert client.get(path).json()["stage"] is None
        assert client.get(path + "/messages").json()[-1]["text"].startswith("Stopped.")
    finally:
        resume.set()
    assert idle(client, project["id"])["error"] is None
    ideas = client.get(path + "/ideas").json()
    assert ideas == []


def test_estimate_failure_keeps_render_without_project_error(client, fal, monkeypatch):
    _, project = new_brand(client)
    idea = db.add_idea(project["id"], dict(hook="Rain", concept="Street", caption="c"))

    def fail(*args):
        raise RuntimeError("Audience provider unavailable")

    monkeypatch.setattr(pipeline.audience, "personas", fail)
    assert client.post(f"/ideas/{idea['id']}/render").status_code == 200
    wait(lambda: db.get_idea(idea["id"])["render"]["status"] == "done")
    assert db.get_idea(idea["id"])["render"]["video_url"] == "https://fal.media/1.mp4"
    assert db.get_project(project["id"])["error"] is None


def test_brief_refinement_keeps_count_and_requires_latest_approval(client, fake_llm, monkeypatch):
    _, project = new_brand(client)
    path = f"/projects/{project['id']}"
    sites = []
    monkeypatch.setattr(website, "read_site", lambda url: sites.append(url) or "Creia notes")
    first = client.post(path + "/brief", json={"text":"Make 10 drafts about study breaks, https://creia.com/"}).json()[1]
    assert first["draft_brief"] == {"count": 10}
    assert sites == ["https://creia.com/"]
    monkeypatch.setattr(drafts, "llm", lambda *args, **kwargs: {"brief":"Night bus commute", "count":0})
    latest = client.post(path + "/brief", json={"text":"Set them on a night bus"}).json()[1]
    assert latest["draft_brief"] == {"count": 10}
    assert client.get(path + "/ideas").json() == []
    assert client.post(path + "/brief/approve", json={"message_id":first["id"]}).status_code == 409
    assert sum("draft_brief" in message for message in client.get(path + "/messages").json()) == 1


def test_named_visual_reference_survives_count_edit_and_reaches_approved_batch(client, monkeypatch):
    _, project = new_brand(client)
    path = f"/projects/{project['id']}"
    monkeypatch.setenv("FIRECRAWL_API_KEY", "fc")
    monkeypatch.setattr(drafts, "llm", lambda *args, **kwargs: {
        "brief": "**Direction** Follow a founder on demo day.", "count": 2, "image_subject": "Entrepreneur First",
    })
    requests = []
    result = {"imageUrl": "https://images.example.com/demo.jpg", "url": "https://example.com/demo", "title": "Founder demo day"}

    def search(url, **kwargs):
        requests.append(kwargs["json"])
        assert url == "https://api.firecrawl.dev/v2/search"
        return httpx.Response(200, request=httpx.Request("POST", url), json={
            "success": True, "data": {"images": [result, result, {**result, "imageUrl": "data:image/png;base64,A"}]},
        })

    monkeypatch.setattr(website.httpx, "post", search)
    reply = client.post(path + "/brief", json={"text": "Make 2 drafts inspired by entrepreneur first."}).json()[-1]
    assert requests[0]["query"] == '"Entrepreneur First"' and requests[0]["sources"] == [{"type": "images"}]
    assert reply["steps"][0]["images"] == [{"image": result["imageUrl"], "url": result["url"], "title": result["title"]}]
    changed = client.post(path + "/brief", json={"text": "Make it 5."}).json()[-1]
    assert len(requests) == 1 and changed["steps"] == reply["steps"]
    assert client.get(path + "/messages").json()[-1]["steps"] == reply["steps"]
    approved = []
    monkeypatch.setattr(pipeline, "start", lambda *args, **kwargs: approved.append(kwargs["approved_brief"]) or True)
    monkeypatch.setenv("OPENAI_API_KEY", "test")
    assert client.post(path + "/brief/approve", json={"message_id": changed["id"]}).status_code == 202
    assert "Founder demo day" in approved[0]
    monkeypatch.setattr(agent, "complete", FakeAgent(("", [("find_images", {"image_subject": "Entrepreneur First"})])))
    standalone = client.post(path + "/messages", json={"text": "Find images of Entrepreneur First"})
    assert standalone.status_code == 200 and standalone.json()[-1]["steps"] == reply["steps"]


def test_count_only_edit_preserves_an_approved_brief(client, monkeypatch):
    _, project = new_brand(client)
    pid = project["id"]
    original = "**Direction** A night-bus study break.\n\n**Constraints** Keep it understated."
    initial = db.save_draft_brief(pid, "Make 2 drafts", original, 2)[1]
    assert db.start_batch(pid, initial["id"])
    db.update_project(pid, stage=None)
    assert db.get_draft_brief(pid) is None

    def unexpected(*args, **kwargs):
        raise AssertionError("Count changes should not re-generate the brief")

    monkeypatch.setattr(drafts, "llm", unexpected)
    response = client.post(f"/projects/{pid}/messages", json={"text": "it should be 5"})
    assert response.status_code == 200
    brief = response.json()[-1]
    assert brief["draft_brief"] == {"count": 5}
    assert brief["text"] == "**Brief for 5 drafts**\n\n**15 seconds per video**\n\n" + original


def test_video_length_can_be_changed_in_chat_and_the_brief(client, monkeypatch):
    _, project = new_brand(client)
    pid = project["id"]
    path = f"/projects/{pid}"
    changed = client.post(path + "/messages", json={"text": "Make them 8 seconds"})
    assert "**8 seconds per video**" in changed.json()[-1]["text"]
    assert client.get(path).json()["rules"]["video_duration"] == 8
    brief = "**Direction** Keep the bus stop opening."
    db.save_draft_brief(pid, "Make 3 drafts", brief, 3)

    def rewrite(prompt, *args, **kwargs):
        assert "current video length is 12 seconds" in prompt
        assert brief in prompt
        return {"brief": brief, "count": 0, "video_duration": 12}

    monkeypatch.setattr(drafts, "llm", rewrite)
    revised = client.post(path + "/brief", json={"text": "Make them 12 seconds"}).json()[-1]
    assert revised["draft_brief"] == {"count": 3}
    assert "**12 seconds per video**" in revised["text"]
    assert client.get(path).json()["rules"]["video_duration"] == 12
    assert client.post(path + "/brief", json={"text": "Make them 20 seconds"}).status_code == 422
    assert client.get(path).json()["rules"]["video_duration"] == 12


def test_selected_references_inform_the_brief(client, monkeypatch):
    _, project = new_brand(client)
    received = []

    def rewrite(prompt, *args, **kwargs):
        received.append(prompt)
        return {"brief": "**Direction** Start with a close-up and cut to the setting.", "count": 3}

    monkeypatch.setattr(drafts, "llm", rewrite)
    response = client.post(f"/projects/{project['id']}/brief", json={
        "text": "Make 3 drafts", "references": [{"title": "A study break", "description": "Hands first, scene second"}],
    })
    assert response.status_code == 200
    assert "Hands first, scene second" in received[0]
    assert db.list_ideas(project["id"]) == []


def test_connected_pano_routes_search_to_mcp(client, monkeypatch):
    import pano

    calls = []
    monkeypatch.setitem(pano.accounts, "session", (time.monotonic() + 60, "auth-token"))

    def search(token, query):
        calls.append((token, query))
        return [pano.reference("ad-creatives/example", "Example video", None)]

    monkeypatch.setattr(pano, "search_mcp", search)
    client.cookies.set(pano.COOKIE, "session")
    result = client.get("/pano/references", params={"q": "study breaks"}).json()
    assert result["source"] == "mcp" and result["connected"]
    assert result["items"][0]["url"] == "https://pano.vasa.works/item/ad-creatives/example"
    assert calls == [("auth-token", "study breaks")]


def test_audience_review_keeps_better_draft_and_stops_at_plateau(monkeypatch):
    calls = []
    attempts = []
    initial = {"score": 30, "source": "simulated", "reactions": []}
    idea = {"id": "idea", "hook": "Study break", "concept": "Desk", "caption": "c", "script_test": initial,
            "render": None, "video_test": None}
    candidates = iter([50, 40])

    class Progress:
        def substep(self, message):
            calls.append(message)

    monkeypatch.setattr(pipeline, "rewrite_draft", lambda brief, draft, *a: {
        "hook": draft["hook"] + " improved", "concept": draft["concept"], "caption": draft["caption"],
        "change": "Tighter opening",
    })
    monkeypatch.setattr(pipeline.audience, "react", lambda *a: {"score": next(candidates), "quotes": []})
    best, report = pipeline.audience_review("Brand brief", idea, initial, [], 70, Progress(), lambda: False,
                                            lambda draft, kept: attempts.append((draft["hook"], kept)))
    assert best["hook"] == "Study break improved"
    assert report["score"] == 50 and report["review"] == {"passes": 2, "improved": True}
    assert len(calls) == 2
    assert attempts == [("Study break improved", True), ("Study break improved improved", False)]


def test_retest_updates_feedback_without_rewriting_or_rendering(client, fake_llm, fal):
    _, project = new_brand(client)
    idea = db.add_idea(project["id"], {"hook":"Evening bus", "concept":"Scene on the bus", "caption":"c"})
    original_review = {"passes": 1, "improved": True}
    db.update_idea(idea["id"], script_test={"score": 10, "reactions": [], "source": "simulated", "review":original_review})
    assert client.post(f"/ideas/{idea['id']}/audience").status_code == 202
    idle(client, project["id"])
    updated = db.get_idea(idea["id"])
    assert updated["hook"] == idea["hook"] and updated["concept"] == idea["concept"]
    assert updated["script_test"]["reactions"] and updated["script_test"]["review"] == original_review
    step = db.list_messages(project["id"])[-1]["steps"][-1]
    assert step["done"] and step["report"] == updated["script_test"]
    assert not fal


def test_retests_only_the_canvas_selection(client, fake_llm, fal):
    _, project = new_brand(client)
    pid = project["id"]
    ids = [db.add_idea(pid, {"hook": name, "concept": name, "caption": "c"})["id"]
           for name in ("Desk", "Bus", "Library")]
    response = client.post(f"/projects/{pid}/audience", json={"idea_ids": ids[:2]})
    assert response.status_code == 202
    idle(client, pid)
    assert all(db.get_idea(iid)["script_test"] for iid in ids[:2])
    assert db.get_idea(ids[-1])["script_test"] is None
    assert "2 of 2" in db.list_messages(pid)[-1]["steps"][-1]["label"]
    assert not fal
