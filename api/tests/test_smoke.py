"""smoke.run against the app in-process (TestClient is an httpx.Client), OpenRouter and Firecrawl faked."""

from __future__ import annotations

from typing import Any

import pytest
from fastapi.testclient import TestClient

import smoke
import website
from test_api import FakeOpenRouter, FakeResponse, client, openrouter  # noqa: F401  (fixtures)


def test_smoke_from_brief(client: TestClient, openrouter: FakeOpenRouter) -> None:
    lines: list[str] = []
    ideas = smoke.run(client, poll=0.1, out=lines.append)
    assert len(ideas) == 4 and all(i["audience"]["score"] == 80 and i["word"] for i in ideas)
    text = "\n".join(lines)
    assert "creating project from creia.md" in text and "[ 80 pass llm] word:" in text and "OK: 4 ideas, 4 scored" in text
    project = client.get(f"/projects/{ideas[0]['project_id']}").json()
    assert project["brief"].startswith("# Brief: Creia") and project["words"] == []


def test_smoke_from_url(client: TestClient, openrouter: FakeOpenRouter, monkeypatch: pytest.MonkeyPatch) -> None:
    scraped: list[str] = []

    def fake_post(url: str, **kw: Any) -> FakeResponse:
        scraped.append(kw["json"]["url"])
        return FakeResponse(200, {"success": True, "data": {"markdown": "Creia. Dirty Lime.", "links": []}})

    monkeypatch.setenv("FIRECRAWL_API_KEY", "fc")
    monkeypatch.setattr(website.httpx, "post", fake_post)
    lines: list[str] = []
    ideas = smoke.run(client, url=smoke.CREIA_URL, poll=0.1, out=lines.append)
    assert scraped == ["https://creia.com"] and len(ideas) == 4
    assert "43 seed words: sachet, gym bag, kettle" in "\n".join(lines)


def test_smoke_fails_loudly_without_a_key(client: TestClient) -> None:
    with pytest.raises(smoke.SmokeFailed, match="HTTP 503: OPENROUTER_API_KEY is not set"):
        smoke.run(client, poll=0.1, out=lambda s: None)
