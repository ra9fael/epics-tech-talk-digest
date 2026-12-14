import { describe, expect, it } from "vitest";
import { countNew, isNewThread, parseLastVisit } from "./lastvisit";
import type { Thread } from "../types";

const t = (date: string): Thread =>
  ({ thread: "x", messages: [{ id: "1", title: "", author: "", date, link: "" }] }) as Thread;
const visit = Date.parse("2026-12-14T00:00:00Z");

describe("lastvisit", () => {
  it("parses stored timestamps defensively", () => {
    expect(parseLastVisit("2026-12-14T00:00:00Z")).toBe(visit);
    expect(parseLastVisit(null)).toBeNull();
    expect(parseLastVisit("junk")).toBeNull();
  });

  it("marks threads whose latest message is after the last visit", () => {
    expect(isNewThread(t("2026-12-14T12:00:00Z"), visit)).toBe(true);
    expect(isNewThread(t("2026-12-13T12:00:00Z"), visit)).toBe(false);
    expect(isNewThread(t("2026-12-15T12:00:00Z"), null)).toBe(false);
  });

  it("counts new threads", () => {
    expect(countNew([t("2026-12-15T00:00:00Z"), t("2026-12-01T00:00:00Z")], visit)).toBe(1);
    expect(countNew([t("2026-12-15T00:00:00Z")], null)).toBe(0);
  });
});
