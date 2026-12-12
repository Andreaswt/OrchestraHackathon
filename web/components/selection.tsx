import { useSyncExternalStore } from "react";
import { downloadVideos, renderSelection, usingFake } from "@/lib/api";
import type { Idea } from "@/lib/types";

type Picked = {id:string; version:number; hook:string; project:string; eligible:boolean; rendered?:boolean};
type State = { items:Picked[]; active:boolean; pending:boolean; notice:string };
const key = usingFake ? "demo-selection" : "reel-selection";
const empty: State = { items:[], active:false, pending:false, notice:"" };
let state = empty;
const listeners = new Set<()=>void>();
function subscribe(fn:()=>void) {
  listeners.add(fn);
  return ()=>{listeners.delete(fn)};
}
function snapshot() {
  if (state === empty) {
    const items = JSON.parse(sessionStorage.getItem(key) || "[]") as Picked[];
    state = {...empty, items, active:items.length>0};
  }
  return state;
}
function update(patch:Partial<State>) {
  state = {...state,...patch};
  if (patch.items) sessionStorage.setItem(key,JSON.stringify(patch.items));
  listeners.forEach(fn=>fn());
}
function pick(ideas:Idea[], project:string, remove=false) {
  if (state.pending) return;
  const map = new Map(state.items.map(i=>[i.id,i]));
  for (const i of ideas) {
    if (remove) map.delete(i.id);
    else map.set(i.id,{id:i.id,version:i.revisions?.length||1,hook:i.hook,project,
      eligible:i.render?.status !== "running", rendered:i.render?.status === "done" && !!i.render.video_url});
  }
  update({items:[...map.values()],active:map.size>0,notice:""});
}
export function useSelection(ideas?: Idea[]) {
  const current = useSyncExternalStore(subscribe,snapshot,()=>empty);
  const byId = new Map(ideas?.map(idea => [idea.id, idea]));
  const eligible = current.items.filter(item => {
    const idea = byId.get(item.id);
    return idea ? idea.render?.status !== "running" && item.version === (idea.revisions?.length || 1) : item.eligible;
  });

  const downloadable = current.items.filter(item => {
    const idea = byId.get(item.id);
    if (!idea) return item.rendered;
    const revision = idea.revisions?.[item.version - 1];
    if (revision) return !!revision.url;
    return item.version === 1 && idea.render?.status === "done" && !!idea.render.video_url;
  });

  async function download() {
    if (!downloadable.length) return;
    try {
      await downloadVideos(Object.fromEntries(downloadable.map(item => [item.id, item.version])));
    } catch (error) {
      update({notice:error instanceof Error ? error.message : "Couldn’t download the selected videos."});
    }
  }

  async function submit(refresh: () => Promise<void>) {
    if(state.pending || !eligible.length) return;
    update({pending:true,notice:""});
    try {
      const {queued,skipped}=await renderSelection(Object.fromEntries(eligible.map(i=>[i.id,i.version])));
      update({items:[],active:false,pending:false,notice:
        [queued.length+" queued",skipped.length ? skipped.length+" skipped (changed, busy or already rendered)" : ""].filter(Boolean).join(" · ")});
      await refresh();
    } catch(e) {
      update({pending:false,notice:e instanceof Error?e.message:"Could not queue renders."});
    }
  }
  return {
    ...current, pick, eligible, downloadable, download, submit,
    clear: () => { if (!state.pending && state.items.length) update(empty); },
  };
}
