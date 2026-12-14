import { describe, expect, it } from "vitest";
import { isCountText, shouldLoadVercount } from "./vercount";

describe("vercount", () => {
  it("loads only on real http(s) hosts", () => {
    expect(shouldLoadVercount("ra9fael.github.io", "https:")).toBe(true);
    expect(shouldLoadVercount("localhost", "http:")).toBe(false);
    expect(shouldLoadVercount("127.0.0.1", "http:")).toBe(false);
    expect(shouldLoadVercount("", "file:")).toBe(false);
  });

  it("recognises filled counter values", () => {
    expect(isCountText("123")).toBe(true);
    expect(isCountText("1,234")).toBe(true);
    expect(isCountText("")).toBe(false);
    expect(isCountText("Loading")).toBe(false);
    expect(isCountText(null)).toBe(false);
  });
});
