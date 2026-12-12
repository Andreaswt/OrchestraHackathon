"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { api, usingFake } from "@/lib/api";
import type { Idea, Project } from "@/lib/types";
import { IdeaCard, CardSkeleton, Player, ReelTile } from "./idea-card";
import { PROJECTS_CHANGED } from "./sidebar";

type Filter = "all" | "passed" | "approved" | "reels";
const FILTERS: { key: Filter; label: string; test: (i: Idea) => boolean }[] = [
  { key: "all", label: "All", test: () => true },
  { key: "passed", label: "Passed", test: (i) => i.audience?.verdict === "pass" && i.status !== "rejected" },
  { key: "approved", label: "Approved", test: (i) => i.status === "approved" },
  { key: "reels", label: "Reels", test: (i) => i.render?.status === "done" },
];

export function Board({ id }: { id: string }) {
  const [project, setProject] = useState<Project | null>(null);
  const [ideas, setIdeas] = useState<Idea[] | null>(null);
  const [filter, setFilter] = useState<Filter>("all");
  const [starting, setStarting] = useState(false);
  const [busy, setBusy] = useState<Set<string>>(new Set());
  const [error, setError] = useState<string | null>(null);
  const [showBrief, setShowBrief] = useState(false);
  const [playing, setPlaying] = useState<string | null>(null);
  const wasGenerating = useRef(false);

  const refresh = useCallback(async () => {
    try {
      const [p, list] = await Promise.all([api.getProject(id), api.listIdeas(id)]);
      setProject(p);
      setIdeas(list);
      if (p.generating !== wasGenerating.current) {
        wasGenerating.current = p.generating;
        window.dispatchEvent(new Event(PROJECTS_CHANGED));
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load the project.");
    }
  }, [id]);

  useEffect(() => {
    // Initial load; setState happens after the await, not synchronously.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    refresh();
  }, [refresh]);

  const rendering = (ideas ?? []).some((i) => i.render?.status === "running");
  const generating = project?.generating ?? false;
  const testing = project?.testing ?? false;
  const polling = generating || testing || rendering;

  useEffect(() => {
    if (!polling) return;
    const t = setInterval(refresh, 2000);
    return () => clearInterval(t);
  }, [polling, refresh]);

  async function generate() {
    if (starting || generating) return;
    setStarting(true);
    setError(null);
    try {
      setProject(await api.generate(id, 10));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not start generating.");
    } finally {
      setStarting(false);
    }
  }

  const untested = (ideas ?? []).filter((i) => !i.audience && i.status !== "rejected");

  async function test() {
    if (starting || testing || untested.length === 0) return;
    setStarting(true);
    setError(null);
    try {
      setProject(await api.testAudience(id));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not start the audience test.");
    } finally {
      setStarting(false);
    }
  }

  async function act(idea: Idea, fn: () => Promise<Idea>) {
    if (busy.has(idea.id)) return;
    setBusy((s) => new Set(s).add(idea.id));
    setError(null);
    try {
      const updated = await fn();
      setIdeas((list) => list?.map((i) => (i.id === updated.id ? updated : i)) ?? null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "That didn't work.");
    } finally {
      setBusy((s) => {
        const n = new Set(s);
        n.delete(idea.id);
        return n;
      });
    }
  }

  // Oldest first, so new cards land at the end and nothing above them moves.
  const ordered = [...(ideas ?? [])].reverse();
  const current = FILTERS.find((f) => f.key === filter) ?? FILTERS[0];
  const shown = ordered.filter(current.test);
  const loading = project === null || ideas === null;
  const empty = !loading && ordered.length === 0 && !generating;

  return (
    <div className="mx-auto max-w-6xl px-5 pt-8 pb-24 md:px-10 md:pt-14">
      <header className="flex flex-col gap-5 md:flex-row md:items-end md:justify-between">
        <div className="min-w-0">
          <h1 className="h-10 truncate text-3xl font-medium tracking-tight">{project?.name ?? ""}</h1>
          <button
            onClick={() => setShowBrief((v) => !v)}
            className="mt-1 h-5 text-sm text-muted hover:text-ink"
            disabled={!project}
          >
            {project?.url && <span className="mr-1.5">{project.url.replace(/^https?:\/\/(www\.)?/, "")}</span>}
            {project && <span className="text-faint">{showBrief ? "Hide brief" : "Brief"}</span>}
          </button>
        </div>
        <div className="flex gap-2">
          <button
            onClick={test}
            disabled={loading || starting || testing || untested.length === 0}
            className="h-10 rounded-full bg-[#ececec] px-4 text-sm font-medium transition-opacity disabled:opacity-40"
          >
            {testing ? "Testing…" : "Test with audience"}
          </button>
          <button
            onClick={generate}
            disabled={loading || starting || generating}
            className="h-10 rounded-full bg-[#111] px-4 text-sm font-medium text-white transition-opacity disabled:opacity-40"
          >
            {generating ? "Generating…" : "Generate ideas"}
          </button>
        </div>
      </header>

      {showBrief && project && (
        <div className="animate-rise mt-6 rounded-2xl border border-line bg-side p-5">
          <p className="whitespace-pre-wrap text-sm leading-relaxed text-muted">{project.brief}</p>
          {project.words.length > 0 && (
            <div className="mt-4 flex flex-wrap gap-1.5">
              {project.words.map((w) => (
                <span key={w} className="rounded-full border border-line bg-white px-2.5 py-0.5 text-xs text-muted">
                  {w}
                </span>
              ))}
            </div>
          )}
        </div>
      )}

      {(error ?? project?.error) && <p className="mt-6 text-sm text-fail">{error ?? project?.error}</p>}

      {empty ? (
        <div className="mt-28 text-center">
          <p className="text-lg">No ideas yet.</p>
          <p className="mt-1 text-sm text-muted">Generate a first batch to fill the board.</p>
        </div>
      ) : (
        <>
          <div className="mt-8 flex h-10 items-center">
            {!loading && ordered.length > 0 && (
              <div className="inline-flex gap-0.5 rounded-full border border-line bg-side p-1 text-sm">
                {FILTERS.map((f) => {
                  const n = ordered.filter(f.test).length;
                  return (
                    <button
                      key={f.key}
                      onClick={() => setFilter(f.key)}
                      className={`rounded-full px-3 py-1 transition-colors ${
                        filter === f.key ? "bg-white text-ink shadow-[0_1px_2px_rgba(0,0,0,0.06)]" : "text-muted hover:text-ink"
                      }`}
                    >
                      {f.label}
                      <span className="ml-1.5 tabular-nums text-faint">{n}</span>
                    </button>
                  );
                })}
              </div>
            )}
          </div>

          {filter === "reels" ? (
            <div className="mt-5 grid grid-cols-2 gap-3 sm:grid-cols-3 sm:gap-4 lg:grid-cols-4">
              {shown.map((idea) => (
                <ReelTile key={idea.id} idea={idea} onPlay={() => setPlaying(idea.id)} />
              ))}
            </div>
          ) : (
          <div className="mt-5 grid auto-rows-fr grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {loading && [0, 1, 2].map((n) => <CardSkeleton key={n} />)}
            {shown.map((idea) => (
              <IdeaCard
                key={idea.id}
                idea={idea}
                busy={busy.has(idea.id)}
                scoring={testing && !idea.audience}
                onStatus={(status) => act(idea, () => api.setStatus(idea.id, status))}
                onRender={() => act(idea, () => api.render(idea.id))}
                onPlay={() => setPlaying(idea.id)}
              />
            ))}
            {generating && filter === "all" && <CardSkeleton />}
          </div>
          )}

          {!loading && shown.length === 0 && !generating && (
            <p className="mt-16 text-center text-sm text-muted">Nothing here yet.</p>
          )}
        </>
      )}

      {playing && (ideas ?? []).some((i) => i.id === playing) && (
        <Player idea={(ideas ?? []).find((i) => i.id === playing) as Idea} onClose={() => setPlaying(null)} />
      )}

      {usingFake && (
        <p className="fixed right-4 bottom-3 text-[11px] text-faint">sample data</p>
      )}
    </div>
  );
}
