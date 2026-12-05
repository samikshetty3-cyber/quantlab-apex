import { describe, expect, it } from "vitest";

import { GLOSSARY, glossaryEntry } from "./glossary";

describe("quantitative glossary", () => {
  it("has unique terms and non-empty definitions", () => {
    const terms = GLOSSARY.map((entry) => entry.term);
    expect(new Set(terms).size).toBe(terms.length);
    for (const entry of GLOSSARY) {
      expect(entry.short.length).toBeGreaterThan(10);
      expect(entry.detail.length).toBeGreaterThan(20);
    }
  });

  it("matches metric labels case-insensitively", () => {
    expect(glossaryEntry("Sharpe ratio")?.term).toBe("Sharpe ratio");
    expect(glossaryEntry("maximum drawdown")?.term).toBe("Maximum drawdown");
    expect(glossaryEntry("Value at Risk")?.term).toBe("Value at Risk");
  });

  it("returns undefined for unknown labels", () => {
    expect(glossaryEntry("not a metric")).toBeUndefined();
  });
});
