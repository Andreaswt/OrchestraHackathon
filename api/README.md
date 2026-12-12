# api

    cp .env.example .env      # add keys
    uv sync
    uv run uvicorn main:app --port 8000
    uv run pytest -q          # no keys or network needed

`main.py` endpoints (CONTRACT.md) · `db.py` SQLite · `harness.py` idea generation (the owner's pipeline, cut down)
· `website.py` URL -> brief + words · `audience.py` LLM panel · `render.py` fal video · `helpers.py` keys + LLM call.
The first generate loads the local embedding model (all-MiniLM-L6-v2, ~90 MB download if not cached).
