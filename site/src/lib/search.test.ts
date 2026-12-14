import { describe, expect, it } from "vitest";
import { fuzzyMatch, searchThreads } from "./search";
import type { Thread } from "../types";

describe("fuzzyMatch", () => {
  it("empty query matches with score 0", () => {
    expect(fuzzyMatch("anything", "  ")).toEqual({ score: 0, indices: [] });
  });
  it("is case-insensitive and indices point into original text", () => {
    const m = fuzzyMatch("Frame-transfer CCD", "ccd");
    expect(m?.indices).toEqual([15, 16, 17]);
  });
  it("requires subsequence order", () => {
    expect(fuzzyMatch("abc", "cba")).toBeNull();
    expect(fuzzyMatch("Frame-transfer", "frmtrnsfr")).not.toBeNull();
  });
  it("exact substring beats scattered subsequence", () => {
    const exact = fuzzyMatch("motor homing", "motor")!;
    const scattered = fuzzyMatch("m o t o r homing", "motor")!;
    expect(exact.score).toBeGreaterThan(scattered.score);
  });
  it("word-boundary match beats mid-word match", () => {
    const boundary = fuzzyMatch("GALIL motor", "motor")!;
    const midword = fuzzyMatch("promotor", "motor")!;
    expect(boundary.score).toBeGreaterThan(midword.score);
  });
  it("finds best alignment, not greedy earliest", () => {
    expect(fuzzyMatch("aab", "ab")?.indices).toEqual([1, 2]);
  });
  it("rejects matches scattered across a long text", () => {
    const summary = "A CCD camera fails. " + "filler words here. ".repeat(10)
      + "Mark Rivers replies.";
    expect(fuzzyMatch(summary, "ccdmark")).toBeNull();
  });
  it("matches CJK by character subsequence", () => {
    expect(fuzzyMatch("帧转移相机故障", "帧故障")?.indices).toEqual([0, 5, 6]);
  });
});

function thread(partial: Partial<Thread>): Thread {
  return {
    thread: "Frame-transfer CCD goes dead",
    messages: [{
      id: "1", title: "Frame-transfer CCD goes dead",
      author: "Mark Rivers", date: "Mon, 14 Dec 2026 11:02:09 GMT",
      link: "https://example.invalid/1", tags: ["AreaDetector"],
    }],
    ai: { summary: { en: "Camera frame goes empty" } },
    ...partial,
  };
}

describe("searchThreads", () => {
  it("does not assemble a term across fields", () => {
    expect(searchThreads([thread({})], "ccdmark", "en")).toEqual([]);
  });
  it("multi-term AND across different fields", () => {
    const hits = searchThreads([thread({})], "ccd mark", "en");
    expect(hits).toHaveLength(1);
  });
  it("ranks title hits above summary hits", () => {
    const inTitle = thread({});
    const inSummary = thread({
      thread: "Motor homing question",
      messages: [{ id: "2", title: "Motor homing question", author: "Jesse",
        date: "Fri, 11 Dec 2026 20:21:03 GMT", link: "https://example.invalid/2" }],
      ai: { summary: { en: "Not about CCD at all" } },
    });
    const hits = searchThreads([inSummary, inTitle], "ccd", "en");
    expect(hits[0].thread).toBe(inTitle);
  });
  it("empty query keeps input order", () => {
    const a = thread({}), b = thread({ thread: "Other" });
    expect(searchThreads([a, b], "", "en").map((h) => h.thread)).toEqual([a, b]);
  });
  it("carries highlight indices for the title field", () => {
    const [hit] = searchThreads([thread({})], "ccd", "en");
    expect(hit.highlights.title).toEqual([15, 16, 17]);
  });
});
