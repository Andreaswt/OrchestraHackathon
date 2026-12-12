"use client";

import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { api, brandsChanged } from "@/lib/api";
import type { Draft, Message, Rules } from "@/lib/types";
import { useLock } from "@/lib/use-lock";
import { Chat, Thinking } from "./chat";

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
  const [error, setError] = useState<string | null>(null);
  const [seeds, setSeeds] = useState<Rules["seeds"]>("brand+wild");
  const input = useRef<HTMLInputElement>(null);
  const lock = useLock();

  useEffect(() => {
    // The opening question gets the time the page opened, which only exists in the browser.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setMessages([{ id: "ask", role: "assistant", text: ASK, steps: [], created_at: new Date().toISOString() }]);
  }, []);

  const send = (text: string) => lock("draft", () => sendNow(text));
  async function sendNow(text: string) {
    if (pending || creating) return;
    const all = [...said, text];
    setSaid(all);
    setError(null);
    setMessages((m) => [...m, { id: `u${all.length}`, role: "user", text, steps: [], created_at: new Date().toISOString() }]);
    setPending(URL_RE.test(all.join(" ")) && all.length === 1 ? "Reading their site" : "Writing the brief");
    try {
      const { reply, draft } = await api.draft(all.join("\n\n"));
      setMessages((m) => [...m, reply]);
      setDraft(draft);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Something went wrong.");
    } finally {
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
      if (seeds !== project.rules.seeds) await api.patchProject(project.id, { rules: { seeds } });
      brandsChanged();
      router.push(`/p/${project.id}`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not create the project.");
      setCreating(false);
    }
  }

  const answered = messages.at(-1)?.role === "assistant" && draft !== null && !pending;

  return (
    <Chat
      header={
        <>
          <span className="inline-flex size-[22px] items-center justify-center rounded-md bg-[#6d4bd8] text-[11px] font-semibold text-white">+</span>
          <span className="text-[15px] font-medium">New project</span>
        </>
      }
      messages={messages}
      speaker="Reel Room"
      stepsFirst
      pending={pending && <Thinking speaker="Reel Room" label={pending} />}
      footer={
        answered && (
            <div className="flex gap-2">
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
      busy={!!pending || creating}
      seeds={seeds}
      onSeeds={setSeeds}
      inputRef={input}
    />
  );
}
