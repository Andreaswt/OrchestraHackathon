import type { Idea, NewProject, Project } from "./types";
import { fake } from "./fake";

export type Api = {
  listProjects(): Promise<Project[]>;
  createProject(body: NewProject): Promise<Project>;
  getProject(id: string): Promise<Project>;
  generate(id: string, count?: number): Promise<Project>;
  listIdeas(id: string): Promise<Idea[]>;
  testAudience(id: string): Promise<Project>;
  setStatus(ideaId: string, status: Idea["status"]): Promise<Idea>;
  render(ideaId: string): Promise<Idea>;
};

const BASE = process.env.NEXT_PUBLIC_API_URL;

async function call<T>(method: string, path: string, body?: unknown): Promise<T> {
  const res = await fetch(`${BASE}${path}`, {
    method,
    headers: body === undefined ? undefined : { "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  const data: unknown = await res.json().catch(() => null);
  if (!res.ok) {
    const detail =
      data && typeof data === "object" && "detail" in data && typeof data.detail === "string"
        ? data.detail
        : `Request failed (${res.status})`;
    throw new Error(detail);
  }
  return data as T;
}

const real: Api = {
  listProjects: () => call("GET", "/projects"),
  createProject: (body) => call("POST", "/projects", body),
  getProject: (id) => call("GET", `/projects/${id}`),
  generate: (id, count = 10) => call("POST", `/projects/${id}/generate`, { count }),
  listIdeas: (id) => call("GET", `/projects/${id}/ideas`),
  testAudience: (id) => call("POST", `/projects/${id}/audience`),
  setStatus: (ideaId, status) => call("PATCH", `/ideas/${ideaId}`, { status }),
  render: (ideaId) => call("POST", `/ideas/${ideaId}/render`),
};

// The one switch: NEXT_PUBLIC_API_URL unset = fake, set = real API.
export const api: Api = BASE ? real : fake;
export const usingFake = !BASE;
