import type { N, Period } from "./types";

/** Phil Town's Rule #1 numbers, for ten full years. Ten years of growth need eleven year-ends. */
export const GOOD_GROWTH = 0.1;
export const MIN_RETURN = 0.15;
/** Very few companies grow faster than this for ten years. Used for a warning, never to change the number. */
export const FAST_GROWTH = 0.15;
export const YEARS_AHEAD = 10;
export const FCF_TO_DEBT = 1 / 3;

const ok = (v: N | undefined): v is number => v !== null && v !== undefined && Number.isFinite(v);

/** Yearly growth over exactly `span` years. Not defined when either end is zero or negative. */
export function cagr(values: (N | undefined)[], span: number): N {
  const last = values[values.length - 1];
  const first = values[values.length - 1 - span];
  return ok(first) && ok(last) && first > 0 && last > 0 ? (last / first) ** (1 / span) - 1 : null;
}

/** Change against the year before. Dividing by the size of the base keeps the sign right after a loss. */
export const changes = (values: (N | undefined)[]): N[] =>
  values.map((v, i) => { const before = values[i - 1]; return i && ok(v) && ok(before) && before !== 0 ? (v - before) / Math.abs(before) : null; });

export function average(values: (N | undefined)[], span: number): N {
  const last = values.slice(-span);
  return last.length === span && last.every(ok) ? last.reduce((a, b) => a + b, 0) / span : null;
}

export function median(values: (N | undefined)[]): N {
  const s = values.filter(ok).sort((a, b) => a - b);
  const m = s.length >> 1;
  return s.length ? (s.length % 2 ? s[m] : (s[m - 1] + s[m]) / 2) : null;
}

/** Operating profit after tax over equity plus debt. Left empty when the filings do not show the debt. */
export const simpleRoic = (y: Period): N => {
  if (!ok(y.nopat) || !ok(y.equity) || !ok(y.debt) || !ok(y.long_term_debt)) return null;
  const capital = y.equity + y.debt;
  return capital > 0 ? y.nopat / capital : null;
};

export const fcfToDebt = (y: Period): N => (ok(y.fcf) && ok(y.long_term_debt) && y.long_term_debt > 0 ? y.fcf / y.long_term_debt : null);

export type Basis = "median" | "bvps" | "eps" | "revenue" | "fcf";
export const MEASURES: [Exclude<Basis, "median">, string][] = [["bvps", "Book value"], ["eps", "EPS"], ["revenue", "Revenue"], ["fcf", "Free cash flow"]];

/** Ten-year growth of each measure, or five-year when ten is not available. The median resists one distorted number. */
export function growthChoices(years: Period[]): Record<Basis, { rate: N; span: number }> {
  const one = (key: Exclude<Basis, "median">) => {
    const values = years.map((y) => y[key]);
    const ten = cagr(values, 10);
    return ten !== null ? { rate: ten, span: 10 } : { rate: cagr(values, 5), span: 5 };
  };
  const all = { bvps: one("bvps"), eps: one("eps"), revenue: one("revenue"), fcf: one("fcf") };
  const found = Object.values(all).filter((c) => c.rate !== null);
  return { ...all, median: { rate: median(found.map((c) => c.rate)), span: found.every((c) => c.span === 10) ? 10 : 5 } };
}

/** Book value growth, as Phil Town suggests. The median steps in when book value is negative or shrinking. */
export const firstBasis = (choices: Record<Basis, { rate: N }>): Basis => ((choices.bvps.rate ?? 0) > 0 ? "bvps" : "median");

/** Twice the growth rate: 12% growth gives a P/E of 24. */
export const futurePe = (growth: number) => growth * 200;

export interface Sticker { futureEps: number; futurePrice: number; sticker: number; mos: number; payback: N }
export function stickerPrice(eps: N | undefined, growth: N, pe: N, price: number): Sticker | null {
  if (!ok(eps) || eps <= 0 || !ok(growth) || growth <= 0 || !ok(pe) || pe <= 0) return null;
  const futureEps = eps * (1 + growth) ** YEARS_AHEAD;
  const futurePrice = futureEps * pe;
  const sticker = futurePrice / (1 + MIN_RETURN) ** YEARS_AHEAD;
  let earned = 0;
  let payback: N = null;
  for (let year = 1; year <= 40 && payback === null; year++) {
    const profit = eps * (1 + growth) ** year;
    if (earned + profit >= price) payback = year - 1 + (price - earned) / profit;
    earned += profit;
  }
  return { futureEps, futurePrice, sticker, mos: sticker / 2, payback };
}

export interface RuleOneValue { basis: Basis; growth: number; span: number; pe: number; sticker: Sticker; needed: N }
/** The sticker price with the starting choices of the Rule #1 table, and the growth that would make it equal to today's price. */
export function ruleOneValue(years: Period[], eps: N | undefined, price: number): RuleOneValue | null {
  const choices = growthChoices(years);
  const basis = firstBasis(choices);
  const { rate, span } = choices[basis];
  if (rate === null || rate <= 0) return null;
  const at = (growth: number) => stickerPrice(eps, growth, futurePe(growth), price);
  const sticker = at(rate);
  if (!sticker) return null;
  let [low, high] = [0, 1];
  if (at(high)!.sticker < price) return { basis, growth: rate, span, pe: futurePe(rate), sticker, needed: null };
  for (let i = 0; i < 50; i++) {
    const middle = (low + high) / 2;
    if (at(middle)!.sticker < price) low = middle; else high = middle;
  }
  return { basis, growth: rate, span, pe: futurePe(rate), sticker, needed: high };
}
