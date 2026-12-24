import type { Assumptions, DcfResult, Report } from "./types";

/** Empty when Python serves the site itself; the Render address on GitHub Pages. */
const API = (import.meta.env.VITE_API_URL ?? "").replace(/\/$/, "");
// A free server sleeps when unused, so wake it as soon as the site opens.
if (API) fetch(`${API}/api/health`).catch(() => undefined);

async function read<T>(response: Response): Promise<T> {
  if (response.ok) return response.json();
  const body = await response.json().catch(() => null);
  const detail = body?.detail;
  throw new Error(typeof detail === "string" ? detail : "Something went wrong. Try again in a minute.");
}

const reports = new Map<string, { at: number; report: Report }>();
const FRESH = 15 * 60 * 1000;

/** Keeps the report in memory, so coming back from the Knowledge page is instant. */
export function savedReport(symbol: string): Report | undefined {
  const saved = reports.get(symbol);
  return saved && Date.now() - saved.at < FRESH ? saved.report : undefined;
}

export async function analyze(symbol: string, signal: AbortSignal): Promise<Report> {
  const report = await read<Report>(await fetch(`${API}/api/analyze/${encodeURIComponent(symbol)}`, { signal }));
  reports.set(symbol, { at: Date.now(), report });
  return report;
}

export interface Match { symbol: string; name: string; exchange: string | null }
export const search = async (text: string, signal: AbortSignal) =>
  read<Match[]>(await fetch(`${API}/api/search?q=${encodeURIComponent(text)}`, { signal }));

export interface CustomDcf { assumptions: Assumptions; result: DcfResult; upside: number }
export const customDcf = async (symbol: string, changes: Partial<Assumptions>, signal: AbortSignal) =>
  read<CustomDcf>(
    await fetch(`${API}/api/dcf/${encodeURIComponent(symbol)}`, {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(changes), signal,
    }),
  );
