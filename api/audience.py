"""Audience test. Brox has no public API (see docs/brox.md), so this is an LLM panel: 5 personas built from the
brief's audience react to each idea. Every result says source "llm" so the UI never passes it off as Brox."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from helpers import llm, strict

PANEL = 5
PASS = 60

PERSONAS_SCHEMA = strict(personas=[strict(name="str", about="str")])
REACT_SCHEMA = strict(reactions=[strict(persona="str", verdict={"type": "string", "enum": ["stops", "maybe", "scrolls"]},
                                         reaction="str")])
POINTS = {"stops": 1.0, "maybe": 0.5, "scrolls": 0.0}


def personas(brief: str) -> list[dict[str, str]]:
    prompt = (f"Brief:\n{brief.strip()}\n\nBuild a panel of {PANEL} distinct, realistic people from this brief's "
              "target audience, spread across its range (age, situation, attitude to brands, how they use "
              "short-form video). Include one sceptic. For each: a first name plus age (e.g. 'Maya, 22') and one "
              "or two sentences on who they are and what makes them scroll past or stop.\n"
              'Return JSON: {"personas": [{"name": str, "about": str}, ...]}')
    found = llm(prompt, PERSONAS_SCHEMA, temperature=0.9).get("personas", [])
    panel = [p for p in found if isinstance(p, dict) and p.get("name")][:PANEL]
    if len(panel) < PANEL:
        raise RuntimeError(f"The persona model returned {len(panel)} people, not {PANEL}.")
    return panel


def react(panel: list[dict[str, str]], idea: dict[str, Any]) -> dict[str, Any]:
    """Each persona decides what decides a reel: do they stop scrolling in the first 2 seconds?
    score = share of "stops" + half the "maybe"s; pass at >= PASS."""
    people = "\n".join(f"- {p['name']}: {p['about']}" for p in panel)
    prompt = (f"These people are scrolling their TikTok / Reels feed:\n{people}\n\nThis reel comes up:\n"
              f"Hook (on-screen text): {idea['hook']}\nWhat happens: {idea['concept']}\nCaption: {idea['caption']}\n\n"
              "In the first 2 seconds each of them sees the hook and the opening shot. Answer honestly as each "
              "person, in their own voice, judging this reel for what it is: a funny, relatable or surprising reel "
              "stops people even when a brand made it; an ad, a product shot or a lecture gets scrolled.\n"
              "verdict: \"stops\" (they stop and watch), \"maybe\" (they give it a few more seconds) or "
              "\"scrolls\" (they move on). reaction: one short sentence, what they'd think or say.\n"
              'Return JSON: {"reactions": [{"persona": str, "verdict": "stops" | "maybe" | "scrolls", '
              '"reaction": str}, ...]} with one entry per person, in order.')
    reactions = [r for r in llm(prompt, REACT_SCHEMA, temperature=0.7).get("reactions", [])
                 if isinstance(r, dict) and r.get("verdict") in POINTS][:PANEL]
    if not reactions:
        raise RuntimeError("The panel returned no reactions.")
    score = round(100 * sum(POINTS[r["verdict"]] for r in reactions) / len(reactions))
    # 2-4 quotes: the strongest reactions on both sides first
    ordered = sorted(reactions, key=lambda r: -POINTS[r["verdict"]])
    picked = ordered[:2] + ordered[2:][-2:] if len(ordered) > 3 else ordered
    quotes = [{"persona": str(r.get("persona", "")), "text": str(r.get("reaction", "")), "verdict": r["verdict"]}
              for r in picked if r.get("reaction")][:4]
    return {"score": score, "verdict": "pass" if score >= PASS else "fail", "quotes": quotes, "source": "llm"}


def score_all(brief: str, ideas: list[dict[str, Any]], stopped: Callable[[], bool] | None = None, *, panel: list[dict[str, str]] | None = None) -> Iterator[tuple[str, dict[str, Any] | Exception]]:
    """Yield (idea id, audience or the error) per idea, as each is scored. One panel per job, so ideas in a
    batch are judged by the same people."""
    if stopped and stopped():
        return
    panel = panel if panel is not None else personas(brief)

    def one(idea: dict[str, Any]) -> tuple[str, dict[str, Any] | Exception]:
        if stopped and stopped():
            return idea["id"], RuntimeError("Stopped")
        try:
            return idea["id"], react(panel, idea)
        except Exception as e:   # one idea failing must not lose the others' scores
            return idea["id"], e

    with ThreadPoolExecutor(4) as pool:
        yield from pool.map(one, ideas)
