"use client";

import { Fragment, useEffect, useRef, useState } from "react";
import type { Message, Reaction, Step, Test } from "@/lib/types";
import { stamp } from "@/lib/ui";
import { DraftMap } from "./draft-map";

/** Plain text with **bold** and blank-line paragraphs. */
function Rich({ text }: { text: string }) {
  return (
    <>
      {text.split(/\n{2,}/).map((para, n) => (
        <p key={n} className={n ? "mt-3" : ""}>
          {para.split(/(\*\*[^*]+\*\*)/).map((part, k) =>
            part.startsWith("**") && part.endsWith("**") ? (
              <strong key={k} className="font-semibold">
                {/\d+ seconds? per video/.test(part)
                  ? <mark className="rounded bg-[#e6eeff] px-1.5 py-0.5 text-[#244776]">{part.slice(2, -2)}</mark>
                  : part.slice(2, -2)}
              </strong>
            ) : (
              <Fragment key={k}>{part}</Fragment>
            ),
          )}
        </p>
      ))}
    </>
  );
}

const REACTION_LABELS: Record<Reaction["verdict"], string> = {
  stops: "Would watch",
  maybe: "Might watch",
  scrolls: "Would scroll",
};

export function AudienceFeedback({report}: {report:Test}) {
  const liked = report.reactions.find(reaction => reaction.verdict === "stops");
  const concern = report.reactions.find(reaction => reaction.verdict !== "stops");
  return <div className="animate-rise space-y-2 pt-2 text-xs text-muted">
      <p className="font-medium">{report.source === "simulated" ? "Simulated audience feedback" : "Audience feedback"}</p>
      {liked && <p><strong className="text-ink">What worked</strong><br />“{liked.text}”</p>}
      {concern && <p><strong className="text-ink">What held people back</strong><br />“{concern.text}”</p>}
      {!liked && !concern && <p>No written feedback available.</p>}
      {!!report.review?.passes && <p>{report.review.passes} refinement {report.review.passes === 1 ? "pass" : "passes"} · {report.review.improved ? "Improved draft kept" : "Original draft kept"}</p>}
      {report.reactions.length > 0 && <details className="audience-report border-t border-line pt-2">
        <summary className="font-medium text-ink">Individual reactions ({report.reactions.length})</summary>
        <ul className="animate-rise mt-1 divide-y divide-line">
          {report.reactions.map((reaction, index) => <li key={index} className="space-y-1 py-2">
            <div className="flex flex-wrap items-baseline justify-between gap-x-3">
              <strong className="wrap-anywhere font-medium text-ink">{reaction.persona.trim() || `Panelist ${index + 1}`}</strong>
              <span>{REACTION_LABELS[reaction.verdict]}{reaction.at && ` · ${reaction.at}`}</span>
            </div>
            {reaction.text && <p className="wrap-anywhere">“{reaction.text}”</p>}
          </li>)}
        </ul>
      </details>}
    </div>;
}

export function Steps({ steps }: { steps: Step[] }) {
  if (!steps.length) return null;
  const writingIndex = steps.findIndex(step => step.draft_map);
  const writing = steps[writingIndex];
  // The server attaches the map to writing so it can add points before testing starts.
  const mapIndex = writing && steps[writingIndex + 1] ? writingIndex + 1 : writingIndex;
  return (
    <ul className="space-y-2 rounded-xl bg-[#fafaf9] px-3 py-2.5 text-[13.5px] text-[#3d4540]">
      {steps.map((s, n) => {
        const label = s.label.replace(/\s*\(above \d+%\)/g, "").replace(/\bscripts?\b/g, word => word === "script" ? "draft" : "drafts");
        const points = n === mapIndex ? writing?.draft_map : undefined;
        const live = !!points && (s.pending ? writing?.done === false : !s.done);
        return <li key={n} className="step-row flex items-start gap-2.5" style={{animationDelay: n*45+"ms"}}>
          {s.done ? (
            <svg width="16" height="16" viewBox="0 0 16 16" className="step-done mt-0.5 shrink-0">
              <circle cx="8" cy="8" r="8" fill="#0cab49" />
              <path d="M4.6 8.2l2.2 2.2 4.6-4.8" fill="none" stroke="white" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" />
            </svg>
          ) : s.pending ? (
            <span className="mt-0.5 size-4 shrink-0 rounded-full border-[1.5px] border-slate-300" />
          ) : (
            <span className="mt-0.5 size-4 shrink-0 animate-spin rounded-full border-[1.5px] border-accent/25 border-t-accent" />
          )}
          <div className="min-w-0 flex-1">
            {s.report || points ? <details className="audience-report" open={live}>
              <summary>{label}</summary>
              {s.report && <AudienceFeedback report={s.report} />}
              {points && <DraftMap points={points} live={live} />}
            </details> : <span>{label}</span>}
            {s.images && <ul className="mt-2 grid grid-cols-4 gap-1.5">
              {s.images.map(({ image, url, title }) => <li key={image} className="min-w-0">
                <a href={url} className="block overflow-hidden rounded-md border border-line bg-white" target="_blank" rel="noreferrer" title={title}>
                  {/* eslint-disable-next-line @next/next/no-img-element */}
                  <img src={image} alt={title} loading="lazy" referrerPolicy="no-referrer" className="aspect-square w-full object-cover" />
                </a>
              </li>)}
            </ul>}
            {s.substep && <div key={s.substep} className="animate-rise mt-1 flex items-center gap-2 text-xs text-muted" role="status">
              <span aria-hidden="true" className="size-1.5 shrink-0 animate-pulse rounded-full bg-accent" />{s.substep}
            </div>}
          </div>
        </li>;
      })}
    </ul>
  );
}

function Bubble({ m, speaker, stepsFirst, footer }: { m: Message; speaker: string; stepsFirst?: boolean; footer?: React.ReactNode }) {
  if (m.role === "user") {
    return (
      <div className="animate-rise flex justify-end">
        <p className="max-w-[94%] whitespace-pre-wrap wrap-anywhere rounded-2xl bg-userpill px-4 py-2.5 text-[14.5px] leading-[21px]">{m.text}</p>
      </div>
    );
  }
  return (
    <div className="animate-rise">
      <p className="mb-1.5 text-xs text-muted">{speaker}</p>
      <div className="assistant-card space-y-3 rounded-xl border border-line bg-white p-4 text-[14.5px] leading-[21px]">
        {stepsFirst && <Steps steps={m.steps} />}
        {m.text && <Rich text={m.text} />}
        {!stepsFirst && <Steps steps={m.steps} />}
        {footer}
      </div>
    </div>
  );
}

export function Thinking({ speaker, label }: { speaker: string; label?: string }) {
  return (
    <div className="animate-rise">
      <p className="mb-1.5 text-xs text-muted">{speaker}</p>
      <div className="rounded-2xl border border-line bg-white p-5">
        {label ? (
          <Steps steps={[{ label, done: false }]} />
        ) : (
          <span className="flex gap-1">
            {[0, 1, 2].map((n) => (
              <span key={n} className="size-1.5 animate-pulse rounded-full bg-faint" style={{ animationDelay: `${n * 150}ms` }} />
            ))}
          </span>
        )}
      </div>
    </div>
  );
}

function Composer({
  placeholder,
  onSend,
  onStop,
  stopping,
  busy,
  inputRef,
}: {
  placeholder: string;
  onSend: (text: string) => void;
  onStop?: () => void;
  stopping?: boolean;
  busy: boolean;
  inputRef?: React.RefObject<HTMLTextAreaElement | null>;
}) {
  const [text, setText] = useState("");
  const can = text.trim().length > 0 && !busy;
  function submit(e: React.FormEvent) {
    e.preventDefault();
    if (!can) return;
    onSend(text.trim());
    setText("");
  }
  return (
    <form onSubmit={submit} className="flex items-center gap-2 rounded-[26px] border border-line bg-white py-2 pr-2 pl-4 shadow-[0_2px_8px_rgba(0,0,0,0.04)]">
      <textarea
        rows={1}
        aria-label="Message"
        onKeyDown={e => {
          if (e.key !== "Enter" || e.shiftKey || e.nativeEvent.isComposing) return;
          e.preventDefault();
          e.currentTarget.form?.requestSubmit();
        }}
        ref={inputRef}
        value={text}
        onChange={(e) => setText(e.target.value)}
        placeholder={placeholder}
        className="max-h-28 min-w-0 flex-1 resize-none bg-transparent py-1.5 text-[14.5px] [field-sizing:content] outline-none placeholder:text-faint"
      />
      {onStop ? <button type="button" aria-label="Stop" title="Stop" disabled={stopping}
        className="grid size-9 shrink-0 place-items-center rounded-full bg-accent text-white disabled:opacity-50"
        onClick={onStop}>
        <span aria-hidden="true" className="size-2.5 rounded-[2px] bg-current" />
      </button> : <button
        type="submit"
        disabled={!can}
        aria-label="Send"
        className="flex size-9 shrink-0 items-center justify-center rounded-full bg-accent text-white transition-opacity disabled:cursor-default disabled:bg-[#7da9ee]"
      >
        <svg width="14" height="14" viewBox="0 0 14 14" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round">
          <path d="M7 12V2M3 6l4-4 4 4" />
        </svg>
      </button>}
    </form>
  );
}

export function Chat({
  header,
  messages,
  speaker,
  stepsFirst,
  pending,
  after,
  footer,
  empty,
  narrow,
  tools,
  activeJob,
  messageFooter,
  ...composer
}: {
  header: React.ReactNode;
  messages: Message[];
  speaker: string;
  stepsFirst?: boolean;
  pending?: React.ReactNode;
  after?: React.ReactNode;
  footer?: React.ReactNode;
  empty?: React.ReactNode;
  tools?: React.ReactNode;
  messageFooter?: (message: Message) => React.ReactNode;
  activeJob?: { messageId: string; stop: () => void; stopping: boolean };
  narrow?: boolean;
  placeholder: string;
  onSend: (text: string) => void;
  onStop?: () => void;
  stopping?: boolean;
  busy: boolean;
  inputRef?: React.RefObject<HTMLTextAreaElement | null>;
}) {
  const scroller = useRef<HTMLDivElement>(null);
  const last = messages.at(-1);
  const mapVisible = !!last?.steps.find(step => step.draft_map);
  const lastKey = `${messages.length}:${last?.steps.filter((s) => s.done).length ?? 0}:${pending ? 1 : 0}:${mapVisible}`;
  useEffect(() => {
    scroller.current?.scrollTo({ top: scroller.current.scrollHeight, behavior: "auto" });
  }, [lastKey]);

  const width = narrow ? "max-w-[600px]" : "max-w-[780px]";
  return (
    <section className="flex h-full min-w-0 flex-1 flex-col bg-[#fcfcfd]">
      <header className="flex h-14 shrink-0 items-center gap-2.5 border-b border-line px-5">{header}</header>
      <div ref={scroller} className="flex-1 overflow-y-auto px-5 motion-safe:scroll-smooth">
        <div className={`mx-auto flex ${width} flex-col gap-5 py-6`}>
          {messages.length > 0 && <p className="text-center text-xs text-muted">{stamp(messages[0].created_at)}</p>}
          {messages.length === 0 && !pending && empty}
          {messages.map((m) => (
            <Bubble key={m.id} m={m} speaker={speaker} stepsFirst={stepsFirst} footer={
              activeJob?.messageId === m.id ? (
                <button type="button" className="job-stop" onClick={activeJob.stop} disabled={activeJob.stopping}>
                  <span aria-hidden="true" className="size-2 rounded-[2px] bg-current" />
                  {activeJob.stopping ? "Stopping…" : "Stop"}
                </button>
              ) : messageFooter?.(m) ?? (m === last ? footer : undefined)
            } />
          ))}
          {pending}
          {after}
        </div>
      </div>
      <div className={`mx-auto w-full ${width} shrink-0 px-5 pb-5`}>
        {tools}
        <Composer {...composer} />
      </div>
    </section>
  );
}
