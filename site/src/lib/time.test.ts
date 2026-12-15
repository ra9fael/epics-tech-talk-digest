import { describe, expect, it } from "vitest";
import {
  authorColor, authorInitials, cleanAuthor, dayKey, dayLabel, intervalText,
  participants, relativeTime, sortHits, usesDayGroups,
} from "./time";
import type { Thread } from "../types";

const msg = (author: string, date: string) =>
  ({ id: author + date, title: "", author, date, link: "" });
const thread = (msgs: ReturnType<typeof msg>[]): Thread =>
  ({ thread: "x", messages: msgs }) as Thread;

describe("time/author", () => {
  it("cleans list author suffixes and collects participants in order", () => {
    expect(cleanAuthor("dwy101 via Tech-talk")).toBe("dwy101");
    const t = thread([
      msg("dwy101 via Tech-talk", "2026-12-14T11:02:09Z"),
      msg("Mark Rivers via Tech-talk", "2026-12-14T14:50:20Z"),
      msg("dwy101 via Tech-talk", "2026-12-14T16:00:00Z"),
    ]);
    expect(participants(t)).toEqual(["dwy101", "Mark Rivers"]);
  });

  it("derives initials and a stable colour", () => {
    expect(authorInitials("Mark Rivers via Tech-talk")).toBe("MR");
    expect(authorInitials("dwy101")).toBe("DW");
    expect(authorColor("Mark Rivers")).toBe(authorColor("Mark Rivers via Tech-talk"));
  });

  it("formats relative time per language", () => {
    const now = Date.parse("2026-12-15T12:00:00Z");
    expect(relativeTime("2026-12-15T09:00:00Z", "en", now)).toContain("3 hours ago");
    expect(relativeTime("2026-12-14T12:00:00Z", "zh", now)).toContain("昨天");
  });

  it("formats reply intervals compactly", () => {
    expect(intervalText("2026-12-14T11:02:00Z", "2026-12-14T14:20:00Z")).toBe("3h 18m");
    expect(intervalText("2026-12-14T11:00:00Z", "2026-12-14T11:45:00Z")).toBe("45m");
    expect(intervalText("2026-12-12T11:00:00Z", "2026-12-14T15:00:00Z")).toBe("2d 4h");
  });

  it("labels today/yesterday dividers", () => {
    const now = new Date(2026, 11, 15, 12, 0);
    expect(dayLabel(new Date(2026, 11, 15, 9, 0).toISOString(), "en", "Today", "Yesterday", now)).toBe("Today");
    expect(dayLabel(new Date(2026, 11, 14, 9, 0).toISOString(), "en", "Today", "Yesterday", now)).toBe("Yesterday");
  });

  it("sorts by activity, newest topic, and reply count", () => {
    const a = { thread: thread([msg("A", "2026-12-01T00:00:00Z"), msg("B", "2026-12-14T00:00:00Z")]) };
    const b = { thread: thread([msg("C", "2026-12-13T00:00:00Z")]) };
    const c = { thread: thread([msg("D", "2026-12-02T00:00:00Z"), msg("E", "2026-12-03T00:00:00Z"), msg("F", "2026-12-04T00:00:00Z")]) };
    expect(sortHits([b, c, a], "activity")).toEqual([a, b, c]);
    expect(sortHits([a, c, b], "newest")).toEqual([b, c, a]);
    expect(sortHits([a, b, c], "replies")).toEqual([c, a, b]);
  });

  it("only groups by day under activity sort, where days are contiguous", () => {
    expect(usesDayGroups("activity")).toBe(true);
    expect(usesDayGroups("newest")).toBe(false);
    expect(usesDayGroups("replies")).toBe(false);
    // Reply counts 3/2/1 with latest days 14th/13th/14th: reply-count
    // sort interleaves the 14th around the 13th.
    const hits = [
      { thread: thread([msg("A", "2026-12-12T01:00:00Z"), msg("B", "2026-12-13T01:00:00Z"), msg("C", "2026-12-14T01:00:00Z")]) },
      { thread: thread([msg("D", "2026-12-12T02:00:00Z"), msg("E", "2026-12-13T02:00:00Z")]) },
      { thread: thread([msg("F", "2026-12-14T03:00:00Z")]) },
    ];
    const lastDay = (h: (typeof hits)[number]) =>
      dayKey(h.thread.messages[h.thread.messages.length - 1].date);
    const days = sortHits(hits, "replies").map(lastDay);
    expect(new Set(days).size).toBeLessThan(days.length);
    expect(days[0]).toBe(days[2]);
  });
});
