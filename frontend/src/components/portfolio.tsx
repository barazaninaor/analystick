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

/** Blue below zero, gray around zero, orange above. The number is always written too. */
function heat(value: N): CSSProperties {
  if (value === null) return {};
  const color = value < 0 ? "0, 140, 190" : "205, 90, 35";
  return { background: `rgba(${color}, ${(Math.min(1, Math.abs(value)) * 0.85).toFixed(2)})` };
}

export function Matrix({ symbols, values, pick, picked }: { symbols: string[]; values: N[][]; pick?: (a: string, b: string) => void; picked?: string }) {
  const show = (v: N) => (v === null ? NONE : num(v));
  return (
    <>
      <div className="da-wrap" tabIndex={0} role="region" aria-label="Correlation table">
        <table className="heat">
          <thead><tr><th scope="col" />{symbols.map((s) => <th key={s} scope="col">{s}</th>)}</tr></thead>
          <tbody>{symbols.map((a, i) => (
            <tr key={a}><th scope="row">{a}</th>{symbols.map((b, j) => {
              if (i === j) return <td key={b} style={{ color: "#6b7280" }}>1</td>;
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
      <p className="muted">Orange: move together. Blue: move in opposite directions. Pale: little connection.</p>
    </>
  );
}
