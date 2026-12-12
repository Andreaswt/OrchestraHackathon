"use client";

import { useId, useState } from "react";
import type { DraftPoint } from "@/lib/types";

export function DraftMap({ points, live }: { points: DraftPoint[]; live: boolean }) {
  const grid = useId();
  const [focused, setFocused] = useState<number>();
  const roots = new Map<number, number>();
  const drafts = new Map<number, DraftPoint>();
  let latest: number | undefined;
  for (const point of points) {
    if (point.kept === false) continue;
    const root = point.parent === undefined ? point.id : roots.get(point.parent) ?? point.id;
    roots.set(point.id, root);
    drafts.set(root, point);
    latest = root;
  }
  const labelled = focused ?? (live && drafts.size <= 8 ? latest : undefined);

  return (
    <figure className="draft-map">
      <div className="draft-map-heading">
        <strong>Idea similarity</strong>
      </div>
      <div className="draft-map-plot">
        <svg viewBox="0 0 300 122" role="group" aria-label="Similar ideas are close together. Dots move as drafts are refined.">
          <defs>
            <pattern id={grid} width="12" height="12" patternUnits="userSpaceOnUse">
              <circle cx="6" cy="6" r=".65" fill="#ccd6e4" />
            </pattern>
          </defs>
          <rect width="300" height="122" rx="8" fill={`url(#${grid})`} />
          {Array.from(drafts, ([root, point]) => {
            const x = 150 + point.x * 54;
            const y = 61 - point.y * 46;
            const label = point.hook.length > 30 ? point.hook.slice(0, 29).trimEnd() + "…" : point.hook;
            return (
              <g key={root} className="draft-map-point" tabIndex={0} aria-label={point.hook}
                style={{ transform: `translate(${x}px, ${y}px)` }}
                onFocus={() => setFocused(root)} onBlur={() => setFocused(undefined)}
                onMouseEnter={() => setFocused(root)} onMouseLeave={() => setFocused(undefined)}>
                <title>{point.hook}</title>
                <circle r="9" fill="transparent" />
                <circle className="draft-map-dot" r="4" fill="currentColor" />
                {labelled === root && <text key={point.id} className={focused === undefined ? "draft-map-label is-temporary" : "draft-map-label"}
                  y={y < 23 ? 17 : -10} textAnchor="middle" aria-hidden="true">{label}</text>}
              </g>
            );
          })}
        </svg>
        {!points.length && <span className="draft-map-wait">Exploring angles…</span>}
      </div>
    </figure>
  );
}
