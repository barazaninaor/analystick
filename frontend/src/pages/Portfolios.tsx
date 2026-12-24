import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { Hindsight, mix, usePortfolios, Waiting } from "../components/portfolio";
import { Learn } from "../components/ui";
import { num, pct } from "../format";
import type { Portfolio } from "../types";
import { titleCase } from "../titles";

const COLUMNS: [string, (p: Portfolio) => number | null, (v: number | null) => string][] = [
  ["Return a year", (p) => p.stats.cagr, pct],
  ["S&P 500, same years", (p) => p.market.cagr, pct],
  ["Largest fall", (p) => p.stats.worst_fall, pct],
  ["Volatility", (p) => p.stats.volatility, pct],
  ["Sharpe", (p) => p.stats.sharpe, num],
  ["Correlation", (p) => p.stats.average_correlation, num],
  ["Yield", (p) => p.stats.yield, pct],
  ["Holdings", (p) => p.holdings.length, (v) => num(v, 0)],
  ["Years tested", (p) => p.years, (v) => num(v, 1)],
];

function Compare({ list }: { list: Portfolio[] }) {
  const [sort, setSort] = useState(0);
  const value = COLUMNS[sort][1];
  const rows = [...list].sort((a, b) => (value(b) ?? -9) - (value(a) ?? -9));
  return (
    <div className="da-wrap" tabIndex={0} role="region" aria-label="All portfolios">
      <table>
        <thead><tr><th scope="col">Portfolio</th>{COLUMNS.map(([name], i) => (
          <th key={name} scope="col" aria-sort={i === sort ? "descending" : undefined}><button className="sort" aria-pressed={i === sort} onClick={() => setSort(i)}>{titleCase(name)}{i === sort ? " ↓" : ""}</button></th>
        ))}</tr></thead>
        <tbody>{rows.map((p) => (
          <tr key={p.id}><th scope="row"><Link to={`/portfolios/${p.id}`}>{p.name}</Link></th>{COLUMNS.map(([name, get, show]) => <td key={name}>{show(get(p))}</td>)}</tr>
        ))}</tbody>
      </table>
    </div>
  );
}

const Card = ({ p }: { p: Portfolio }) => (
  <Link to={`/portfolios/${p.id}`} className="card hover portfolio">
    <h3>{p.name}</h3>
    <p>{p.idea}</p>
    <div className="split" aria-hidden="true">{p.holdings.map((h, i) => <i key={h.symbol} style={{ flex: h.weight, opacity: Math.max(0.3, 1 - i * (p.holdings.length > 8 ? 0.035 : 0.14)) }} />)}</div>
    <span className="mix">{mix(p.holdings)}</span>
    <dl className="quick">
      <div><dt>Return a Year</dt><dd>{pct(p.stats.cagr)}</dd></div>
      <div><dt>Largest Fall</dt><dd>{pct(p.stats.worst_fall, 0)}</dd></div>
      <div><dt>Yield</dt><dd>{pct(p.stats.yield)}</dd></div>
      <div><dt>Correlation</dt><dd>{num(p.stats.average_correlation)}</dd></div>
    </dl>
  </Link>
);

export default function Portfolios() {
  const { report, error } = usePortfolios();
  const [params, setParams] = useSearchParams();
  const [table, setTable] = useState(false);
  useEffect(() => { document.title = "Portfolios | Analystick"; }, []);
  if (!report) return <Waiting error={error} />;
  const kind = params.get("kind") === "stocks" ? "stocks" : "funds";
  const sizes = [...new Set(report.portfolios.filter((p) => p.kind === "stocks").map((p) => p.holdings.length))].sort((a, b) => a - b);
  const size = kind === "stocks" && sizes.includes(Number(params.get("size"))) ? Number(params.get("size")) : null;
  const goal = report.groups.some((g) => g.id === params.get("goal")) ? params.get("goal") : null;
  const list = report.portfolios.filter((p) => p.kind === kind && (!goal || p.group === goal) && (!size || p.holdings.length === size));
  const groups = report.groups.filter((g) => list.some((p) => p.group === g.id));
  const choose = (change: Record<string, string | number | null>) => {
    const next = Object.entries({ kind, goal, size, ...change }).filter(([, value]) => value !== null).map(([key, value]) => [key, String(value)]);
    setParams(Object.fromEntries(next), { replace: true, preventScrollReset: true });
  };
  const count = (k: string) => report.portfolios.filter((p) => p.kind === k).length;
  return (
    <div className="page">
      <h1 className="main-title">Portfolios</h1>
      <p className="lead">{report.portfolios.length} model portfolios for different goals, tested on real prices. They are starting points for learning, not advice for you personally.</p>
      <div className="parts" role="group" aria-label="Kind of portfolio">
        <button aria-pressed={kind === "funds"} onClick={() => choose({ kind: "funds", size: null })}><strong>Funds</strong><span>{count("funds")} portfolios of ETFs</span></button>
        <button aria-pressed={kind === "stocks"} onClick={() => choose({ kind: "stocks" })}><strong>Stocks</strong><span>{count("stocks")} portfolios of 5 to 20 companies</span></button>
      </div>
      {kind === "stocks" && <Hindsight />}
      <div className="filters" role="group" aria-label="Goal">
        <button aria-pressed={!goal} onClick={() => choose({ goal: null })}>All Goals</button>
        {report.groups.map((g) => <button key={g.id} aria-pressed={goal === g.id} onClick={() => choose({ goal: g.id })}>{titleCase(g.title)}</button>)}
      </div>
      {kind === "stocks" && (
        <div className="filters" role="group" aria-label="Number of stocks">
          <button aria-pressed={!size} onClick={() => choose({ size: null })}>Any Size</button>
          {sizes.map((n) => <button key={n} aria-pressed={size === n} onClick={() => choose({ size: n })}>{n} Stocks</button>)}
        </div>
      )}
      <div className="chart-controls">
        <div className="toggle" role="group" aria-label="View">
          <button aria-pressed={!table} onClick={() => setTable(false)}>Cards</button>
          <button aria-pressed={table} onClick={() => setTable(true)}>Compare in a Table</button>
        </div>
        <div className="learn-row"><span>Learn:</span><Learn id="correlation" /><Learn id="portfolio-mix" /></div>
      </div>
      {table ? <Compare list={list} /> : groups.map((g) => (
        <section key={g.id} aria-labelledby={`goal-${g.id}`}>
          <h2 className="group-title" id={`goal-${g.id}`}>{titleCase(g.title)}</h2>
          <p className="intro">{g.intro}</p>
          <div className="grid three">{list.filter((p) => p.group === g.id).map((p) => <Card key={p.id} p={p} />)}</div>
        </section>
      ))}
      <ul className="notes">
        <li>Results include dividends and are set back to the chosen weights once a year. They do not include taxes or trading costs.</li>
        <li>Funds that started later shorten the test, so compare each portfolio with the S&amp;P 500 over the same years. Those years were unusually good for US stocks.</li>
        {kind === "stocks" && <li>All companies start with equal parts. Single stocks move together less than funds do, because each has its own news, so for them about 0.45 is already high.</li>}
        <li>Correlation is the average between every two holdings. Yield is the average payment of the last two years, divided by the latest price.</li>
        <li>Falls are measured at the end of each month, so the worst day was deeper. Data up to {report.month}, from Yahoo Finance.</li>
      </ul>
    </div>
  );
}
