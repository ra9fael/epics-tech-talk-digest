import type { Message, Thread } from "../types";

// Deep links look like #thread/msg01124 -- the archive message number of
// the thread's first message. Short, stable, and human-checkable against
// the original archive URL. Resolution matches ANY message in the thread,
// so a link keeps working even if an older message later joins the thread
// and changes which message is first.
export function messageSlug(m: Pick<Message, "id" | "link">): string {
  const base = (m.link || "").split("/").pop() || "";
  const slug = base.replace(/\.(php|html?)$/i, "");
  return slug || m.id;
}

export function threadSlug(t: Thread): string {
  const first = t.messages[0];
  return first ? messageSlug(first) : t.thread;
}

export function parseThreadHash(hash: string): string | null {
  const match = /^#thread\/(.+)$/.exec(hash || "");
  if (!match) return null;
  try {
    return decodeURIComponent(match[1]);
  } catch {
    return match[1];
  }
}

export function threadMatchesSlug(t: Thread, slug: string): boolean {
  return t.messages.some((m) => messageSlug(m) === slug || m.id === slug);
}

export function threadUrl(slug: string): string {
  return `${location.origin}${location.pathname}#thread/${encodeURIComponent(slug)}`;
}
