import { describe, expect, it } from "vitest";

import { safeFilename } from "./download";

describe("safeFilename", () => {
  it("lowercases and replaces unsafe characters", () => {
    expect(safeFilename("Sharpe Ratio / 2024")).toBe("sharpe-ratio-2024");
  });

  it("removes leading and trailing separators", () => {
    expect(safeFilename("  ---QQLX Alpha!!!  ")).toBe("qqlx-alpha");
  });

  it("bounds length and falls back for empty input", () => {
    expect(safeFilename("a".repeat(200)).length).toBe(80);
    expect(safeFilename("!!!")).toBe("quantlab");
  });
});
