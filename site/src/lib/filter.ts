import type { Thread } from "../types";

// Status/tag filtering across all months (like search), so a filter
// never looks empty just because the thread sits in another month.
export const STATUSES = [
  "open",
  "answered",
  "action_required",
  "announced",
  "unknown",
] as const;
export type Status = (typeof STATUSES)[number];

export interface ThreadFilter {
  status: string | null;
  tag: string | null;
}

export function threadStatus(t: Thread): string {
  return t.ai?.status || "unknown";
}

export function threadTags(t: Thread): string[] {
  return [
    ...new Set([
      ...(t.ai?.tags || []),
      ...t.messages.flatMap((m) => m.tags || []),
    ]),
  ];
}

export function collectTags(threads: Thread[]): string[] {
  const counts = new Map<string, number>();
  for (const t of threads)
    for (const tag of threadTags(t)) counts.set(tag, (counts.get(tag) || 0) + 1);
  return [...counts.entries()]
    .sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]))
    .map(([tag]) => tag);
}

export function matchesFilter(t: Thread, f: ThreadFilter): boolean {
  if (f.status && threadStatus(t) !== f.status) return false;
  if (f.tag && !threadTags(t).includes(f.tag)) return false;
  return true;
}

export function filterActive(f: ThreadFilter): boolean {
  return !!(f.status || f.tag);
}
