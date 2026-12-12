# Brox: what exists, and what the app does instead

**Short version:** Brox has no public or self-serve API. The audience test is therefore an LLM panel
(`api/audience.py`), and every score it produces says `source: "llm"`. Nothing in the app claims to be Brox.

## What I found (checked 2026-12-12)
- **https://brox.ai**: no API, developer or pricing link. The only ways in are "Schedule a demo" and email
  **humans@brox.ai**. Quote: "Contact us and we'll set up a call ... We'll also explain how we build our digital
  twins, why you can trust them, how to deploy them, how much it costs (it's a lot) ..."
  There's a "Login" link to **https://app.brox.ai** (the web product, "Ask Brox").
- **https://brox.ai/faq**: "Ask Brox is the self-service platform for running natural-language research against
  your twins. You ask a question in plain language and get a dashboard with metrics and Decision Drivers in under
  15 minutes." It says "30,000+ active digital twins across the US, UK, Japan and Turkey", used by "around 20
  enterprise clients". (Press in 2026, e.g. VentureBeat, says 60,000.) The UK is covered, which suits Creia.
- **404s**: brox.ai/api, /developers, /pricing, /contact, and api.brox.ai. **docs.brox.ai** doesn't resolve.
- Web search turned up press coverage only, no API docs. Results for "digital twins API" are for neuroflash,
  a different company.

## To get real Brox scores at the event
1. Ask the Brox people there (or email humans@brox.ai) for API access, or at least a hackathon login to
   app.brox.ai, and a UK 18-35 panel.
2. If they give you an API: send me (or the next builder) the base URL, auth header and one example request and
   response. It drops into `api/audience.py`: replace `personas()` + `react()` with one call per idea that returns
   a score and 2-4 quotes, set `source: "brox"`, and read `BROX_API_KEY` (already in `.env.example`).
   The contract's `Audience` shape doesn't change.
3. If they only give you the web app: run the top ideas through Ask Brox by hand for the demo, and say so on
   stage. Don't label LLM scores as Brox.

## The LLM panel used meanwhile
One call builds 5 personas from the brief's **Audience** line (spread across the range, one sceptic). Then, per
idea, one call has all 5 react in their own voice: would they watch to the end, would they share, one sentence.
`score` = % of the 5 who'd watch to the end or share; `pass` at >= 60 (3 of 5). Quotes: up to 2 yes + 2 no.
The same panel judges every idea in a batch. Model: `openai/gpt-oss-120b` on Groq (free tier, ~1.2K tokens per idea).
Caveat: an LLM panel is a sanity filter, not audience research. That gap is exactly what Brox claims to close.
