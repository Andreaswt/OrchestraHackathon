import type { Idea, Render, Rules } from "./types";

export function renderProgress(render: Render | null | undefined) {
  switch (render?.phase) {
    case "queued": return "In render queue";
    case "generating": return "Generating video…";
    case "finalizing": return "Getting video…";
    default: return "Rendering…";
  }
}

/** "now", "2m", "3h", "1d", "1w" */
export function ago(iso: string, now: number) {
  const s = Math.max(0, (now - new Date(iso).getTime()) / 1000);
  if (s < 60) return "now";
  if (s < 3600) return `${Math.floor(s / 60)}m`;
  if (s < 86400) return `${Math.floor(s / 3600)}h`;
  if (s < 7 * 86400) return `${Math.floor(s / 86400)}d`;
  return `${Math.floor(s / (7 * 86400))}w`;
}

/** "Today, 12:51" or "12 Dec, 12:51" */
export function stamp(iso: string) {
  const d = new Date(iso);
  const time = d.toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit" });
  const today = d.toDateString() === new Date().toDateString();
  return `${today ? "Today" : d.toLocaleDateString("en-GB", { day: "numeric", month: "short" })}, ${time}`;
}

/** "Mon 9:00" */
export function weekdayTime(iso: string) {
  const d = new Date(iso);
  return `${d.toLocaleDateString("en-GB", { weekday: "short" })} ${d.getHours()}:${String(d.getMinutes()).padStart(2, "0")}`;
}

const AVATARS = ["#2f6b5b", "#5b7a2a", "#6d4bd8", "#a3542f", "#2f5c8a", "#8a2f5c"];
const TILES = ["#3a3a40", "#1f4a44", "#3d3833", "#1f2a3d", "#2e2a6b", "#4a2f3a"];
function hash(s: string) {
  let h = 0;
  for (const c of s) h = (h * 31 + c.charCodeAt(0)) >>> 0;
  return h;
}
const brandColors: Record<string,string> = { Creia: "#0f766e", PerfectTed: "#4d7c0f", "Ramen Club": "#7c3aed" };
export const avatarColor = (name: string) => brandColors[name] ?? AVATARS[hash(name) % AVATARS.length];
export const tileColor = (id: string) => TILES[hash(id) % TILES.length];

/** Pipeline sections, derived exactly as CONTRACT.md says. */
export function sections(ideas: Idea[], rules: Rules) {
  const script = (i: Idea) => i.script_test?.score ?? -1;
  return {
    ideas,
    passed: ideas.filter((i) => script(i) >= rules.render_above).sort((a, b) => script(b) - script(a)),
    rendering: ideas.filter((i) => i.render?.status === "running"),
    ready: ideas.filter(
      (i) =>
        i.render?.status === "done" &&
        (i.decision === "post_ready" || (!rules.test_videos && i.decision === null)),
    ),
    feed: ideas.filter((i) => i.render?.status === "done" && i.decision === null),
  };
}
