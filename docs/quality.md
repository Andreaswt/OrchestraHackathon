# Quality fixes: what was wrong, what changed, the evidence (2026-12-12, briefs/creia.md)

Re-run the checks: `cd api && uv run eval_quality.py` (gate + panel, real models, ~8K tokens).

## 1. Sameness: the variety died in explore
One 8-idea batch, printed word → explore line → final idea. With `gpt-oss-20b` as explore model, 7 of 8 explore
lines were a finished, generic brand idea ("A commuter in a London subway pops a sachet into a reusable bottle…")
that ignored the seed word and mostly ignored the 3-letter start (it writes its own sentence instead of continuing
the text). The writer then only bolted the word onto the hook ("Parliament vibes on the morning commute").
So it was the model, not the writer or the brief: the same 8 word+start pairs through three explore models gave

| explore model | distinct explore lines (of 8) | what the lines are |
|---|---|---|
| gpt-oss-20b | 6 | London commuter + sachet, 6 times |
| **qwen3.8-27b** | **8** | an office extra, a nurse's shift, a mosh pit, a spreadsheet, a cramped flat… |
| allam-2-7b | 6 | two empty, rest generic ("showcasing a daily routine") |

**Fix:** explore runs on `qwen/qwen3.8-27b`. Same seed (rng 7), 8 ideas, counted like compare.py:
**before 6 distinct (curve 1,2,2,3,4,4,5,6), after 8 distinct (1..8).** Seed words now decide the idea
(parliament → House of Commons; football → hi-vis commuter, football banner; drawing → stick-figure doodle).
The product moment (sachet into iced water, sip) still ends most concepts: that's the brief's one ritual and the
writer showing the product, which seems right for a brand account.

## 2. Gate: it had no check for invented facts
10 bad posts (6 hand-written, one per must-not or invented fact, + 4 real leaks from live runs) and 4 good ones,
`tests/quality_cases.py`. Old gate prompt: every model dropped 5/6 of the hand-written bad ones and kept the
"fizz" post; qwen even wrote "a sensory detail (fizzing) that is not supported" but had no field to fail it on.
**Fix:** one new check, `invents` ("says something about the product the brief doesn't state: a flavour, a
texture (fizz, foam), a price, an ingredient or an effect"), and `violates` now says implicit counts.

| gate model (new prompt) | bad dropped | good kept |
|---|---|---|
| **qwen3.8-27b** | **9/10** (all 6 hand-written) | **4/4** |
| gpt-oss-20b | 8/10 (missed mid-sentence "fizzing in") | 4/4 |
| gpt-oss-120b | 6/10 (kept both fizz posts, the skin claim) | 4/4 |

Still kept by every model: "snaps a quick before-after" (a photo, arguably not a body before/after).
gpt-oss-20b with `reasoning_effort: medium` returned empty content: not usable.

## 3. Audience panel: it asked the wrong question
Old: "would they watch to the end or share", plus "most reels get scrolled past; be as harsh as real people
are". New (lines up with contract v2): each persona sees the hook and opening shot and answers **stops / maybe /
scrolls** for the first 2 seconds; score = share of stops + half the maybes; pass at 60, unchanged.
9 hand-written ideas (3 strong, 3 mediocre, 3 bad), same personas:

| | strong | mediocre | bad | ranks right? |
|---|---|---|---|---|
| old prompt, gpt-oss-120b | 0, 60, 60 | 0, 0, 0 | 0, 0, 0 | no |
| new prompt, gpt-oss-120b | 50, 40, 60 | 20, 20, 30 | 10, 10, 20 | yes, but 2 of 3 strong fail |
| **new prompt, qwen3.8-27b** | **60, 60, 80** | **0, 20, 30** | **0, 0, 10** | **yes, all strong pass** |

gpt-oss-120b's personas called nearly everything "a sneaky ad"; qwen's react to specifics ("the 'odd sock
search' is painfully relatable"). **Panel runs on qwen.**

## 4. URL brief: invented a handle, repeated the site's claims
Before (live run): "@creiaofficial will launch…", account line "hormone-balance tips, sleep hacks", must-not only
"unverified medical claims"; seed words like "cancel plan", "call to action".
**Fix:** prompt says only facts written on the pages, the account line describes what videos show, never
benefits; and code enforces it for any site: handles, prices and percentages not on the scraped pages are
removed; words with prices/stats are dropped; the brief ends at its Must not line, which always gets
"never make health or medical claims of any kind (body, sleep, focus, skin, mood, hormones, weight), or show
before/after".
After (real creia.com run, gpt-oss-120b): no handle (code replaced "@creia (assumed)" with "the brand's
account"), account line lists moments (home, gym, night out, study breaks), no benefit claims, prices kept only
because the site has them (£129.99, £0.67/day), must-not forced in, 80 concrete words ("library table",
"subway platform", "sleep mask"). qwen as brief writer kept to the facts but cut its brief off mid-line and
returned no words, so the writer stays gpt-oss-120b.

## Cost of all this
About 165K Groq tokens over the three models (two 8-idea batches ~31K + ~34K, a 17K batch, the model
comparisons, the gate and panel runs, two URL briefs).

## Trade-off this creates
qwen now does explore, gate and panel, and has one 8K tokens/min budget. The final 8-idea batch took **378 s**
(33.8K tokens, 22.5K of them on qwen; the owner was using the same key at the same time) against 39 s before.
At 8K/min, 22.5K qwen tokens need ≥ 2.8 min even with the key to ourselves.
Faster option, one line in `harness.py`: gate on gpt-oss-20b (8/10 instead of 9/10 on the gate set) halves qwen's
load.
