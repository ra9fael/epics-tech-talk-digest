import type { Thread } from "../types";

// "New since last visit": the previous visit time lives in localStorage.
// A thread counts as new when its latest message arrived after that.
// First visit ever -> nothing is marked (no baseline to compare with).
export const LAST_VISIT_KEY = "epics-last-visit";

export function parseLastVisit(raw: string | null): number | null {
  if (!raw) return null;
  const t = Date.parse(raw);
  return isNaN(t) ? null : t;
}

export function isNewThread(t: Thread, lastVisitMs: number | null): boolean {
  if (lastVisitMs === null) return false;
  const last = t.messages[t.messages.length - 1];
  if (!last) return false;
  const d = Date.parse(last.date);
  return !isNaN(d) && d > lastVisitMs;
}

export function countNew(threads: Thread[], lastVisitMs: number | null): number {
  return threads.filter((t) => isNewThread(t, lastVisitMs)).length;
}
