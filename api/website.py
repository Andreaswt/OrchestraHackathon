"""A project from a URL: Firecrawl scrapes the homepage and up to 4 linked pages, then one LLM call writes the brief
(same format as briefs/corner.md) and pulls 40-80 concrete, filmable nouns from the site."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any
from urllib.parse import urldefrag, urlparse

import httpx

import re

from helpers import MissingKey, key, llm, log, strict

EXAMPLE = (Path(__file__).parent / "briefs" / "corner.md").read_text()
SKIP = ("login", "signin", "sign-in", "account", "cart", "checkout", "basket", "privacy", "terms", "cookie",
        "policy", "legal", "careers", "jobs", "wp-", "cdn-cgi", "mailto:", "tel:", ".pdf", ".jpg", ".png", ".xml")
SCHEMA = strict(brief="str", words=[{"type": "string"}])


class ScrapeError(RuntimeError):
    pass


def scrape(url: str) -> dict[str, Any]:
    """Firecrawl /v2/scrape: the network boundary. Returns {markdown, links}."""
    resp = httpx.post("https://api.firecrawl.dev/v2/scrape", timeout=60,
                      headers={"Authorization": f"Bearer {key('FIRECRAWL_API_KEY')}"},
                      json={"url": url, "formats": ["markdown", "links"], "onlyMainContent": True})
    body = resp.json() if resp.headers.get("content-type", "").startswith("application/json") else {}
    if resp.status_code != 200 or not body.get("success"):
        raise ScrapeError(f"Firecrawl could not read {url}: {body.get('error') or f'HTTP {resp.status_code}'}")
    data = body.get("data") or {}
    return {"markdown": data.get("markdown") or "", "links": data.get("links") or []}


def image_references(query: str) -> list[dict[str, str]]:
    """Find a few source-linked images with one optional Firecrawl request."""
    try:
        response = httpx.post("https://api.firecrawl.dev/v2/search", timeout=15,
                              headers={"Authorization": f"Bearer {key('FIRECRAWL_API_KEY')}"},
                              json={"query": query, "sources": [{"type": "images"}], "limit": 4,
                                    "safe": True, "timeout": 12000})
        response.raise_for_status()
        body = response.json()
    except (MissingKey, httpx.HTTPError, ValueError) as exc:
        log.info("Firecrawl image search unavailable: %s", type(exc).__name__)
        return []
    if not body.get("success"):
        return []
    references = []
    seen = set()
    for item in (body.get("data") or {}).get("images") or []:
        image, source = item.get("imageUrl"), item.get("url")
        if not isinstance(image, str) or not isinstance(source, str) or image in seen:
            continue
        if not (image.startswith("https://") and source.startswith(("https://", "http://"))):
            continue
        seen.add(image)
        references.append({"image": image, "url": source,
                           "title": " ".join(str(item.get("title") or query).split())[:140]})
    return references[:4]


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
              "Only state facts that are written on these pages: product, ingredients, flavours, prices, claims, "
              "social handles. If the pages don't say something, leave it out rather than guess: never invent a "
              "handle, a number or a product detail. The Audience line may be inferred, and must say so "
              "(\"likely ...\"). The account line says what the videos show (people, places, moments), never "
              "product benefits: do not repeat the site's health or performance claims anywhere. Must not: what the brand clearly must avoid (tone it would hate, claims it cannot make).\n"
              "Then list 40-80 seed words: concrete things you could point a camera at that appear on or are "
              "clearly implied by the site (products, ingredients, objects, places, people, moments). Single words "
              "or short noun phrases; no abstract words ('quality', 'energy boost'), no website actions ('checkout "
              "page', 'cancel plan', 'call to action'), no brand names.\n"
              'Return JSON: {"brief": markdown string, "words": [string, ...]}')
    result = llm(prompt, SCHEMA, temperature=0.4)
    brief = str(result.get("brief", "")).strip()
    words = list(dict.fromkeys(w.strip().lower() for w in result.get("words", []) if isinstance(w, str) and w.strip()
                               and not re.search(r"[0-9£$€%]", w)))   # prices and stats aren't things to film
    brief = drop_unsupported(brief, site)
    if not brief:
        raise ScrapeError("The model returned an empty brief for this site. Try again or type the brief.")
    return with_must_not(brief), words[:80]


def drop_unsupported(brief: str, site: str) -> str:
    """Remove social handles, prices and percentages the scraped pages don't contain: the brief must not invent them."""
    def check(m: re.Match) -> str:
        return m.group(0) if m.group(1).lower() in site.lower() else ""
    brief = re.sub(r"\s?(@\w+)(?:\s*\([^)]*\))?", lambda m: m.group(0) if m.group(1).lower() in site.lower()
                   else " the brand's account", brief)
    return re.sub(r"\s?([£$€]\s?\d+(?:[.,]\d+)*|\d+(?:[.,]\d+)*\s?%)", check, brief)


ALWAYS_MUST_NOT = ("make health or medical claims of any kind (body, sleep, focus, skin, mood, hormones, weight), "
                   "or show before/after.")


def with_must_not(brief: str) -> str:
    """Every brief made from a site forbids health claims and before/after, whatever the site itself claims.
    Like briefs/corner.md, it ends at the Must not line (models sometimes append their word list after it)."""
    lines = brief.splitlines()
    for n, line in enumerate(lines):
        if line.lstrip().startswith("**Must not"):
            lines[n] = line.rstrip().rstrip(".") + "; never " + ALWAYS_MUST_NOT
            return "\n".join(lines[:n + 1])
    return brief.rstrip() + "\n**Must not:** " + ALWAYS_MUST_NOT[0].upper() + ALWAYS_MUST_NOT[1:]
