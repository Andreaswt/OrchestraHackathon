"""A project from a URL: Firecrawl scrapes the homepage and up to 4 linked pages, then one LLM call writes the brief
(same format as briefs/corner.md) and pulls 40-80 concrete, filmable nouns from the site."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any
from urllib.parse import urldefrag, urlparse

import httpx

from helpers import key, llm, strict

MODEL = "openai/gpt-4o-mini"
EXAMPLE = (Path(__file__).parent / "briefs" / "corner.md").read_text()
SKIP = ("login", "signin", "sign-in", "account", "cart", "checkout", "basket", "privacy", "terms", "cookie",
        "policy", "legal", "careers", "jobs", "wp-", "cdn-cgi", "mailto:", "tel:", ".pdf", ".jpg", ".png", ".xml")
SCHEMA = strict(brief="str", words=[{"type": "string"}])


class ScrapeError(RuntimeError):
    pass


def scrape(url: str) -> dict[str, Any]:
    """Firecrawl /v1/scrape: the network boundary. Returns {markdown, links}."""
    resp = httpx.post("https://api.firecrawl.dev/v1/scrape", timeout=60,
                      headers={"Authorization": f"Bearer {key('FIRECRAWL_API_KEY')}"},
                      json={"url": url, "formats": ["markdown", "links"], "onlyMainContent": True})
    body = resp.json() if resp.headers.get("content-type", "").startswith("application/json") else {}
    if resp.status_code != 200 or not body.get("success"):
        raise ScrapeError(f"Firecrawl could not read {url}: {body.get('error') or f'HTTP {resp.status_code}'}")
    data = body.get("data") or {}
    return {"markdown": data.get("markdown") or "", "links": data.get("links") or []}


def pick_links(home: str, links: list[str], n: int = 4) -> list[str]:
    """Up to n same-site pages worth reading, shortest paths first (they're usually the main sections)."""
    host = urlparse(home).netloc.removeprefix("www.")
    seen = {urldefrag(home)[0].rstrip("/")}
    out = []
    for link in links:
        link = urldefrag(link)[0].rstrip("/")
        parsed = urlparse(link)
        if (parsed.scheme not in ("http", "https") or parsed.netloc.removeprefix("www.") != host or parsed.query
                or link in seen or any(s in link.lower() for s in SKIP)):
            continue
        seen.add(link)
        out.append(link)
    return sorted(out, key=lambda u: (urlparse(u).path.count("/"), len(u)))[:n]


def read_site(url: str) -> str:
    """Homepage plus up to 4 linked pages as one markdown text, cut to fit the prompt cap."""
    home = scrape(url)
    pages = pick_links(url, home["links"])
    with ThreadPoolExecutor(4) as pool:
        others = list(pool.map(_try_scrape, pages))
    text = f"# {url}\n{home['markdown'][:4000]}"
    for page, md in zip(pages, others):
        if md:
            text += f"\n\n# {page}\n{md[:1500]}"
    return text[:9500]


def _try_scrape(url: str) -> str:
    try:
        return scrape(url)["markdown"]
    except ScrapeError:
        return ""   # a linked page failing is fine; the homepage is required


def brief_from_url(name: str, url: str) -> tuple[str, list[str]]:
    site = read_site(url)
    prompt = (f"Here is the website of a brand, '{name}':\n\n{site}\n\n---\n\n"
              "Write a creative brief for this brand's short-form vertical video account (TikTok / Reels), in "
              "exactly the format of this example brief (same bold labels, similar length):\n\n"
              f"{EXAMPLE}\n\n---\n\n"
              "Base every fact on the website; where it says nothing (e.g. audience), infer what is most likely "
              "and keep it plausible. Must not: include anything the brand clearly must avoid (claims it cannot "
              "make, tone it would hate).\n"
              "Then list 40-80 words: concrete, filmable nouns that appear on or are clearly implied by the site "
              "(products, ingredients, objects, places, people, moments). Single words or short noun phrases, "
              "no adjectives, no abstract words like 'quality' or 'community', no brand names.\n"
              'Return JSON: {"brief": markdown string, "words": [string, ...]}')
    result = llm(prompt, SCHEMA, model=MODEL, temperature=0.4)
    brief = str(result.get("brief", "")).strip()
    words = list(dict.fromkeys(w.strip().lower() for w in result.get("words", []) if isinstance(w, str) and w.strip()))
    if not brief:
        raise ScrapeError("The model returned an empty brief for this site. Try again or type the brief.")
    return brief, words[:80]
