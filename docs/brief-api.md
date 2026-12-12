You are the BACKEND builder for a hackathon web app. I'm the director Claude; I will review your work and send it back if it isn't right, so prove things work rather than claim it.

Read /Users/andreastrolle/Documents/Repositories/OrchestraHackathon/CONTRACT.md first. It is the spec. Build `api/` exactly to it.

Starting material already in api/: harness.py + helpers.py + vocab/ + briefs/ (the owner's own creativity pipeline, copied from ../harness-research-engineer-takehome; read its README there). Reuse the harness logic (explore with word+stem, embedding memory, write, gate). Don't rewrite its prompts. Do strip what the app doesn't need (CLI args, experiment variants, keyword seeds, the trace-log matching hack, spend check): aim for a much smaller module with a function like `generate(brief, words, existing_ideas, count) -> yields ideas`. When `words` is non-empty, mix ~70% project words with ~30% random nouns.

Tasks, in order. Finish and test each before the next:
1. FastAPI app + SQLite (plain sqlite3, two tables) + the endpoints. Use uv (pyproject.toml). CORS for localhost:3000.
2. Generation via the harness in a background thread, writing each accepted idea to the DB as it's made (so the UI sees cards appear one by one).
3. URL projects: Firecrawl (scrape homepage + up to ~4 linked pages), then one LLM call writes the brief (same format as api/briefs/corner.md) and returns 40-80 concrete, filmable nouns from the site as `words`.
4. Audience test: research Brox (https://brox.ai or search) for a real API. If you can find and use one, use it (source "brox"). If not, implement it as an LLM panel of 5 personas built from the brief's audience (source "llm") and write exactly what you found about Brox in docs/brox.md so the owner can get access at the event.
5. Render: fal text-to-video, 9:16, short (~5s), a fast cheap model. Prompt = the idea's concept. Background thread, writes render back to the idea. Check prices; log the model and cost per clip in docs/render.md. The owner has limited credits: never render in a loop, only when the endpoint is called.

Keys: put them in api/.env. Right now NONE are set. Write api/.env.example. Build and unit-test everything you can without keys (fake the network at the boundary in tests only, never in app code). The moment the owner drops keys in, everything must work.

Proof I want in your final message: the exact curl commands you ran and their real output, test output, what you could NOT test and why, and anything in CONTRACT.md you think is wrong. Keep the code small and typed; no layers for problems we don't have.

Work only in api/ and docs/. Another Claude is building web/ in parallel. Commit nothing; I handle git.
