// In-browser stand-in for the API, used when NEXT_PUBLIC_API_URL is unset.
// Same shapes and timings as CONTRACT.md. State lives in sessionStorage.
// Failure paths, so they can be seen on screen:
// - the "rain" idea's first render fails (Render again succeeds);
// - a project's second Generate stops after 3 ideas and sets project.error.
import type { Api } from "./api";
import type { Idea, Project } from "./types";

type State = { projects: Project[]; ideas: Idea[] };
const KEY = "reels-fake";
const wait = (ms: number) => new Promise((r) => setTimeout(r, ms));
const id = () => Math.random().toString(36).slice(2, 10);
const now = () => new Date().toISOString();
const copy = <T,>(x: T): T => JSON.parse(JSON.stringify(x)) as T;

function load(): State {
  const raw = typeof window === "undefined" ? null : sessionStorage.getItem(KEY);
  return raw ? (JSON.parse(raw) as State) : { projects: [], ideas: [] };
}
function save(s: State) {
  sessionStorage.setItem(KEY, JSON.stringify(s));
}
function mutate(fn: (s: State) => void) {
  const s = load();
  fn(s);
  save(s);
}
function project(s: State, pid: string) {
  const p = s.projects.find((x) => x.id === pid);
  if (!p) throw new Error("Project not found.");
  return p;
}

const CREIA_BRIEF = `# Brief: Creia (single-serve creatine)

**Client:** Creia, single-serve creatine sticks. One stick, one glass of water, done. London.
**Objective:** make daily creatine feel normal and easy, not a gym-bro thing.
**Audience:** UK, 18-30. Students, commuters, gym-goers.
**Must not:** make medical claims or body-shame.`;

const CREIA_WORDS = ["night bus", "gym bag", "lecture hall", "oyster card", "meal deal", "kettle", "tote bag", "rain", "flatmate", "8am seminar", "jubilee line", "corner shop"];

const SAMPLES: Omit<Idea, "id" | "project_id" | "status" | "audience" | "render" | "created_at">[] = [
  { word: "night bus", hook: "POV: your creatine is in your coat pocket on the N29", concept: "Late bus home after the gym. One stick, one bottle of water, done before Camden.", caption: "No tub. No scoop. No excuses. #creatine #london" },
  { word: "gym bag", hook: "Everything in my gym bag ranked by how often I forget it", concept: "Quick-cut ranking. The Creia stick wins because it lives in the bag.", caption: "The only thing I never forget." },
  { word: "lecture hall", hook: "Taking creatine in a 9am lecture without anyone noticing", concept: "Deadpan stealth mission: tear, pour, shake, back to notes.", caption: "Gains during macroeconomics." },
  { word: "oyster card", hook: "Tap in. Tear open. That's the whole routine.", concept: "Rhythm edit matching the Oyster beep to the stick tearing.", caption: "Two taps a day." },
  { word: "meal deal", hook: "Rating meal deals by how well they go with creatine", concept: "Corner-shop taste test. Honest, a bit silly, always ends with the stick.", caption: "Main, snack, drink, creatine." },
  { word: "kettle", hook: "My flatmate thought this was a sugar packet", concept: "Kitchen mix-up skit that explains what it is in one line.", caption: "It is not for your tea." },
  { word: "rain", hook: "It's raining, the gym is far, but the stick is right here", concept: "Rainy-day consistency: you can't always train, you can always take it.", caption: "Consistency > motivation." },
  { word: "8am seminar", hook: "3 things I do before an 8am that actually matter", concept: "Fast morning routine. Water, stick, out the door.", caption: "Small habits, loud results." },
  { word: "tote bag", hook: "What's in a London girl's tote: gym edition", concept: "Tote unpacking trend, Creia stick as the reveal at the end.", caption: "Always in the tote." },
  { word: "jubilee line", hook: "Things that take longer than taking creatine", concept: "Counting: escalator at Canary Wharf, the queue at Pret, the Creia stick (3 seconds).", caption: "3 seconds. Every day." },
];

const QUOTES = [
  { persona: "Maya, 21, student", text: "I'd watch to the end, the stealth bit is funny." },
  { persona: "Tom, 27, commuter", text: "Feels like something my mate would send me." },
  { persona: "Priya, 24, gym-goer", text: "Clear what it is in two seconds. I'd share it." },
  { persona: "Jake, 19, fresher", text: "Bit samey, I'd scroll past." },
  { persona: "Lena, 29, nurse", text: "Love that it's not a shouty gym ad." },
];

function startGenerate(pid: string, count: number, failAfter: number | null) {
  let made = 0;
  const tick = () => {
    if (failAfter !== null && made >= failAfter) {
      mutate((s) =>
        Object.assign(project(s, pid), {
          generating: false,
          error: `OpenRouter rate limit hit after ${made} ideas. Try Generate again in a minute.`,
        }),
      );
      return;
    }
    mutate((s) => {
      const used = s.ideas.filter((i) => i.project_id === pid).length;
      const sample = SAMPLES[used % SAMPLES.length];
      s.ideas.unshift({ ...sample, id: id(), project_id: pid, status: "new", audience: null, render: null, created_at: now() });
      made++;
      if (made >= count) project(s, pid).generating = false;
    });
    if (made < count) setTimeout(tick, 1400);
  };
  setTimeout(tick, 1800);
}

export const fake: Api = {
  async listProjects() {
    await wait(150);
    return copy(load().projects);
  },
  async createProject(body) {
    const isUrl = "url" in body;
    await wait(isUrl ? 7000 : 400);
    const p: Project = {
      id: id(),
      name: body.name,
      brief: isUrl ? CREIA_BRIEF : body.brief,
      url: isUrl ? body.url : null,
      words: isUrl ? CREIA_WORDS : [],
      generating: false,
      testing: false,
      error: null,
      created_at: now(),
    };
    mutate((s) => s.projects.unshift(p));
    return copy(p);
  },
  async getProject(pid) {
    await wait(100);
    return copy(project(load(), pid));
  },
  async generate(pid, count = 10) {
    await wait(200);
    if (load().projects.find((p) => p.id === pid)?.generating) throw new Error("Already generating ideas for this project.");
    const hadIdeas = load().ideas.some((i) => i.project_id === pid);
    mutate((s) => Object.assign(project(s, pid), { generating: true, error: null }));
    startGenerate(pid, count, hadIdeas ? 3 : null);
    return copy(project(load(), pid));
  },
  async listIdeas(pid) {
    await wait(120);
    return copy(load().ideas.filter((i) => i.project_id === pid));
  },
  async testAudience(pid) {
    await wait(200);
    if (project(load(), pid).testing) throw new Error("An audience test is already running.");
    const targets = load().ideas.filter((i) => i.project_id === pid && !i.audience).map((i) => i.id);
    mutate((s) => Object.assign(project(s, pid), { testing: targets.length > 0, error: null }));
    targets.forEach((iid, n) =>
      setTimeout(() => {
        mutate((s) => {
          if (n === targets.length - 1) project(s, pid).testing = false;
          const idea = s.ideas.find((i) => i.id === iid);
          if (!idea) return;
          const score = [82, 47, 71, 64, 38, 90, 55, 76, 61, 43][(s.ideas.length + n) % 10];
          idea.audience = {
            score,
            verdict: score >= 60 ? "pass" : "fail",
            quotes: QUOTES.slice(n % 3, (n % 3) + 3),
            source: "llm",
          };
        });
      }, 1500 + n * 700),
    );
    return copy(project(load(), pid));
  },
  async setStatus(iid, status) {
    await wait(200);
    let out: Idea | undefined;
    mutate((s) => {
      const idea = s.ideas.find((i) => i.id === iid);
      if (!idea) throw new Error("Idea not found.");
      idea.status = status;
      out = idea;
    });
    return copy(out as Idea);
  },
  async render(iid) {
    await wait(300);
    let out: Idea | undefined;
    let fail = false;
    mutate((s) => {
      const idea = s.ideas.find((i) => i.id === iid);
      if (!idea) throw new Error("Idea not found.");
      fail = idea.word === "rain" && idea.render === null;
      if (idea.status !== "approved") throw new Error("Approve the idea before rendering it.");
      if (idea.render?.status === "running") throw new Error("This reel is already rendering.");
      idea.render = { status: "running", video_url: null, error: null };
      out = idea;
    });
    setTimeout(
      () =>
        mutate((s) => {
          const idea = s.ideas.find((i) => i.id === iid);
          if (!idea) return;
          idea.render = fail
            ? { status: "failed", video_url: null, error: "fal: the video model timed out after 120s." }
            : { status: "done", video_url: "/sample-reel.mp4", error: null };
        }),
      fail ? 4000 : 8000,
    );
    return copy(out as Idea);
  },
};
