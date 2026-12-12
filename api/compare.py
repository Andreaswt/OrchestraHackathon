"""Naive vs harness on one brief: how many distinct ideas does each give in N posts?

    uv run compare.py briefs/corner.md --n 50      ->  data/compare-corner.json
    uv run compare.py <project id> --n 50          ->  data/compare-<project name>.json

Naive is the take-home's naive.py (same prompt, independent calls, on the harness's writer model). The harness is harness.generate
with empty memory. Ideas are counted as the take-home's evaluate.py counts them: "hook. concept" embedded with
all-MiniLM-L6-v2, clustered in run order, a post joining the most similar idea if at least THRESHOLD similar.
THRESHOLD is the value evaluate.py fitted to 120 labelled same/different pairs (runs/eval/pairs.jsonl, best
balanced accuracy, 85% agreement with the labels).
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import numpy as np

import db
import harness
from helpers import STRONG, MissingKey, key, llm

THRESHOLD = 0.61
NAIVE_MODEL = STRONG   # naive.py used gpt-4o-mini (OpenRouter); here: the harness's own writer
NAIVE_PROMPT = ("You are a brilliant creative director. Write one short-form video post for this "
                "brief: an on-screen hook (max 10 words), the concept (what happens in the video, "
                "max 40 words) and a caption. Be original.\n\n")
POST_SCHEMA = {"type": "object", "additionalProperties": False, "required": ["hook", "concept", "caption"],
               "properties": {"hook": {"type": "string"}, "concept": {"type": "string"}, "caption": {"type": "string"}}}


def naive_post(brief: str) -> dict[str, str] | None:
    try:
        post = llm(NAIVE_PROMPT + brief, schema=POST_SCHEMA, model=NAIVE_MODEL)
        return {k: str(post[k]) for k in ("hook", "concept", "caption")}
    except Exception as e:   # like naive.py: a failed run is skipped, not fatal
        print(f"naive post failed: {e}", file=sys.stderr)
        return None


def naive(brief: str, n: int) -> list[dict[str, str]]:
    with ThreadPoolExecutor(8) as pool:
        return [p for p in pool.map(lambda _: naive_post(brief), range(n)) if p]


def distinct_curve(posts: list[dict[str, Any]], threshold: float = THRESHOLD) -> list[int]:
    """evaluate.py's cluster(): the number of distinct ideas after each post, in run order."""
    centres: list[np.ndarray] = []
    sums: list[np.ndarray] = []
    curve: list[int] = []
    for v in harness.embed([f"{p['hook']}. {p['concept']}" for p in posts]):
        sims = np.array(centres) @ v if centres else np.array([])
        best = int(sims.argmax()) if centres else -1
        if centres and sims[best] >= threshold:
            sums[best] = sums[best] + v
            centres[best] = sums[best] / np.linalg.norm(sums[best])
        else:
            centres.append(v.copy())
            sums.append(v.copy())
        curve.append(len(centres))
    return curve


def load(target: str) -> tuple[str, str, list[str]]:
    """(name, brief, words) from a brief file or a project id."""
    path = Path(target)
    if path.suffix == ".md" and path.exists():
        return path.stem, path.read_text(), []
    db.init()
    project = db.get_project(target)
    if not project:
        raise SystemExit(f"{target} is neither a brief .md file nor a project id in {db.PATH}.")
    return re.sub(r"[^a-z0-9]+", "-", project["name"].lower()).strip("-"), project["brief"], project["words"]


def compare(name: str, brief: str, words: list[str], n: int, out_dir: Path = db.PATH.parent) -> dict[str, Any]:
    naive_posts = naive(brief, n)
    harness_posts = [{k: idea[k] for k in ("hook", "concept", "caption", "word")}
                     for idea in harness.generate(brief, words, [], n)]
    result: dict[str, Any] = {"brief": name, "n": n, "threshold": THRESHOLD}
    for label, posts in (("naive", naive_posts), ("harness", harness_posts)):
        curve = distinct_curve(posts)
        result[label] = {"posts": posts, "curve": curve, "distinct": curve[-1] if curve else 0}
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / f"compare-{name}.json").write_text(json.dumps(result, indent=1, ensure_ascii=False))
    return result


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("target", help="a brief .md file or a project id")
    ap.add_argument("--n", type=int, default=50)
    args = ap.parse_args()
    try:
        key("GROQ_API_KEY")
    except MissingKey as e:
        raise SystemExit(str(e))
    name, brief, words = load(args.target)
    r = compare(name, brief, words, args.n)
    nv, hv = r["naive"], r["harness"]
    print(f"{name}: {args.n} posts each, ideas counted at {THRESHOLD:.0%} similarity")
    print(f"naive   {nv['distinct']:>3} distinct ideas in {len(nv['posts'])} posts")
    print(f"harness {hv['distinct']:>3} distinct ideas in {len(hv['posts'])} posts  ->  data/compare-{name}.json")


if __name__ == "__main__":
    main()
