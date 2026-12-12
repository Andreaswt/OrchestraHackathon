import { useEffect, useRef } from "react";
import type { Idea } from "@/lib/types";

export function useMarquee(grid: React.RefObject<HTMLDivElement | null>, selecting: boolean,
  items: Idea[], add: (items: Idea[]) => void) {
  const box = useRef<HTMLDivElement>(null);
  const stop = useRef<(() => void) | null>(null);
  const dragged = useRef(false);
  useEffect(() => () => stop.current?.(), [selecting]);

  function start(e: React.PointerEvent<HTMLDivElement>) {
    const port = e.currentTarget;
    if (e.button !== 0 || !e.isPrimary || e.pointerType === "touch") return;
    dragged.current = false;
    // Any mouse drag can start a box. A stationary click still reaches the tile.
    e.preventDefault();
    stop.current?.();
    (e.target as HTMLElement).closest("button")?.focus({preventScroll:true});
    const rect = port.getBoundingClientRect();
    const x = e.clientX, y = e.clientY;
    const left = port.scrollLeft, top = port.scrollTop;
    const pointer = e.pointerId;
    let endX = x, endY = y, frame = 0;
    let hits: HTMLElement[] = [];
    const marker = box.current!;
    const tiles = Array.from(grid.current?.querySelectorAll<HTMLElement>(".tile") ?? []);
    const speed = (d: number, size: number) =>
      Math.min(20, Math.max(0, (d-size+28)/2)) - Math.min(20, Math.max(0, (28-d)/2));

    function paint() {
      const sx=x+left-port.scrollLeft, sy=y+top-port.scrollTop;
      const x1=Math.min(sx,endX), y1=Math.min(sy,endY);
      const x2=Math.max(sx,endX), y2=Math.max(sy,endY);
      const next = tiles.filter(tile=>{
        const r=tile.getBoundingClientRect();
        return r.right>x1 && r.left<x2 && r.bottom>y1 && r.top<y2;
      });
      hits.forEach(tile=>tile.removeAttribute("data-hit"));
      hits=next;
      hits.forEach(tile=>tile.setAttribute("data-hit",""));
      Object.assign(marker.style,{display:"block",left:x1-rect.left+"px",top:y1-rect.top+"px",
        width:x2-x1+"px",height:y2-y1+"px"});
    }
    function tick() {
      frame=0;
      const dx=speed(endX-rect.left,rect.width), dy=speed(endY-rect.top,rect.height);
      if(dx || dy) { port.scrollBy(dx,dy); frame=requestAnimationFrame(tick); }
      paint();
    }
    function move(ev:PointerEvent) {
      if(ev.pointerId!==pointer) return;
      endX=ev.clientX; endY=ev.clientY;
      if(!dragged.current && Math.hypot(endX-x,endY-y)<5) return;
      if(!dragged.current) {
        port.setPointerCapture(pointer);
        port.dataset.dragging = "true";
      }
      dragged.current=true;
      if(!frame) frame=requestAnimationFrame(tick);
    }
    function cancel() {
      cancelAnimationFrame(frame);
      delete port.dataset.dragging;
      marker.style.display="none";
      hits.forEach(tile=>tile.removeAttribute("data-hit"));
      window.removeEventListener("pointermove",move);
      window.removeEventListener("pointerup",finish);
      window.removeEventListener("pointercancel",cancel);
      window.removeEventListener("blur",cancel);
      window.removeEventListener("keydown",escape);
      stop.current=null;
    }
    function escape(ev:KeyboardEvent) { if(ev.key==="Escape") cancel(); }
    function finish(ev:PointerEvent) {
      if(ev.pointerId!==pointer) return;
      if(dragged.current) {
        if(frame) paint();
        const selected=items.filter((_,i)=>tiles[i]?.hasAttribute("data-hit"));
        if(selected.length) add(selected);
      }
      cancel();
    }
    stop.current=cancel;
    window.addEventListener("pointermove",move);
    window.addEventListener("pointerup",finish);
    window.addEventListener("pointercancel",cancel);
    window.addEventListener("blur",cancel);
    window.addEventListener("keydown",escape);
  }
  return {box, start, suppressClick(e: React.MouseEvent) {
    if (dragged.current && e.detail) { e.preventDefault(); e.stopPropagation(); }
    dragged.current=false;
  }};
}
