Director: new direction from the owner. Redesign web/ to match the owner's mockups, which are now the design:
  docs/design/A-B-chat-pipeline-detail-rules.png  (top-left: new project chat; top-right: pipeline; bottom-left: idea detail; bottom-right: rules)
  docs/design/C-feed.png                          (feed)
Open both images and study them closely first. Then read CONTRACT.md (rewritten, v2). Build to it.

Layout (three columns, like the mockups and getenergy):
- Left sidebar: workspace "Reel Room", "+ New project", Projects = brands with their campaigns nested under them (with "2m"-style relative times), then "Your Assistants": Inspiration fetcher, Audience tester, Reel renderer. Each assistant shows a small live dot while its stage runs (ideas -> Inspiration fetcher, script_test/video_test -> Audience tester, rendering -> Reel renderer). No "+ Add assistant", no search icon.
- Middle: the chat with the current project. User messages right in a soft blue pill, assistant messages as cards labelled with the brand name, with a checklist of steps (green check = done, empty circle = running). Composer at the bottom: "Ask for changes...", a "Seeds: brand + wild" dropdown that sets rules.seeds, and a round send button.
- Right panel: tabs Pipeline / Feed / Rules, with a status at top right ("Running · rendering" while stage != null, "Next batch Mon 9:00" when weekly, otherwise nothing).
  - Pipeline: sections Ideas / Passed audience test / Rendering / Ready to post, derived exactly as CONTRACT.md says. Small cards with score %. Rendering and ready cards are 9:16 tiles. Clicking any idea opens the idea detail (mockup bottom-left) in the panel, with a back link: hook, concept, seed chip, script score and video score, and "What the audience said" rows (persona, quote, Stops/Maybe/Scrolls). Leave out the "Style: Pano" chip.
  - Feed: the phone player (mockup C) for reels with decision null, the hook overlaid, caption at the bottom, reactions with timestamps to the right, "1 of N", Send back / Mark post-ready.
  - Rules: exactly the Rules fields, grouped Audience / Auto-approve / Schedule like the mockup. Editing calls PATCH.
- New project: the chat in mockup A. The assistant asks "Who are we making reels for? Paste their website or just tell me about the brand." The answer goes to POST /drafts; show its steps and summary, then "Create project" and "Change something" (Change something = keep chatting; send another /drafts with the extra text appended).
- "simulated" label on every audience score while Brox is mocked, small and quiet.

Update web/lib/fake.ts to the v2 shapes. The fake must play the whole loop on its own so the UI can be shown without the API: a batch moves through ideas -> script_test -> rendering -> video_test over ~20s, cards appear one by one, the assistant message's steps tick off live. The fake chat can answer from a few canned patterns; the real agent comes from the API.

Keep what was good: calm, aligned, equal-size tiles, nothing jumps, buttons can't be double pressed. Delete code from v1 that v2 no longer needs; don't keep two versions.

Proof: screenshots in docs/screens/v2/ matching each mockup panel (new project chat, pipeline mid-batch, idea detail, rules, feed) at 1440 wide, plus one at 390 wide (on mobile: chat full screen, the right panel behind a button). tsc + lint + build with zero errors. Put each of your screenshots side by side with the mockup panel in your head and list the differences you kept on purpose.
