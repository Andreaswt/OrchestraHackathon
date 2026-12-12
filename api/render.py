"""Render one idea to a short vertical video with fal. Prices and why this model: docs/render.md.
One clip per call, through manual rendering or a capped project batch."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any, Literal

from helpers import key

MODEL = "alibaba/wan-3.0/text-to-video"
ONE_SECOND_MODEL = "fal-ai/pixverse/v6/text-to-video"
DEFAULT_DURATION = 15
MIN_DURATION = 1
MAX_DURATION = 15
RenderPhase = Literal["queued", "generating", "finalizing"]


def fal_run(prompt: str, duration: int, on_phase: Callable[[RenderPhase], None] | None = None) -> dict[str, Any]:
    """The network boundary: submit, wait for the result, return fal's JSON."""
    import fal_client

    client = fal_client.SyncClient(key=key("FAL_KEY"), default_timeout=300)
    args = {"prompt": prompt, "duration": duration, "aspect_ratio": "9:16"}
    if duration == MIN_DURATION:
        args.update(prompt=prompt.encode("utf-8")[:2048].decode("utf-8", errors="ignore"),
                    resolution="720p", generate_audio_switch=True)
        model = ONE_SECOND_MODEL
    else:
        args.update(resolution="1080p", audio=True, enable_thinking=duration >= 10)
        model = MODEL
    def on_queue_update(status: fal_client.Status) -> None:
        if on_phase is None:
            return
        if isinstance(status, fal_client.Queued):
            on_phase("queued")
        elif isinstance(status, fal_client.InProgress):
            on_phase("generating")
        elif isinstance(status, fal_client.Completed):
            on_phase("finalizing")

    return client.subscribe(model, arguments=args, client_timeout=600,
                            on_queue_update=on_queue_update if on_phase else None)  # type: ignore[return-value]


def pacing_for(duration: int) -> str:
    if duration < 10:
        return "Open on one clear action and resolve it in the same shot."
    return (f"0–2s: start on the strongest visible action. 2–{duration - 3}s: develop one situation, "
            f"using a relevant detail or reaction. {duration - 3}–{duration}s: land the payoff and let it register.")


def prompt_for(idea: dict[str, Any], duration: int = DEFAULT_DURATION) -> str:
    return (
        f"Make a {duration}-second vertical social reel with believable phone footage.\n"
        f"Opening hook as creative direction (no on-screen text): {idea['hook']}\n"
        f"Scene: {idea['concept']}\n"
        f"Timing: {pacing_for(duration)}\n"
        "Keep the cast, wardrobe, location, lighting and product appearance consistent. "
        "Cut only when a new angle helps explain the action. Keep product handling and reactions natural. "
        "Use room tone and sounds synced to visible action. Include brief dialogue only if specified. "
        "Keep product effects physically realistic and avoid invented claims. "
        "Leave generated captions, logos and watermarks off-screen."
    )


def render(concept: str, duration: int = DEFAULT_DURATION, *, on_phase: Callable[[RenderPhase], None] | None = None) -> str:
    """The idea's concept in, a video URL out."""
    result = fal_run(concept, duration, on_phase)
    url = (result.get("video") or {}).get("url")
    if not url:
        raise RuntimeError(f"fal returned no video URL: {str(result)[:200]}")
    return url
