"use client";

import Link from "next/link";
import Image from "next/image";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import { api, BRANDS_CHANGED } from "@/lib/api";
import type { Brand, Stage } from "@/lib/types";
import { ago, avatarColor } from "@/lib/ui";

export function Avatar({ name, size = 22 }: { name: string; size?: number }) {
  return (
    <span
      className="inline-flex shrink-0 items-center justify-center rounded-md text-[11px] font-semibold text-white"
      style={{ width: size, height: size, background: avatarColor(name) }}
    >
      {name.charAt(0).toUpperCase()}
    </span>
  );
}

export function Sidebar() {
  const pathname = usePathname();
  const [brands, setBrands] = useState<Brand[] | null>(null);
  const [now, setNow] = useState(0);
  const [open, setOpen] = useState(false);
  const [lastPath, setLastPath] = useState(pathname);
  if (pathname !== lastPath) {
    setLastPath(pathname);
    setOpen(false);
  }

  const stages: Stage[] = (brands ?? []).flatMap((b) => b.projects.map((p) => p.stage)).filter((s) => s !== null);
  const running = stages.length > 0;

  useEffect(() => {
    const load = () => {
      setNow(Date.now());
      api.listBrands().then(setBrands, () => setBrands([]));
    };
    load();
    window.addEventListener(BRANDS_CHANGED, load);
    const t = setInterval(load, running ? 2000 : 30000);
    return () => {
      window.removeEventListener(BRANDS_CHANGED, load);
      clearInterval(t);
    };
  }, [running]);

  const activeId = pathname.startsWith("/p/") ? pathname.slice(3) : null;
  const wordmark = <>
    <Image src="/reellab-mark.png" alt="" width={28} height={28} className="shrink-0" />
    <span className="text-[15px] font-semibold tracking-tight">ReelLab</span>
  </>;

  const body = (
    <>
      <Link href="/" className="flex items-center gap-2.5 px-2 py-1">
        {wordmark}
      </Link>

      <Link
        href="/new"
        className="mt-4 rounded-xl border border-line bg-white py-2 text-center text-sm font-medium shadow-[0_1px_2px_rgba(0,0,0,0.05)] hover:bg-white/70"
      >
        + New project
      </Link>

      <p className="mt-6 px-2 text-xs text-muted">Projects</p>
      <nav className="mt-1.5 flex flex-col gap-0.5">
        {(pathname === "/" || pathname === "/new") && (
          <div className="flex items-center gap-2.5 rounded-lg bg-black/[0.05] px-2 py-1.5 text-sm">
            <span className="inline-flex size-[22px] items-center justify-center rounded-md bg-[#6d4bd8] text-[11px] font-semibold text-white">N</span>
            <span className="flex-1">New project</span>
            <span className="text-xs text-faint">now</span>
          </div>
        )}
        {brands?.map((b, n) => {
          const brandActive = b.projects.some((p) => p.id === activeId);
          // Campaigns show under the open brand, or under the most recent one when none is open.
          const expanded = brandActive || (!activeId && n === 0);
          const first = b.projects[0];
          return (
            <div key={b.id}>
              <Link
                href={first ? `/p/${first.id}` : "/"}
                className={`flex items-center gap-2.5 rounded-lg px-2 py-1.5 text-sm transition-colors ${
                  brandActive ? "bg-black/[0.05]" : "hover:bg-black/[0.03]"
                }`}
              >
                <Avatar name={b.name} />
                <span className="flex-1 truncate">{b.name}</span>
                <span className="text-xs text-faint">{now ? ago(first?.created_at ?? b.created_at, now) : ""}</span>
              </Link>
              {expanded &&
                b.projects.map((p) => (
                  <Link
                    key={p.id}
                    href={`/p/${p.id}`}
                    className={`flex items-center gap-2 py-1 pr-2 pl-[42px] text-[13px] ${
                      p.id === activeId ? "font-medium text-ink" : "text-muted hover:text-ink"
                    }`}
                  >
                    <span className="flex-1 truncate">{p.name}</span>
                    {p.stage && <span className="size-1.5 rounded-full bg-pass" />}
                    <span className="text-xs font-normal text-faint">{now ? ago(p.created_at, now) : ""}</span>
                  </Link>
                ))}
            </div>
          );
        })}
      </nav>

    </>
  );

  const surface = "bg-side bg-[radial-gradient(rgba(29,37,33,0.07)_1px,transparent_1px)] [background-size:14px_14px]";

  return (
    <>
      <aside className={`hidden h-dvh w-60 shrink-0 flex-col overflow-y-auto border-r border-line p-3 md:flex ${surface}`}>{body}</aside>

      <div className="flex h-14 items-center justify-between border-b border-line bg-white px-4 md:hidden">
        <button onClick={() => setOpen(true)} className="flex items-center gap-2" aria-label="Open menu">
          <svg width="18" height="18" viewBox="0 0 18 18" stroke="currentColor" strokeWidth="1.4">
            <path d="M3 5h12M3 9h12M3 13h12" />
          </svg>
          {wordmark}
        </button>
      </div>
      {open && (
        <div className="fixed inset-0 z-40 md:hidden" onClick={() => setOpen(false)}>
          <div className="absolute inset-0 bg-black/25" />
          <aside className={`absolute inset-y-0 left-0 flex w-72 flex-col overflow-y-auto p-3 shadow-xl ${surface}`} onClick={(e) => e.stopPropagation()}>
            {body}
          </aside>
        </div>
      )}
    </>
  );
}
