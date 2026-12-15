import type { Lang, Thread } from "../types";

// Card time/author helpers. Times render in the reader's local timezone
// with Intl relative formatting per UI language; the full absolute time
// stays available as a tooltip.
export function localeOf(lang: Lang): string {
  return lang === "zh" ? "zh-CN" : lang;
}

export function cleanAuthor(author: string): string {
  return (author || "").replace(/\s+via Tech-talk\s*$/i, "").trim();
}

export function participants(t: Thread): string[] {
  return [...new Set(t.messages.map((m) => cleanAuthor(m.author)).filter(Boolean))];
}

export function authorInitials(author: string): string {
  const name = cleanAuthor(author);
  const words = name.split(/\s+/).filter(Boolean);
  if (words.length >= 2) return (words[0][0] + words[1][0]).toUpperCase();
  return name.slice(0, 2).toUpperCase() || "?";
}

export function authorColor(author: string): string {
  let hash = 0;
  for (const ch of cleanAuthor(author)) hash = (hash * 31 + ch.codePointAt(0)!) >>> 0;
  return `hsl(${hash % 360} 45% 42%)`;
}

export function relativeTime(dateStr: string, lang: Lang, now = Date.now()): string {
  const t = Date.parse(dateStr);
  if (isNaN(t)) return dateStr;
  const diffSec = Math.round((t - now) / 1000);
  const abs = Math.abs(diffSec);
  const rtf = new Intl.RelativeTimeFormat(localeOf(lang), { numeric: "auto" });
  if (abs < 3600) return rtf.format(Math.round(diffSec / 60), "minute");
  if (abs < 86400) return rtf.format(Math.round(diffSec / 3600), "hour");
  if (abs < 86400 * 30) return rtf.format(Math.round(diffSec / 86400), "day");
  if (abs < 86400 * 365) return rtf.format(Math.round(diffSec / (86400 * 30)), "month");
  return rtf.format(Math.round(diffSec / (86400 * 365)), "year");
}

export function absoluteTime(dateStr: string, lang: Lang): string {
  const t = Date.parse(dateStr);
  if (isNaN(t)) return dateStr;
  return new Intl.DateTimeFormat(localeOf(lang), {
    month: "short", day: "numeric", hour: "2-digit", minute: "2-digit",
  }).format(t);
}

export function fullTime(dateStr: string, lang: Lang): string {
  const t = Date.parse(dateStr);
  if (isNaN(t)) return dateStr;
  return new Intl.DateTimeFormat(localeOf(lang), {
    year: "numeric", month: "long", day: "numeric",
    weekday: "short", hour: "2-digit", minute: "2-digit",
  }).format(t);
}

// Compact language-neutral gap between two messages: 45m / 3h18m / 2d4h.
export function intervalText(prevDate: string, date: string): string {
  const diffMin = Math.round((Date.parse(date) - Date.parse(prevDate)) / 60000);
  if (isNaN(diffMin) || diffMin < 0) return "";
  if (diffMin < 60) return `${diffMin}m`;
  const hours = Math.floor(diffMin / 60);
  if (hours < 48) return `${hours}h${diffMin % 60 ? ` ${diffMin % 60}m` : ""}`;
  const days = Math.floor(hours / 24);
  return `${days}d${hours % 24 ? ` ${hours % 24}h` : ""}`;
}

export function dayKey(dateStr: string): string {
  const d = new Date(dateStr);
  if (isNaN(d.getTime())) return "";
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
}

export function dayLabel(
  dateStr: string, lang: Lang, today: string, yesterday: string, now = new Date(),
): string {
  const key = dayKey(dateStr);
  const pad = (n: number) => String(n).padStart(2, "0");
  const keyOf = (d: Date) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
  if (key === keyOf(now)) return today;
  const y = new Date(now);
  y.setDate(y.getDate() - 1);
  if (key === keyOf(y)) return yesterday;
  const t = Date.parse(dateStr);
  return isNaN(t)
    ? dateStr
    : new Intl.DateTimeFormat(localeOf(lang), {
        year: "numeric", month: "long", day: "numeric", weekday: "short",
      }).format(t);
}

export type SortMode = "activity" | "newest" | "replies";

// Day dividers are keyed by each thread's latest message, so they only
// form contiguous groups under activity sort. Newest-topic and
// reply-count sorts interleave days, which would repeat the same date
// divider (each showing the full day count) and scatter one day's
// threads across several foldable fragments.
export function usesDayGroups(mode: SortMode): boolean {
  return mode === "activity";
}

export function sortHits<T extends { thread: Thread }>(hits: T[], mode: SortMode): T[] {
  const last = (t: Thread) => Date.parse(t.messages[t.messages.length - 1]?.date || "") || 0;
  const first = (t: Thread) => Date.parse(t.messages[0]?.date || "") || 0;
  return [...hits].sort((a, b) => {
    if (mode === "newest") return first(b.thread) - first(a.thread);
    if (mode === "replies")
      return b.thread.messages.length - a.thread.messages.length
        || last(b.thread) - last(a.thread);
    return last(b.thread) - last(a.thread);
  });
}
