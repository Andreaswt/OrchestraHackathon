"use client";

import type { Idea, Project, Test } from "@/lib/types";
import { sections, tileColor } from "@/lib/ui";

/** "simulated" sits on every score while Brox is mocked. */
export function Sim({ test, dark }: { test: Test | null; dark?: boolean }) {
  if (test?.source !== "simulated") return null;
  return <span className={`text-[9px] tracking-wide ${dark ? "text-white/45" : "text-faint"}`}>simulated</span>;
}

function Section({ title, count, meta, children }: { title: string; count: number; meta: string; children: React.ReactNode }) {
  return (
    <section className="rounded-2xl border border-line bg-white p-4">
      <div className="mb-3 flex items-baseline justify-between gap-3">
        <h3 className="text-[13.5px] font-semibold">
          {title} <span className="ml-1 font-normal text-muted">{count}</span>
        </h3>
        <span className="truncate text-[11px] text-muted">{meta}</span>
      </div>
      {children}
    </section>
  );
}

/** While a batch runs, empty rows keep their height so nothing jumps as cards arrive. */
function Row({ height, reserve, empty, children }: { height: string; reserve: boolean; empty: React.ReactNode; children: React.ReactNode[] }) {
  return (
    <div className={`no-scrollbar -mx-4 flex gap-2 overflow-x-auto px-4 ${children.length || reserve ? height : ""}`}>
      {children.length ? children : <div className="flex h-full min-h-8 items-center text-[13px] text-faint">{empty}</div>}
    </div>
  );
}

function IdeaCard({ idea, onOpen }: { idea: Idea; onOpen: () => void }) {
  const t = idea.script_test;
  return (
    <button
      onClick={onOpen}
      className="animate-rise flex h-full w-[calc((100%-24px)/4)] min-w-[100px] shrink-0 flex-col justify-between rounded-xl bg-panel p-2.5 text-left transition-colors hover:bg-black/[0.04]"
    >
      <span className="line-clamp-3 text-[12px] leading-snug">{idea.hook}</span>
      <span className="flex h-4 items-center gap-1.5 text-[11px] font-medium">
        {t ? (
          <>
            {t.score}% <Sim test={t} />
          </>
        ) : (
          <span className="h-2.5 w-7 animate-pulse rounded bg-black/[0.06]" />
        )}
      </span>
    </button>
  );
}

export function Tile({ idea, label, test, onOpen }: { idea: Idea; label: React.ReactNode; test: Test | null; onOpen: () => void }) {
  return (
    <button
      onClick={onOpen}
      className="animate-rise relative flex aspect-[9/16] h-full shrink-0 flex-col justify-between rounded-xl p-2.5 text-left text-white"
      style={{ background: tileColor(idea.id) }}
    >
      <span className="line-clamp-4 text-[12px] leading-snug font-semibold">{idea.hook}</span>
      <span className="flex flex-col text-[11px] leading-tight font-medium">
        {label}
        <Sim test={test} dark />
      </span>
    </button>
  );
}

export function Pipeline({
  project,
  ideas,
  onOpen,
  onRunBatch,
  starting,
}: {
  project: Project;
  ideas: Idea[];
  onOpen: (id: string) => void;
  onRunBatch: () => void;
  starting: boolean;
}) {
  const r = project.rules;
  const s = sections(ideas, r);
  const oldestFirst = [...s.ideas].reverse();
  const seeds = new Set(ideas.map((i) => i.word).filter(Boolean)).size;
  const reserve = project.stage !== null;

  return (
    <div className="space-y-3">
      <Section title="Ideas" count={s.ideas.length} meta={seeds ? `written from ${seeds} seeds` : ""}>
        <Row
          height="h-[92px]"
          reserve
          empty={
            project.stage ? (
              "Writing the first ideas…"
            ) : (
              <span className="flex items-center gap-3">
                No ideas yet.
                <button
                  onClick={onRunBatch}
                  disabled={starting}
                  className="rounded-lg bg-[#111] px-3 py-1.5 text-xs font-medium text-white disabled:opacity-40"
                >
                  {starting ? "Starting…" : "Run a batch"}
                </button>
              </span>
            )
          }
        >
          {oldestFirst.map((i) => (
            <IdeaCard key={i.id} idea={i} onOpen={() => onOpen(i.id)} />
          ))}
        </Row>
      </Section>

      <Section title="Passed audience test" count={s.passed.length} meta={`above ${r.render_above}%`}>
        <Row height="h-[92px]" reserve={reserve} empty="Nothing yet.">
          {s.passed.map((i) => (
            <IdeaCard key={i.id} idea={i} onOpen={() => onOpen(i.id)} />
          ))}
        </Row>
      </Section>

      <Section title="Rendering" count={s.rendering.length} meta="fal · about 2 min each">
        <Row height="h-[176px]" reserve={reserve} empty="Nothing rendering.">
          {s.rendering.map((i) => (
            <Tile key={i.id} idea={i} test={null} onOpen={() => onOpen(i.id)} label={<span className="animate-pulse">rendering</span>} />
          ))}
        </Row>
      </Section>

      <Section title="Ready to post" count={s.ready.length} meta={r.test_videos ? "video tested" : "script tested"}>
        <Row height="h-[176px]" reserve={reserve} empty="Nothing ready yet.">
          {s.ready.map((i) => {
            const t = r.test_videos ? i.video_test : i.script_test;
            return (
              <Tile
                key={i.id}
                idea={i}
                test={t}
                onOpen={() => onOpen(i.id)}
                label={t ? `${t.score}% ${r.test_videos ? "watch" : "stop"}` : ""}
              />
            );
          })}
        </Row>
      </Section>
    </div>
  );
}

const VERDICT = {
  stops: { label: "Stops", className: "text-pass" },
  maybe: { label: "Maybe", className: "text-maybe" },
  scrolls: { label: "Scrolls", className: "text-muted" },
} as const;

function ScoreBox({ test, what }: { test: Test | null; what: string }) {
  return (
    <div className="flex-1 rounded-xl border border-line bg-white px-3 py-2.5">
      <p className="text-xl font-semibold tracking-tight">{test ? `${test.score}%` : "–"}</p>
      <p className="text-[11px] text-muted">
        {what} {test && <Sim test={test} />}
      </p>
    </div>
  );
}

export function Detail({
  idea,
  onBack,
  onRender,
  busy,
}: {
  idea: Idea;
  onBack: () => void;
  onRender: () => void;
  busy: boolean;
}) {
  const r = idea.render;
  const reactions = idea.script_test?.reactions ?? [];
  return (
    <div className="animate-rise">
      <button onClick={onBack} className="mb-3 text-[13px] text-muted hover:text-ink">
        ← Pipeline
      </button>
      <div className="flex gap-4">
        <div
          className="relative flex aspect-[9/16] w-[132px] shrink-0 items-center justify-center overflow-hidden rounded-xl p-3 text-center"
          style={{ background: tileColor(idea.id) }}
        >
          {r?.status === "done" && r.video_url && (
            <>
              <video src={r.video_url} autoPlay muted loop playsInline className="absolute inset-0 size-full object-cover" />
              <span className="absolute inset-0 bg-black/45" />
            </>
          )}
          <span className="relative text-[13px] leading-snug font-semibold text-white">{idea.hook}</span>
        </div>
        <div className="min-w-0 flex-1">
          <h3 className="text-[16px] leading-snug font-semibold">{idea.hook}</h3>
          <p className="mt-1.5 text-[13px] leading-relaxed text-muted">{idea.concept}</p>
          {idea.word && (
            <span className="mt-2.5 inline-block rounded-md bg-[#fbefd0] px-2 py-0.5 text-[11px] text-[#7a5a12]">Seed: {idea.word}</span>
          )}
          <div className="mt-3 flex gap-2">
            <ScoreBox test={idea.script_test} what="script: would stop" />
            <ScoreBox test={idea.video_test} what="video: watched to end" />
          </div>
          <div className="mt-3 flex h-8 items-center gap-3 text-[12px]">
            {(!r || r.status === "failed") && (
              <button onClick={onRender} disabled={busy} className="h-8 rounded-lg bg-[#111] px-3 font-medium text-white disabled:opacity-40">
                {r?.status === "failed" ? "Render again" : "Render this idea"}
              </button>
            )}
            {r?.status === "running" && <span className="animate-pulse text-muted">Rendering with fal…</span>}
            {r?.status === "failed" && <span className="truncate text-fail">{r.error ?? "Render failed."}</span>}
          </div>
        </div>
      </div>

      <h4 className="mt-5 mb-2 text-[13px] font-semibold">What the audience said</h4>
      {reactions.length === 0 && <p className="text-[13px] text-faint">Not tested yet.</p>}
      <ul className="space-y-1.5">
        {reactions.map((x, n) => (
          <li key={n} className="flex items-center gap-3 rounded-xl border border-line bg-white px-3.5 py-2.5 text-[12.5px]">
            <span className="w-[112px] shrink-0 font-medium">{x.persona}</span>
            <span className="min-w-0 flex-1 truncate text-[#3d4540]">“{x.text}”</span>
            <span className={`shrink-0 text-[11px] font-medium ${VERDICT[x.verdict].className}`}>{VERDICT[x.verdict].label}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}
