"""compare.py with OpenRouter faked at helpers.chat; idea counting uses the real local embedding model."""

from __future__ import annotations

import itertools
import json
from pathlib import Path

import pytest

import compare
import helpers
from test_api import BRIEF, FakeOpenRouter

DIFFERENT = [("Marathon at dawn", "A runner crosses the finish line as the sun rises over the Thames."),
             ("Grandma's first selfie", "An 80-year-old learns the front camera and laughs at her own face."),
             ("The fridge at 3am", "A student opens the fridge, finds only mustard, and makes a sandwich anyway."),
             ("Rain on the night bus", "Raindrops race down the window while the driver hums along to the radio."),
             ("Lost dog, found owner", "A muddy spaniel trots into the shop and sits by the till until its owner appears.")]
TAKEHOME_RUNS = Path(__file__).parents[3] / "harness-research-engineer-takehome" / "runs"


def fake_naive(posts):
    cycle = itertools.cycle(posts)

    def chat(model, messages, temperature, response_format=None):
        assert model == compare.NAIVE_MODEL and messages[-1]["content"].startswith(compare.NAIVE_PROMPT)
        hook, concept = next(cycle)
        return json.dumps({"hook": hook, "concept": concept, "caption": "c"})
    return chat


def test_identical_posts_are_one_idea(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(helpers, "chat", fake_naive([DIFFERENT[0]]))
    posts = compare.naive(BRIEF, 5)
    assert len(posts) == 5 and compare.distinct_curve(posts) == [1, 1, 1, 1, 1]


def test_very_different_posts_are_n_ideas(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(helpers, "chat", fake_naive(DIFFERENT))
    posts = compare.naive(BRIEF, 5)
    assert compare.distinct_curve(posts) == [1, 2, 3, 4, 5]


def test_compare_writes_the_json(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    fake = FakeOpenRouter()
    naive_chat = fake_naive([DIFFERENT[0]])
    monkeypatch.setattr(helpers, "chat", lambda m, msgs, t, rf=None: (
        naive_chat if msgs[-1]["content"].startswith(compare.NAIVE_PROMPT) else fake)(m, msgs, t, rf))
    r = compare.compare("corner", BRIEF, [], 4, tmp_path)
    saved = json.loads((tmp_path / "compare-corner.json").read_text())
    assert saved["naive"]["distinct"] == 1 and saved["naive"]["curve"] == [1, 1, 1, 1]
    assert len(saved["harness"]["posts"]) == 4 and saved["harness"]["distinct"] == r["harness"]["distinct"] >= 1
    assert saved["threshold"] == 0.61


@pytest.mark.skipif(not TAKEHOME_RUNS.exists(), reason="the take-home repo isn't next to this one")
def test_counts_match_evaluate_py_on_the_owners_runs() -> None:
    """Same counting as evaluate.py on the owner's real corner runs: its report says naive found 7 ideas in the
    first 100 posts; 85 for the harness is what evaluate.py's cluster() gives on the same posts."""
    def first(method: str) -> list[dict]:
        lines = (TAKEHOME_RUNS / method / "corner.jsonl").read_text().splitlines()[:100]
        return [json.loads(line) for line in lines]
    assert compare.distinct_curve(first("naive"))[-1] == 7
    assert compare.distinct_curve(first("harness"))[-1] == 85
