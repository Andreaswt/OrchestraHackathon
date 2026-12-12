Director review of the Groq run: excellent report, honest and measured. Committed. The render: I'm getting the owner to approve it, skip it.

The two problems you found are the product's core claim, so they come first. Fix the cause one level up, never special cases. Budget: Groq gives ~130 ideas/day on explore, so use small batches (6-8 ideas) and say how many tokens you used.

1. Sameness ("commute + sachet + iced water" every time, seed word barely matters). Diagnose before fixing: for one 8-idea batch print seed word -> explore line -> final hook+concept side by side, and find where the variety dies (explore, write, or the brief). My guesses to check, not to assume: the brief over-describes the ritual ("one sachet in a glass of iced water"), so the writer anchors on it; the writer sees several seeds at once and averages them; gpt-oss-20b with reasoning doesn't behave like a completion model, so explore lines are generic. Fix what the evidence points to. Prove it: distinct ideas (compare.py's clustering) and your own read of 8 ideas before vs after, pasted verbatim.

2. Gate let through "fizz" (Creia isn't fizzy), "before-after" (a must-not) and "better sleep" (health claim). Obvious check: write 6 deliberately bad posts (each breaks one must-not or invents a fact) and 4 good ones; the gate must drop all 6 and keep all 4. Fix the gate until it does. Model choice is yours.

3. Audience panel fails everything (0-40). Obvious check: 3 clearly strong reel ideas (write them like proven viral formats for this audience), 3 mediocre, 3 bad or off-brief. The panel must rank strong > mediocre > bad, strong ones should pass (>= 60), bad ones fail. Don't just lower the bar: fix the panel prompt so its scores mean something (e.g. each persona answers "would you stop scrolling in the first 2s, yes/maybe/no" and the score is the share of yes + half maybe). The contract v2 uses verdicts stops/maybe/scrolls, so line up with that.

4. URL brief: it invented @creiaofficial and copied the site's health claims. The brief writer must only state facts found on the pages, and must always add "no health claims, no before/after" to Must not. Check with one real creia.com run.

Keep tests green. Reply with the before/after evidence for each of the 4 points.

After that, CONTRACT.md has been rewritten to v2 (the owner's new mockups: chat agent, automatic batch pipeline, rules, feed). Read it, but don't build it until I send the go; the quality fixes come first.
