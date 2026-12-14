import type { Digest, Lang, Thread } from "../types";

export async function loadDigest(): Promise<Digest | null> {
  // Published site: latest.json is generated at deploy time (never
  // committed) and copied into dist/data/ by the workflow.
  for (const url of ["data/latest.json", "../data/sample-digest-2026-12-08.json"]) {
    try {
      const r = await fetch(url, { cache: "no-store" });
      if (r.ok) return (await r.json()) as Digest;
    } catch {
      // try next source
    }
  }
  return null;
}

export function threadMonth(t: Thread): string {
  const msgs = t.messages || [];
  const d = new Date((msgs[msgs.length - 1] || {}).date || "");
  return isNaN(d.getTime()) ? "" : d.toISOString().slice(0, 7);
}

function fuzzy(q: string, text: string): boolean {
  q = q.toLowerCase().replace(/\s+/g, "");
  text = text.toLowerCase();
  if (!q) return true;
  if (text.includes(q)) return true;
  let i = 0;
  for (const ch of text) {
    if (ch === q[i]) i++;
    if (i === q.length) return true;
  }
  return false;
}

export function threadMatches(t: Thread, query: string, lang: Lang): boolean {
  if (!query.trim()) return true;
  const ai = t.ai || {};
  const hay = [
    t.thread,
    ai.title?.[lang],
    ai.summary?.[lang],
    ...(t.messages || []).flatMap((m) => [m.title, m.author, ...(m.tags || [])]),
  ].join(" ");
  return query.trim().split(/\s+/).every((part) => fuzzy(part, hay));
}
