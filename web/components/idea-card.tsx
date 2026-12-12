"use client";

import { useEffect, useState } from "react";
import type { Idea } from "@/lib/types";

const card = "rounded-2xl border border-line bg-white p-5";
const primary =
  "h-9 rounded-full bg-[#111] px-4 text-sm font-medium text-white transition-opacity disabled:opacity-40";
const ghost = "h-9 rounded-full px-3 text-sm text-muted transition-colors hover:text-ink disabled:opacity-40";

export function CardSkeleton() {
  return (
    <div className={`${card} flex h-full min-h-60 flex-col gap-4`}>
      <div className="h-6 w-20 rounded-full bg-black/[0.04]" />
      <div className="space-y-2">
        <div className="h-5 w-11/12 animate-pulse rounded bg-black/[0.05]" />
        <div className="h-5 w-2/3 animate-pulse rounded bg-black/[0.05]" />
      </div>
      <div className="h-4 w-4/5 rounded bg-black/[0.03]" />
    </div>
  );
}

function Play({ size = 10 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 10 10" aria-hidden>
      <path d="M2 1.2v7.6L8.6 5z" fill="currentColor" />
    </svg>
  );
}

/** The hook as on-screen text, in CSS, over the video. */
function Overlay({ hook, small }: { hook: string; small?: boolean }) {
  return (
    <p
      className={`pointer-events-none absolute top-[22%] text-center font-semibold ${
        small ? "inset-x-3 text-[12px] leading-[1.6]" : "inset-x-6 text-[18px] leading-[1.6]"
      }`}
    >
      <span className="box-decoration-clone rounded bg-white/95 px-1.5 py-0.5 text-ink">{hook}</span>
    </p>
  );
}

/** Full-screen player with sound. */
export function Player({ idea, onClose }: { idea: Idea; onClose: () => void }) {
  useEffect(() => {
    const key = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", key);
    return () => window.removeEventListener("keydown", key);
  }, [onClose]);
  if (!idea.render?.video_url) return null;
  return (
    <div className="fixed inset-0 z-40 flex items-center justify-center bg-black/70 p-4" onClick={onClose}>
      <div
        className="relative aspect-[9/16] h-[min(86dvh,calc((100vw-2rem)*16/9))] overflow-hidden rounded-2xl bg-black"
        onClick={(e) => e.stopPropagation()}
      >
        <video src={idea.render.video_url} autoPlay loop playsInline controls className="absolute inset-0 size-full object-cover" />
        <Overlay hook={idea.hook} />
      </div>
      <button onClick={onClose} className="absolute top-4 right-5 text-sm text-white/80 hover:text-white">
        Close
      </button>
    </div>
  );
}

/** Reels tab: equal 9:16 tiles. */
export function ReelTile({ idea, onPlay }: { idea: Idea; onPlay: () => void }) {
  return (
    <button
      onClick={onPlay}
      className="group animate-rise relative aspect-[9/16] w-full overflow-hidden rounded-2xl border border-line bg-side text-left"
    >
      {idea.render?.video_url && (
        <video src={idea.render.video_url} autoPlay muted loop playsInline className="absolute inset-0 size-full object-cover" />
      )}
      <Overlay hook={idea.hook} small />
      <span className="absolute bottom-3 left-3 flex size-8 items-center justify-center rounded-full bg-white/90 text-ink transition-transform group-hover:scale-105">
        <Play />
      </span>
    </button>
  );
}

function Thumb({ idea, onPlay }: { idea: Idea; onPlay: () => void }) {
  const r = idea.render;
  if (!r || r.status === "failed") return null;
  const base = "relative aspect-[9/16] w-12 shrink-0 overflow-hidden rounded-lg bg-side";
  if (r.status === "running") return <div className={`${base} animate-pulse`} title="Rendering" />;
  return (
    <button onClick={onPlay} className={`${base} group`} title="Play reel">
      {r.video_url && <video src={r.video_url} muted playsInline preload="metadata" className="absolute inset-0 size-full object-cover" />}
      <span className="absolute inset-0 flex items-center justify-center text-ink">
        <span className="flex size-6 items-center justify-center rounded-full bg-white/90 transition-transform group-hover:scale-110">
          <Play size={8} />
        </span>
      </span>
    </button>
  );
}

export function IdeaCard({
  idea,
  busy,
  scoring,
  onStatus,
  onRender,
  onPlay,
}: {
  idea: Idea;
  busy: boolean;
  scoring: boolean;
  onStatus: (s: Idea["status"]) => void;
  onRender: () => void;
  onPlay: () => void;
}) {
  const [open, setOpen] = useState(false);
  const a = idea.audience;
  const rejected = idea.status === "rejected";
  const r = idea.render;

  return (
    <article className={`${card} animate-rise relative flex h-full min-h-60 flex-col gap-4 transition-opacity ${rejected ? "opacity-40" : ""}`}>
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

      {/* Quotes float over the card so opening them never reflows the grid. */}
      {open && a && (
        <>
          <div className="fixed inset-0 z-10" onClick={() => setOpen(false)} />
          <ul className="animate-rise absolute inset-x-3 top-12 z-20 space-y-2.5 rounded-xl border border-line bg-white p-4 shadow-[0_8px_30px_rgba(0,0,0,0.08)]">
            {a.quotes.map((q, n) => (
              <li key={n} className="text-sm">
                <span className="text-ink">“{q.text}”</span>
                <span className="block text-xs text-faint">{q.persona}</span>
              </li>
            ))}
          </ul>
        </>
      )}

      <div className="flex gap-4">
        <div className="min-w-0 flex-1 space-y-3">
          <h3 className="text-lg leading-snug font-medium tracking-tight">{idea.hook}</h3>
          <p className="text-sm leading-relaxed text-muted">{idea.concept}</p>
        </div>
        <Thumb idea={idea} onPlay={onPlay} />
      </div>

      {r?.status === "failed" && (
        <p className="line-clamp-2 text-xs leading-relaxed text-fail" title={r.error ?? undefined}>
          {r.error ?? "Render failed."}
        </p>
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
        {idea.status === "approved" && r?.status !== "done" && (
          <button className={primary} disabled={busy || r?.status === "running"} onClick={onRender}>
            {r?.status === "running" ? "Rendering…" : r?.status === "failed" ? "Render again" : "Render"}
          </button>
        )}
        {idea.status === "approved" && r?.status === "done" && (
          <button className={`${ghost} -ml-3`} onClick={onPlay}>
            Play reel
          </button>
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
