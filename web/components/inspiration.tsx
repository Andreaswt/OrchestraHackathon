import "./inspiration.css";
import { useEffect, useRef, useState } from "react";
import type { PanoReference } from "@/lib/types";

type ReferenceList = {items: PanoReference[]; connected: boolean};
type Preview = {video: string | null; description: string | null};
const previews = new Map<string, Promise<Preview>>();

function loadPreview(item: PanoReference): Promise<Preview> {
  let pending = previews.get(item.id);
  if (!pending) {
    pending = fetch(`/pano-api/preview?item=${encodeURIComponent(item.id)}`)
      .then(response => {
        if (!response.ok) throw new Error("Preview unavailable");
        return response.json() as Promise<Preview>;
      }).catch(() => {
        previews.delete(item.id);
        return {video: null, description: null};
      });
    previews.set(item.id, pending);
  }
  return pending;
}

function ReferenceTile({item, selected, full, toggle}: {
  item: PanoReference; selected: boolean; full: boolean; toggle: () => void;
}) {
  const [video, setVideo] = useState(item.video);
  const [hovered, setHovered] = useState(false);
  const [playing, setPlaying] = useState(false);
  const player = useRef<HTMLVideoElement>(null);
  useEffect(() => {
    if (!hovered || !video) return;
    const element = player.current;
    if (!element) return;
    let active = true;
    element.muted = false;
    void element.play().catch((error: unknown) => {
      if (!active || !(error instanceof DOMException) || error.name !== "NotAllowedError") return;
      element.muted = true;
      void element.play().catch(() => {});
    });
    return () => {
      active = false;
      element.pause();
    };
  }, [hovered, video]);

  return <article className="inspiration-card" data-picked={selected} data-playing={hovered && playing}
    onPointerEnter={event => {
      if (event.pointerType !== "mouse") return;
      setHovered(true);
      if (!video) void loadPreview(item).then(info => setVideo(info.video));
    }} onPointerLeave={() => setHovered(false)}>
    <button onClick={event => {
      if (event.isTrusted && hovered && player.current?.muted) {
        player.current.muted = false;
        void player.current.play().catch(() => {});
      }
      toggle();
    }} className="inspiration-thumbnail" aria-label={`Select ${item.title}`}
      aria-pressed={selected} disabled={full && !selected}>
      {/* eslint-disable-next-line @next/next/no-img-element */}
      {item.image && <img src={item.image} alt="" loading="lazy" />}
      {video && <video ref={player} src={video} loop playsInline preload="none" aria-hidden="true" onPlaying={() => setPlaying(true)} onPause={() => setPlaying(false)} />}
      <span className="inspiration-caption">{item.title}</span>
      {selected && <span className="pick-dot" aria-hidden="true">✓</span>}
    </button>
  </article>;
}

export function Inspiration({projectId, suggested, open, close, selected, toggle, useReferences}: {
  projectId: string; suggested: string; open: boolean; close: () => void; selected: PanoReference[];
  toggle: (item: PanoReference) => void; useReferences: () => void;
}) {
  const [results, setResults] = useState<ReferenceList | null>(null);
  const [failed, setFailed] = useState(false);
  const [retry, setRetry] = useState(0);

  useEffect(() => {
    if (!open) return;
    const controller = new AbortController();
    fetch(`/pano-api/references?${new URLSearchParams({suggested})}`, {signal:controller.signal})
      .then(response => {
        if (!response.ok) throw new Error("Unavailable");
        return response.json() as Promise<ReferenceList>;
      })
      .then(result => {
        if (!controller.signal.aborted) {
          setResults(result);
          setFailed(false);
        }
      })
      .catch(() => { if (!controller.signal.aborted) setFailed(true); });
    return () => controller.abort();
  }, [open, retry, suggested]);

  function signIn() {
    const path = new URLSearchParams({origin:window.location.origin, project:projectId});
    // Full navigation is required for the external OAuth redirect.
    // eslint-disable-next-line @next/next/no-location-assign-relative-destination
    window.location.assign(`/pano-api/connect?${path}`);
  }
  return <section className="inspiration-pane" aria-label="Suggested content formats" data-open={open} inert={!open}>
      <header className="inspiration-heading">
        <h2>Suggested content formats</h2>
        {!results?.connected && <button onClick={signIn} className="inspiration-connect">Connect PANO</button>}
        <button onClick={close} aria-label="Close inspiration" className="inspiration-close">×</button>
      </header>
      <div className="inspiration-results">
        {failed ? (
          <p className="inspiration-empty">Couldn’t load references. <button onClick={() => {setFailed(false); setRetry(n => n+1);}}>Try again</button></p>
        ) : !results ? (
          <p className="inspiration-empty" role="status">Loading suggestions…</p>
        ) : results.items.length ? (
          <div className="inspiration-grid">
            {results.items.map(item => <ReferenceTile key={item.id} item={item} selected={selected.some(ref => ref.id === item.id)}
              full={selected.length >= 6} toggle={() => toggle(item)} />)}
          </div>
        ) : <p className="inspiration-empty">No suggestions available.</p>}
      </div>
      {selected.length > 0 && <footer className="inspiration-foot">
        <span aria-live="polite">{selected.length} selected</span>
        <button onClick={useReferences}>Use in brief</button>
      </footer>}
    </section>;
}
