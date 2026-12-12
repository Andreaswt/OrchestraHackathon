import type { Brand, Draft, Idea, Message, Project, Rules } from "./types";
import { fake } from "./fake";

export type ProjectPatch = { rules?: Partial<Rules>; name?: string; angle?: string };

export type Api = {
  listBrands(): Promise<Brand[]>;
  draft(text: string, signal?: AbortSignal): Promise<{ reply: Message; draft: Draft }>;
  createBrand(draft: Draft, project_name: string): Promise<Brand>;
  createProject(brandId: string, name: string, angle: string): Promise<Project>;
  getProject(id: string): Promise<Project>;
  patchProject(id: string, patch: ProjectPatch): Promise<Project>;
  listMessages(id: string): Promise<Message[]>;
  sendMessage(id: string, text: string, target?: {idea_id:string; version:number; revise:boolean} | { refine: Record<string, number> }, signal?: AbortSignal): Promise<Message[]>;
  prepareBrief(id: string, text: string, fresh: boolean, signal?: AbortSignal, references?: {title:string; description:string}[]): Promise<Message[]>;
  approveBrief(id: string, messageId: string): Promise<Project>;
  listIdeas(id: string): Promise<Idea[]>;
  decide(ideaId: string, decision: Idea["decision"]): Promise<Idea>;
  improve(ideaId: string): Promise<Idea>;
  render(ideaId: string, rerender?: boolean): Promise<Idea>;
};

const BASE = process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8123";

async function request(method: string, path: string, body?: unknown, signal?: AbortSignal) {
  const res = await fetch(`${BASE}${path}`, {
    method,
    signal,
    headers: body === undefined ? undefined : { "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
  }).catch(error => { if (signal?.aborted) throw error; throw new Error("Cannot reach ReelLab at " + BASE + ". Check the API server."); });
  if (!res.ok) {
    const data: unknown = await res.json().catch(() => null);
    if (res.status === 404) {
      throw new Error("This item is unavailable. Refresh ReelLab and try again.");
    }
    const detail =
      data && typeof data === "object" && "detail" in data && typeof data.detail === "string"
        ? data.detail
        : `Request failed (${res.status})`;
    throw new Error(detail);
  }
  return res;
}

async function call<T>(method: string, path: string, body?: unknown, signal?: AbortSignal): Promise<T> {
  return (await request(method, path, body, signal)).json();
}

export async function downloadVideos(versions: Record<string, number>) {
  const response = usingFake
    ? await fetch("/sample-reel.mp4")
    : await request("POST", "/videos/download", {versions});
  if (!response.ok) throw new Error("Couldn’t download the selected videos.");
  const url = URL.createObjectURL(await response.blob());
  const link = document.createElement("a");
  link.href = url;
  link.download = usingFake ? "sample-reel.mp4" : "reel-room-videos.zip";
  document.body.append(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 60_000);
}

const real: Api = {
  listBrands: () => call("GET", "/brands"),
  draft: (text, signal) => call("POST", "/drafts", { text }, signal),
  createBrand: (draft, project_name) => call("POST", "/brands", { draft, project_name }),
  createProject: (brandId, name, angle) => call("POST", `/brands/${brandId}/projects`, { name, angle }),
  getProject: (id) => call("GET", `/projects/${id}`),
  patchProject: (id, patch) => call("PATCH", `/projects/${id}`, patch),
  listMessages: (id) => call("GET", `/projects/${id}/messages`),
  sendMessage: (id, text, target, signal) => call("POST", `/projects/${id}/messages`, { text, ...target }, signal),
  prepareBrief: (id, text, fresh, signal, references) => call("POST", `/projects/${id}/brief`, {text, fresh, references}, signal),
  approveBrief: (id, message_id) => call("POST", `/projects/${id}/brief/approve`, {message_id}),
  listIdeas: (id) => call("GET", `/projects/${id}/ideas`),
  decide: (ideaId, decision) => call("PATCH", `/ideas/${ideaId}`, { decision }),
  improve: (ideaId) => call("POST", `/ideas/${ideaId}/improve`),
  render: (ideaId, rerender) => call("POST", `/ideas/${ideaId}/render?rerender=${!!rerender}`),
};

export const usingFake = process.env.NEXT_PUBLIC_DEMO === "1";
export const api: Api = usingFake ? fake : real;

/** Fired after anything that changes the sidebar (new brand, stage change). */
export const BRANDS_CHANGED = "brands-changed";
export const brandsChanged = () => window.dispatchEvent(new Event(BRANDS_CHANGED));

export async function renderSelection(versions: Record<string, number>) {
  if (!usingFake) return call<{ queued: string[]; skipped: string[] }>("POST", "/renders", { versions, rerender: true });
  const queued = Object.keys(versions);
  await Promise.all(queued.map(id => fake.render(id)));
  return {queued, skipped: [] as string[]};
}

export const stopDraftJob = (id: string) => call<{ stopping: boolean }>("POST", `/projects/${id}/stop`);


export async function retestAudience(projectId: string, idea_ids: string[]) {
  return call<Project>("POST", `/projects/${projectId}/audience`, {idea_ids});
}
