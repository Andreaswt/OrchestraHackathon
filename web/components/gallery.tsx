import { useMarquee } from "./use-marquee";
import { useSelection } from "./selection";
import { useCanvas } from "./use-canvas";
import { memo, useCallback, useEffect, useLayoutEffect, useRef, useState, type CSSProperties } from "react";
import type { Idea, Project } from "@/lib/types";
import { renderProgress } from "@/lib/ui";

const colors = ["#1e293b","#443f3a","#3d2e30","#334155","#124e4a","#2e3a2b","#3f3f46","#203a5f"];
const sections = ["Rendered", "Rendering", "Ready for render", "Draft ready"] as const;
function reelSection(idea: Idea) {
  if (idea.render?.status === "done") return "Rendered";
  if (idea.render?.status === "running") return "Rendering";
  return idea.script_test ? "Ready for render" : "Draft ready";
}

const filters = ["All","Latest batch"] as const;

export function Gallery({ scriptOpen, onScript, choice, setIndex, selected, select, project, ideas, onClose }: {
  scriptOpen:boolean; onScript:()=>void; choice:number | null; setIndex:(i:number | null)=>void; selected: string; select: (id: string) => void;
  project: Project; ideas: Idea[]; onClose: () => void;
}) {
  const [filter,setFilter] = useState<typeof filters[number]>("All");
  const [query,setQuery] = useState("");
  const [sort,setSort] = useState("Newest");
  const {viewport,plane,label,zoom} = useCanvas(JSON.stringify([filter,query,sort]));
  const grid = useRef<HTMLDivElement>(null);
  const overlay = useRef<HTMLDivElement>(null);
  const previousTiles = useRef(new Map<string, {rect: DOMRect; section: string; scrollX: number; scrollY: number}>());
  useLayoutEffect(() => {
    const scroll = viewport.current;
    if (!grid.current || !scroll) return;
    const updated = new Map<string, {rect: DOMRect; section: string; scrollX: number; scrollY: number}>();
    const viewportRect = scroll.getBoundingClientRect();
    const reduce = matchMedia("(prefers-reduced-motion: reduce)").matches;
    for (const tile of grid.current.querySelectorAll<HTMLElement>("[data-reel-id]")) {
      const id = tile.dataset.reelId!;
      const section = tile.dataset.reelSection!;
      const rect = tile.getBoundingClientRect();
      const before = previousTiles.current.get(id);
      if (!reduce && section === "Ready for render" && before?.section === "Draft ready") {
        const scale = rect.width / tile.offsetWidth || 1;
        const previousTop = before.rect.top + before.scrollY - scroll.scrollTop;
        const fromVisible = previousTop < viewportRect.bottom && previousTop + before.rect.height > viewportRect.top;
        const toVisible = rect.top < viewportRect.bottom && rect.bottom > viewportRect.top;
        if (toVisible) {
          const x = fromVisible ? (before.rect.left + before.scrollX - scroll.scrollLeft - rect.left) / scale : 0;
          const y = fromVisible ? (previousTop - rect.top) / scale : 14;
          tile.animate([{transform:`translate(${x}px, ${y}px) scale(.97)`}, {transform:"none"}],
            {duration:420, easing:"cubic-bezier(.2,.7,.2,1)"});
        }
      }
      updated.set(id, {rect, section, scrollX:scroll.scrollLeft, scrollY:scroll.scrollTop});
    }
    previousTiles.current = updated;
  });
  const close = useCallback(() => {
    const node = overlay.current;
    if (!node || matchMedia("(prefers-reduced-motion: reduce)").matches) return select("");
    if (node.dataset.closing) return;
    node.dataset.closing = "true";
    node.animate([{opacity:1},{opacity:0}], {duration:165,fill:"forwards"}).onfinish = () => {
      if (overlay.current === node) select("");
    };
  }, [select]);
  const selection = useSelection();
  const anchor = useRef("");
  const picked = new Set(selection.items.map(i=>i.id));
  const videos = ideas.filter(i => i.render?.status === "done");
  const latestBatch = ideas.find(idea => idea.batch_id)?.batch_id;
  const latestDrafts = latestBatch ? ideas.filter(idea => idea.batch_id === latestBatch) : [];
  const lists = {All:ideas, "Latest batch":latestDrafts};
  const item = ideas.find(i=>i.id===selected);
  const versions = item?.revisions ?? [];
  const index = choice ?? Math.max(0, versions.length - 1);
  const current = versions[index];
  const many = versions.length > 1;
  const newest = !many || index === versions.length-1;
  const url = current?.hook ? current.url : item?.render?.video_url;
  const duration = current?.hook ? current.duration : item?.render?.duration;
  const title = project.angle || project.name;
  const term = query.trim().toLowerCase();
  const matching = lists[filter].filter(v => !term ||
    [v.hook,v.caption,v.word,v.concept].some(t => t?.toLowerCase().includes(term)));
  const score = (v:Idea) => v.video_test?.score ?? v.script_test?.score ?? -1;
  if (sort==="Top score") matching.sort((a,b)=>score(b)-score(a));
  if (sort==="Oldest") matching.reverse();
  const groups = sections.map(label => ({label, reels: matching.filter(idea => reelSection(idea) === label)}));
  const results = groups.flatMap(group => group.reels);
  const {box,start,suppressClick} = useMarquee(grid,selection.active,results,rows=>selection.pick(rows,project.name));
  function open(id:string,e:React.MouseEvent) {
    if (!selection.active && !e.metaKey && !e.ctrlKey && !e.shiftKey) return select(id);
    const from = results.findIndex(i=>i.id===anchor.current);
    const to = results.findIndex(i=>i.id===id);
    if (e.shiftKey && from>=0) {
      selection.pick(results.slice(Math.min(from,to),Math.max(from,to)+1),project.name);
    } else {
      selection.pick([results[to]],project.name,picked.has(id));
      anchor.current=id;
    }
  }
  const position = results.findIndex(v=>v.id===selected);
  const previous = results[position-1]?.id;
  const next = position>=0 ? results[position+1]?.id : undefined;

  useEffect(()=>{
    if (!selected || !overlay.current?.offsetWidth) return;
    const tile = grid.current?.querySelectorAll<HTMLElement>(".tile")[position];
    tile?.scrollIntoView({block:"nearest"});
    function navigate(e:KeyboardEvent) {
      if(e.defaultPrevented || e.altKey || e.metaKey || e.ctrlKey) return;
      if(e.key==="Escape") return close();
      if((e.target as HTMLElement)?.closest("input,textarea,select,video,[contenteditable]")) return;
      const id = e.key==="ArrowLeft" ? previous : e.key==="ArrowRight" ? next : undefined;
      if(id) { e.preventDefault(); select(id); }
    }
    window.addEventListener("keydown",navigate);
    return ()=>window.removeEventListener("keydown",navigate);
  },[selected,close,select,previous,next,position]);

  function moveFocus(e:React.KeyboardEvent<HTMLDivElement>) {
    const el = (e.target as HTMLElement).closest(".tiles");
    if (!el) return;
    const columns = getComputedStyle(el).gridTemplateColumns.split(" ").length;
    const delta = {ArrowLeft:-1,ArrowRight:1,ArrowUp:-columns,ArrowDown:columns}[e.key];
    if (!delta) return;
    e.preventDefault();
    const n = Array.from(el.children).indexOf(e.target as Element);
    (el.children[n+delta] as HTMLElement | undefined)?.focus();
  }

  return <div className="gallery flex h-full flex-col bg-white">
    <header className="flex min-h-14 flex-wrap items-center justify-between gap-1 border-b border-line px-[3.2%] py-2">
      <h2 className="min-w-0 truncate text-sm font-medium first-letter:uppercase">{title} · {videos.length} video{videos.length!==1?"s":""}{ideas.length>videos.length && ` · ${ideas.length-videos.length} draft${ideas.length-videos.length===1?"":"s"}`}</h2>
      <div className="flex rounded-[10px] bg-[#f0eeec] p-[3px] text-xs font-medium">
        {filters.filter(f => f !== "Latest batch" || latestDrafts.length > 0).map(f=><button key={f} aria-pressed={filter===f} onClick={()=>{setFilter(f);select("")}} className="rounded-[7px] px-3 py-1 text-stone-600 aria-pressed:bg-white aria-pressed:text-ink aria-pressed:shadow-xs">{f} {lists[f].length}</button>)}
      </div>
      <button className="text-xs md:hidden" onClick={onClose}>Back to chat</button>
    </header>
    <div className="canvas relative flex min-h-0 flex-1 flex-col">
      <div className="browse" inert={!!item}>
        <label>
          <svg width="15" height="15" viewBox="0 0 20 20" stroke="currentColor" fill="none" strokeWidth="1.6"><circle cx="8" cy="8" r="6"/><path d="m13 13 5 5"/></svg>
          <input type="search" aria-label="Search reels" placeholder="Search reels…" value={query} onChange={e=>setQuery(e.target.value)}/>
          {term && <span aria-live="polite">{results.length}</span>}
        </label>
        <span className="sort-reels"><select aria-label="Sort reels" value={sort} onChange={e=>setSort(e.target.value)}>
          <option>Newest</option><option>Top score</option><option>Oldest</option>
        </select><svg aria-hidden="true" width="14" height="14" viewBox="0 0 16 16"><path d="m4 6 4 4 4-4" stroke="currentColor" strokeWidth="1.5" fill="none"/></svg></span>
        <div>
          <button aria-label="Zoom out" onClick={()=>zoom(1/1.2)}>−</button>
          <button aria-label="Reset zoom" title="Reset zoom" ref={label} onClick={()=>zoom(0)}>100%</button>
          <button aria-label="Zoom in" onClick={()=>zoom(1.2)}>+</button>
        </div>
      </div>
      <div className="marquee" ref={box}/>
      <div ref={viewport} data-selecting={selection.active} onPointerDownCapture={start} onDragStart={e=>e.preventDefault()} onClickCapture={suppressClick} onClick={e => {
        if (!(e.target as HTMLElement).closest("button")) selection.clear();
      }} inert={!!item} className="canvas-viewport no-scrollbar min-h-0 flex-1">
        <div className="relative">
        <div ref={plane} className="canvas-plane">
        <div ref={grid} onKeyDown={moveFocus} className="space-y-7">
          {groups.filter(group => group.reels.length).map(group => (
            <section key={group.label} aria-label={group.label}>
              <h3 className="canvas-section-label">{group.label} <span>{group.reels.length}</span></h3>
              <div className={`tiles ${group.reels.length<=4?"sparse":""} grid gap-y-3`} style={{"--tile-count":group.reels.length} as CSSProperties}>
                {group.reels.map((v,n)=><Tile key={v.id} v={v} n={n} picked={picked.has(v.id)} selecting={selection.active} open={open}
                  latest={!!latestBatch && v.batch_id === latestBatch}/>)}
              </div>
            </section>
          ))}
        </div>
        {!results.length && <p className="mt-16 text-center text-sm text-muted">{term ? <>No matches. <button className="text-accent" onClick={()=>setQuery("")}>Clear search</button></> : project.stage ? "Making videos…" : ideas.length ? "No reels in this filter." : "Ask for a batch in chat."}</p>}
      </div>
      </div></div>
      {item && <div ref={overlay} className="veil absolute inset-0 z-20 flex items-center justify-center bg-white/55" onClick={close}>
        <section role="dialog" aria-label={item.hook} className="recipe" onClick={e=>e.stopPropagation()}>
          <div className="player">
            <div key={index} className="version grid aspect-[9/16] place-items-center overflow-hidden rounded-xl bg-[#1e293b] text-white">
              {url ? <video key={url} className="size-full object-cover" src={url} controls autoPlay playsInline/> :
                <strong className="px-4 text-center text-sm">{current?.hook ?? item.hook}</strong>}
            </div>
          </div>
          <div className="inspector">
            <div className="flex items-center justify-between text-xs text-muted">
              <span>{url?"Video":"Draft"} · v{index+1}{url && duration ? ` · ${duration} sec target` : ""}{newest?" · Latest":""}</span>
              {results.length>1 && position>=0 && <div className="flex items-center gap-1">
                <button className="px-2 text-lg" aria-label="Previous reel" disabled={!previous} onClick={()=>previous && select(previous)}>‹</button>
                {position+1} / {results.length}
                <button className="px-2 text-lg" aria-label="Next reel" disabled={!next} onClick={()=>next && select(next)}>›</button>
              </div>}
              <button aria-label="Close reel" className="text-xl px-1" onClick={close}>×</button>
            </div>
            <h3 className="font-semibold text-[15px] leading-snug">{current?.hook ?? item.hook}</h3>
            {many && <div className="versions">{versions.map((v,i)=>
              <button key={i} aria-pressed={i===index} onClick={()=>setIndex(i===versions.length-1?null:i)}>v{i+1}</button>)}</div>}
            <p className="text-muted line-clamp-3">{current?.change || current?.prompt || item.concept}</p>
            <button className="self-start text-[13px] font-medium text-accent hover:underline" onClick={onScript}>{scriptOpen?"Hide draft":"View draft in chat"} ↗</button>
            {newest && item.render?.status==="failed" && <p className="text-xs text-muted">Render didn’t finish. You can retry from chat.</p>}
            {newest && item.render?.status==="running" && <span className="text-xs text-muted" role="status">{renderProgress(item.render)}</span>}
          </div>
        </section>
      </div>}
    </div>
  </div>;
}


const Tile = memo(function Tile({v,n,open,picked,selecting,latest}: {
  v: Idea; n: number; picked:boolean; selecting:boolean; latest:boolean; open: (id: string,e:React.MouseEvent) => void;
}) {
  const color = v.id.startsWith("sample-") ? Number(v.id.slice(7)) : Array.from(v.id).reduce(
    (hash, character) => (hash * 31 + character.charCodeAt(0)) >>> 0, 0
  );
  const count = v.revisions?.length ?? 1;
  const scene = !v.render && v.concept?.trim();
  return <button data-reel-id={v.id} data-reel-section={reelSection(v)} aria-pressed={selecting?picked:undefined} title={v.hook} style={{animationDelay: Math.min(n, 11)*22+"ms"}} className="tile min-w-0 text-left text-[11.5px] leading-4" onClick={e=>open(v.id,e)}>
    <span className="poster" style={{backgroundColor:colors[color % colors.length]}}>
      {v.render?.video_url && <video className="absolute inset-0 size-full object-cover" muted playsInline loop preload={n<18?"metadata":"none"} src={v.render.video_url} onMouseEnter={e=>void e.currentTarget.play().catch(()=>{})} onMouseLeave={e=>e.currentTarget.pause()}/>}
      {(selecting || picked) && <span className="pick-dot">{picked?"✓":""}</span>}
      {(latest || count>1) && <span className="absolute top-1.5 right-1 flex items-center gap-1">
        {latest && <span className="latest-reel">New</span>}
        {count>1 && <b className="rounded bg-black/50 px-1 text-[9px] leading-[13px] text-white">v{count}</b>}
      </span>}
      {!scene && v.render?.status!=="done" && <span className="px-2 text-center text-xs text-white/80">{v.render?.status==="running"?renderProgress(v.render):v.render?.status==="failed"?"Render failed":"Draft"}</span>}
      <span className={scene ? "tile-caption draft-caption" : "tile-caption"}>
        {!v.render?.video_url && v.word && <span className="draft-seed line-clamp-1">{v.word}</span>}
        <strong className="line-clamp-3">{v.hook}</strong>
        {scene && <span className="draft-scene line-clamp-3">{scene}</span>}
      </span>
    </span>
  </button>;
});
