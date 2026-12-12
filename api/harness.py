"""The owner's creativity harness, cut down for the app: random seeds to escape the mean, memory to never repeat,
a writer and a gate for quality. Prompts are unchanged from the take-home.

Each round produces up to K ideas:
  1. explore  A small model completes "Idea related to WORD: STEM..." with a seed word and a random 3-letter word
              start (Recoding-Decoding, Luo et al. 2026). With project words, ~70% of seed words come from the
              project's pool and ~30% are random common nouns.
  2. memory   Every accepted idea is embedded locally. Seeds too close to earlier ones are dropped. The writer
              sees the 3 nearest earlier ideas per seed and the words the account already overuses.
  3. write    A stronger model turns the seeds into ideas, built around each seed's angle.
  4. gate     Drops ideas that are off-brief, break a must-not, are garbled or weird for the sake of it, and
              ideas too close to an earlier one.

    for idea in generate(brief, words, existing_ideas, count=10): save(idea)
"""

from __future__ import annotations

import random
import re
import threading
from collections import Counter
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import numpy as np

from helpers import MissingKey, RateLimited, llm, strict

K = 2                   # ideas per round
SEED_SIMILARITY = 0.80  # drop a seed this close to an earlier seed
POST_SIMILARITY = 0.75  # drop an idea this close to an earlier idea
PROJECT_WORD_SHARE = 0.7

VOCAB = Path(__file__).parent / "vocab"
# Seed words show on the idea cards, so words no brand wants next to its name are left out.
OFF_LIMITS = set("""abortion abuse alcohol anxiety blood body bomb cancer christ church crime death depression devil diet
disease drug drugs election funeral god gun guns hell hitler hospital illness jesus killing murder patient police
politics prison racism rape religion russia sex sexual shooting slave slavery suicide terror terrorist victim
violence virus war weapon weapons weight""".split())
NOUNS = [w.lower() for w in (VOCAB / "nouns.txt").read_text().split()   # 2,000 most common English nouns
         if w.lower() not in OFF_LIMITS]
STEMS = (VOCAB / "stems.txt").read_text().split()   # 3-letter starts of the 5,000 most common words
STOP_WORDS = set("""the and for with you your this that from are was were have has had not but they them their
his her she him who what when where how all can will just into out about over after before while our its it's
one more than then video post shows show cut cuts close up text overlay caption hook concept""".split())

WRITE_SCHEMA = strict(posts=[strict(i="int", hook="str", concept="str", caption="str")])
GATE_SCHEMA = strict(checks=[strict(i="int", on_brief="bool", violates="bool", invents="bool", garbled="bool",
                                     weird="bool", why="str")])

_embedder: Any = None
_embedder_lock = threading.Lock()


def embed(texts: list[str]) -> np.ndarray:
    """Normalised sentence embeddings, computed locally."""
    global _embedder
    if not texts:
        return np.zeros((0, 384))
    with _embedder_lock:
        if _embedder is None:
            from sentence_transformers import SentenceTransformer
            _embedder = SentenceTransformer("all-MiniLM-L6-v2")
        return _embedder.encode(texts, normalize_embeddings=True)


def pick_word(rng: random.Random, words: list[str]) -> str:
    if words and rng.random() < PROJECT_WORD_SHARE:
        return rng.choice(words).lower()
    return rng.choice(NOUNS)


def explore(brief: str, rng: random.Random, words: list[str]) -> dict:
    """One rough idea. A seed word and word start steer it away from the obvious."""
    word, stem = pick_word(rng, words), rng.choice(STEMS)
    prompt = "Brainstorm one original short-form video idea for this brief.\n\n" + brief.strip()
    prompt += f"\n\nIdea related to {word.lower()}: {stem}"
    out = llm(prompt, temperature=1.0,
              system="Simulate a completion API to complete the next sentence. Continue the text exactly "
                     "from its last character. Output only the continuation, one sentence.")

    lines = [line.strip() for line in out.splitlines() if line.strip()]
    text = lines[0].replace("**", "").strip('"') if lines else ""
    echoed = text.lower().startswith(stem.lower())   # it repeated the start itself: "Nor was..."
    stem_used = echoed or text[:1].islower()          # or continued it, e.g. "Jan" + "itor..."
    if echoed:
        text = text[len(stem):]   # glued back on below, once
    if stem_used:
        seed = stem + text
    else:   # it started its own sentence: drop an echoed label such as "Idea related to buses:"
        seed = re.sub(r"^(idea|ide|description)\b[^:]{0,60}:\s*", "", text, flags=re.I)
    return {"seed": seed, "word": word}


def write(brief: str, seeds: list[dict], nearby: list[list[str]], overused: list[str]) -> list[dict]:
    """Turn seeds into ideas, each built around its seed's angle and away from what was done before."""
    items = []
    for i, seed in enumerate(seeds):
        item = f"[{i}] seed: {seed['seed']}\n    angle word: {seed['word'].lower()}"
        for post in nearby[i]:
            item += f"\n    already done nearby: {post}"
        items.append(item)

    prompt = (
        f"Brief:\n{brief.strip()}\n\nTurn each seed below into one short-form video post: an on-screen hook "
        "(max 10 words of on-screen text that makes a scroller stop through tension, surprise or a specific "
        "detail; never a title, label or 'X: Y'), the concept "
        "(what the camera sees from opening action to payoff, max 60 words) and a caption. "
        "Fit the brief's timing. Use concrete actions someone could film on a phone. Keep product handling "
        "physically plausible and avoid invented claims or effects.\n"
        "Seeds come from a random brainstorm and may be odd, generic or garbled. Build each post around the "
        "most specific, unusual element of its seed, and around its angle word if one is given: let that "
        "decide WHAT the post is about. Do not fall back on the obvious, most typical idea for this brief; "
        "the angle is the point. Use the angle word as loose inspiration (a situation, object, feeling or "
        "metaphor it suggests), not as a literal ingredient, so the post is surprising but never forced or "
        "random. Interpret it intelligently so the post still fits the client, audience, "
        "musts and must-nots, and is something a sharp creative director would be glad to have. If the brief "
        "involves real people, never put invented words in their mouths (no made-up first-person lines or "
        "quotes in hook, concept or caption). Never copy "
        "garbled words. Each post must be clearly different from the 'already done nearby' posts under it.\n")
    if overused:
        prompt += f"The account already leans heavily on: {', '.join(overused)}. Avoid these unless the seed demands it.\n"
    prompt += "\n" + "\n".join(items)
    prompt += '\n\nReturn JSON: {"posts": [{"i": int, "hook": str, "concept": str, "caption": str}, ...]}'

    result = llm(prompt, WRITE_SCHEMA, temperature=1.0)
    return [p for p in result.get("posts", [])
            if isinstance(p, dict) and p.get("hook") and p.get("concept") and p.get("caption")]


def gate(brief: str, posts: list[dict]) -> list[dict]:
    """Check each idea against the brief, like a demanding creative director."""
    listing = "\n\n".join(f"[{i}] Hook: {p['hook']}\nConcept: {p['concept']}\nCaption: {p['caption']}"
                          for i, p in enumerate(posts))
    prompt = (f"Brief:\n{brief.strip()}\n\nYou are a demanding creative director checking short-form video posts "
              "against this brief. Lists of examples in the brief are examples, not limits: a post about "
              "something not listed can be fine.\n"
              "- on_brief: fits the client, objective and audience, and the client could really film and post it\n"
              "- violates: clearly breaks a Must or Must not, even implicitly (a before/after shot implies results; "
              "a bedtime sip implies sleep)\n"
              "- invents: says something about the product the brief doesn't state, such as a flavour, a texture "
              "(fizz, foam), a price, an ingredient or an effect. Showing it being used is fine; inventing facts isn't\n"
              "- garbled: contains nonsense words, broken grammar or does not make sense\n"
              "- weird: odd for the sake of it, forced or convoluted: you would not want it on the content "
              "calendar (surprising is good; random is not)\n\n" + listing +
              '\n\nReturn JSON: {"checks": [{"i": int, "on_brief": bool, "violates": bool, "invents": bool, '
              '"garbled": bool, "weird": bool, "why": str}, ...]}')
    result = llm(prompt, GATE_SCHEMA, temperature=0)
    return [check for check in result.get("checks", []) if isinstance(check, dict)]


def overused_words(archive: list[dict], k: int = 8) -> list[str]:
    """The words that show up in a large share of the ideas so far."""
    if len(archive) < 10:
        return []
    counts: Counter[str] = Counter()
    for post in archive:
        counts.update(w for w in set(re.findall(r"[a-z']{4,}", f"{post['hook']} {post['concept']}".lower()))
                      if w not in STOP_WORDS)
    return [w for w, n in counts.most_common(k) if n >= max(3, len(archive) // 10)]


def generate(brief: str, words: list[str], existing: list[dict], count: int,
             rng: random.Random | None = None, *, include_vectors: bool = False) -> Iterator[dict]:
    """Yield up to `count` new ideas {hook, concept, caption, word, seed}, unlike `existing` and each other.
    `existing` are earlier ideas with hook, concept and (optionally) seed. Stops early if 20 rounds in a row
    produce nothing; raises if 5 rounds in a row fail."""
    rng = rng or random.Random()
    archive = list(existing)
    seed_vecs = embed([p["seed"] for p in archive if p.get("seed")])
    post_vecs = embed([f"{p['hook']}. {p['concept']}" for p in archive])
    made, failures, stalled = 0, 0, 0

    while made < count and stalled < 20:
        stalled += 1
        try:
            # 1. explore, dropping seeds close to earlier ones before paying for a write
            rngs = [random.Random(rng.random()) for _ in range(K + 1)]
            with ThreadPoolExecutor(K + 1) as pool:
                candidates = list(pool.map(lambda r: explore(brief, r, words), rngs))
            seeds = []
            for seed in candidates:
                if len(seeds) >= K or len(seed["seed"]) < 12:
                    continue
                seed["vec"] = embed([seed["seed"]])[0]
                if len(seed_vecs) and (seed_vecs @ seed["vec"]).max() >= SEED_SIMILARITY:
                    continue
                seeds.append(seed)
            if not seeds:
                failures = 0
                continue

            # 2. memory for the writer: nearest earlier ideas per seed, and overused words
            nearby: list[list[str]] = [[] for _ in seeds]
            if archive:
                for i, seed in enumerate(seeds):
                    closest = np.argsort(-(post_vecs @ seed["vec"]))[:3]
                    nearby[i] = [f"{archive[j]['hook']} | {archive[j]['concept'][:90]}" for j in closest]

            # 3. write, 4. gate
            drafts = write(brief, seeds, nearby, overused_words(archive))
            checks = {int(c.get("i", -1)): c for c in gate(brief, drafts)} if drafts else {}
        except (MissingKey, RateLimited):
            raise
        except Exception:
            failures += 1
            if failures >= 5:
                raise
            continue
        failures = 0

        for n, draft in enumerate(drafts):
            i = int(draft["i"]) if str(draft.get("i", "")).isdigit() else -1
            check = checks.get(n, {})
            if not 0 <= i < len(seeds) or not check.get("on_brief") or any(
                    check.get(k) for k in ("violates", "invents", "garbled", "weird")):
                continue
            vec = embed([f"{draft['hook']}. {draft['concept']}"])[0]
            if len(post_vecs) and (post_vecs @ vec).max() >= POST_SIMILARITY:
                continue
            idea = {"hook": draft["hook"].strip(), "concept": draft["concept"].strip(),
                    "caption": draft["caption"].strip(), "word": seeds[i]["word"], "seed": seeds[i]["seed"]}
            archive.append(idea)
            seed_vecs = np.vstack([seed_vecs, seeds[i]["vec"]])
            post_vecs = np.vstack([post_vecs, vec])
            stalled = 0
            made += 1
            yield {**idea, "_embedding": vec} if include_vectors else idea
            if made >= count:
                return
