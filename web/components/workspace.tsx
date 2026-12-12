"use client";

import { useSearchParams } from "next/navigation";
import { Inspiration } from "./inspiration";
import { ReelNote, type NoteKind } from "./reel-note";
import { useCallback, useEffect, useRef, useState } from "react";
import { api, brandsChanged, retestAudience, stopDraftJob, usingFake } from "@/lib/api";
import type { Idea, Message, PanoReference, Project, Stage, Step } from "@/lib/types";
import { renderProgress } from "@/lib/ui";
import { useLock } from "@/lib/use-lock";
import { Chat, Steps, Thinking } from "./chat";
import { useSelection } from "./selection";
import { Assistants } from "./assistants";
import { Gallery } from "./gallery";
import { Avatar } from "./sidebar";

export function Workspace({ id }: { id: string }) {
  const params = useSearchParams();
  const [inspirationOpen, setInspirationOpen] = useState(() => !!params.get("inspiration"));
  const [references, setReferences] = useState<PanoReference[]>([]);
  function toggleReference(item: PanoReference) {
    setReferences(current => current.some(ref => ref.id === item.id) ? current.filter(ref => ref.id !== item.id) :
      current.length < 6 ? [...current, item] : current);
    if (!references.some(ref => ref.id === item.id) && references.length < 6 && !item.video) {
      fetch(`/pano-api/preview?item=${encodeURIComponent(item.id)}`)
        .then(response => response.json())
        .then(preview => setReferences(current => current.map(ref => ref.id === item.id
          ? {...ref, description: preview.description || ref.description, video: preview.video || ref.video}
          : ref)))
        .catch(() => {});
    }
  }
  const [project, setProject] = useState<Project | null>(null);
  const [brand, setBrand] = useState("");
  const [ideas, setIdeas] = useState<Idea[]>([]);
  const [messages, setMessages] = useState<Message[]>([]);
  const [note,setNote] = useState<NoteKind | null>(null);
  const [preview, setPreview] = useState("");
  const [choice, setChoice] = useState<number | null>(null);
  const [revise, setRevise] = useState(false);
  const request = useRef<AbortController | null>(null);
  const input = useRef<HTMLTextAreaElement>(null);
  const select = useCallback((id:string) => {
    if (id) setInspirationOpen(false);
    setChoice(null);
    setRevise(false);
    setNote(null);
    setPreview(id);
  }, []);
  const target = ideas.find(i=>i.id===preview);
  const version = choice === null ? target?.revisions?.length || 1 : choice+1;
  const revision = target?.revisions?.[version-1];
  const hook = revision?.hook ?? target?.hook;
  const latest = version === (target?.revisions?.length || 1);
  function toggleNote(kind: NoteKind) {
    setPanelOpen(false);
    setNote(old => old===kind ? null : kind);
  }
  function focusChat(edit:boolean) {
    setRevise(edit);
    setPanelOpen(false);
    input.current?.focus();
  }
  const [sending, setSending] = useState(false);
  const [stoppingJob, setStoppingJob] = useState<string | null>(null);
  const [starting, setStarting] = useState(false);
  const [briefMode, setBriefMode] = useState<"new" | "refine" | null>(null);
  const pendingBrief = messages.find(message => message.draft_brief);
  const [busy, setBusy] = useState<Set<string>>(new Set());
  const [error, setError] = useState<string | null>(null);
  const [panelOpen, setPanelOpen] = useState(false);
  const lastStage = useRef<Stage | undefined>(undefined);
  const lock = useLock();
  const selection = useSelection();
  const hasSelection = selection.items.length > 0;
  const [refining, setRefining] = useState(false);
  const draftVersions = Object.fromEntries(selection.items.filter(item => ideas.some(idea =>
    idea.id === item.id && idea.render?.status !== "done" && idea.render?.status !== "running"
  )).map(item => [item.id, item.version]));
  const canRefine = !usingFake && Object.keys(draftVersions).length > 0;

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
  }, [id, setError]);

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
    if (pendingBrief?.draft_brief?.count && !target && !hasSelection && /^approve(?: the brief)?[.!]?$/i.test(text)) {
      await approve(pendingBrief.id);
      return;
    }
    const controller = new AbortController();
    request.current = controller;
    setNote(null);
    setSending(true);
    setError(null);
    const temp: Message = { id: "pending-user", role: "user", text, steps: [], created_at: new Date().toISOString() };
    setMessages((m) => [...m, temp]);
    try {
      const refineSelected = canRefine && (refining || /^(?:please\s+)?refine\b/i.test(text));
      const generating = !revise && /\b(?:generate|write|create|make|want|need)\b[\s\S]*\bdrafts?\b/i.test(text);
      const countChange = !revise && !target && !hasSelection && /^(?:(?:please )?(?:it should be|make (?:it|that)|change (?:it|the count) to|set the count to|actually|i (?:want|meant)) +)?\d+ *(?:(?:video )?drafts?)? *(?:instead|please)?[.!?]?$/i.test(text.trim());
      const preparing = !refineSelected && (briefMode !== null || generating || countChange || (!!pendingBrief && !target && !hasSelection));
      const briefReferences = preparing && !countChange ? references : [];
      const pair = preparing
        ? await api.prepareBrief(id, text, !countChange && (briefMode === "new" || (generating && !pendingBrief)), controller.signal,
          briefReferences.map(({title, description}) => ({title, description})))
        : await api.sendMessage(id, text, refineSelected ? {refine:draftVersions} :
        target && !hasSelection && !generating ? {idea_id:target.id, version, revise} : undefined, controller.signal);
      if (controller.signal.aborted) {
        setMessages(m => m.filter(message => message.id !== temp.id));
        return;
      }
      if (preparing) {
        setBriefMode(null);
        if (pair.some(message => message.draft_brief) && briefReferences.length) {
          const used = new Set(briefReferences.map(reference => reference.id));
          setReferences(current => current.filter(reference => !used.has(reference.id)));
        }
      }
      if (refineSelected) {
        setRefining(false);
        selection.clear();
      }
      if (target && pair[1]?.text.startsWith("Saved v")) {
        setChoice(null);
        setRevise(false);
      }
      setMessages(m => [...m.filter(x => x.id !== temp.id).map(x =>
        pair.some(message => message.draft_brief) && x.draft_brief ? {...x, draft_brief: undefined} : x
      ), ...pair]);
      await refresh();
    } catch (err) {
      setMessages((m) => m.filter((x) => x.id !== temp.id));
      if (!controller.signal.aborted) setError(err instanceof Error ? err.message : "The message didn't go through.");
    } finally {
      request.current = null;
      setSending(false);
    }
  }

  async function stopJob(messageId: string) {
    setStoppingJob(messageId);
    try {
      const result = await stopDraftJob(id);
      if (!result.stopping) setStoppingJob(null);
      await refresh();
    } catch {
      setStoppingJob(null);
    }
  }

  function focusBrief(mode: "new" | "refine") {
    setInspirationOpen(false);
    select("");
    selection.clear();
    setBriefMode(mode);
    setPanelOpen(false);
    input.current?.focus();
  }

  const approve = (messageId: string) => lock("approve", async () => {
    if (starting || project?.stage) return;
    setStarting(true);
    setError(null);
    try {
      setProject(await api.approveBrief(id, messageId));
      setBriefMode(null);
      await refresh();
      brandsChanged();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Couldn’t approve the brief.");
    } finally {
      setStarting(false);
    }
  });

  const retest = (drafts: Idea[]) => lock("audience-retest", async () => {
    if (!project || project.stage || drafts.some(draft => draft.render?.status === "running")) return;
    setError(null);
    try {
      setProject(await retestAudience(id, drafts.map(draft => draft.id)));
      await refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Couldn’t start the audience retest.");
    }
  });

  const act = (idea: Idea, fn: () => Promise<Idea>) => lock(idea.id, () => actNow(idea, fn));
  async function actNow(idea: Idea, fn: () => Promise<Idea>) {
    if (busy.has(idea.id)) return;
    setError(null);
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

  const panel = project && <Gallery scriptOpen={note==="script"} onScript={()=>toggleNote("script")}
    selected={preview} select={select} choice={choice} setIndex={setChoice} project={project} ideas={ideas}
    onClose={() => setPanelOpen(false)} />;
  const hasVideo = latest ? target?.render?.status === "done" : !!revision?.url;
  const audienceReport = latest ? target?.script_test : revision?.feedback;
  const hasScore = latest ? target?.script_test != null : revision?.script != null;
  const testing = latest && project?.stage === "script_test" && !hasScore;
  const isRendering = latest && target?.render?.status === "running";
  const failed = latest && target?.render?.status === "failed";
  const progress: Step[] = [
    {label:"Draft ready", done:true},
    {label:testing ? "Running audience test…" : "Audience test", done:hasScore, pending:!testing, report:audienceReport ?? undefined},
    {label:isRendering ? renderProgress(target?.render) : failed ? "Render failed" : hasVideo ? "Rendered" : hasScore ? "Ready for render" : "Render", done:hasVideo, pending:!isRendering},
  ];
  const stages = ["ideas", "script_test", "rendering", "video_test"];
  const stageIndex = project?.stage ? stages.indexOf(project.stage) : -1;
  const runningMessage = stageIndex >= 0 ? messages.map(m => m.steps.some(step => !step.done)).lastIndexOf(true) : -1;
  const runningDraftJob = !usingFake && (project?.stage === "ideas" || project?.stage === "script_test");
  const activeJob = runningDraftJob ? messages[runningMessage] : undefined;
  const upcoming = ["Write drafts", "Audience test"];
  const displayedMessages = messages.map((message, index) => {
    if (message.draft_brief && project && !/\*\*\d+ seconds? per video\*\*/.test(message.text)) {
      const [heading, ...body] = message.text.split("\n\n");
      const seconds = project.rules.video_duration;
      const length = `**${seconds} ${seconds === 1 ? "second" : "seconds"} per video**`;
      return {...message, text: [heading, length, ...body].join("\n\n")};
    }
    if (index !== runningMessage) return message;
    return {...message, steps: [...message.steps, ...upcoming.slice(message.text.startsWith("Refining") ? 2 : stageIndex+1)
      .map(label => ({label, done:false, pending:true}))]};
  });

  return (
    <div className="project-workspace relative flex h-full">
      <Chat
        header={
          <>
            {brand && <Avatar name={brand} />}
            <span className="flex-1 truncate text-[15px] font-medium">{id === "exam-season" ? "Exam season push" : project?.name}
</span>
            <button onClick={() => setPanelOpen(true)} className="rounded-full border border-line px-3 py-1 text-[13px] md:hidden">
              {project?.stage ? "● " : ""}Videos
            </button>
          </>
        }
        messages={displayedMessages}
        messageFooter={message => message.draft_brief && (
          <div className="reel-commands">
            {message.draft_brief.count ? (
              <button className="render-next" disabled={sending || starting || !!project?.stage}
                onClick={() => approve(message.id)}>{starting ? "Starting…" : "Approve brief"}</button>
            ) : <p className="w-full text-sm text-muted">How many drafts would you like?</p>}
            <button disabled={sending || starting} onClick={() => focusBrief("refine")}>Refine brief</button>
          </div>
        )}
        speaker={brand}
        narrow
        pending={sending && <Thinking speaker={brand} />}
        after={
          <>
            {target && note && <ReelNote key={target.id+version+note} idea={target} version={version} kind={note} close={()=>setNote(null)}/>}
            {(error || project?.error) && <p className="text-[13px] text-muted" role="status">{error || project?.error}</p>}
          </>
        }
        empty={
          <p className="pt-24 text-center text-sm text-muted">
            Tell me what you need. Try <span className="text-ink">“Generate 10 drafts”</span>.
          </p>
        }
        inputRef={input}
        tools={<>
          {references.length > 0 && <div className="inspiration-tags" aria-label="Selected inspiration">
            <span className="inspiration-tag-count">{references.length} {references.length === 1 ? "format" : "formats"}</span>
            {references.map(item => <button key={item.id} title={item.title} aria-label={`Remove reference ${item.title}`} onClick={() => toggleReference(item)}>
              {/* eslint-disable-next-line @next/next/no-img-element */}
              {item.image && <img src={item.image} alt="" />}
              <span aria-hidden="true">×</span>
            </button>)}
          </div>}
          {target && !hasSelection ? <div className="reel-tag animate-rise">
          <div className="flex items-center gap-2">
            <b>v{version}</b><span className="min-w-0 flex-1 whitespace-normal wrap-anywhere" title={hook}>{hook}</span>
            <button aria-label="Remove reel from chat" onClick={()=>select("")}>×</button>
          </div>
          <div className="mt-2 animate-rise" key={target.id+":"+version}><Steps steps={progress}/></div>
          <div className="reel-commands">
            {!usingFake && <button disabled={target.render?.status === "running" || !!project?.stage} aria-pressed={revise} onClick={()=>focusChat(true)}>Change draft</button>}
            <button aria-pressed={!revise} onClick={()=>focusChat(false)}>Ask about reel</button>
            {latest && <button className={!hasVideo && revision ? "render-next" : undefined} disabled={sending || busy.has(target.id) || !!project?.stage || target.render?.status==="running"}
                onClick={()=>act(target,()=>api.render(target.id, true))}>
                {target.render?.status==="running"?"Rendering…":hasVideo?"Rerender":"Render"}
              </button>}
            {!usingFake && latest && <button disabled={!!project?.stage || target.render?.status === "running"}
              onClick={() => retest([target])}>{hasScore ? "Retest with audience" : "Test with audience"}</button>}
            <button aria-pressed={note==="recipe"} onClick={()=>toggleNote("recipe")}>Reel details</button>
          </div>
        </div> : null}
        <Assistants onRefine={canRefine ? () => {
          setRefining(true);
          setPanelOpen(false);
          input.current?.focus();
        } : undefined} refresh={refresh} project={project} ideas={ideas}
          starting={starting} busy={busy}
          onRetest={usingFake ? undefined : retest} onBrief={() => focusBrief("new")} ideasOpen={inspirationOpen} onIdeas={setInspirationOpen} onRender={idea => act(idea, () => api.render(idea.id))}
          onOpen={idea => {
            select(idea.id);
            setPanelOpen(window.innerWidth < 768);
          }} /></>}
        placeholder={briefMode ? briefMode === "new" ? "Describe what you want to make…" : "What should change in the brief?" : hasSelection ? canRefine && refining ? "How should these drafts change?" : "Ask about the videos…" : target ? revise ? "What should change?" : "Ask about this version…" : pendingBrief ? "Edit the brief, e.g. “Make them 8 seconds”" : "Ask about the videos…"}
        onSend={send}
        onStop={sending ? () => request.current?.abort() : undefined}
        activeJob={activeJob ? {
          messageId: activeJob.id, stop: () => void stopJob(activeJob.id), stopping: stoppingJob === activeJob.id,
        } : undefined}
        busy={sending || !project}
      />

      <aside className="relative hidden w-[66%] max-w-[calc(100%-260px)] shrink-0 flex-col overflow-hidden border-l border-line bg-panel md:flex">{panel}</aside>
      <Inspiration projectId={id} suggested={project?.angle || brand} open={inspirationOpen} close={() => setInspirationOpen(false)}
        selected={references} toggle={toggleReference} useReferences={() => focusBrief(pendingBrief ? "refine" : "new")} />
      {panelOpen && <div className="fixed inset-0 z-30 flex flex-col bg-panel md:hidden">{panel}</div>}

      {usingFake && <p className="pointer-events-none fixed left-3 bottom-1.5 text-[10px] text-faint">sample data</p>}
    </div>
  );
}
