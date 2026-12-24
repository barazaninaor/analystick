import type { N } from "./types";

export const NONE = "–";
const has = (v: N | undefined): v is number => v !== null && v !== undefined && Number.isFinite(v);

export const num = (v: N | undefined, digits = 2) =>
  has(v) ? v.toLocaleString("en-US", { minimumFractionDigits: digits, maximumFractionDigits: digits }) : NONE;
export const pct = (v: N | undefined, digits = 1) => (has(v) ? `${num(v * 100, digits)}%` : NONE);
export const signed = (v: N | undefined, digits = 1) => (has(v) ? `${v > 0 ? "+" : ""}${pct(v, digits)}` : NONE);
export const times = (v: N | undefined, digits = 1) => (has(v) ? `${num(v, digits)}x` : NONE);
/** Tiny invested capital makes ROIC explode; past 100% the exact figure says nothing. */
export const roic = (v: N | undefined) => (has(v) ? (v > 1 ? ">100%" : v < -1 ? "<-100%" : pct(v)) : NONE);

const SYMBOLS: Record<string, string> = { USD: "$", ILS: "₪", EUR: "€", GBP: "£", JPY: "¥" };
export const unit = (currency: string) => SYMBOLS[currency] ?? `${currency} `;
export const price = (v: N | undefined, currency: string) => (has(v) ? `${v < 0 ? "-" : ""}${unit(currency)}${num(Math.abs(v))}` : NONE);
export const compact = (v: N | undefined) => {
  if (!has(v)) return NONE;
  if (v === 0) return "0";
  const size = Math.abs(v);
  const [scale, suffix] = size >= 1e12 ? [1e12, "T"] : size >= 1e9 ? [1e9, "B"] : size >= 1e6 ? [1e6, "M"] : size >= 1e3 ? [1e3, "K"] : [1, ""];
  const value = v / (scale as number);
  return `${num(value, Math.abs(value) >= 100 ? 0 : Math.abs(value) >= 10 ? 1 : 2)}${suffix}`;
};
export const money = (v: N | undefined, currency: string) => (has(v) ? `${v < 0 ? "-" : ""}${unit(currency)}${compact(Math.abs(v))}` : NONE);

export function byKind(v: N, kind: string, currency: string): string {
  switch (kind) {
    case "pct": return pct(v);
    case "pct2": return pct(v, 2);
    case "pct_signed": return signed(v);
    case "pts": return has(v) ? `${v > 0 ? "+" : ""}${num(v * 100, 1)} pts` : NONE;
    case "roic": return roic(v);
    case "x": return has(v) && v >= 99 ? ">99x" : times(v, 2);
    case "money": return money(v, currency);
    case "money_usd": return money(v, "USD");
    case "num0": return num(v, 0);
    default: return num(v);
  }
}
export const tone = (v: N | undefined) => (!has(v) || v === 0 ? "" : v > 0 ? "up" : "down");
export const day = (iso: string | null) =>
  iso ? new Date(`${iso.slice(0, 10)}T00:00:00`).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" }) : NONE;
