import { useRef } from "react";

/**
 * Guards an async action against double presses. State-based `disabled` only applies after
 * a re-render, so two clicks in the same tick both get through; a ref closes that gap.
 * Keys let one lock cover many items (e.g. one per idea).
 */
export function useLock() {
  const held = useRef(new Set<string>());
  return async function run<T>(key: string, fn: () => Promise<T>): Promise<T | undefined> {
    if (held.current.has(key)) return undefined;
    held.current.add(key);
    try {
      return await fn();
    } finally {
      held.current.delete(key);
    }
  };
}
