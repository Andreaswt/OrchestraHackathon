You are the FRONTEND builder for a hackathon web app. I'm the director Claude; I will review screenshots of your work and send it back if it isn't right.

Read /Users/andreastrolle/Documents/Repositories/OrchestraHackathon/CONTRACT.md first. It is the spec. Build `web/` to it. Another Claude is building the API in parallel, so it won't be running yet: put a tiny fake in web/ that returns realistic sample data with the exact contract shapes (Creia: single-serve creatine sticks, London, audience 18-30 students/commuters/gym-goers), switchable with NEXT_PUBLIC_API_URL unset = fake, set = real API. One small file, one switch.

Look: getenergy.com. Study it first (fetch the site, take screenshots with whatever browser tool you have). The owner said earlier mockups were "very complex" and didn't feel like Energy. Energy is: white/off-white, one calm sans font, very few colors, thin borders, rounded cards, a narrow left sidebar, generous space, almost no labels. If someone looks for 2 seconds they should get it. Beauty means removing.

Three surfaces, nothing more:
1. Projects: left sidebar lists projects + "New project". New project = one input that accepts a brief OR a URL (detect which), plus a name. Creating from a URL shows real progress while it scrapes.
2. Idea board: the project's main view. Cards appear one by one while generating (poll every 2s). Each card: hook big, concept small, the seed word as a quiet chip ("night bus"). Approve / reject. Approved cards get "Render"; when done the card shows the 9:16 video with the hook overlaid as on-screen text in CSS.
3. Audience test: one button "Test with audience" scores untested ideas; each card then shows the score and a pass/fail mark, quotes behind a click. Show `source` subtly so we never pass off LLM twins as Brox.
Board columns or filters (e.g. Ideas / Passed / Approved / Rendered) are your call; pick the simplest one that reads instantly.

Rules: Next.js App Router, TypeScript strict, Tailwind, no component library unless it clearly removes code. Nothing jumps or shifts while cards load. Buttons can't be double pressed while working. Works at 1440px and 390px wide.

Proof I want in your final message: screenshots (saved as files in docs/screens/, desktop and mobile, empty state and full state) and `npm run build` + `tsc` output with zero errors. Say what you didn't check.

Work only in web/ and docs/screens/. Commit nothing; I handle git.
