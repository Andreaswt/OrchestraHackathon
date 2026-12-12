"use client";

import { Fragment, useEffect, useRef, useState } from "react";
import type { Message, Rules, Step } from "@/lib/types";
import { stamp } from "@/lib/ui";

/** Plain text with **bold** and blank-line paragraphs. */
function Rich({ text }: { text: string }) {
  return (
    <>
      {text.split(/\n{2,}/).map((para, n) => (
        <p key={n} className={n ? "mt-3" : ""}>
          {para.split(/(\*\*[^*]+\*\*)/).map((part, k) =>
            part.startsWith("**") && part.endsWith("**") ? (
              <strong key={k} className="font-semibold">
                {part.slice(2, -2)}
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

export function Steps({ steps }: { steps: Step[] }) {
  if (!steps.length) return null;
  return (
    <ul className="space-y-2 rounded-xl bg-side px-4 py-3 text-[13.5px] text-[#3d4540]">
      {steps.map((s, n) => (
        <li key={n} className="flex items-center gap-2.5">
          {s.done ? (
            <svg width="16" height="16" viewBox="0 0 16 16" className="shrink-0">
              <circle cx="8" cy="8" r="8" fill="#3f9a4f" />
              <path d="M4.6 8.2l2.2 2.2 4.6-4.8" fill="none" stroke="white" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" />
            </svg>
          ) : (
            <span className="size-4 shrink-0 animate-pulse rounded-full border-[1.5px] border-accent/70" />
          )}
          <span>{s.label}</span>
        </li>
      ))}
    </ul>
  );
}

function Bubble({ m, speaker, stepsFirst, footer }: { m: Message; speaker: string; stepsFirst?: boolean; footer?: React.ReactNode }) {
  if (m.role === "user") {
    return (
      <div className="flex justify-end">
        <p className="max-w-[80%] rounded-2xl bg-userpill px-4 py-2 text-[14.5px] leading-relaxed">{m.text}</p>
      </div>
    );
  }
  return (
    <div>
      <p className="mb-1.5 text-xs text-muted">{speaker}</p>
      <div className="space-y-4 rounded-2xl border border-line bg-white p-5 text-[14.5px] leading-relaxed">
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

const SEEDS: { value: Rules["seeds"]; label: string }[] = [
  { value: "brand+wild", label: "brand + wild" },
  { value: "brand", label: "brand only" },
  { value: "wild", label: "wild only" },
];

function Composer({
  placeholder,
  onSend,
  busy,
  seeds,
  onSeeds,
  inputRef,
}: {
  placeholder: string;
  onSend: (text: string) => void;
  busy: boolean;
  seeds: Rules["seeds"];
  onSeeds: (s: Rules["seeds"]) => void;
  inputRef?: React.RefObject<HTMLInputElement | null>;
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
    <form onSubmit={submit} className="flex items-center gap-2 rounded-2xl border border-line bg-white py-2 pr-2 pl-4 shadow-[0_2px_8px_rgba(0,0,0,0.04)]">
      <input
        ref={inputRef}
        value={text}
        onChange={(e) => setText(e.target.value)}
        placeholder={placeholder}
        className="min-w-0 flex-1 bg-transparent py-1.5 text-[14.5px] outline-none placeholder:text-faint"
      />
      <label className="relative flex shrink-0 items-center text-xs text-muted">
        <span className="pointer-events-none">
          Seeds: {SEEDS.find((s) => s.value === seeds)?.label} <span className="text-[9px]">▾</span>
        </span>
        <select
          value={seeds}
          onChange={(e) => onSeeds(e.target.value as Rules["seeds"])}
          className="absolute inset-0 cursor-pointer opacity-0"
          aria-label="Seed words"
        >
          {SEEDS.map((s) => (
            <option key={s.value} value={s.value}>
              {s.label}
            </option>
          ))}
        </select>
      </label>
      <button
        type="submit"
        disabled={!can}
        aria-label="Send"
        className="flex size-9 shrink-0 items-center justify-center rounded-full bg-accent text-white transition-opacity disabled:opacity-40"
      >
        <svg width="14" height="14" viewBox="0 0 14 14" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round">
          <path d="M7 12V2M3 6l4-4 4 4" />
        </svg>
      </button>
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
  narrow?: boolean;
  placeholder: string;
  onSend: (text: string) => void;
  busy: boolean;
  seeds: Rules["seeds"];
  onSeeds: (s: Rules["seeds"]) => void;
  inputRef?: React.RefObject<HTMLInputElement | null>;
}) {
  const scroller = useRef<HTMLDivElement>(null);
  const last = messages.at(-1);
  const lastKey = `${messages.length}:${last?.steps.filter((s) => s.done).length ?? 0}:${pending ? 1 : 0}`;
  useEffect(() => {
    scroller.current?.scrollTo({ top: scroller.current.scrollHeight, behavior: "smooth" });
  }, [lastKey]);

  const width = narrow ? "max-w-[600px]" : "max-w-[780px]";
  return (
    <section className="flex h-full min-w-0 flex-1 flex-col bg-white">
      <header className="flex h-14 shrink-0 items-center gap-2.5 border-b border-line px-5">{header}</header>
      <div ref={scroller} className="flex-1 overflow-y-auto px-5">
        <div className={`mx-auto flex ${width} flex-col gap-5 py-6`}>
          {messages.length > 0 && <p className="text-center text-xs text-muted">{stamp(messages[0].created_at)}</p>}
          {messages.length === 0 && !pending && empty}
          {messages.map((m) => (
            <Bubble key={m.id} m={m} speaker={speaker} stepsFirst={stepsFirst} footer={m === last ? footer : undefined} />
          ))}
          {pending}
          {after}
        </div>
      </div>
      <div className={`mx-auto w-full ${width} shrink-0 px-5 pb-5`}>
        <Composer {...composer} />
      </div>
    </section>
  );
}
