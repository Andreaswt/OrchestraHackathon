import type { Brand, Draft, Idea, Message, Project, Rules } from "./types";
import { fake } from "./fake";

export type ProjectPatch = { rules?: Partial<Rules>; name?: string; angle?: string };

export type Api = {
  listBrands(): Promise<Brand[]>;
  draft(text: string): Promise<{ reply: Message; draft: Draft }>;
  createBrand(draft: Draft, project_name: string): Promise<Brand>;
  createProject(brandId: string, name: string, angle: string): Promise<Project>;
  getProject(id: string): Promise<Project>;
  patchProject(id: string, patch: ProjectPatch): Promise<Project>;
  listMessages(id: string): Promise<Message[]>;
  sendMessage(id: string, text: string): Promise<Message[]>;
  startBatch(id: string): Promise<Project>;
  listIdeas(id: string): Promise<Idea[]>;
  decide(ideaId: string, decision: Idea["decision"]): Promise<Idea>;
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
  listBrands: () => call("GET", "/brands"),
  draft: (text) => call("POST", "/drafts", { text }),
  createBrand: (draft, project_name) => call("POST", "/brands", { draft, project_name }),
  createProject: (brandId, name, angle) => call("POST", `/brands/${brandId}/projects`, { name, angle }),
  getProject: (id) => call("GET", `/projects/${id}`),
  patchProject: (id, patch) => call("PATCH", `/projects/${id}`, patch),
  listMessages: (id) => call("GET", `/projects/${id}/messages`),
  sendMessage: (id, text) => call("POST", `/projects/${id}/messages`, { text }),
  startBatch: (id) => call("POST", `/projects/${id}/batch`),
  listIdeas: (id) => call("GET", `/projects/${id}/ideas`),
  decide: (ideaId, decision) => call("PATCH", `/ideas/${ideaId}`, { decision }),
  render: (ideaId) => call("POST", `/ideas/${ideaId}/render`),
};

// The one switch: NEXT_PUBLIC_API_URL unset = fake, set = real API.
export const api: Api = BASE ? real : fake;
export const usingFake = !BASE;

/** Fired after anything that changes the sidebar (new brand, stage change). */
export const BRANDS_CHANGED = "brands-changed";
export const brandsChanged = () => window.dispatchEvent(new Event(BRANDS_CHANGED));
