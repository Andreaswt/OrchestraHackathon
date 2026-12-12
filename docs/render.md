# Render: model and cost per clip

**Model:** `fal-ai/pixverse/v6/text-to-video` (PixVerse V6 on fal), in `api/render.py`.
**Settings:** `aspect_ratio: "9:16"`, `duration: 5`, `resolution: "540p"`, no audio. Prompt = the idea's concept.
**Cost per clip: $0.175** (5 s × $0.035/s).

## Prices (fal model page, read 2026-12-12)
https://fal.ai/models/fal-ai/pixverse/v6/text-to-video: "Billing is calculated per second of video generated.
Rates without audio / with audio are 360p: $0.025 / $0.035; 540p: $0.035 / $0.045; 720p: $0.045 / $0.060;
1080p: $0.090 / $0.115."

| resolution | per 5 s clip, no audio |
|---|---|
| 360p | $0.125 |
| **540p (used)** | **$0.175** |
| 720p | $0.225 |
| 1080p | $0.45 |

**Discrepancy:** https://fal.ai/pricing.md lists the same model at "$0.005 per seconds" ($0.025 per clip).
I budgeted with the higher model-page price. After the first real render, check the fal dashboard
(Billing → Usage) and correct this file.

## Why this model
- One of the cheapest text-to-video models on fal, and one of the few whose 9:16 and 5 s support I could
  verify on the model page (aspect_ratio enum includes "9:16"; duration 1-15 s).
- Cheaper on the pricing page: `minimax/h3-max-turbo/text-to-video` at $0.025/s ($0.125 per 5 s, the same as
  PixVerse 360p). I couldn't verify its 9:16 support, so I didn't pick it.
- To change it: `MODEL` and `ARGS` in `api/render.py`. 360p saves $0.05 per clip but looks rough on a phone; 720p adds $0.05.

## Spend guard
A render runs only when `POST /ideas/{id}/render` is called, for one approved idea, and never while that idea is
already rendering (checked atomically in SQL, so a double click can't pay twice). There are no retries:
a failed render is shown on the card and costs at most one clip. 10 demo renders ≈ $1.75.

## Log
| date | idea | model | res | cost | result |
|---|---|---|---|---|---|
| (none yet: no FAL_KEY during the build) | | | | | |
