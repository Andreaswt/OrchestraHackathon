// In-browser stand-in for the API, only used with NEXT_PUBLIC_DEMO=1.
// Same shapes as CONTRACT.md v2. It plays the whole loop on its own:
// ideas -> script_test -> rendering -> video_test in ~20s, ticking off the steps of the
// chat message that started it. The chat answers from a few canned patterns.
// Failure path you can trigger: the "rain" idea's batch render fails (manual Render then works).
// State lives in sessionStorage; a reload mid-batch leaves that batch stuck (timers die).
import type { Api, ProjectPatch } from "./api";
import type { Brand, Draft, Idea, Message, Project, Reaction, Rules, Test } from "./types";

type StoredBrand = Omit<Brand, "projects">;
type StoredMessage = Message & { project_id: string };
type State = { brands: StoredBrand[]; projects: Project[]; ideas: Idea[]; messages: StoredMessage[] };

const KEY = "reel-room-fake";
const wait = (ms: number) => new Promise((r) => setTimeout(r, ms));
const uid = () => Math.random().toString(36).slice(2, 10);
const iso = (msAgo = 0) => new Date(Date.now() - msAgo).toISOString();
const copy = <T,>(x: T): T => JSON.parse(JSON.stringify(x)) as T;
const MIN = 60_000;
const DAY = 24 * 60 * MIN;

function requestedDuration(text: string) {
  const match = text.match(/^(?:please\s+)?(?:(?:make (?:it|them|the videos?)|use|set (?:the )?(?:video )?length to)\s+)?(-?\d+(?:\.\d+)?)\s*(?:seconds?|secs?|s)(?:\s+(?:each|per video|instead|please))*[.!?]?$/i)
    ?? text.match(/\b(\d+)[ -]+second(?:s per video| videos?\b| drafts?\b)/i);
  if (!match) return undefined;
  const seconds = Number(match[1]);
  if (!Number.isInteger(seconds) || seconds < 1 || seconds > 15) {
    throw new Error("Choose a whole video length between 1 and 15 seconds.");
  }
  return seconds;
}

const RULES: Rules = {
  seeds: "brand+wild",
  ideas_per_batch: 12,
  render_above: 70,
  max_renders: 5,
  video_duration: 15,
  test_videos: true,
  post_above: 75,
  weekly: false,
};

const CREIA_BRIEF = `# Brief: Creia (single-serve creatine)

**Client:** Creia, single-serve creatine sticks. One stick, one glass of water. London.
**Audience:** UK, 18-30. Students, commuters, gym-goers.
**Must not:** make health claims or body-shame.`;

const CREIA_WORDS = ["night bus", "library", "keys", "flatmate", "kettle", "revision", "choir", "ferry", "umbrella", "grandad", "rain", "oyster card"];

function newProject(brand_id: string, name: string, angle: string, ago: number): Project {
  return { id: uid(), brand_id, name, angle, rules: { ...RULES }, stage: null, next_batch_at: null, error: null, created_at: iso(ago) };
}

function seed(): State {
  const creia: StoredBrand = { id: uid(), name: "Creia", url: "https://creia.com", brief: CREIA_BRIEF, words: CREIA_WORDS, created_at: iso(3 * DAY) };
  const ted: StoredBrand = { id: uid(), name: "PerfectTed", url: null, brief: "# Brief: PerfectTed (matcha energy drinks)", words: [], created_at: iso(3 * DAY) };
  const ramen: StoredBrand = { id: uid(), name: "Ramen Club", url: null, brief: "# Brief: Ramen Club (ramen bar, Soho)", words: [], created_at: iso(7 * DAY) };
  return {
    brands: [creia, ted, ramen],
    projects: [
      { ...newProject(creia.id, "Exam season reels", "Exam season", 2 * MIN), id: "exam-season" },
      newProject(creia.id, "Commuter angle", "commuters", DAY),
      newProject(ted.id, "Summer launch", "", 3 * DAY),
      newProject(ramen.id, "Late night menu", "", 7 * DAY),
    ],
    ideas: sampleReels(),
    messages: [
      { ...assistant("exam-season", "Make 500 reels for the exam season push."), role: "user" },
      assistant("exam-season", "Done. 500 videos made and tested. 212 are ready.", [
        { label: "Wrote 1,400 ideas, kept 500", done: true },
        { label: "Rendered and tested on 20 twins", done: true },
      ]),
    ],
  };
}

function save(s: State) {
  sessionStorage.setItem(KEY, JSON.stringify(s));
}
function load(): State {
  const raw = sessionStorage.getItem(KEY);
  if (raw) {
    const state = JSON.parse(raw) as State;
    for (const project of state.projects) project.rules.video_duration ??= RULES.video_duration;
    if (!state.projects.some(p => p.id === "exam-season")) {
      const demo = seed();
      const old = state.projects.find(p => p.name === "Exam season reels");
      if (old && ![...state.messages, ...state.ideas].some(i => i.project_id === old.id)) old.id = "exam-season";
      else state.projects.push({...demo.projects[0], brand_id: old?.brand_id ?? state.brands[0].id});
      state.ideas.push(...demo.ideas);
      state.messages.push(...demo.messages);
      save(state);
    }
    return state;
  }
  const s = seed();
  save(s);
  return s;
}
function mutate<T>(fn: (s: State) => T): T {
  const s = load();
  const out = fn(s);
  save(s);
  return out;
}
function findProject(s: State, id: string) {
  const p = s.projects.find((x) => x.id === id);
  if (!p) throw new Error("Project not found.");
  return p;
}
function findIdea(s: State, id: string) {
  const i = s.ideas.find((x) => x.id === id);
  if (!i) throw new Error("Idea not found.");
  return i;
}

const IDEAS: { word: string; hook: string; concept: string; caption: string }[] = [
  { word: "night bus", hook: "Last bus home after the library shuts", concept: "Student on the night bus, sachet in coat pocket, notes on lap. City lights through the window.", caption: "Exam season. Pocket-sized." },
  { word: "keys", hook: "She packs it next to her keys", concept: "Morning door routine in close-ups: phone, keys, Creia stick. Out.", caption: "Keys, phone, Creia." },
  { word: "flatmate", hook: "The flatmate who labels everything", concept: "Deadpan flat-share skit: every shelf labelled, the Creia sticks labelled twice.", caption: "Hands off my creatine." },
  { word: "kettle", hook: "Study group, one kettle", concept: "Four students, one kettle, one stick each. Revision montage.", caption: "Group project energy." },
  { word: "revision", hook: "Day 3 of revision", concept: "Diary-style: day 1 chaos, day 3 routine. The stick is the constant.", caption: "Small habit, long week." },
  { word: "choir", hook: "Choir practice, row three", concept: "A tenor sneaks a stick between hymns. Gentle, funny, very British.", caption: "Hit the high notes." },
  { word: "ferry", hook: "Ferry commute, laptop open", concept: "Thames Clipper at 7am. Laptop, coffee, stick in the water bottle.", caption: "Commute like you mean it." },
  { word: "umbrella", hook: "Umbrella, keys, sachet. Out.", concept: "Three-beat rhythm edit leaving the flat in the rain.", caption: "Three things. Every day." },
  { word: "grandad", hook: "Grandad's new morning routine", concept: "Grandad asks what the sticks are, then adopts them. Warm and silly.", caption: "Never too late." },
  { word: "rain", hook: "It's raining, the gym is far, the stick is right here", concept: "Rainy-day consistency: you can't always train, you can always take it.", caption: "Consistency > motivation." },
  { word: "oyster card", hook: "Tap in. Tear open. That's the routine.", concept: "Rhythm edit matching the Oyster beep to the stick tearing.", caption: "Two taps a day." },
  { word: "library", hook: "POV: your creatine lives in your pencil case", concept: "Library desk flat-lay. Highlighters, notes, one Creia stick.", caption: "Study kit, upgraded." },
];
const SCRIPT_SCORES = [84, 79, 76, 71, 66, 55, 49, 63, 58, 81, 44, 61];
const PERSONAS = ["Student, 20", "Nurse, 29", "Office worker, 35", "Runner, 41"];
const LINES: Record<Reaction["verdict"], string[]> = {
  stops: ["That is literally my Tuesday.", "The night bus part feels real.", "Stopped. That's my commute.", "Feels real, not like an ad."],
  maybe: ["Not sure what the product does.", "Funny, but what's the sachet?", "I'd watch if it were shorter."],
  scrolls: ["I want training, not studying.", "Seen this one before.", "Bit slow for me."],
};

function makeTest(score: number, n0: number, video: boolean): Test {
  const reactions: Reaction[] = PERSONAS.map((persona, n) => {
    const roll = (n * 23 + n0 * 11) % 100;
    const verdict: Reaction["verdict"] = roll < score - 15 ? "stops" : roll < score + 10 ? "maybe" : "scrolls";
    const pool = LINES[verdict];
    return { persona, verdict, text: pool[(n0 + n) % pool.length], at: video ? `0:0${2 + n * 2}` : null };
  });
  return { score, reactions: video ? reactions.slice(0, 3) : reactions, source: "simulated" };
}

function sampleReels(): Idea[] {
  return Array.from({length: 500}, (_, n) => {
    const base = IDEAS[n % IDEAS.length];
    const rank = n * 137 % 500;
    const score = n === 0 ? 81 : rank < 212 ? 75 + rank % 12 : 63 + rank % 12;
    const count = n % 13 === 0 || n % 11 === 4 ? 3 : n % 7 === 2 ? 2 : 1;
    const revisions = Array.from({length: count}, (_, index) => ({
      score: score - [0,5,13][count-index-1], script: score + 3 - (count-index-1)*4,
      prompt: ["Vertical 9:16, handheld. " + base.concept, "Open on the action, then cut to the product.", "Same as v2, 6 seconds, faster first cut."][index],
      change: ["", "Twins wanted the action earlier.", "Twins said it felt long, so it was cut to 6 seconds."][index],
    }));
    const video = makeTest(score,n,true);
    if (!n) {
      video.reactions[0].text = "That bus is my commute.";
      video.reactions[1].text = "Feels real, not an ad.";
    }
    return {...base, id: "sample-"+n, project_id:"exam-season", created_at:iso(),
      script_test:makeTest(score+3,n,false), video_test:video, revisions,
      render:{status:"done",video_url:null,error:null},
      autoReady:rank < 212, decision:rank < 212 ? "post_ready" : rank < 243 ? "sent_back" : null};
  });
}

function setSteps(msgId: string | null, steps: Message["steps"]) {
  if (!msgId) return;
  mutate((s) => {
    const m = s.messages.find((x) => x.id === msgId);
    if (m) m.steps = copy(steps);
  });
}

function nextMonday9() {
  const d = new Date();
  d.setDate(d.getDate() + ((8 - d.getDay()) % 7 || 7));
  d.setHours(9, 0, 0, 0);
  return d.toISOString();
}

async function runBatch(pid: string, msgId: string | null, draftsOnly = false, requestedCount?: number) {
  const { rules, brand, offset } = mutate((s) => {
    const p = findProject(s, pid);
    Object.assign(p, { stage: "ideas", error: null });
    const brand = s.brands.find((b) => b.id === p.brand_id)?.name ?? "the brand";
    return { rules: p.rules, brand, offset: s.ideas.filter((i) => i.project_id === pid).length };
  });
  const batchId = msgId ?? uid();
  const ids: string[] = [];
  const steps: Message["steps"] = [{ label: `Writing ideas from ${brand}'s site and trends`, done: false }];
  setSteps(msgId, steps);

  for (let n = 0; n < (requestedCount ?? rules.ideas_per_batch); n++) {
    await wait(700);
    const base = IDEAS[(offset + n) % IDEAS.length];
    const id = uid();
    ids.push(id);
    mutate((s) =>
      s.ideas.unshift({ ...base, id, project_id: pid, batch_id: batchId, script_test: null, render: null, video_test: null, decision: null, created_at: iso() }),
    );
  }
  steps[0] = { label: `Wrote ${ids.length} ideas from ${brand}'s site and trends`, done: true };
  steps.push({ label: "Testing the scripts on 20 twins", done: false });
  setSteps(msgId, steps);
  mutate((s) => (findProject(s, pid).stage = "script_test"));

  for (const [n, id] of ids.entries()) {
    await wait(250);
    mutate((s) => (findIdea(s, id).script_test = makeTest(SCRIPT_SCORES[(offset + n) % SCRIPT_SCORES.length], offset + n, false)));
  }
  const scored = load().ideas.filter((i) => ids.includes(i.id));
  const passed = scored.filter((i) => (i.script_test?.score ?? 0) >= rules.render_above);
  const chosen = [...passed].sort((a, b) => (b.script_test?.score ?? 0) - (a.script_test?.score ?? 0)).slice(0, draftsOnly ? 0 : rules.max_renders);
  steps[1] = { label: `${passed.length} passed the audience test`, done: true };

  if (chosen.length > 0) {
    steps.push({ label: `Rendering the ${chosen.length} strongest`, done: false });
    setSteps(msgId, steps);
    mutate((s) => {
      findProject(s, pid).stage = "rendering";
      for (const c of chosen) findIdea(s, c.id).render = { status: "running", video_url: null, error: null };
    });
    for (const c of chosen) {
      await wait(1400);
      mutate((s) => {
        const idea = findIdea(s, c.id);
        idea.render =
          idea.word === "rain"
            ? { status: "failed", video_url: null, error: "fal: the video model timed out after 120s." }
            : { status: "done", video_url: "/sample-reel.mp4", error: null };
      });
    }
    const done = load().ideas.filter((i) => chosen.some((c) => c.id === i.id) && i.render?.status === "done");
    steps[2] = { label: `Rendered ${done.length} with fal`, done: true };

    if (rules.test_videos && done.length > 0) {
      steps.push({ label: "Testing the videos on 20 twins", done: false });
      setSteps(msgId, steps);
      mutate((s) => (findProject(s, pid).stage = "video_test"));
      for (const [n, d] of done.entries()) {
        await wait(700);
        const script = d.script_test?.score ?? 70;
        mutate((s) => (findIdea(s, d.id).video_test = makeTest(Math.max(40, script - [3, 9, 1, 14, 6][n % 5]), offset + n + 3, true)));
      }
      steps[3] = { label: "Tested the videos on 20 twins", done: true };
    }
  } else if (!draftsOnly) {
    steps.push({ label: `Nothing scored above ${rules.render_above}%, so nothing was rendered`, done: true });
  }
  setSteps(msgId, steps);
  mutate((s) => {
    const p = findProject(s, pid);
    p.stage = null;
    p.next_batch_at = p.rules.weekly ? nextMonday9() : null;
  });
}

function assistant(pid: string, text: string, steps: Message["steps"] = []): StoredMessage {
  return { id: uid(), project_id: pid, role: "assistant", text, steps, created_at: iso() };
}

/** Canned replies. The real agent is an LLM with tools on the API side. */
function reply(s: State, pid: string, text: string): { msg: StoredMessage; startBatch: boolean } {
  const p = findProject(s, pid);
  const t = text.toLowerCase();
  const ideas = s.ideas.filter((i) => i.project_id === pid);
  const say = (text: string, steps: Message["steps"] = [], startBatch = false) => ({ msg: assistant(pid, text, steps), startBatch });

  if (/\b(run|start|batch)\b/.test(t)) {
    if (p.stage) return say("A batch is already running. I'll tell you when the reels are ready.");
    return say("On it. Ideas move through the pipeline on their own. You only hear from me when reels are ready.", [], true);
  }
  if (/(render|strong|max|above|threshold)/.test(t)) {
    const max = /max\D{0,3}(\d+)/.exec(t);
    const above = /(?:above|over)\D{0,3}(\d+)/.exec(t);
    const steps: Message["steps"] = [];
    if (above || /really strong/.test(t)) {
      p.rules.render_above = above ? Math.min(100, Number(above[1])) : 80;
      steps.push({ label: `Render threshold set to ${p.rules.render_above}%`, done: true });
    }
    if (max) {
      p.rules.max_renders = Number(max[1]);
      steps.push({ label: `Max ${p.rules.max_renders} renders per batch`, done: true });
    }
    if (steps.length) return say("Done. I updated the rules on the right. You can also change them there any time.", steps);
  }
  if (/(weekly|monday|every week)/.test(t)) {
    p.rules.weekly = true;
    p.next_batch_at = nextMonday9();
    return say("Done. A fresh batch will start by itself every Monday at 9:00.", [{ label: "Weekly batch on", done: true }]);
  }
  if (/(why|win|best)/.test(t)) {
    const score = (i: Idea) => i.video_test?.score ?? i.script_test?.score ?? 0;
    const named = ideas.find((i) => i.word && t.includes(i.word));
    const best = named ?? [...ideas].sort((a, b) => score(b) - score(a))[0];
    if (!best?.script_test) return say("Nothing has been tested yet. Run a batch first.");
    const steps = [{ label: `Text test: ${best.script_test.score}% would stop`, done: true }];
    if (best.video_test) steps.push({ label: `Video test: ${best.video_test.score}% watched to the end`, done: true });
    return say(
      `**${best.hook}** won because students and shift workers saw themselves in it. The weak spot: some twins couldn't tell what the product is, so I'd show the sachet earlier.`,
      steps,
    );
  }
  if (/(ready|show|feed)/.test(t)) {
    const n = ideas.filter((i) => i.render?.status === "done" && i.decision === null).length;
    if (!n) return say("Nothing is waiting in the Feed yet.");
    return say(`${n} reel${n > 1 ? "s are" : " is"} ready. Swipe through them in the Feed on the right.`, [
      { label: "Rendered with fal", done: true },
      ...(p.rules.test_videos ? [{ label: "Tested the videos on 20 twins", done: true }] : []),
    ]);
  }
  return say("I can run a batch, change the rules, or tell you why an idea won. Try **Run this week's batch**.");
}

const URL_RE = /((https?:\/\/)?([a-z0-9-]+\.)+[a-z]{2,}(\/\S*)?)/i;

export const fake: Api = {
  async listBrands() {
    await wait(80);
    const s = load();
    const latest = (b: Brand) => b.projects[0]?.created_at ?? b.created_at;
    return copy(
      s.brands
        .map((b) => ({
          ...b,
          projects: s.projects.filter((p) => p.brand_id === b.id).sort((x, y) => y.created_at.localeCompare(x.created_at)),
        }))
        .sort((x, y) => latest(y).localeCompare(latest(x))),
    );
  },

  async draft(text) {
    const url = URL_RE.exec(text)?.[1] ?? null;
    await wait(url ? 3500 : 1200);
    const host = url ? url.replace(/^https?:\/\//i, "").replace(/^www\./i, "").split("/")[0] : null;
    const name = host
      ? host.split(".")[0].replace(/^./, (c) => c.toUpperCase())
      : (/\bfor ([A-Z][\w'&-]*(?: [A-Z][\w'&-]*)?)/.exec(text)?.[1] ?? "New brand");
    const isCreia = /creia/i.test(text);
    const steps = [
      ...(url ? [{ label: "Read 9 pages of their site", done: true }, { label: "Pulled 24 seed words", done: true }] : []),
      ...(text.includes("\n\n") ? [{ label: "Added your notes", done: true }] : []),
      { label: "Wrote a first brief", done: true },
    ];
    const summary = isCreia
      ? "Here's what I got. Creia makes **single-serve creatine for life beyond the gym**. I'd aim reels at students, commuters and gym-goers in London, keep it real and everyday, and never make health claims."
      : `Here's what I got. I wrote a first brief for **${name}**. I'd aim reels at the people it speaks to, keep it real and everyday, and never claim what it can't back up.`;
    const draft: Draft = {
      name,
      url: url ? (/^https?:\/\//i.test(url) ? url : `https://${url}`) : null,
      brief: isCreia ? CREIA_BRIEF : `# Brief: ${name}\n\n${text}`,
      words: url && isCreia ? CREIA_WORDS : [],
      summary,
    };
    return { reply: { id: uid(), role: "assistant", text: `${summary}\n\nShall I create the project?`, steps, created_at: iso() }, draft };
  },

  async createBrand(draft, project_name) {
    await wait(300);
    return mutate((s) => {
      const b: StoredBrand = { id: uid(), name: draft.name, url: draft.url, brief: draft.brief, words: draft.words, created_at: iso() };
      const p = newProject(b.id, project_name, "", 0);
      s.brands.push(b);
      s.projects.push(p);
      return copy({ ...b, projects: [p] });
    });
  },

  async createProject(brandId, name, angle) {
    await wait(200);
    return mutate((s) => {
      const p = newProject(brandId, name, angle, 0);
      s.projects.push(p);
      return copy(p);
    });
  },

  async getProject(id) {
    await wait(60);
    return copy(findProject(load(), id));
  },

  async patchProject(id, patch: ProjectPatch) {
    await wait(150);
    return mutate((s) => {
      const p = findProject(s, id);
      if (patch.name !== undefined) p.name = patch.name;
      if (patch.angle !== undefined) p.angle = patch.angle;
      if (patch.rules) p.rules = { ...p.rules, ...patch.rules };
      p.next_batch_at = p.rules.weekly ? (p.next_batch_at ?? nextMonday9()) : null;
      return copy(p);
    });
  },

  async listMessages(id) {
    await wait(60);
    return copy(load().messages.filter((m) => m.project_id === id));
  },

  async sendMessage(id, text) {
    await wait(900);
    const draftRequest = /\b(?:generate|write|create|make)\b.*\bdrafts?\b/i.test(text);
    const count = draftRequest ? Number(text.match(/\b(\d+)\s+drafts?\b/i)?.[1]) : NaN;
    const duration = requestedDuration(text);
    const { user, msg, startBatch } = mutate((s) => {
      const user: StoredMessage = { id: uid(), project_id: id, role: "user", text, steps: [], created_at: iso() };
      const project = findProject(s, id);
      if (duration !== undefined) {
        if (project.stage) throw new Error("Wait for the current draft job to finish before changing the video length.");
        project.rules.video_duration = duration;
      }
      const r = duration !== undefined && !draftRequest
        ? {msg: assistant(id, `Future videos are set to **${duration} ${duration === 1 ? "second" : "seconds"} per video**.`), startBatch: false}
        : reply(s, id, draftRequest ? "start draft batch" : text);
      s.messages.push(user, r.msg);
      if (r.startBatch) findProject(s, id).stage = "ideas";
      return { user, ...r };
    });
    if (startBatch) void runBatch(id, msg.id, true, count >= 1 && count <= 50 ? count : undefined);
    return copy([user, msg]);
  },

  async prepareBrief(id, text, fresh, signal) {
    await wait(300);
    signal?.throwIfAborted();
    const match = text.match(/\b(\d+)\s+drafts?\b/i);
    const duration = requestedDuration(text);
    if (match && (+match[1] < 1 || +match[1] > 50)) throw new Error("Choose between 1 and 50 drafts.");
    return mutate(s => {
      const project = findProject(s, id);
      if (duration !== undefined) {
        if (project.stage) throw new Error("Wait for the current draft job to finish before changing the video length.");
        project.rules.video_duration = duration;
      }
      const existing = s.messages.find(m => m.project_id === id && m.draft_brief);
      const count = match ? +match[1] : fresh ? null : existing?.draft_brief?.count ?? null;
      const previous = !fresh ? existing?.text.split("\n\n").slice(1)
        .filter(line => !/^\*\*\d+ seconds? per video\*\*$/.test(line)).join("\n\n") : "";
      if (existing) delete existing.draft_brief;
      const user = {...assistant(id, text), role: "user" as const};
      const seconds = project.rules.video_duration;
      const brief = {...assistant(id, `**Draft brief**\n\n**${seconds} ${seconds === 1 ? "second" : "seconds"} per video**\n\n${[previous,text].filter(Boolean).join("\n\n")}`),
        draft_brief: {count}};
      s.messages.push(user, brief);
      return copy([user, brief]);
    });
  },

  async approveBrief(id, messageId) {
    const {message, count, project} = mutate(s => {
      const project = findProject(s, id);
      const brief = s.messages.find(m => m.project_id === id && m.id === messageId);
      if (!brief?.draft_brief?.count || project.stage) throw new Error("Review the latest brief and try again.");
      const count = brief.draft_brief.count;
      delete brief.draft_brief;
      project.stage = "ideas";
      const message = assistant(id, `Generating and audience testing ${count} drafts.`);
      s.messages.push(message);
      return {message, count, project: copy(project)};
    });
    void runBatch(id, message.id, true, count);
    return project;
  },

  async listIdeas(id) {
    await wait(60);
    return copy(load().ideas.filter((i) => i.project_id === id));
  },

  async decide(ideaId, decision) {
    await wait(150);
    return mutate((s) => {
      const i = findIdea(s, ideaId);
      i.decision = decision;
      i.autoReady = false;
      return copy(i);
    });
  },

  async improve() { throw new Error("Revisions require the live API."); },
  async render(ideaId) {
    await wait(200);
    const out = mutate((s) => {
      const i = findIdea(s, ideaId);
      if (i.render?.status === "running") throw new Error("This reel is already rendering.");
      i.render = { status: "running", video_url: null, error: null };
      return copy(i);
    });
    setTimeout(() => mutate((s) => (findIdea(s, ideaId).render = { status: "done", video_url: "/sample-reel.mp4", error: null })), 5000);
    return out;
  },
};
