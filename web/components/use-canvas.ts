import { useLayoutEffect, useRef } from "react";

const origin = 1024;
type Point = { x: number; y: number };
type Gesture = MouseEvent & { scale: number };

export function useCanvas(view: string) {
  const viewport = useRef<HTMLDivElement>(null);
  const plane = useRef<HTMLDivElement>(null);
  const label = useRef<HTMLButtonElement>(null);
  const controls = useRef<(factor: number) => void>(() => {});

  useLayoutEffect(() => {
    const box = viewport.current!;
    const layer = plane.current!;
    const space = layer.parentElement!;
    let scale = 1;
    let pinch: { distance: number; center: Point } | undefined;
    let safariScale = 1;

    function paint() {
      space.style.width = 2*origin + box.clientWidth*scale + "px";
      space.style.height = 2*origin + layer.offsetHeight*scale + "px";
      layer.style.transform = "scale("+scale+")";
      box.style.backgroundSize = 14*scale+"px "+14*scale+"px";
      label.current!.textContent = Math.round(scale*100)+"%";
    }
    function resize() {
      layer.style.width = box.clientWidth+"px";
      paint();
    }
    function apply(factor: number, center: Point, previous = center) {
      const next = Math.max(.25, Math.min(4, scale*factor));
      const ratio = next/scale;
      const x = origin + (box.scrollLeft-origin+previous.x)*ratio-center.x;
      const y = origin + (box.scrollTop-origin+previous.y)*ratio-center.y;
      scale = next;
      paint();
      box.scrollTo(x,y);
    }
    function reset() {
      scale = 1;
      resize();
      box.scrollTo(origin,origin);
    }
    controls.current = factor => {
      if (!factor) return reset();
      apply(factor, {x:box.clientWidth/2,y:box.clientHeight/2});
    };
    function local(point: {clientX:number;clientY:number}) {
      const rect = box.getBoundingClientRect();
      return {x:point.clientX-rect.left,y:point.clientY-rect.top};
    }
    function wheel(e: WheelEvent) {
      // Ordinary two-finger scrolling uses the browser's native momentum.
      if (!e.ctrlKey && !e.metaKey) return;
      e.preventDefault();
      apply(Math.exp(-e.deltaY*.01),local(e));
    }
    function gesture(event: Event) {
      const e = event as Gesture;
      e.preventDefault();
      if (pinch) return;
      if (e.type==="gesturechange") apply(e.scale/safariScale,local(e));
      safariScale = e.type==="gestureend" ? 1 : e.scale;
    }
    function touch(e: TouchEvent) {
      if (e.touches.length!==2) { pinch=undefined; return; }
      e.preventDefault();
      const a=local(e.touches[0]), b=local(e.touches[1]);
      const center={x:(a.x+b.x)/2,y:(a.y+b.y)/2};
      const distance=Math.max(1,Math.hypot(a.x-b.x,a.y-b.y));
      if (pinch) apply(distance/pinch.distance,center,pinch.center);
      pinch={center,distance};
    }
    const observer = new ResizeObserver(resize);
    observer.observe(box);
    observer.observe(layer);
    reset();
    const gestures = ["gesturestart","gesturechange","gestureend"];
    const touches = ["touchstart","touchmove","touchend","touchcancel"] as const;
    box.addEventListener("wheel",wheel,{passive:false});
    gestures.forEach(name=>box.addEventListener(name,gesture,{passive:false}));
    touches.forEach(name=>box.addEventListener(name,touch,{passive:false}));
    return () => {
      observer.disconnect();
      box.removeEventListener("wheel",wheel);
      gestures.forEach(name=>box.removeEventListener(name,gesture));
      touches.forEach(name=>box.removeEventListener(name,touch));
    };
  },[view]);
  return {viewport,plane,label,zoom:(factor:number)=>controls.current(factor)};
}
