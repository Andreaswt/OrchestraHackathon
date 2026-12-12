# Reel Room

Run these commands in separate terminals from the repo root. Configure `api/.env` using `api/.env.example` first. ReelLab uses `OPENAI_API_KEY` with `gpt-6-luna` for writing, chat, and judging. URL imports use Firecrawl. Video renders spend fal credits.

```sh
cd api && uv sync && uv run uvicorn main:app --host 127.0.0.1 --port 8123
```

```sh
cd web && npm install && npm run dev
```

Open http://localhost:3000. The app uses the local API by default and stores projects in `api/data/reel-room.db`. Override the URL with `NEXT_PUBLIC_API_URL`. For an isolated sample session set `NEXT_PUBLIC_DEMO=1` before starting Next.

Open Rules from the project menu. New projects allow up to five paid renders per batch. Set the maximum to zero for scripts only. Manual rendering costs one clip per click. Weekly batches run while the API is online.

The LLM panel scores a script using five simulated personas. Each stop earns one point and each maybe earns half. After rendering, the optional retention estimate uses the hook, concept and caption. No video frames or real viewer data are analyzed. Improve script and Send back use feedback to write, check and rescore a revision while preserving prior versions. Rendering that revision is a separate action.

Run `cd api && uv run pytest -q` for offline tests. With the API running, `cd api && uv run smoke.py --count 1` creates a real project and uses OpenAI with rendering disabled.

See [the API contract](CONTRACT.md), [quality evaluation](docs/quality.md) and [rendering notes](docs/render.md).
