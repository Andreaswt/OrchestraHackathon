"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { api, brandsChanged, usingFake } from "@/lib/api";
import type { Idea, Message, Project, Rules as R, Stage } from "@/lib/types";
import { sections, weekdayTime } from "@/lib/ui";
import { useLock } from "@/lib/use-lock";
import { Chat, Thinking } from "./chat";
import { Feed } from "./feed";
import { Detail, Pipeline } from "./pipeline";
import { Rules } from "./rules";
import { Avatar } from "./sidebar";

type Tab = "pipeline" | "feed" | "rules";
const TABS: { key: Tab; label: string }[] = [
  { key: "pipeline", label: "Pipeline" },
  { key: "feed", label: "Feed" },
  { key: "rules", label: "Rules" },
];
const STAGE: Record<NonNullable<Stage>, string> = {
  ideas: "writing ideas",
  script_test: "testing scripts",
  rendering: "rendering",
  video_test: "testing videos",
};

export function Workspace({ id }: { id: string }) {
  const [project, setProject] = useState<Project | null>(null);
  const [brand, setBrand] = useState("");
  const [ideas, setIdeas] = useState<Idea[]>([]);
  const [messages, setMessages] = useState<Message[]>([]);
  const [tab, setTab] = useState<Tab>("pipeline");
  const [detail, setDetail] = useState<string | null>(null);
  const [sending, setSending] = useState(false);
  const [starting, setStarting] = useState(false);
  const [busy, setBusy] = useState<Set<string>>(new Set());
  const [error, setError] = useState<string | null>(null);
  const [panelOpen, setPanelOpen] = useState(false);
  const lastStage = useRef<Stage | undefined>(undefined);
  const lock = useLock();

  const refresh = useCallback(async () => {
    try {
      const [p, list, msgs] = await Promise.all([api.getProject(id), api.listIdeas(id), api.listMessages(id)]);
      setProject(p);
      setIdeas(list);
      setMessages(msgs);
      if (lastStage.current !== undefined && lastStage.current !== p.stage) brandsChanged();
      lastStage.current = p.stage;
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load the project.");
    }
  }, [id]);

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- state is set after the awaits
    refresh();
    api.listBrands().then((bs) => setBrand(bs.find((b) => b.projects.some((p) => p.id === id))?.name ?? ""), () => {});
  }, [id, refresh]);

  const rendering = ideas.some((i) => i.render?.status === "running");
  const polling = !!project?.stage || rendering;
  useEffect(() => {
    if (!polling) return;
    const t = setInterval(refresh, 2000);
    return () => clearInterval(t);
  }, [polling, refresh]);

  const send = (text: string) => lock("send", () => sendNow(text));
  async function sendNow(text: string) {
    if (sending) return;
    setSending(true);
    setError(null);
    const temp: Message = { id: "pending-user", role: "user", text, steps: [], created_at: new Date().toISOString() };
    setMessages((m) => [...m, temp]);
    try {
      const pair = await api.sendMessage(id, text);
      setMessages((m) => [...m.filter((x) => x.id !== temp.id), ...pair]);
      await refresh();
    } catch (err) {
      setMessages((m) => m.filter((x) => x.id !== temp.id));
      setError(err instanceof Error ? err.message : "The message didn't go through.");
    } finally {
      setSending(false);
    }
  }

  async function patchRules(rules: Partial<R>) {
    try {
      setProject(await api.patchProject(id, { rules }));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save the rule.");
    }
  }

  const runBatch = () => lock("batch", runBatchNow);
  async function runBatchNow() {
    if (starting || project?.stage) return;
    setStarting(true);
    try {
      setProject(await api.startBatch(id));
      brandsChanged();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not start a batch.");
    } finally {
      setStarting(false);
    }
  }

  const act = (idea: Idea, fn: () => Promise<Idea>) => lock(idea.id, () => actNow(idea, fn));
  async function actNow(idea: Idea, fn: () => Promise<Idea>) {
    if (busy.has(idea.id)) return;
    setBusy((s) => new Set(s).add(idea.id));
    try {
      const updated = await fn();
      setIdeas((list) => list.map((i) => (i.id === updated.id ? updated : i)));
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

  const open = detail ? ideas.find((i) => i.id === detail) : undefined;
  const status = project
    ? [project.stage && `Running · ${STAGE[project.stage]}`, project.rules.weekly && project.next_batch_at && `Next batch ${weekdayTime(project.next_batch_at)}`]
        .filter(Boolean)
        .join(" · ")
    : "";
  const placeholder = open ? "Ask about this idea…" : tab === "rules" ? "Change a rule…" : "Ask for changes…";
  const handle = brand.toLowerCase().replace(/[^a-z0-9]/g, "") || "brand";

  const panel = project && (
    <>
      <div className="flex h-14 shrink-0 items-center justify-between gap-3 px-5">
        <div className="flex rounded-lg bg-black/[0.045] p-0.5 text-[13px]">
          {TABS.map((t) => (
            <button
              key={t.key}
              onClick={() => {
                setTab(t.key);
                setDetail(null);
              }}
              className={`rounded-md px-3 py-1 transition-colors ${
                tab === t.key ? "bg-white font-medium shadow-[0_1px_2px_rgba(0,0,0,0.06)]" : "text-muted hover:text-ink"
              }`}
            >
              {t.label}
            </button>
          ))}
        </div>
        <div className="flex items-center gap-3">
          {status && (
            <span className="flex items-center gap-1.5 text-[12px] text-muted">
              {project.stage && <span className="size-1.5 rounded-full bg-pass" />}
              {status}
            </span>
          )}
          <button onClick={() => setPanelOpen(false)} className="text-[13px] text-muted md:hidden">
            Close
          </button>
        </div>
      </div>
      {project.error && <p className="px-5 pb-2 text-[13px] text-fail">{project.error}</p>}
      <div className="min-h-0 flex-1 overflow-y-auto px-5 pb-5">
        {tab === "pipeline" &&
          (open ? (
            <Detail idea={open} busy={busy.has(open.id)} onBack={() => setDetail(null)} onRender={() => act(open, () => api.render(open.id))} />
          ) : (
            <Pipeline project={project} ideas={ideas} onOpen={setDetail} onRunBatch={runBatch} starting={starting} />
          ))}
        {tab === "feed" && (
          <Feed
            reels={[...sections(ideas, project.rules).feed].reverse()}
            handle={handle}
            busy={busy.size > 0}
            onDecide={(idea, decision) => act(idea, () => api.decide(idea.id, decision))}
          />
        )}
        {tab === "rules" && <Rules rules={project.rules} onSave={patchRules} />}
      </div>
    </>
  );

  return (
    <div className="flex h-full">
      <Chat
        header={
          <>
            {brand && <Avatar name={brand} />}
            <span className="flex-1 truncate text-[15px] font-medium">{project?.name ?? ""}</span>
            <button onClick={() => setPanelOpen(true)} className="rounded-full border border-line px-3 py-1 text-[13px] md:hidden">
              {project?.stage ? "● " : ""}Pipeline
            </button>
          </>
        }
        messages={messages}
        speaker={brand}
        narrow
        pending={sending && <Thinking speaker={brand} />}
        after={
          <>
            {project?.stage && (
              <p className="text-[12px] text-muted">
                Rules: render above {project.rules.render_above}%, max {project.rules.max_renders} per batch
              </p>
            )}
            {error && <p className="text-[13px] text-fail">{error}</p>}
          </>
        }
        empty={
          <p className="pt-24 text-center text-sm text-muted">
            Tell me what you need. Try <span className="text-ink">“Run this week&apos;s batch”</span>.
          </p>
        }
        placeholder={placeholder}
        onSend={send}
        busy={sending || !project}
        seeds={project?.rules.seeds ?? "brand+wild"}
        onSeeds={(seeds) => patchRules({ seeds })}
      />

      <aside className="hidden w-[46%] max-w-[700px] min-w-[480px] shrink-0 flex-col border-l border-line bg-panel md:flex">{panel}</aside>
      {panelOpen && <div className="fixed inset-0 z-30 flex flex-col bg-panel md:hidden">{panel}</div>}

      {usingFake && <p className="pointer-events-none fixed right-3 bottom-1.5 text-[10px] text-faint">sample data</p>}
    </div>
  );
}
