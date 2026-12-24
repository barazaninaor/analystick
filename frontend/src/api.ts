import { setToken, token } from "./auth";
import type { Match } from "./symbols";
import type { Assumptions, Comparison, DcfResult, PortfolioReport, Report } from "./types";

/** Empty when Python serves the site itself; the Render address on GitHub Pages. */
const API = (import.meta.env.VITE_API_URL ?? "").replace(/\/$/, "");
// A free server sleeps when unused, so wake it as soon as the site opens.
if (API) fetch(`${API}/api/health`).catch(() => undefined);

async function read<T>(response: Response): Promise<T> {
  if (response.ok) return response.json();
  if (response.status === 401) setToken(null);
  const body = await response.json().catch(() => null);
  const detail = body?.detail;
  throw new Error(typeof detail === "string" ? detail : "Something went wrong. Try again in a minute.");
}

const signed = (): Record<string, string> => { const value = token(); return value ? { Authorization: `Bearer ${value}` } : {}; };

export async function logIn(username: string, password: string) {
  const response = await fetch(`${API}/api/login`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ username, password }) });
  setToken((await read<{ token: string }>(response)).token);
}
export function logOut() {
  reports.clear();
  portfolios = undefined;
  setToken(null);
}

const reports = new Map<string, { at: number; report: Report }>();
const FRESH = 15 * 60 * 1000;

/** Keeps the report in memory, so coming back from the Knowledge page is instant. */
export function savedReport(symbol: string): Report | undefined {
  const saved = reports.get(symbol);
  return saved && Date.now() - saved.at < FRESH ? saved.report : undefined;
}

export async function analyze(symbol: string, signal: AbortSignal): Promise<Report> {
  const report = await read<Report>(await fetch(`${API}/api/analyze/${encodeURIComponent(symbol)}`, { signal, headers: signed() }));
  reports.set(symbol, { at: Date.now(), report });
  return report;
}

export const search = async (text: string, signal: AbortSignal) =>
  read<Match[]>(await fetch(`${API}/api/search?q=${encodeURIComponent(text)}`, { signal }));

export interface CustomDcf { assumptions: Assumptions; result: DcfResult; upside: number }
export const customDcf = async (symbol: string, changes: Partial<Assumptions>, signal: AbortSignal) =>
  read<CustomDcf>(
    await fetch(`${API}/api/dcf/${encodeURIComponent(symbol)}`, {
      method: "POST", headers: { "Content-Type": "application/json", ...signed() }, body: JSON.stringify(changes), signal,
    }),
  );

let portfolios: { at: number; report: PortfolioReport } | undefined;
export const savedPortfolios = () => (portfolios && Date.now() - portfolios.at < FRESH ? portfolios.report : undefined);
export async function loadPortfolios(signal: AbortSignal): Promise<PortfolioReport> {
  const report = await read<PortfolioReport>(await fetch(`${API}/api/portfolios`, { signal, headers: signed() }));
  portfolios = { at: Date.now(), report };
  return report;
}

export const correlations = async (query: URLSearchParams, signal: AbortSignal) =>
  read<Comparison>(await fetch(`${API}/api/correlations?${query}`, { signal, headers: signed() }));
