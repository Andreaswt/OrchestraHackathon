// Shapes copied from CONTRACT.md (v2). Do not drift.
export type Rules = {
  seeds: "brand+wild" | "brand" | "wild";
  ideas_per_batch: number;
  render_above: number;
  max_renders: number;
  video_duration: number;
  test_videos: boolean;
  post_above: number;
  weekly: boolean;
};

export type Stage = null | "ideas" | "script_test" | "rendering" | "video_test";

export type Project = {
  id: string;
  brand_id: string;
  name: string;
  angle: string;
  rules: Rules;
  stage: Stage;
  next_batch_at: string | null;
  error: string | null;
  created_at: string;
};

export type Brand = {
  id: string;
  name: string;
  url: string | null;
  brief: string;
  words: string[];
  projects: Project[];
  created_at: string;
};

export type Reaction = { persona: string; text: string; verdict: "stops" | "maybe" | "scrolls"; at: string | null };
export type Test = { score: number; reactions: Reaction[]; source: "brox" | "simulated"; review?: {passes: number; improved: boolean} };
export type Render = {
  status: "running" | "done" | "failed";
  video_url: string | null;
  error: string | null;
  duration?: number;
  phase?: "queued" | "generating" | "finalizing";
};

export type Revision = { score: number | null; script: number | null; prompt: string; change: string; url?: string | null; hook?: string; caption?: string; feedback?: Test | null; duration?: number | null };
export type Idea = {
  batch_id?: string;
  autoReady?: boolean;
  revisions?: Revision[];
  id: string;
  project_id: string;
  hook: string;
  concept: string;
  caption: string;
  word: string | null;
  script_test: Test | null;
  render: Render | null;
  video_test: Test | null;
  decision: null | "post_ready" | "sent_back";
  created_at: string;
};

export type DraftPoint = { id: number; hook: string; x: number; y: number; parent?: number; kept?: boolean };
export type ImageReference = { image: string; url: string; title: string };
export type Step = { label: string; done: boolean; pending?: boolean; substep?: string; report?: Test; draft_map?: DraftPoint[]; images?: ImageReference[] };
export type Message = {
  id: string;
  role: "user" | "assistant";
  draft_brief?: { count: number | null };
  text: string;
  steps: Step[];
  created_at: string;
};

export type Draft = { name: string; url: string | null; brief: string; words: string[]; summary: string; images?: ImageReference[] };

export type PanoReference = {
  id: string;
  title: string;
  description: string;
  image: string | null;
  video: string | null;
  url: string;
};
