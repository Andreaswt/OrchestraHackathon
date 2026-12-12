"""Check the gate and the audience panel against hand-written posts (tests/quality_cases.py), with the real models.

    uv run eval_quality.py gate     # 10 bad posts must be dropped, 4 good ones kept   (~1 call, ~3K tokens)
    uv run eval_quality.py panel    # strong > mediocre > bad, strong >= 60             (~10 calls, ~5K tokens)
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "tests"))

import audience  # noqa: E402
import harness  # noqa: E402
from helpers import LLM_MODEL  # noqa: E402
from quality_cases import GATE_BAD, GATE_GOOD, GATE_SUBTLE, PANEL  # noqa: E402

BRIEF = (Path(__file__).parent / "briefs" / "creia.md").read_text()


def gate() -> bool:
    bad = GATE_BAD + GATE_SUBTLE
    posts = [{k: p[k] for k in ("hook", "concept", "caption")} for p in bad + GATE_GOOD]
    checks = {int(c.get("i", -1)): c for c in harness.gate(BRIEF, posts)}
    kept = [bool(c.get("on_brief")) and not any(c.get(k) for k in ("violates", "invents", "garbled", "weird"))
            for c in (checks.get(i, {}) for i in range(len(posts)))]
    for i, post in enumerate(posts):
        label = bad[i]["why"] if i < len(bad) else "good"
        print(f"  {'keep' if kept[i] else 'DROP'}  {label:<38} {post['hook'][:44]}")
    dropped, good = sum(not k for k in kept[:len(bad)]), sum(kept[len(bad):])
    print(f"gate ({LLM_MODEL}): dropped {dropped}/{len(bad)} bad, kept {good}/{len(GATE_GOOD)} good")
    return dropped == len(bad) and good == len(GATE_GOOD)


def panel() -> bool:
    people = audience.personas(BRIEF)
    means = {}
    for group, ideas in PANEL.items():
        scores = [audience.react(people, idea)["score"] for idea in ideas]
        means[group] = sum(scores) / len(scores)
        print(f"  {group:<9} {scores}  mean {means[group]:.0f}")
    ok = means["strong"] > means["mediocre"] > means["bad"] and means["strong"] >= audience.PASS
    print(f"panel ({audience.MODEL}): strong > mediocre > bad and strong passes: {ok}")
    return ok


if __name__ == "__main__":
    which = sys.argv[1:] or ["gate", "panel"]
    results = [{"gate": gate, "panel": panel}[w]() for w in which]
    sys.exit(0 if all(results) else 1)
