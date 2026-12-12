"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { PROJECTS_CHANGED } from "./sidebar";

const URL_RE = /^(https?:\/\/)?([a-z0-9-]+\.)+[a-z]{2,}(\/\S*)?$/i;

function hostOf(url: string) {
  return url.replace(/^https?:\/\//i, "").replace(/^www\./i, "").split("/")[0];
}

export function NewProject() {
  const router = useRouter();
  const [name, setName] = useState("");
  const [text, setText] = useState("");
  const [startedAt, setStartedAt] = useState<number | null>(null);
  const [seconds, setSeconds] = useState(0);
  const [error, setError] = useState<string | null>(null);

  const value = text.trim();
  const isUrl = URL_RE.test(value);
  const busy = startedAt !== null;
  const autoName = isUrl ? hostOf(value).split(".")[0].replace(/^./, (c) => c.toUpperCase()) : "";
  const finalName = name.trim() || autoName;

  useEffect(() => {
    if (startedAt === null) return;
    const t = setInterval(() => setSeconds(Math.floor((Date.now() - startedAt) / 1000)), 250);
    return () => clearInterval(t);
  }, [startedAt]);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (busy || !value || !finalName) return;
    setError(null);
    setSeconds(0);
    // Event handler, not render: the lint rule misreads the async function.
    // eslint-disable-next-line react-hooks/purity
    setStartedAt(Date.now());
    try {
      const url = /^https?:\/\//i.test(value) ? value : `https://${value}`;
      const p = await api.createProject(isUrl ? { name: finalName, url } : { name: finalName, brief: value });
      window.dispatchEvent(new Event(PROJECTS_CHANGED));
      router.push(`/p/${p.id}`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Something went wrong.");
      setStartedAt(null);
    }
  }

  return (
    <div className="mx-auto max-w-xl px-5 pt-16 pb-24 md:pt-32">
      <h1 className="text-3xl font-medium tracking-tight md:text-4xl">New project</h1>
      <p className="mt-2 text-muted">Paste a brief, or a link to the brand&apos;s site.</p>

      <form onSubmit={submit} className="mt-8 rounded-2xl border border-line bg-white shadow-[0_1px_3px_rgba(0,0,0,0.04)]">
        <input
          value={name}
          onChange={(e) => setName(e.target.value)}
          placeholder={autoName || "Name"}
          disabled={busy}
          className="w-full rounded-t-2xl border-b border-line bg-transparent px-4 py-3 outline-none placeholder:text-faint disabled:text-muted"
        />
        <textarea
          value={text}
          onChange={(e) => setText(e.target.value)}
          placeholder="Brief or link"
          rows={6}
          disabled={busy}
          className="block w-full resize-none bg-transparent px-4 py-3 leading-relaxed outline-none placeholder:text-faint disabled:text-muted"
        />
        <div className="flex h-14 items-center justify-between gap-3 px-3">
          <span className="truncate pl-1 text-xs text-muted">
            {value ? (isUrl ? `Link · we'll read ${hostOf(value)}` : "Brief") : ""}
          </span>
          <button
            type="submit"
            disabled={busy || !value || !finalName}
            className="shrink-0 rounded-full bg-[#111] px-4 py-2 text-sm font-medium text-white transition-opacity disabled:opacity-30"
          >
            {busy ? "Creating…" : "Create"}
          </button>
        </div>
      </form>

      <div className="mt-6 h-12">
        {busy && isUrl && (
          <div className="animate-rise">
            <div className="flex justify-between text-sm text-muted">
              <span>Reading {hostOf(value)} and writing the brief</span>
              <span className="tabular-nums">{seconds}s</span>
            </div>
            <div className="mt-2 h-0.5 overflow-hidden rounded-full bg-line">
              <div className="animate-slide h-full w-2/5 rounded-full bg-ink/60" />
            </div>
          </div>
        )}
        {error && <p className="text-sm text-fail">{error}</p>}
      </div>
    </div>
  );
}
