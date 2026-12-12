# Reels agent: the one source of truth both halves build against

## What it is (read this first)
A web app in the style of getenergy.com: calm, white, lots of space, one thing per screen.
A small founder (demo client: Creia, single-serve creatine, London) makes short vertical reels.

1. **Projects.** One project = one brand or campaign. Create it from a typed brief, OR from a URL:
   Firecrawl scrapes the site, an LLM writes the brief and pulls a pool of concrete seed words.
2. **Idea board.** The agent generates many reel ideas (hook, concept, caption). Creativity comes from
   `api/harness.py` (the owner's own pipeline): each idea is seeded with "Idea related to WORD: STEM..."
   so ideas don't collapse to the same one; embedding memory drops repeats; a gate drops bad ones.
   Each card shows its seed word, so you can see where the idea came from.
3. **Audience test.** Before rendering anything, ideas are scored by digital twins of the target
   audience (Brox). Text is cheap, video is expensive: only ideas that pass get rendered (fal), 9:16.

Flow: project -> generate ideas -> audience test -> approve -> render -> reel on the card.

## Layout
- `api/` Python 3.12, FastAPI, uv. SQLite file `api/data/app.db`. Port 8000.
- `web/` Next.js (App Router, TypeScript strict) + Tailwind. Port 3000. Calls `http://localhost:8000`
  (env `NEXT_PUBLIC_API_URL`).
- Keys live in `api/.env` (never committed): `OPENROUTER_API_KEY`, `FIRECRAWL_API_KEY`, `FAL_KEY`. (Brox has no public API: see docs/brox.md.)

## Data (JSON shapes, exactly)
```ts
type Project = {
  id: string; name: string;
  brief: string;            // markdown, same format as api/briefs/*.md
  url: string | null;       // set when created from a URL
  words: string[];          // seed pool. From the site when url is set, else [] (harness uses random nouns)
  generating: boolean;      // true while a generate job runs
  testing: boolean;         // true while an audience test runs
  error: string | null;     // last background-job failure in plain English (generate/audience); cleared when a new job starts
  created_at: string;       // ISO
};

type Audience = {
  score: number;            // 0-100, share of twins who'd watch to the end / share
  verdict: "pass" | "fail"; // pass = score >= 60
  quotes: { persona: string; text: string }[];   // 2-4 short reactions
  source: "brox" | "llm";   // which engine scored it, shown in the UI so we never fake Brox
};

type Render = {
  status: "running" | "done" | "failed";
  video_url: string | null;
  error: string | null;
};

type Idea = {
  id: string; project_id: string;
  hook: string; concept: string; caption: string;
  word: string | null;      // the seed word that produced it
  status: "new" | "approved" | "rejected";
  audience: Audience | null;
  render: Render | null;
  created_at: string;
};
```

## Endpoints
| Method | Path | Body | Returns |
|---|---|---|---|
| GET | /projects | | Project[] newest first |
| POST | /projects | `{name, brief}` or `{name, url}` | 201 Project (url: scrape + write brief first, may take ~20s) |
| GET | /projects/{id} | | Project |
| POST | /projects/{id}/generate | `{count}` 1-50 (default 10) | 202 Project with `generating: true`. 409 if already generating |
| GET | /projects/{id}/ideas | | Idea[] newest first. The UI polls this and the project every 2s while `generating`, `testing` or any render is running |
| POST | /projects/{id}/audience | | 202 Project with `testing: true` (false if nothing to test). Scores every idea with `audience == null`. 409 if already testing |
| PATCH | /ideas/{id} | `{status}` | Idea |
| POST | /ideas/{id}/render | | 200 Idea with `render.status = "running"`. 409 unless approved, or if already running |

Errors: HTTP 4xx/5xx with `{detail: string}` in plain English. No silent fallbacks: a missing key is an error that says which key.

## Rules for both halves
- Smallest thing that works end to end beats more features. No caches, queues, retries layers, or config nobody changes.
- Don't change this file on your own. If the contract is wrong, say so in your final message and the director changes it.
