import { useEffect } from "react";
import { Link, useParams } from "react-router-dom";
import { TimeLines } from "../components/charts";
import { Hindsight, Matrix, usePortfolios, Waiting, weight } from "../components/portfolio";
import { Learn, Section, Stat, Table } from "../components/ui";
import { num, pct } from "../format";
import { titleCase } from "../titles";

export default function PortfolioPage() {
  const { id } = useParams();
  const { report, error } = usePortfolios();
  const p = report?.portfolios.find((x) => x.id === id);
  useEffect(() => { document.title = `${p?.name ?? "Portfolio"} | Analystick`; }, [p]);
  if (!report) return <Waiting error={error} />;
  if (!p) return <div className="page narrow center"><h1>This Portfolio Does Not Exist</h1><p><Link className="btn" to="/portfolios">All Portfolios</Link></p></div>;
  const s = p.stats;
  const symbols = p.holdings.map((h) => h.symbol);
  const average = s.average_correlation ?? 0;
  const others = report.portfolios.filter((x) => x.group === p.group && x.kind === p.kind && x.id !== p.id);
  return (
    <div className="page">
      <Link to={`/portfolios?kind=${p.kind}&goal=${p.group}`}>← {titleCase(report.groups.find((g) => g.id === p.group)?.title ?? "")}</Link>
      <div className="stock-head"><h1>{p.name}</h1></div>
      <p className="intro">{p.idea}</p>
      <p className="watch"><strong>Watch out:</strong> {p.watch}</p>
      {p.kind === "stocks" && <Hindsight />}

      <Section id="result" title="How it did" learn={["portfolio-mix", "risk"]} intro={`Tested over ${num(p.years, 1)} years, ${p.from} to ${p.to}. The past is not a forecast.`}>
        <div className="stats">
          <Stat label="Return a year" value={pct(s.cagr)} note={`S&P 500: ${pct(p.market.cagr)}`} />
          <Stat label="Largest fall" value={pct(s.worst_fall)} note={`S&P 500: ${pct(p.market.worst_fall)}`} learn="risk" />
          <Stat label="Worst 12 months" value={pct(s.worst_year)} note={`S&P 500: ${pct(p.market.worst_year)}`} />
          <Stat label="Volatility" value={pct(s.volatility)} note={`S&P 500: ${pct(p.market.volatility)}`} learn="portfolio-mix" />
          <Stat label="Sharpe ratio" value={num(s.sharpe)} note={`S&P 500: ${num(p.market.sharpe)}`} learn="portfolio-mix" />
          <Stat label="Yield today" value={pct(s.yield)} note={s.income_growth !== null ? `Income grew ${pct(s.income_growth)} a year over 5 years` : `${num(s.yield * 10000, 0)} a year for every 10,000`} />
          <Stat label="Return if the income is spent" value={pct(s.cagr_income_spent)} note={s.cagr_income_spent < 0 ? "The capital itself shrank" : "Growth of the capital alone"} />
        </div>
        <TimeLines title="Growth of 100 invested at the start, with dividends" rows={p.growth} x="month" keys={[["portfolio", p.name], ["market", "S&P 500"]]} format={(v) => num(v, 0)} />
      </Section>

      <Section id="holdings" title="What it holds" learn={["position-sizing"]}>
        <Table caption="Holdings" head={["Holding", "Weight", "Return a year", "Volatility", "Largest fall", "Yield"]} rows={p.holdings.map((h) => [
          <>{h.stock ? <Link to={`/stock/${h.symbol}`}>{h.symbol}</Link> : h.symbol} <span className="what">{h.name}. {h.what}</span></>,
          weight(h.weight), pct(h.cagr), pct(h.volatility), pct(h.worst_fall), pct(h.yield),
        ])} />
        {p.holdings.some((h) => h.stock) && <p className="muted">Click a stock for its full analysis.</p>}
      </Section>

      <Section id="correlation" title="Do the parts move together?" learn={["correlation"]}
        intro={`The average correlation is ${num(s.average_correlation)}. ${average >= 0.7 ? "The parts move almost as one, so this is close to a single bet." : average >= 0.3 ? "The parts help each other to some degree." : "The parts move for different reasons, which is real diversification."} Mixing them removed ${pct(s.risk_removed, 0)} of the volatility. The correlation of the whole portfolio with the S&P 500 is ${num(s.with_market)}.`}>
        <Matrix symbols={symbols} values={p.correlation} />
        <Link className="btn small" to={`/correlations?symbols=${symbols.join(",")}`}>See How it Changed over Time</Link>
      </Section>

      <h2 className="group-title">Others with the Same Goal</h2>
      <div className="links">{others.map((x) => <Link key={x.id} className="btn small" to={`/portfolios/${x.id}`}>{x.name}</Link>)}</div>
      <p className="muted">A model for learning, not advice for you personally. Taxes and costs are not included. <Learn id="portfolio-mix">How to read these numbers</Learn></p>
    </div>
  );
}
