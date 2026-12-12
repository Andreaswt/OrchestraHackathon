Next task (director). This is the evidence for the pitch: "ask an LLM 50 times and you get 5 ideas; our harness gives you 40".

Build api/compare.py, a small CLI script (not an endpoint yet):
  uv run compare.py <brief.md or project id> --n 50
It runs N naive posts (same prompt and model as ../harness-research-engineer-takehome/naive.py) and N harness posts (harness.generate with empty memory), then counts distinct ideas for each by clustering in run order exactly as evaluate.py's cluster() does, with the same fitted threshold (find the value in that repo, don't invent one). Output: one JSON file in api/data/compare-<name>.json with both post lists, the distinct-idea curve for each (count after each post), and the final counts. Print a 3-line summary.

Reuse before writing: the owner already ran this on corner and night-bus. Read ../harness-research-engineer-takehome/runs/ and its evaluate.py output and tell me the real numbers it found (naive vs harness distinct ideas, at what N), quoted from the files, so we have a proven number for the slide even before keys arrive.

Proof: a test with faked LLM calls that shows identical posts count as 1 idea and very different posts count as N. Real run waits for OPENROUTER_API_KEY. Keep it under ~120 lines. Reply with test output and the quoted numbers.
