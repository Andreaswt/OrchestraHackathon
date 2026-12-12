import { useEffect, useRef } from "react";
import type { Idea } from "@/lib/types";

export type NoteKind = "script" | "recipe";

export function ReelNote({idea, version, kind, close}: {
  idea: Idea; version: number; kind: NoteKind; close: () => void;
}) {
  const card = useRef<HTMLElement>(null);
  const revision = idea.revisions?.[version-1];
  const test = revision?.hook ? revision.feedback : idea.video_test ?? idea.script_test;
  const full = kind === "recipe";
  useEffect(() => {
    card.current?.scrollIntoView({block:"nearest"});
  }, []);
  let word = 0;
  function reveal(text: string) {
    return text.split(/(\s+)/).map((part,i) => part.trim() ?
      <span key={i} style={{animationDelay:Math.min(1100,word++*18)+"ms"}}>{part}</span> : part);
  }
  return <article className="reel-note animate-rise" ref={card}>
    <header className="flex items-center justify-between">
      <strong>{full ? "Reel details" : "Draft"} · v{version}</strong>
      <button aria-label="Dismiss reel details" className="text-lg text-muted px-1" onClick={close}>×</button>
    </header>
    <div className="overflow-y-auto overscroll-contain pr-2" tabIndex={0}>
      {full && idea.word && <p>Seed · {idea.word}</p>}
      <h4>Scene</h4><p>{reveal(revision?.prompt ?? idea.concept)}</p>
      <h4>Caption</h4><p>{reveal(revision?.caption ?? idea.caption)}</p>
      {full && revision?.change && <><h4>Changes</h4><p>{reveal(revision.change)}</p></>}
      {full && test && <>
        <h4>LLM panel · {test.score}%</h4>
        <ul className="list-disc pl-4 space-y-2">
          {test.reactions.map((r,i)=><li key={i}><strong>{r.persona}</strong> — {reveal(r.text)}</li>)}
        </ul>
      </>}
    </div>
  </article>;
}
