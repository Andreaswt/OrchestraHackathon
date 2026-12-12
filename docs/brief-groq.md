Next task (director). Keys are now in api/.env: GROQ_API_KEY, FIRECRAWL_API_KEY, FAL_KEY. The owner is using Groq (free tier) instead of OpenRouter. Brox stays mocked (the llm panel) for now.

1. Switch every LLM call to Groq (OpenAI-compatible, https://api.groq.com/openai/v1). One place: helpers.py. Remove OpenRouter everywhere (key checks, error messages, README, .env.example, compare.py, smoke.py). Pick models from Groq's CURRENT model list (check the docs/API, don't guess): a small fast one for explore, a strong one for write/gate/audience/brief. Check which models support JSON schema / structured output on Groq and use what works; the harness depends on it.
2. Groq free tier has tight rate limits (requests and tokens per minute, per day). Look up the real limits for the models you pick and write them in docs/groq.md. A 429 must be waited out (respect retry-after), not turned into a failed job, because on stage a failed job is worse than a slow one.
3. PROVE it with real calls: run the API, then `uv run smoke.py` (brief) and `uv run smoke.py --url` (Firecrawl on creia.com). Measure: seconds per idea, ideas per minute, how many calls and tokens a 10-idea batch uses, and whether a 10-idea batch fits inside the per-minute limits. Paste real output, and paste 5 of the generated Creia ideas verbatim so I can judge quality.
4. Render exactly ONE test clip with fal (about $0.18, approved) on the best idea, and give me the video URL and the real cost/time.
5. Do NOT run compare.py at 50 yet (it would burn the free daily quota); run it at --n 6 only to show it works.

Reply with the numbers, the 5 ideas, the video URL, and anything that looks risky for a live demo.
