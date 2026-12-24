import { useEffect, useState, type CSSProperties } from "react";
import { loadPortfolios, savedPortfolios } from "../api";
import { NONE, num } from "../format";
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
