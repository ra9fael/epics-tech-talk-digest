import { describe, expect, it } from "vitest";
import { shortcutAction } from "./shortcuts";

const input = { tagName: "INPUT" } as unknown as EventTarget;
const body = { tagName: "BODY" } as unknown as EventTarget;

describe("shortcuts", () => {
  it("maps the documented keys", () => {
    expect(shortcutAction({ key: "/", target: body })).toEqual({ type: "focus-search" });
    expect(shortcutAction({ key: "j", target: body })).toEqual({ type: "next" });
    expect(shortcutAction({ key: "k", target: body })).toEqual({ type: "prev" });
    expect(shortcutAction({ key: "Enter", target: body })).toEqual({ type: "read" });
    expect(shortcutAction({ key: "b", target: body })).toEqual({ type: "theme" });
    expect(shortcutAction({ key: "u", target: body })).toEqual({ type: "page-up" });
    expect(shortcutAction({ key: "d", target: body })).toEqual({ type: "page-down" });
    expect(shortcutAction({ key: "t", target: body })).toBeNull();
    expect(shortcutAction({ key: "m", target: body })).toEqual({ type: "fold-all" });
    expect(shortcutAction({ key: "o", target: body })).toEqual({ type: "unfold-all" });
    expect(shortcutAction({ key: "G", target: body })).toEqual({ type: "last" });
    expect(shortcutAction({ key: "g", target: body })).toEqual({ type: "g-pending" });
    expect(shortcutAction({ key: "1", target: body })).toEqual({ type: "lang", index: 0 });
    expect(shortcutAction({ key: "7", target: body })).toEqual({ type: "lang", index: 6 });
    expect(shortcutAction({ key: "8", target: body })).toBeNull();
    expect(shortcutAction({ key: "x", target: body })).toBeNull();
  });

  it("never fires while typing, except Escape", () => {
    expect(shortcutAction({ key: "j", target: input })).toBeNull();
    expect(shortcutAction({ key: "/", target: input })).toBeNull();
    expect(shortcutAction({ key: "1", target: input })).toBeNull();
    expect(shortcutAction({ key: "Escape", target: input })).toEqual({ type: "escape" });
  });

  it("leaves Enter on buttons/links alone", () => {
    const button = { tagName: "BUTTON" } as unknown as EventTarget;
    expect(shortcutAction({ key: "Enter", target: button })).toBeNull();
  });

  it("leaves modified keys to the browser", () => {
    expect(shortcutAction({ key: "b", ctrlKey: true, target: body })).toBeNull();
    expect(shortcutAction({ key: "1", metaKey: true, target: body })).toBeNull();
    expect(shortcutAction({ key: "j", altKey: true, target: body })).toBeNull();
  });
});
