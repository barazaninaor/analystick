import assert from "node:assert/strict";
import { test } from "node:test";
import { cagr, changes, fcfToDebt, firstBasis, futurePe, growthChoices, ruleOneValue, simpleRoic, stickerPrice } from "../src/ruleone.ts";
import type { Period } from "../src/types.ts";

const near = (a: number | null, b: number, by = 1e-9) => assert.ok(a !== null && Math.abs(a - b) < by, `${a} is not ${b}`);
const year = (values: object) => ({ period: "2025-12-31", label: "2025", source: "", ...values }) as Period;

test("ten years of growth use eleven year-ends", () => {
  const doubling = Array.from({ length: 11 }, (_, i) => 2 ** i);
  near(cagr(doubling, 10), 1);
  assert.equal(cagr(doubling.slice(1), 10), null);
});

test("a negative start or end has no growth rate, and signs stay right", () => {
  assert.equal(cagr([-11.2, -12.6, -13.3], 2), null); // the spreadsheet showed +9.1% here
  near(changes([-28.26, 7.23])[1], 1.25584, 1e-4); // loss to profit is an improvement
  near(changes([-10, -12])[1], -0.2); // a larger loss is worse
});

test("sticker price by hand: EPS 2, growth 10%, P/E 20", () => {
  const s = stickerPrice(2, 0.1, futurePe(0.1), 40)!;
  near(s.futureEps, 5.187485, 1e-6);
  near(s.futurePrice, 103.7497, 1e-4);
  near(s.sticker, 25.6454, 1e-3);
  near(s.mos, s.sticker / 2);
  assert.ok(s.payback! > 10 && s.payback! < 11); // 2.2 + 2.42 + ... reaches 40 during year 11
});

test("the future P/E is twice the growth rate, without a limit", () => {
  near(futurePe(0.08), 16);
  near(futurePe(0.303), 60.6);
});

test("no sticker price without profit or growth", () => {
  assert.equal(stickerPrice(-1, 0.1, 20, 10), null);
  assert.equal(stickerPrice(1, -0.02, 20, 10), null);
  assert.equal(stickerPrice(1, null, 20, 10), null);
});

test("negative book value does not break the growth estimate", () => {
  const years = Array.from({ length: 11 }, (_, i) => year({ bvps: 5 - i, eps: 1.1 ** i, revenue: 1.08 ** i, fcf: 1.05 ** i }));
  const g = growthChoices(years);
  assert.equal(g.bvps.rate, null);
  near(g.median.rate, 0.08);
  assert.equal(firstBasis(g), "median");
  assert.equal(firstBasis({ ...g, bvps: { rate: 0.303 } }), "bvps");
  assert.equal(firstBasis({ ...g, bvps: { rate: -0.05 } }), "median");
  assert.equal(g.median.span, 10);
});

test("missing debt is not treated as zero debt", () => {
  assert.equal(simpleRoic(year({ nopat: 10, equity: 50 })), null);
  near(simpleRoic(year({ nopat: 10, equity: 50, debt: 50, long_term_debt: 40 })), 0.1);
  assert.equal(fcfToDebt(year({ fcf: 10 })), null);
});

test("the needed growth gives a sticker price equal to today's price", () => {
  const years = Array.from({ length: 11 }, (_, i) => year({ bvps: 1.3 ** i, eps: 1.1 ** i, revenue: 1.08 ** i, fcf: 1.05 ** i }));
  const v = ruleOneValue(years, 3.72, 234.54)!;
  near(v.growth, 0.3);
  near(v.pe, 60);
  near(v.needed, 0.202, 1e-3);
  near(stickerPrice(3.72, v.needed, futurePe(v.needed!), 234.54)!.sticker, 234.54, 1e-6);
  assert.equal(ruleOneValue(years, -1, 10), null);
});
