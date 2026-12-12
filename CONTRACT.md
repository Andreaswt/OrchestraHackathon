# Reel Room: the one source of truth both halves build against (v2)

## What it is (read this first)
An Energy-style workspace (getenergy.com) where a small brand gets reels made by a team of assistants,
and stays in charge by chatting and setting rules. Demo client: Creia (creia.com, single-serve creatine, London).
The design is the owner's mockups in `docs/design/` (A new project chat, B pipeline / idea detail / rules, C feed).
Match their layout and calm style. When the mockups and this file disagree on data, this file wins.

The loop, all automatic once started (a "batch"):
1. **Ideas.** `api/harness.py` writes ideas (hook, concept, caption). Each is seeded with a word ("Idea related to
   night bus: ..."), from the brand's site (Firecrawl) and/or random nouns: that is the creativity engine.
2. **Script test.** Every idea is scored by audience twins (Brox, MOCKED for now as an LLM panel: always label it).
3. **Render.** Ideas scoring >= `rules.render_above` are rendered with fal (9:16), strongest first, max `rules.max_renders`.
4. **Video test.** If `rules.test_videos`, the LLM estimates retention from the hook, concept and caption after rendering. It does not watch the video.
5. **Feed.** Undecided rendered reels wait in the Feed. The human marks each post-ready or sends it back.

The human talks to it in the chat ("Run this week's batch", "Only render the really strong ones, max 5",
"Why did the night bus one win?"). The chat is a real LLM agent with tools, not canned replies.

## Layout
- `api/` Python 3.12, FastAPI, uv, SQLite `api/data/reel-room.db`, port 8123. LLM: Groq. Keys in `api/.env`.
- `web/` Next.js App Router, TypeScript strict, Tailwind, port 3000. Live by default. Set `NEXT_PUBLIC_DEMO=1` for sample data.

## Data (JSON shapes, exactly)
```ts
type Brand = {
  id: string; name: string;
  url: string | null;
  brief: string;                 // markdown, format of api/briefs/creia.md
  words: string[];               // seed words from the site ([] if made from a typed brief)
  projects: Project[];           // its campaigns, newest first
  created_at: string;
};

type Rules = {
  seeds: "brand+wild" | "brand" | "wild";   // seed words: ~70/30 mix, site only, random nouns only
  ideas_per_batch: number;       // default 12
  render_above: number;          // 0-100, default 70
  max_renders: number;           // default 5, protects fal credits
  video_duration: number;        // whole seconds, 1–15, default 5
  test_videos: boolean;          // default true
  post_above: number;            // 0-100, default 75: video score that counts as "ready to post"
  weekly: boolean;               // default false. true = a batch starts by itself every Monday 09:00
};

type Project = {                 // a campaign of one brand, e.g. "Exam season reels"
  id: string; brand_id: string; name: string;
  angle: string;                 // extra brief for this campaign ("exam season"); may be ""
  rules: Rules;
  stage: null | "ideas" | "script_test" | "rendering" | "video_test";   // null = idle
  next_batch_at: string | null;  // ISO, set when rules.weekly
  error: string | null;          // last failure in plain English, cleared when a batch starts
  created_at: string;
};

type Reaction = { persona: string; text: string; verdict: "stops" | "maybe" | "scrolls"; at: string | null };
// persona like "Student, 20". at = "0:02" for video tests, null for script tests

type Test = { score: number; reactions: Reaction[]; source: "brox" | "simulated" };

type Render = { status: "running" | "done" | "failed"; video_url: string | null; error: string | null; duration?: number; phase?: "queued" | "generating" | "finalizing" };

type Idea = {
  id: string; project_id: string;
  hook: string; concept: string; caption: string;
  word: string | null;           // the seed word
  script_test: Test | null;
  render: Render | null;
  video_test: Test | null;
  autoReady?: boolean;
  revisions?: {hook: string; prompt: string; caption: string; change: string; script: number | null; score: number | null; url: string | null; duration?: number | null; feedback: Test | null}[];
  decision: null | "post_ready" | "sent_back";
  created_at: string;
};

type Step = { label: string; done: boolean };     // a checklist line in an assistant message
type Message = {
  id: string; role: "user" | "assistant";
  text: string;                  // plain text, **bold** allowed
  steps: Step[];                 // live-updated while a batch it started runs
  created_at: string;
};

type Draft = { name: string; url: string | null; brief: string; words: string[]; summary: string };
```

Pipeline sections in the UI are derived, not stored:
Ideas = all · Passed = script_test.score >= render_above · Rendering = render.status running ·
An LLM estimate at or above post_above automatically sets post_ready unless the owner already decided. Manual decisions override this.
Feed = render done and decision == null.

## Endpoints
| Method | Path | Body | Returns |
|---|---|---|---|
| GET | /brands | | Brand[] with projects (sidebar) |
| POST | /drafts | `{text}` (a URL or a description) | `{reply: Message, draft: Draft}`. URL: Firecrawl + brief. Steps like "Read 5 pages of their site", "Wrote a first brief" |
| POST | /brands | `{draft: Draft, project_name}` | 201 Brand, with one project |
| POST | /brands/{id}/projects | `{name, angle}` | 201 Project |
| GET | /projects/{id} | | Project |
| PATCH | /projects/{id} | `{rules?: Partial<Rules>, name?, angle?}` | Project |
| GET | /projects/{id}/messages | | Message[] oldest first |
| POST | /projects/{id}/messages | `{text}` | Message[] (the user's + the assistant's reply). The agent may start a batch or change rules |
| POST | /projects/{id}/batch | | 202 Project (stage "ideas"). 409 if one is running |
| GET | /projects/{id}/ideas | | Idea[] newest first |
| POST | /ideas/{id}/improve | No body | Quality-checked, rescored Idea with revisions (no render) |
| PATCH | /ideas/{id} | `{decision}` | Idea |
| POST | /ideas/{id}/render | | Idea. Manual render of any idea (409 if running) |

The UI polls project, ideas and messages every 2s while `stage != null` or any render runs.
Errors: `{detail: string}` in plain English. A missing key names the key. Groq 429s are waited out, never shown as failures.

## Rules for both halves
- Smallest thing that works end to end. No caches, queues, retry layers, or config nobody changes.
- Never fake silently: Brox is labelled "simulated" until real access exists.
- Don't change this file. If it's wrong, say so in your final message and the director changes it.
