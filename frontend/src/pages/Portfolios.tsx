import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { usePortfolios, Waiting } from "../components/portfolio";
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
    <div className="split" aria-hidden="true">{p.holdings.map((h, i) => <i key={h.symbol} style={{ flex: h.weight, opacity: Math.max(0.3, 1 - i * 0.14) }} />)}</div>
    <span className="mix">{p.holdings.map((h) => `${h.symbol} ${num(h.weight * 100, h.weight * 100 % 1 ? 1 : 0)}%`).join(" · ")}</span>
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
  const goal = report.groups.some((g) => g.id === params.get("goal")) ? params.get("goal") : null;
  const groups = report.groups.filter((g) => !goal || g.id === goal);
  const choose = (id: string | null) => setParams(id ? { goal: id } : {}, { replace: true, preventScrollReset: true });
  return (
    <div className="page">
      <h1 className="main-title">Portfolios</h1>
      <p className="lead">{report.portfolios.length} model portfolios for different goals, tested on real prices. They are starting points for learning, not advice for you personally.</p>
      <div className="filters" role="group" aria-label="Goal">
        <button aria-pressed={!goal} onClick={() => choose(null)}>All</button>
        {report.groups.map((g) => <button key={g.id} aria-pressed={goal === g.id} onClick={() => choose(g.id)}>{titleCase(g.title)}</button>)}
      </div>
      <div className="chart-controls">
        <div className="toggle" role="group" aria-label="View">
          <button aria-pressed={!table} onClick={() => setTable(false)}>Cards</button>
          <button aria-pressed={table} onClick={() => setTable(true)}>Compare in a Table</button>
        </div>
        <div className="learn-row"><span>Learn:</span><Learn id="correlation" /><Learn id="portfolio-mix" /></div>
      </div>
      {table ? <Compare list={report.portfolios.filter((p) => !goal || p.group === goal)} /> : groups.map((g) => (
        <section key={g.id} aria-labelledby={`goal-${g.id}`}>
          <h2 className="group-title" id={`goal-${g.id}`}>{titleCase(g.title)}</h2>
          <p className="intro">{g.intro}</p>
          <div className="grid three">{report.portfolios.filter((p) => p.group === g.id).map((p) => <Card key={p.id} p={p} />)}</div>
        </section>
      ))}
      <ul className="notes">
        <li>Results include dividends and are set back to the chosen weights once a year. They do not include taxes or trading costs.</li>
        <li>Funds that started later shorten the test, so compare each portfolio with the S&amp;P 500 over the same years. Those years were unusually good for US stocks.</li>
        <li>Correlation is the average between every two holdings. Yield is the average payment of the last two years, divided by the latest price.</li>
        <li>Falls are measured at the end of each month, so the worst day was deeper. Data up to {report.month}, from Yahoo Finance.</li>
      </ul>
    </div>
  );
}
