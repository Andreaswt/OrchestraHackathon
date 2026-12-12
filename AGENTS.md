# Reel Room handoff · 12 Dec 2026

Keep replies and context reads economical. Work directly in Codex. Prioritize recent owner requests over worker briefs. Verify the running demo before claiming success.

Build a simple Energy-style web workspace for small brands, with Creia as demo. Users manage projects, chat with assistants and review reels tested against an audience. Use Groq. Keep simulated panel results clearly labelled. See CONTRACT.md for v2 data and batch flow. The README and older briefs describe parts of v1.

## Owner's latest design
Read docs/design/grid.png for the main view. Keep the light dotted project and assistant sidebar, persistent chat with progress and bottom composer, and wide results pane. Use six large portrait tiles across at reference width, short captions, coloured score dots, version badges, hover preview and All / Ready / Improving counts. Counts are examples.
Use detail.png for a centred popup over the faded results pane only. Keep chat usable. Use versions.png for multiple versions, with newest large, older playable thumbnails, scores, change rationale, seed, prompt, twin feedback, readiness controls and full recipe. Prefer grid.png density over detail.png's tiny background tiles. Ignore screenshot viewer chrome. Earlier A-B and C images cover other flows. Avoid adding dashboard clutter.

## Current integration
The v2 backend and quality work are combined in the main working tree. Live API on 8123, preview on 3123. Avoid interrupting owner servers on 3000/8000. Demo only with NEXT_PUBLIC_DEMO=1. See README.md for paid rendering and judge behavior. Preserve the live SQLite database. Never copy secrets from transcripts.
