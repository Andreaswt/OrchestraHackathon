"""Audience test. Brox has no public API (see docs/brox.md), so this is an LLM panel: 5 personas built from the
brief's audience react to each idea. Every result says source "llm" so the UI never passes it off as Brox."""

from __future__ import annotations

from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from helpers import STRONG, llm, strict

MODEL = STRONG   # off the gate's per-minute budget; spreads scores more than qwen did on the same ideas
PANEL = 5
PASS = 60

PERSONAS_SCHEMA = strict(personas=[strict(name="str", about="str")])
REACT_SCHEMA = strict(reactions=[strict(persona="str", watches_to_end="bool", would_share="bool", reaction="str")])


def personas(brief: str) -> list[dict[str, str]]:
    prompt = (f"Brief:\n{brief.strip()}\n\nBuild a panel of {PANEL} distinct, realistic people from this brief's "
              "target audience, spread across its range (age, situation, attitude to brands, how they use "
              "short-form video). Include one sceptic. For each: a first name plus age (e.g. 'Maya, 22') and one "
              "or two sentences on who they are and what makes them scroll past or stop.\n"
              'Return JSON: {"personas": [{"name": str, "about": str}, ...]}')
    found = llm(prompt, PERSONAS_SCHEMA, model=MODEL, temperature=0.9).get("personas", [])
    panel = [p for p in found if isinstance(p, dict) and p.get("name")][:PANEL]
    if len(panel) < PANEL:
        raise RuntimeError(f"The persona model returned {len(panel)} people, not {PANEL}.")
    return panel


def react(panel: list[dict[str, str]], idea: dict[str, Any]) -> dict[str, Any]:
    people = "\n".join(f"- {p['name']}: {p['about']}" for p in panel)
    prompt = (f"These people are scrolling short-form video:\n{people}\n\nThis reel comes up:\n"
              f"Hook (on-screen text): {idea['hook']}\nWhat happens: {idea['concept']}\nCaption: {idea['caption']}\n\n"
              "Answer honestly as each person, in their own voice. Most reels get scrolled past; be as harsh as "
              "real people are. watches_to_end: would they watch it to the end; would_share: would they send it "
              "to someone or share it. reaction: one short sentence, what they'd think or say.\n"
              'Return JSON: {"reactions": [{"persona": str, "watches_to_end": bool, "would_share": bool, '
              '"reaction": str}, ...]} with one entry per person, in order.')
    reactions = [r for r in llm(prompt, REACT_SCHEMA, model=MODEL, temperature=0.7).get("reactions", [])
                 if isinstance(r, dict)][:PANEL]
    if not reactions:
        raise RuntimeError("The panel returned no reactions.")
    hits = sum(1 for r in reactions if r.get("watches_to_end") or r.get("would_share"))
    score = round(100 * hits / len(reactions))
    # 2-4 quotes: lead with the most telling ones, a mix of yes and no when there is one
    yes = [r for r in reactions if r.get("watches_to_end") or r.get("would_share")]
    no = [r for r in reactions if r not in yes]
    picked = (yes[:2] + no[:2]) if yes and no else reactions[:3]
    quotes = [{"persona": str(r.get("persona", "")), "text": str(r.get("reaction", ""))} for r in picked
              if r.get("reaction")][:4]
    return {"score": score, "verdict": "pass" if score >= PASS else "fail", "quotes": quotes, "source": "llm"}


def score_all(brief: str, ideas: list[dict[str, Any]]) -> Iterator[tuple[str, dict[str, Any] | Exception]]:
    """Yield (idea id, audience or the error) per idea, as each is scored. One panel per job, so ideas in a
    batch are judged by the same people."""
    panel = personas(brief)

    def one(idea: dict[str, Any]) -> tuple[str, dict[str, Any] | Exception]:
        try:
            return idea["id"], react(panel, idea)
        except Exception as e:   # one idea failing must not lose the others' scores
            return idea["id"], e

    with ThreadPoolExecutor(4) as pool:
        yield from pool.map(one, ideas)
