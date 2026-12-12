# Reels agent

Brief or URL in, a board of reel ideas out: tested on an audience panel, rendered to 9:16 video when approved.
Spec: [CONTRACT.md](CONTRACT.md).

```bash
# 1. API on :8000 (keys: cp api/.env.example api/.env, then fill it in)
cd api && uv sync && uv run uvicorn main:app --port 8000

# 2. Web on :3000, talking to the real API (leave NEXT_PUBLIC_API_URL unset for fake data)
cd web && npm install && NEXT_PUBLIC_API_URL=http://localhost:8000 npm run dev

# 3. Naive vs harness: distinct ideas in 50 posts each  ->  api/data/compare-creia.json
cd api && uv run compare.py briefs/creia.md --n 50
```

Checks: `cd api && uv run pytest -q` (no keys needed) · `uv run smoke.py [--url]` runs the real path against
the running API: a project, 4 ideas and an audience test, no render.
Docs: [docs/groq.md](docs/groq.md) (models, rate limits, cost of a batch) · [docs/render.md](docs/render.md) (model, cost per clip) · [docs/brox.md](docs/brox.md) (why scores say "llm").
