"use client";

import { useState } from "react";
import type { Idea } from "@/lib/types";
import { tileColor } from "@/lib/ui";
import { Sim } from "./pipeline";

export function Feed({
  reels,
  handle,
  busy,
  onDecide,
}: {
  reels: Idea[];
  handle: string;
  busy: boolean;
  onDecide: (idea: Idea, decision: "post_ready" | "sent_back") => void;
}) {
  const [index, setIndex] = useState(0);
  const [progress, setProgress] = useState(0);
  const [muted, setMuted] = useState(true);
  const i = Math.min(index, Math.max(0, reels.length - 1));
  const reel = reels[i];

  if (!reel) {
    return <p className="pt-24 text-center text-sm text-muted">Nothing waiting. Reels land here once they&apos;re rendered.</p>;
  }

  const test = reel.video_test ?? reel.script_test;
  const reactions = reel.video_test?.reactions ?? reel.script_test?.reactions ?? [];

  return (
    <div className="flex h-full flex-col">
      <div key={reel.id} className="animate-rise flex flex-1 flex-col items-center justify-center gap-4 py-4 sm:flex-row">
        <button
          onClick={() => setMuted((m) => !m)}
          className="relative aspect-[9/16] h-[min(470px,60dvh)] shrink-0 overflow-hidden rounded-[34px] border-[7px] border-[#1b1b1b] text-left"
          style={{ background: tileColor(reel.id) }}
          title={muted ? "Tap for sound" : "Tap to mute"}
        >
          {reel.render?.video_url && (
            <video
              key={reel.id}
              src={reel.render.video_url}
              autoPlay
              loop
              playsInline
              muted={muted}
              onTimeUpdate={(e) => setProgress(e.currentTarget.currentTime / (e.currentTarget.duration || 1))}
              className="absolute inset-0 size-full object-cover"
            />
          )}
          <span className="absolute inset-0 bg-black/45" />
          <span className="absolute inset-x-5 top-1/2 -translate-y-1/2 text-center text-[19px] leading-snug font-bold text-white [text-shadow:0_1px_8px_rgba(0,0,0,0.35)]">
            {reel.hook}
          </span>
          <span className="absolute top-3 right-3 text-[10px] text-white/70">{muted ? "sound off" : "sound on"}</span>
          <span className="absolute inset-x-3 bottom-5 text-[11px] leading-snug text-white">
            @{handle} · {reel.caption}
          </span>
          <span className="absolute inset-x-3 bottom-2.5 h-[2px] rounded bg-white/25">
            <span className="block h-full rounded bg-white" style={{ width: `${progress * 100}%` }} />
          </span>
        </button>

        <div className="flex w-full max-w-[300px] shrink-0 flex-col gap-2 sm:w-[150px]">
          {test && (
            <div className="rounded-xl border border-line bg-white px-3 py-2.5">
              <p className="text-xl font-semibold tracking-tight">{test.score}%</p>
              <p className="text-[11px] leading-tight text-muted">
                {reel.video_test ? "retention estimate" : "script score"} <Sim test={test} />
              </p>
            </div>
          )}
          {reactions.map((x, n) => (
            <div key={n} className="rounded-xl border border-line bg-white px-3 py-2">
              <p className="text-[10.5px] text-muted">
                {x.persona}
                {x.at && ` · ${x.at}`}
              </p>
              <p className="mt-0.5 text-[12px] leading-snug">{x.text}</p>
            </div>
          ))}
        </div>
      </div>

      <div className="flex h-12 shrink-0 items-center justify-between">
        <div className="flex items-center gap-1 text-[13px] text-muted">
          <button onClick={() => setIndex(Math.max(0, i - 1))} disabled={i === 0} className="px-1.5 disabled:opacity-30" aria-label="Previous">
            ‹
          </button>
          {i + 1} of {reels.length}
          <button
            onClick={() => setIndex(Math.min(reels.length - 1, i + 1))}
            disabled={i >= reels.length - 1}
            className="px-1.5 disabled:opacity-30"
            aria-label="Next"
          >
            ›
          </button>
        </div>
        <div className="flex gap-2">
          <button
            onClick={() => onDecide(reel, "sent_back")}
            disabled={busy}
            className="h-9 rounded-lg border border-line bg-white px-3.5 text-[13px] font-medium disabled:opacity-40"
          >
            Send back
          </button>
          <button
            onClick={() => onDecide(reel, "post_ready")}
            disabled={busy}
            className="h-9 rounded-lg bg-accent px-3.5 text-[13px] font-medium text-white disabled:opacity-40"
          >
            Mark post-ready
          </button>
        </div>
      </div>
    </div>
  );
}
