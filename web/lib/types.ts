// Shapes copied from CONTRACT.md. Do not drift.
export type Project = {
  id: string;
  name: string;
  brief: string;
  url: string | null;
  words: string[];
  generating: boolean;
  testing: boolean;
  error: string | null;
  created_at: string;
};

export type Audience = {
  score: number;
  verdict: "pass" | "fail";
  quotes: { persona: string; text: string }[];
  source: "brox" | "llm";
};

export type Render = {
  status: "running" | "done" | "failed";
  video_url: string | null;
  error: string | null;
};

export type Idea = {
  id: string;
  project_id: string;
  hook: string;
  concept: string;
  caption: string;
  word: string | null;
  status: "new" | "approved" | "rejected";
  audience: Audience | null;
  render: Render | null;
  created_at: string;
};

export type NewProject = { name: string; brief: string } | { name: string; url: string };
