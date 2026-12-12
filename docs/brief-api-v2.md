Director review of web v2: it matches the mockups very closely, committed as fb7c41c. Small fixes later, not now:
the Feed caption handle should be @drinkcreia, and the Ideas row cuts off its 5th card at the panel edge (show 4 + a "+8" chip instead).

Your next job is the BACKEND for v2, because you know exactly what the UI needs. The other Claude is in the main checkout fixing idea quality in api/harness.py, api/audience.py, api/website.py and api/helpers.py: do NOT edit those four files.

Work in your own git worktree so you don't collide:
  git worktree add ../OrchestraHackathon-v2 -b api-v2 fb7c41c
Build CONTRACT.md v2 in api/ there: new db schema (brands, projects with rules/stage/next_batch_at, ideas with script_test/render/video_test/decision, messages), all v2 endpoints, delete v1 endpoints and code that v2 replaces.
- Batch pipeline (one function, background thread): generate (harness.generate, seeds per rules.seeds) -> script test all -> render top ideas >= render_above, max max_renders -> video test if test_videos. Update project.stage and the assistant message's steps as it goes. Audience calls: use audience.py as it is (wrap it; its output shape will change slightly when quality fixes land, so adapt in one small place). Reaction verdicts stops/maybe/scrolls, source "simulated".
- Video test = same simulated panel judging hook+concept as a finished reel, with "at" timestamps. Keep it tiny.
- Chat agent: Groq tool calling (openai/gpt-oss-120b) with tools start_batch, set_rules(partial), and the current project state (rules, top ideas with scores and reactions) in the system prompt so it can answer "why did X win". One call per user message plus tool execution; reply is short and plain.
- /drafts: website.brief_from_url for URLs (steps "Read N pages of their site", "Pulled N seed words", "Wrote a first brief"), or one LLM call that turns a description into a brief. Summary 1-2 sentences.
- weekly: a tiny loop thread that starts due batches (Monday 09:00 local) and sets next_batch_at.
- Wire web/ to the real API (NEXT_PUBLIC_API_URL) and check the real thing in a browser on port 3100 (web) + 8100 (api). Never ports 3000/8000: the owner is testing there.
Budget: Groq free tier is ~130 ideas/day and the owner is using it too. Use batches of 4 ideas with max_renders 0 while developing; fake the network in tests. One real end-to-end batch with ONE render at the end (fal, about $0.18) is approved; if your permission check blocks it, skip it and tell me.

Proof: tests green, a real end-to-end batch run through the UI with screenshots (chat steps ticking, pipeline filled, feed), and the real chat agent changing a rule from "only render the really strong ones, max 3". Commit on branch api-v2 when done (you may commit there); I'll merge.
