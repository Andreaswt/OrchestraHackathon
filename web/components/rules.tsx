"use client";

import { useState } from "react";
import type { Rules as R } from "@/lib/types";
import { useLock } from "@/lib/use-lock";

const pill = "rounded-lg bg-side px-2.5 py-1 text-[13px] font-medium";

function Line({ label, hint, children }: { label: string; hint: string; children: React.ReactNode }) {
  return (
    <div className="flex items-center justify-between gap-4 border-t border-line py-2.5 first:border-t-0">
      <div>
        <p className="text-[13px]">{label}</p>
        <p className="text-[11px] text-muted">{hint}</p>
      </div>
      {children}
    </div>
  );
}

function Group({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section className="rounded-2xl border border-line bg-white px-4 pt-3 pb-1">
      <h3 className="pb-1 text-[13px] font-semibold">{title}</h3>
      {children}
    </section>
  );
}

function NumberPill({ value, min, max, suffix, disabled, onSave }: { value: number; min: number; max: number; suffix?: string; disabled: boolean; onSave: (n: number) => void }) {
  const [text, setText] = useState(String(value));
  const [synced, setSynced] = useState(value);
  if (value !== synced) {
    setSynced(value);
    setText(String(value));
  }
  function commit() {
    const n = Math.round(Number(text));
    if (!Number.isFinite(n) || text.trim() === "") return setText(String(value));
    const clamped = Math.min(max, Math.max(min, n));
    setText(String(clamped));
    if (clamped !== value) onSave(clamped);
  }
  return (
    <label className={`${pill} flex items-center`}>
      <input
        value={text}
        disabled={disabled}
        inputMode="numeric"
        onChange={(e) => setText(e.target.value.replace(/[^0-9]/g, ""))}
        onBlur={commit}
        onKeyDown={(e) => e.key === "Enter" && e.currentTarget.blur()}
        className="w-8 bg-transparent text-right outline-none disabled:opacity-50"
      />
      {suffix}
    </label>
  );
}

function Toggle({ on, labels, disabled, onSave }: { on: boolean; labels: [string, string]; disabled: boolean; onSave: (v: boolean) => void }) {
  return (
    <button onClick={() => onSave(!on)} disabled={disabled} className={`${pill} ${on ? "" : "text-muted"} disabled:opacity-50`}>
      {on ? labels[0] : labels[1]}
    </button>
  );
}

export function Rules({ rules, onSave }: { rules: R; onSave: (patch: Partial<R>) => Promise<void> }) {
  const [saving, setSaving] = useState(false);
  const lock = useLock();
  const save = (patch: Partial<R>) =>
    lock("save", async () => {
      setSaving(true);
      try {
        await onSave(patch);
      } finally {
        setSaving(false);
      }
    });
  return (
    <div className="space-y-3">
      <Group title="Audience">
        <Line label="Test videos too" hint="after rendering">
          <Toggle on={rules.test_videos} labels={["On", "Off"]} disabled={saving} onSave={(v) => save({ test_videos: v })} />
        </Line>
      </Group>

      <Group title="Auto-approve">
        <Line label="Render ideas scoring above" hint="script test">
          <NumberPill value={rules.render_above} min={0} max={100} suffix="%" disabled={saving} onSave={(n) => save({ render_above: n })} />
        </Line>
        <Line label="Max renders per batch" hint="protects fal credits">
          <NumberPill value={rules.max_renders} min={0} max={50} disabled={saving} onSave={(n) => save({ max_renders: n })} />
        </Line>
        <Line label="Post-ready when video scores above" hint="video test">
          <NumberPill value={rules.post_above} min={0} max={100} suffix="%" disabled={saving} onSave={(n) => save({ post_above: n })} />
        </Line>
      </Group>

      <Group title="Schedule">
        <Line label="New batch" hint="fresh inspiration from the site and trends">
          <Toggle on={rules.weekly} labels={["Mondays 9:00", "Off"]} disabled={saving} onSave={(v) => save({ weekly: v })} />
        </Line>
        <Line label="Ideas per batch" hint="how many the fetcher writes">
          <NumberPill value={rules.ideas_per_batch} min={1} max={50} disabled={saving} onSave={(n) => save({ ideas_per_batch: n })} />
        </Line>
        <Line label="Seed words" hint="from the brand's site, random nouns, or both">
          <select
            value={rules.seeds}
            disabled={saving}
            onChange={(e) => save({ seeds: e.target.value as R["seeds"] })}
            className={`${pill} cursor-pointer outline-none disabled:opacity-50`}
          >
            <option value="brand+wild">Brand + wild</option>
            <option value="brand">Brand only</option>
            <option value="wild">Wild only</option>
          </select>
        </Line>
      </Group>
    </div>
  );
}
