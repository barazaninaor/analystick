import { useEffect, useState, type FormEvent } from "react";
import { useSearchParams } from "react-router-dom";
import { correlations } from "../api";
import { TimeLines } from "../components/charts";
import { Matrix } from "../components/portfolio";
import { Section, Stat, Table } from "../components/ui";
import { num, pct } from "../format";
import type { Comparison } from "../types";

const EXAMPLES: [string, string][] = [
  ["Stocks, bonds, gold", "SPY,TLT,GLD,DBC,BTC-USD"], ["Big technology", "AAPL,MSFT,NVDA,GOOGL,AMZN,META"],
  ["Rivals", "KO,PEP,V,MA,HD,LOW"], ["Sectors", "XLK,XLF,XLE,XLV,XLP,XLU"],
];
const START = "SPY,TLT,GLD,DBC,BTC-USD";

export default function Correlations() {
  const [params, setParams] = useSearchParams();
  const now = { symbols: params.get("symbols") ?? START, basis: params.get("basis") ?? "monthly", years: params.get("years") ?? "10", window: params.get("window") ?? "36" };
  const query = new URLSearchParams(now).toString();
  const [text, setText] = useState(now.symbols);
  const [result, setResult] = useState<Comparison>();
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(true);
  const [pair, setPair] = useState("");
  useEffect(() => { document.title = "Correlations | Analystick"; }, []);
  useEffect(() => { setText(now.symbols); }, [now.symbols]);
  useEffect(() => {
    const stop = new AbortController();
    setBusy(true); setError("");
    correlations(new URLSearchParams(query), stop.signal).then(
      (r) => { setResult(r); setPair(`${r.symbols[0]}/${r.symbols[1]}`); setBusy(false); },
      (e: Error) => { if (!stop.signal.aborted) { setResult(undefined); setError(e.message); setBusy(false); } },
    );
    return () => stop.abort();
  }, [query]);

  const go = (change: Partial<typeof now>) => setParams({ ...now, symbols: text, ...change }, { preventScrollReset: true });
  const submit = (event: FormEvent) => { event.preventDefault(); go({}); };
  const line = result?.rolling.find((r) => `${r.a}/${r.b}` === pair);
  return (
    <div className="page">
      <h1 className="main-title">Correlations</h1>
      <p className="lead">See which investments really move together, and which only have different names.</p>
      <form className="card checker" onSubmit={submit}>
        <label>Symbols, 2 to 8 (stocks, funds or BTC-USD)<input value={text} onChange={(e) => setText(e.target.value)} autoCapitalize="characters" spellCheck={false} /></label>
        <label>Returns<select value={now.basis} onChange={(e) => go({ basis: e.target.value })}><option value="monthly">Monthly</option><option value="daily">Daily</option></select></label>
        <label>Period<select value={now.years} onChange={(e) => go({ years: e.target.value })}><option value="3">3 years</option><option value="5">5 years</option><option value="10">10 years</option></select></label>
        <label>Rolling window<select value={now.window} onChange={(e) => go({ window: e.target.value })}><option value="12">12 months</option><option value="24">24 months</option><option value="36">36 months</option></select></label>
        <button className="btn" disabled={busy}>{busy ? "Calculating" : "Calculate"}</button>
      </form>
      <div className="chips"><span>Try</span>{EXAMPLES.map(([name, symbols]) => <button key={name} className="btn small" onClick={() => go({ symbols })}>{name}</button>)}</div>
      {error && <p className="error center" role="alert">{error}</p>}
      {!result && busy && <div className="loading"><div className="spinner" /></div>}
      {result && (
        <div style={{ opacity: busy ? 0.5 : 1 }}>
          <Section id="table" title="Correlation table" learn={["correlation"]} intro={`${result.count} ${result.basis} returns, ${result.from} to ${result.to}. The symbol with the shortest history sets the start.`}>
            <div className="stats"><Stat label="Average correlation" value={num(result.average)} note={(result.average ?? 0) >= 0.7 ? "Almost one bet" : (result.average ?? 0) >= 0.3 ? "Some diversification" : "Real diversification"} learn="correlation" /></div>
            <Matrix symbols={result.symbols} values={result.correlation} picked={pair} pick={(a, b) => setPair(`${a}/${b}`)} />
          </Section>
          <Section id="rolling" title="How it changed over time" learn={["correlation"]} intro="Click any number in the table to choose a pair.">
            {line && line.points.length > 1
              ? <TimeLines title={`${line.a} and ${line.b}: correlation over the ${result.window} months before each date`} rows={line.points} x="date" keys={[["value", "Correlation"]]} format={(v) => num(v)} domain={[-1, 1]} />
              : <p>There is not enough history for this window. Choose a shorter window or a longer period.</p>}
          </Section>
          <Section id="assets" title="Each one alone" learn={["risk", "portfolio-mix"]}>
            <Table caption="Return and risk" head={["Symbol", "Return a year", "Volatility", "Largest fall"]} rows={result.assets.map((a) => [a.symbol, pct(a.cagr), pct(a.volatility), pct(a.worst_fall)])} />
          </Section>
          <p className="muted">Returns include dividends, in the currency each symbol trades in. The past is not a forecast.</p>
        </div>
      )}
    </div>
  );
}
