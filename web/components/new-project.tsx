"use client";

import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { api, brandsChanged } from "@/lib/api";
import type { Draft, Message } from "@/lib/types";
import { useLock } from "@/lib/use-lock";
import { Chat, Thinking } from "./chat";
import { Assistants } from "./assistants";

const ASK = "Who are we making reels for? Paste their website or just tell me about the brand.";
const URL_RE = /([a-z0-9-]+\.)+[a-z]{2,}/i;
const FIRST_PROJECT = "First reels";

export function NewProject() {
  const router = useRouter();
  const [messages, setMessages] = useState<Message[]>([]);
  const [said, setSaid] = useState<string[]>([]);
  const [draft, setDraft] = useState<Draft | null>(null);
  const [pending, setPending] = useState<string | null>(null);
  const [creating, setCreating] = useState(false);
  const [canvasOpen, setCanvasOpen] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [ideasOpen, setIdeasOpen] = useState(false);
  const request = useRef<AbortController | null>(null);
  const input = useRef<HTMLTextAreaElement>(null);
  const lock = useLock();

  useEffect(() => {
    // The opening question gets the time the page opened, which only exists in the browser.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setMessages([{ id: "ask", role: "assistant", text: ASK, steps: [], created_at: new Date().toISOString() }]);
  }, []);

  const send = (text: string) => lock("draft", () => sendNow(text));
  async function sendNow(text: string) {
    if (pending || creating) return;
    const controller = new AbortController();
    request.current = controller;
    const all = [...said, text];
    setSaid(all);
    setError(null);
    setMessages((m) => [...m, { id: `u${all.length}`, role: "user", text, steps: [], created_at: new Date().toISOString() }]);
    setPending(URL_RE.test(all.join(" ")) ? "Reading their site" : "Writing the brief");
    try {
      const { reply, draft } = await api.draft(all.join("\n\n"), controller.signal);
      if (controller.signal.aborted) return;
      setMessages((m) => [...m, reply]);
      setDraft(draft);
    } catch (err) {
      if (controller.signal.aborted) {
        setSaid(said);
        setMessages(m => m.filter(message => message.id !== `u${all.length}`));
      } else setError(err instanceof Error ? err.message : "Something went wrong.");
    } finally {
      request.current = null;
      setPending(null);
    }
  }

  const create = () => lock("create", createNow);
  async function createNow() {
    if (!draft || creating) return;
    setCreating(true);
    setError(null);
    try {
      const brand = await api.createBrand(draft, FIRST_PROJECT);
      const project = brand.projects[0];
      brandsChanged();
      router.push(`/p/${project.id}`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not create the project.");
      setCreating(false);
    }
  }

  const answered = messages.at(-1)?.role === "assistant" && draft !== null && !pending;

  const canvas = (
    <section className="gallery flex h-full flex-col bg-white">
      <header className="flex min-h-14 shrink-0 items-center justify-between gap-2 border-b border-line px-[3.2%] py-2">
        <h2 className="truncate text-sm font-medium">{draft?.name ?? "New project"} · 0 videos</h2>
        <button className="text-xs md:hidden" onClick={() => setCanvasOpen(false)}>Back to chat</button>
      </header>
      <div className="canvas min-h-0 flex-1" />
    </section>
  );

  return (
    <div className="flex h-full">
      <Chat
        header={
          <>
            <span className="inline-flex size-[22px] items-center justify-center rounded-md bg-[#6d4bd8] text-[11px] font-semibold text-white">+</span>
            <span className="flex-1 text-[15px] font-medium">New project</span>
            <button onClick={() => setCanvasOpen(true)} className="rounded-full border border-line px-3 py-1 text-[13px] md:hidden">
              Videos
            </button>
          </>
        }
        narrow
        messages={messages}
        speaker="ReelLab"
        stepsFirst
        pending={pending && <Thinking speaker="ReelLab" label={pending} />}
        footer={
          answered && (
              <div className="flex flex-wrap gap-2">
                <button
                  onClick={create}
                  disabled={creating}
                  className="h-9 rounded-lg bg-accent px-4 text-sm font-medium text-white transition-opacity disabled:opacity-50"
                >
                  {creating ? "Creating…" : "Create project"}
                </button>
                <button
                  onClick={() => input.current?.focus()}
                  disabled={creating}
                  className="h-9 rounded-lg border border-line bg-white px-4 text-sm font-medium disabled:opacity-50"
                >
                  Change something
                </button>
              </div>
          )
        }
        after={error && <p className="text-sm text-fail">{error}</p>}
        placeholder={draft ? "Reply or change the brief…" : "Paste their website or tell me about the brand…"}
        onSend={send}
        onStop={pending ? () => request.current?.abort() : undefined}
        busy={!!pending || creating}
        tools={<Assistants starting={!!pending || creating} ideasOpen={ideasOpen} onIdeas={setIdeasOpen}
          onBrief={() => input.current?.focus()} />}
        inputRef={input}
      />
      <aside className="hidden w-[66%] max-w-[calc(100%-260px)] shrink-0 border-l border-line bg-panel md:block">
        {canvas}
      </aside>
      {canvasOpen && <div className="fixed inset-0 z-30 bg-panel md:hidden">{canvas}</div>}
    </div>
  );
}
