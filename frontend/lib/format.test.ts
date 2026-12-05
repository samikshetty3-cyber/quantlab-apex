import { describe, expect, it } from "vitest";

import { compact, num, pct, ratio, signedPct, toneFor } from "./format";

describe("financial formatting", () => {
  it("formats percentages with a fixed number of decimals", () => {
    expect(pct(0.12345)).toBe("12.35%");
    expect(pct(0.12345, 1)).toBe("12.3%");
    expect(signedPct(0.05)).toBe("+5.00%");
    expect(signedPct(-0.05)).toBe("-5.00%");
  });

  it("returns an em dash for null, undefined, NaN, and infinity", () => {
    for (const value of [null, undefined, Number.NaN, Number.POSITIVE_INFINITY]) {
      expect(pct(value)).toBe("—");
      expect(num(value)).toBe("—");
      expect(ratio(value)).toBe("—");
      expect(compact(value)).toBe("—");
    }
  });

  it("does not add a plus sign to zero", () => {
    expect(signedPct(0)).toBe("0.00%");
    expect(toneFor(0)).toBe("neutral");
  });

  it("classifies tones consistently", () => {
    expect(toneFor(0.1)).toBe("positive");
    expect(toneFor(-0.1)).toBe("negative");
    expect(toneFor(null)).toBe("neutral");
  });

  it("formats ratios and compact values", () => {
    expect(ratio(1.23456, 3)).toBe("1.235");
    expect(compact(12500, 1)).toBe("12.5K");
  });
});
