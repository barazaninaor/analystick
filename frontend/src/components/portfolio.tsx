import { useEffect, useState, type CSSProperties } from "react";
import { loadPortfolios, savedPortfolios } from "../api";
import { NONE, num } from "../format";
import type { Holding } from "../types";
import type { N, PortfolioReport } from "../types";

export function usePortfolios() {
  const [report, setReport] = useState(savedPortfolios);
  const [error, setError] = useState("");
  useEffect(() => {
    if (report) return;
    const stop = new AbortController();
    loadPortfolios(stop.signal).then(setReport, (e: Error) => { if (!stop.signal.aborted) setError(e.message); });
    return () => stop.abort();
  }, [report]);
  return { report: report as PortfolioReport | undefined, error };
}

/** 0.4 is "40%" and a fifteenth is "6.7%". */
export const weight = (value: number) => `${Math.round(value * 1000) / 10}%`;
export const mix = (holdings: Holding[]) => holdings.every((h) => h.weight === holdings[0].weight) && holdings.length > 4
  ? `${weight(holdings[0].weight)} each: ${holdings.map((h) => h.symbol).join(", ")}`
  : holdings.map((h) => `${h.symbol} ${weight(h.weight)}`).join(" · ");

/** Single stocks were picked knowing how the last ten years ended. */
export const Hindsight = () => (
  <p className="watch"><strong>Read the results with care:</strong> these companies were chosen at the end of 2026, when it was already known that they had survived and mostly done well.
    Nobody could have picked this list ten years ago, so the past return is much higher than what you should expect. The volatility and the correlations tell you more.</p>
);

export const Waiting = ({ error }: { error: string }) => (
  <div className="loading">{error ? <p className="error" role="alert">{error}</p> : <><div className="spinner" /><p>Calculating the portfolios</p><small>The first visit can take up to a minute.</small></>}</div>
);

const NEUTRAL = [24, 31, 42], TOGETHER = [8, 120, 176], OPPOSITE = [146, 64, 190];

/** Slate at zero, blue toward +1, purple toward -1. The number is always written too. */
function heat(value: N): CSSProperties {
  if (value === null) return {};
  const end = value < 0 ? OPPOSITE : TOGETHER;
  const share = Math.min(1, Math.abs(value)) ** 0.85;
  return { background: `rgb(${NEUTRAL.map((from, i) => Math.round(from + (end[i] - from) * share)).join(", ")})` };
}

export function Matrix({ symbols, values, pick, picked }: { symbols: string[]; values: N[][]; pick?: (a: string, b: string) => void; picked?: string }) {
  const show = (v: N) => (v === null ? NONE : num(Math.round(v * 100) / 100 || 0));
  return (
    <>
      <div className="da-wrap" tabIndex={0} role="region" aria-label="Correlation table">
        <table className="heat">
          <thead><tr><th scope="col" />{symbols.map((s) => <th key={s} scope="col">{s}</th>)}</tr></thead>
          <tbody>{symbols.map((a, i) => (
            <tr key={a}><th scope="row">{a}</th>{symbols.map((b, j) => {
              if (i === j) return <td key={b} className="self">1</td>;
              const [first, second] = i < j ? [a, b] : [b, a];
              return (
                <td key={b} style={heat(values[i][j])}>
                  {pick ? <button aria-pressed={picked === `${first}/${second}`} aria-label={`${a} and ${b}: ${show(values[i][j])}`} onClick={() => pick(first, second)}>{show(values[i][j])}</button> : show(values[i][j])}
                </td>
              );
            })}</tr>
          ))}</tbody>
        </table>
      </div>
      <div className="heat-key"><span>-1 opposite directions</span><i aria-hidden="true" /><span>+1 move together</span></div>
    </>
  );
}
