"""Render one idea to a short vertical video with fal. Prices and why this model: docs/render.md.
Called only from POST /ideas/{id}/render, one clip per call: never in a loop."""

from __future__ import annotations

from typing import Any

from helpers import key

MODEL = "fal-ai/pixverse/v6/text-to-video"
ARGS = {"aspect_ratio": "9:16", "duration": 5, "resolution": "540p", "generate_audio_switch": False}
# $0.035/s at 540p without audio (fal model page, Dec 2026) -> 5 s = $0.175 per clip


def fal_run(prompt: str) -> dict[str, Any]:
    """The network boundary: submit, wait for the result, return fal's JSON."""
    import fal_client

    client = fal_client.SyncClient(key=key("FAL_KEY"), default_timeout=300)
    return client.subscribe(MODEL, arguments={"prompt": prompt, **ARGS}, client_timeout=600)  # type: ignore[return-value]


def render(concept: str) -> str:
    """The idea's concept in, a video URL out."""
    result = fal_run(concept[:2000])
    url = (result.get("video") or {}).get("url")
    if not url:
        raise RuntimeError(f"fal returned no video URL: {str(result)[:200]}")
    return url
