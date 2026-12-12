"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import type { Project } from "@/lib/types";

export const PROJECTS_CHANGED = "projects-changed";

export function Sidebar() {
  const pathname = usePathname();
  const [projects, setProjects] = useState<Project[] | null>(null);
  const [open, setOpen] = useState(false);
  const [lastPath, setLastPath] = useState(pathname);

  // Close the mobile sheet whenever the route changes.
  if (pathname !== lastPath) {
    setLastPath(pathname);
    setOpen(false);
  }

  useEffect(() => {
    const load = () => api.listProjects().then(setProjects, () => setProjects([]));
    load();
    window.addEventListener(PROJECTS_CHANGED, load);
    return () => window.removeEventListener(PROJECTS_CHANGED, load);
  }, []);

  const list = (
    <>
      <Link href="/" className="px-2 py-1 text-[15px] font-semibold tracking-tight">
        reels
      </Link>
      <Link
        href="/"
        className={`mt-5 rounded-xl border border-line px-3 py-2 text-sm transition-colors hover:bg-white ${
          pathname === "/" ? "bg-white shadow-[0_1px_2px_rgba(0,0,0,0.04)]" : ""
        }`}
      >
        + New project
      </Link>
      <nav className="mt-5 flex flex-col gap-0.5">
        {projects?.map((p) => {
          const active = pathname === `/p/${p.id}`;
          return (
            <Link
              key={p.id}
              href={`/p/${p.id}`}
              className={`flex items-center justify-between gap-2 rounded-lg px-2 py-1.5 text-sm transition-colors ${
                active ? "bg-black/[0.05] text-ink" : "text-muted hover:text-ink"
              }`}
            >
              <span className="truncate">{p.name}</span>
              {p.generating && <span className="size-1.5 shrink-0 rounded-full bg-ink/40 animate-pulse" />}
            </Link>
          );
        })}
      </nav>
    </>
  );

  return (
    <>
      <aside className="sticky top-0 hidden h-dvh w-60 shrink-0 flex-col border-r border-line bg-side p-3 md:flex">
        {list}
      </aside>

      <div className="sticky top-0 z-20 flex h-14 items-center justify-between border-b border-line bg-white/90 px-5 backdrop-blur md:hidden">
        <Link href="/" className="text-[15px] font-semibold tracking-tight">
          reels
        </Link>
        <button onClick={() => setOpen(true)} className="rounded-full border border-line px-3 py-1 text-sm">
          Projects
        </button>
      </div>
      {open && (
        <div className="fixed inset-0 z-30 md:hidden" onClick={() => setOpen(false)}>
          <div className="absolute inset-0 bg-black/20" />
          <aside
            className="absolute inset-y-0 left-0 flex w-72 flex-col bg-side p-3 shadow-xl"
            onClick={(e) => e.stopPropagation()}
          >
            {list}
          </aside>
        </div>
      )}
    </>
  );
}
