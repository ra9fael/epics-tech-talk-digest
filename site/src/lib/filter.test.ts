import { describe, expect, it } from "vitest";
import { collectTags, matchesFilter, threadStatus, threadTags } from "./filter";
import type { Thread } from "../types";

const t = (status: string | undefined, tags: string[]): Thread =>
  ({
    thread: "x",
    ai: status ? { status, tags: ["AI-tag"] } : undefined,
    messages: [{ id: "1", title: "t", author: "a", date: "", link: "", tags }],
  }) as Thread;

describe("filter", () => {
  it("falls back to unknown status without AI", () => {
    expect(threadStatus(t("open", []))).toBe("open");
    expect(threadStatus(t(undefined, []))).toBe("unknown");
  });

  it("unions AI and message tags", () => {
    expect(threadTags(t("open", ["Motor", "AI-tag"])).sort()).toEqual(["AI-tag", "Motor"]);
  });

  it("matches status and tag together (AND)", () => {
    const thread = t("answered", ["Motor"]);
    expect(matchesFilter(thread, { status: "answered", tag: "Motor" })).toBe(true);
    expect(matchesFilter(thread, { status: "open", tag: "Motor" })).toBe(false);
    expect(matchesFilter(thread, { status: null, tag: "CALC" })).toBe(false);
    expect(matchesFilter(thread, { status: null, tag: null })).toBe(true);
  });

  it("collects tags by frequency", () => {
    const threads = [t(undefined, ["Motor"]), t(undefined, ["Motor", "CALC"]), t(undefined, ["CALC"]), t(undefined, ["Motor"])];
    expect(collectTags(threads)[0]).toBe("Motor");
  });
});
