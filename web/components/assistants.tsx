import { AudienceFeedback } from "./chat";
import { useSelection } from "./selection";
import { usingFake } from "@/lib/api";
import { useState } from "react";
import type { Idea, Project, Stage } from "@/lib/types";

const ASSISTANTS: { name: string; label: string; stages: Stage[]; icon: React.ReactNode }[] = [
  {
    name: "Inspiration fetcher", label: "Ideas",
    stages: ["ideas"],
    icon: (
      <svg width="15" height="15" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.2">
        <circle cx="8" cy="8" r="6.2" />
        <path d="M1.8 8h12.4M8 1.8c1.8 1.9 2.6 3.9 2.6 6.2S9.8 12.3 8 14.2M8 1.8C6.2 3.7 5.4 5.7 5.4 8s.8 4.3 2.6 6.2" />
      </svg>
    ),
  },
  {
    name: "Audience tester", label: "Audience",
    stages: ["script_test", "video_test"],
    icon: (
      <svg width="15" height="15" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.2">
        <circle cx="6" cy="5.5" r="2.3" />
        <path d="M1.8 13.5c.4-2.4 2-3.7 4.2-3.7s3.8 1.3 4.2 3.7" />
        <path d="M10.6 3.4a2.2 2.2 0 0 1 0 4.2M12 9.9c1.2.5 2 1.7 2.2 3.6" />
      </svg>
    ),
  },
  {
    name: "Reel renderer", label: "Render",
    stages: ["rendering"],
    icon: (
      <svg width="15" height="15" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.2">
        <rect x="4" y="1.8" width="8" height="12.4" rx="1.6" />
        <path d="M7.2 6.3v3.4L9.8 8z" fill="currentColor" stroke="none" />
      </svg>
    ),
  },
];

type Props = {
  project?: Project | null;
  ideas?: Idea[];
  starting: boolean;
  busy?: Set<string>;
  onRefine?: () => void;
  refresh?: () => Promise<void>;
  onBrief: () => void;
  ideasOpen: boolean;
  onIdeas: (open: boolean) => void;
  onRetest?: (drafts: Idea[]) => void;
  onRender?: (idea: Idea) => void;
  onOpen?: (idea: Idea) => void;
};

export function Assistants({ project, ideas = [], starting, busy, onBrief, ideasOpen, onIdeas, onRetest, onRender, onOpen, refresh, onRefine }: Props) {
  const [active, setActive] = useState(() => ideasOpen ? "Ideas" : "");
  const [assistantOpen, setAssistantOpen] = useState(false);
  const expanded = active === "Ideas" ? ideasOpen : assistantOpen;
  function closeAssistant() {
    setAssistantOpen(false);
    onIdeas(false);
  }
  const [downloading, setDownloading] = useState(false);
  const [offset, setOffset] = useState(0);
  const selection = useSelection(ideas);
  const hasSelection = !!project && selection.items.length > 0;
  const stage = project?.stage ?? null;
  const running = ideas.filter(i => i.render?.status === "running");
  const scripts = ideas.filter(i => !i.render || i.render.status === "failed");
  const tested = ideas.filter(i => i.script_test);
  const readyToRender = tested.filter(idea => !idea.render || idea.render.status === "failed").length;
  const selectedIds = new Set(selection.items.map(item => item.id));
  const retestDrafts = ideas.filter(idea => selectedIds.has(idea.id));
  const visibleReports = retestDrafts.length ? retestDrafts : tested.slice(0, 3);
  const rows = [...running, ...scripts];
  const start = offset < rows.length ? offset : 0;

  return <div className="assistants" onKeyDown={e => { if (expanded && e.key === "Escape") { e.preventDefault(); closeAssistant(); } }}>
    <div className="drawer" data-open={expanded} inert={!expanded}>
      <div className="overflow-hidden">
        <section className="mb-2 max-h-[34dvh] overflow-auto rounded-2xl border border-line bg-white p-3 text-xs shadow-xs">
          <div className="mb-2 flex items-center justify-between font-medium">
            {active === "Ideas" ? (project ? "Generate drafts" : "Get started") : ASSISTANTS.find(a => a.label === active)?.name}
            <button aria-label="Close assistant" onClick={()=>closeAssistant()} className="px-1 text-base text-muted">×</button>
          </div>
          {active && <div key={active} className="animate-rise space-y-2">
            {active === "Ideas" ? (
              <>
                <p className="text-muted">{project
                  ? "Describe what you want to make and how many drafts you need. You can include a website link."
                  : "Share the brand’s website or describe it in chat to start a project."}</p>
                <div className="flex justify-end">
                  <button className="primary" disabled={starting || !!stage} onClick={() => {closeAssistant(); onBrief();}}>
                    {project ? "Generate drafts" : "Continue in chat"}
                  </button>
                </div>
              </>
            ) : !project ? (
              <p className="text-muted">{active === "Audience"
                ? "Create a project to test drafts with an audience."
                : "Create a project to render videos from drafts."}</p>
            ) : active === "Render" && hasSelection && refresh ? (
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="text-muted">
                  {selection.eligible.length
                    ? `${selection.eligible.length} ${usingFake ? "sample" : "paid fal"} renders`
                    : "No selected reels are available to render."}
                </span>
                {!!selection.eligible.length && <button className="primary" disabled={selection.pending}
                  onClick={async () => { await selection.submit(refresh); closeAssistant(); }}>
                  {selection.pending ? "Queuing…" : "Confirm"}
                </button>}
              </div>
            ) : active === "Audience" ? (
              <>
                <p className="font-medium text-ink">
                  {readyToRender
                    ? `${readyToRender} tested ${readyToRender === 1 ? "draft" : "drafts"} available to select and render`
                    : `${tested.length} tested ${tested.length === 1 ? "draft" : "drafts"}`}
                </p>
                {visibleReports.map(idea => <details key={idea.id} className="audience-report" open={visibleReports.length === 1 || undefined}>
                  <summary>{idea.hook}</summary>
                  {idea.script_test ? <AudienceFeedback report={idea.script_test} /> : <p className="mt-1 text-muted">Waiting for audience feedback.</p>}
                </details>)}
                {onRetest && retestDrafts.length > 0 ? <button className="primary"
                  disabled={!!stage || retestDrafts.some(idea => busy?.has(idea.id) || idea.render?.status === "running")}
                  onClick={() => {closeAssistant(); onRetest(retestDrafts);}}>
                  Retest with audience{retestDrafts.length > 1 ? ` · ${retestDrafts.length}` : ""}
                </button> : <p className="text-muted">Select drafts on the canvas to retest them.</p>}
              </>
            ) : (
              <>
                {active === "Render" && <p className="text-muted">{ideas.length-rows.length} rendered · {running.length} in progress · {scripts.length} available</p>}
                {rows.slice(start, start+3).map(i =>
                  <div key={i.id} className="animate-rise flex items-center gap-2">
                    <button className="min-w-0 flex-1 truncate text-left hover:text-accent" onClick={()=>onOpen?.(i)}>{i.hook} ↗</button>
                    {active==="Render" && (i.render?.status==="running" ? <span className="animate-pulse">Rendering…</span> :
                      <button className="primary" disabled={!onRender || busy?.has(i.id) || !!stage} onClick={()=>onRender?.(i)}>Render</button>)}
                  </div>)}
                {rows.length>3 && <button className="text-accent" onClick={()=>setOffset(start+3>=rows.length?0:start+3)}>More drafts →</button>}
              </>
            )}
          </div>}
        </section>
      </div>
    </div>
    {project && selection.notice && <p className="mb-2 text-xs text-muted" role="status">{selection.notice}</p>}
    {hasSelection && <div className="chat-selection">
      <span aria-live="polite">{selection.items.length} selected</span>
      {selection.downloadable.length > 0 && <button disabled={downloading} onClick={async () => {
        setDownloading(true);
        try { await selection.download(); } finally { setDownloading(false); }
      }}>{downloading ? "Preparing…" : "Download"}</button>}
      {onRefine && <button disabled={!!stage} onClick={() => {closeAssistant(); onRefine();}}>Refine drafts</button>}
      <button disabled={selection.pending} onClick={() => { selection.clear(); closeAssistant(); }}>Clear</button>
    </div>}
    <div role="group" aria-label="Assistants" className="tools">
      {ASSISTANTS.map(a => <button key={a.label} title={a.name} data-selected={a.label==="Render" && hasSelection} aria-pressed={expanded && active===a.label}
        onClick={()=>{
          const open = !expanded || active!==a.label;
          setOffset(0); setAssistantOpen(open && a.label !== "Ideas"); setActive(a.label);
          onIdeas(open && a.label === "Ideas");
        }}>
        {a.icon}{a.label}
        {(a.stages.includes(stage) || (a.label==="Render" && running.length>0)) &&
          <span className="size-1.5 animate-pulse rounded-full bg-pass"/>}
      </button>)}
    </div>
  </div>;
}
