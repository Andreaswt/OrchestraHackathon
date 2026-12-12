# Groq: models, limits, and what a batch costs

All LLM calls go through `api/helpers.py` to Groq (`https://api.groq.com/openai/v1`, key `GROQ_API_KEY`).

## Models (from `GET /v1/models` with our key, 2026-12-12)
Chat models available: `openai/gpt-oss-20b`, `openai/gpt-oss-120b`, `qwen/qwen3.8-27b`, `openai/gpt-oss-safeguard-20b`,
`allam-2-7b`. Structured outputs with `strict: true` (constrained decoding) work on gpt-oss-20b, gpt-oss-120b and
qwen3.8-27b (https://console.groq.com/docs/structured-outputs). We use strict json_schema everywhere.

| role | model | why |
|---|---|---|
| explore (rough seed) | `openai/gpt-oss-20b` | small and fast; ~0.4 s a call |
| write, URL brief, audience panel, compare's naive | `openai/gpt-oss-120b` | the strongest model on the list |
| gate | `qwen/qwen3.8-27b` | strong enough, and a separate per-minute budget |

**Each model has its own rate limit**, so spreading the roles over three models triples the per-minute budget.
gpt-oss models run with `reasoning_effort: "low"`: their reasoning tokens count against the token budget.

## Limits for this key
From the response headers (`x-ratelimit-limit-*`), the same for all three models:
**1,000 requests per day, 8,000 tokens per minute** (per model).
https://console.groq.com/docs/rate-limits lists the same 30 RPM / 1K RPD / 8K TPM, plus **200K tokens per day**
(not in the headers). The models page's "250K TPM" is for a paid plan; it doesn't apply to this key.

## 429s
`helpers.chat` waits out every 429 for as long as `retry-after` says (5 s if missing), then retries, forever,
as long as a single wait is ≤ 120 s. A longer wait means the **daily** budget is gone: the job then fails with
"Groq's daily limit for <model> is used up; it frees up in about N minutes." (shown as Project.error).

## Measured (2026-12-12, creia.md brief, empty memory)
**10-idea batch:** 46 s, 4.6 s per idea, **13 ideas/min**.

| model | calls | tokens (in / out) | rate during the batch | waited on 429s |
|---|---|---|---|---|
| gpt-oss-20b (explore) | 24 | 15,323 (13,010 / 2,313) | 20,149 tokens/min | 0 s |
| gpt-oss-120b (write) | 8 | 11,860 (9,683 / 2,177) | 15,595 tokens/min | 0 s |
| qwen3.8-27b (gate) | 8 | 7,965 (6,446 / 1,519) | 10,474 tokens/min | 22 s |

So a 10-idea batch does **not** fit inside 8K tokens/min on paper: it bursts to 1.3–2.5× that for under a
minute. Groq let the gpt-oss models burst without a 429; qwen was throttled and waited 22 s in total. A second
batch straight after the first will wait longer.

**Audience test, 4 ideas:** 5 calls (1 panel + 4 ideas), about 5.8K tokens on gpt-oss-120b.
**Smoke tests:** brief path 113 s (4 ideas + audience, while the panel still ran on qwen, which waited out many
429s); URL path 36 s (Firecrawl 2 pages + brief + 4 ideas + audience, panel on gpt-oss-120b).

## Daily budget
At ~15K tokens per 10 ideas on gpt-oss-20b, **200K tokens/day ≈ 130 ideas a day** before explore runs out (and
less after today's testing). `compare.py --n 50` costs about 75K tokens on gpt-oss-20b plus 50 naive calls on
gpt-oss-120b: run it once, not on stage.
