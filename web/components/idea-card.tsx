"use client";

import { useState } from "react";
import type { Idea } from "@/lib/types";

const card = "rounded-2xl border border-line bg-white p-5";
const primary =
  "h-9 rounded-full bg-[#111] px-4 text-sm font-medium text-white transition-opacity disabled:opacity-40";
const ghost = "h-9 rounded-full px-3 text-sm text-muted transition-colors hover:text-ink disabled:opacity-40";

export function CardSkeleton() {
  return (
    <div className={`${card} flex min-h-56 flex-col gap-4`}>
      <div className="h-6 w-20 rounded-full bg-black/[0.04]" />
      <div className="space-y-2">
        <div className="h-5 w-11/12 animate-pulse rounded bg-black/[0.05]" />
        <div className="h-5 w-2/3 animate-pulse rounded bg-black/[0.05]" />
      </div>
      <div className="h-4 w-4/5 rounded bg-black/[0.03]" />
    </div>
  );
}

function Reel({ idea }: { idea: Idea }) {
  const r = idea.render;
  if (!r) return null;
  return (
    <div className="-mx-1 -mt-1 rounded-xl bg-side py-5">
    <div className="relative mx-auto aspect-[9/16] w-[56%] overflow-hidden rounded-lg bg-black/[0.04]">
      {r.status === "done" && r.video_url && (
        <video src={r.video_url} autoPlay muted loop playsInline className="absolute inset-0 size-full object-cover" />
      )}
      {r.status === "running" && <div className="absolute inset-0 animate-pulse bg-black/[0.04]" />}
      {r.status !== "failed" && (
        <p className="absolute inset-x-3 top-[22%] text-center text-[12px] leading-[1.6] font-semibold">
          <span className="box-decoration-clone rounded bg-white/95 px-1.5 py-0.5 text-ink">{idea.hook}</span>
        </p>
      )}
      {r.status === "running" && (
        <span className="absolute inset-x-0 bottom-3 text-center text-[11px] text-muted">Rendering</span>
      )}
      {r.status === "failed" && (
        <p className="absolute inset-0 flex items-center justify-center p-4 text-center text-xs text-fail">
          {r.error ?? "Render failed."}
        </p>
      )}
    </div>
    </div>
  );
}

export function IdeaCard({
  idea,
  busy,
  scoring,
  onStatus,
  onRender,
}: {
  idea: Idea;
  busy: boolean;
  scoring: boolean;
  onStatus: (s: Idea["status"]) => void;
  onRender: () => void;
}) {
  const [open, setOpen] = useState(false);
  const a = idea.audience;
  const rejected = idea.status === "rejected";
  const renderState = idea.render?.status;

  return (
    <article className={`${card} animate-rise flex min-h-56 flex-col gap-4 transition-opacity ${rejected ? "opacity-40" : ""}`}>
      <Reel idea={idea} />

      <div className="flex h-6 items-center justify-between gap-2">
        {idea.word ? (
          <span className="truncate rounded-full border border-line px-2.5 py-0.5 text-xs text-muted">{idea.word}</span>
        ) : (
          <span />
        )}
        {a ? (
          <button
            onClick={() => setOpen((v) => !v)}
            title={a.source === "brox" ? "Scored by Brox audience twins" : "Scored by LLM stand-in twins, not Brox"}
            className="flex shrink-0 items-center gap-1.5 text-sm"
          >
            <span className="text-[10px] tracking-wide text-faint uppercase">{a.source === "brox" ? "Brox" : "LLM"}</span>
            <span className="font-medium tabular-nums">{a.score}</span>
            <span className={a.verdict === "pass" ? "text-pass" : "text-fail"}>{a.verdict === "pass" ? "✓" : "✕"}</span>
          </button>
        ) : (
          scoring && <span className="h-4 w-10 animate-pulse rounded bg-black/[0.05]" />
        )}
      </div>

      <h3 className="text-lg leading-snug font-medium tracking-tight">{idea.hook}</h3>
      <p className="text-sm leading-relaxed text-muted">{idea.concept}</p>

      {open && a && (
        <ul className="animate-rise space-y-2 border-t border-line pt-4">
          {a.quotes.map((q, n) => (
            <li key={n} className="text-sm">
              <span className="text-ink">“{q.text}”</span>
              <span className="block text-xs text-faint">{q.persona}</span>
            </li>
          ))}
        </ul>
      )}

      <div className="mt-auto flex items-center gap-1 pt-1">
        {idea.status === "new" && (
          <>
            <button className={primary} disabled={busy} onClick={() => onStatus("approved")}>
              Approve
            </button>
            <button className={ghost} disabled={busy} onClick={() => onStatus("rejected")}>
              Reject
            </button>
          </>
        )}
        {idea.status === "approved" && renderState !== "done" && (
          <button
            className={primary}
            disabled={busy || renderState === "running"}
            onClick={onRender}
          >
            {renderState === "running" ? "Rendering…" : renderState === "failed" ? "Try again" : "Render"}
          </button>
        )}
        {idea.status === "approved" && renderState === "done" && idea.render?.video_url && (
          <a href={idea.render.video_url} target="_blank" rel="noreferrer" className={`${ghost} -ml-3 inline-flex items-center`}>
            Open video
          </a>
        )}
        {rejected && (
          <button className={`${ghost} -ml-3`} disabled={busy} onClick={() => onStatus("new")}>
            Restore
          </button>
        )}
      </div>
    </article>
  );
}
