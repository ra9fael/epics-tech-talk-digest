import { describe, expect, it } from "vitest";
import { messageSlug, parseThreadHash, threadMatchesSlug, threadSlug } from "./deeplink";
import type { Thread } from "../types";

const msg = (n: string) => ({
  id: `id-${n}@example.com`,
  title: "t",
  author: "a",
  date: "2026-12-14T00:00:00Z",
  link: `https://epics.anl.gov/tech-talk/2026/msg${n}.php`,
});

describe("deeplink", () => {
  it("derives the slug from the archive link", () => {
    expect(messageSlug(msg("01124"))).toBe("msg01124");
    expect(messageSlug({ id: "abc@x", link: "" })).toBe("abc@x");
  });

  it("uses the first message as the thread slug", () => {
    const t = { thread: "x", messages: [msg("01124"), msg("01125")] } as Thread;
    expect(threadSlug(t)).toBe("msg01124");
  });

  it("parses #thread/<slug> hashes only", () => {
    expect(parseThreadHash("#thread/msg01124")).toBe("msg01124");
    expect(parseThreadHash("#thread/a%40b")).toBe("a@b");
    expect(parseThreadHash("#other")).toBeNull();
    expect(parseThreadHash("")).toBeNull();
  });

  it("matches any message in the thread, so old links survive regrouping", () => {
    const t = { thread: "x", messages: [msg("01120"), msg("01124")] } as Thread;
    expect(threadMatchesSlug(t, "msg01124")).toBe(true);
    expect(threadMatchesSlug(t, "id-01120@example.com")).toBe(true);
    expect(threadMatchesSlug(t, "msg99999")).toBe(false);
  });
});
