import { useEffect, useState, type ReactNode } from "react";
import { Link, useParams } from "react-router-dom";
import { analyze, savedReport } from "../api";
import { PriceChart, SignedBars, ValueField, YearBars, YearLines } from "../components/charts";
import { Checklist } from "../components/Checklist";
import { DcfPanel } from "../components/DcfPanel";
import { Overview, Swot } from "../components/Overview";
import { RuleOne } from "../components/RuleOne";
import { SymbolSearch } from "../components/SymbolSearch";
import { Checks, Learn, Section, Stat, Table } from "../components/ui";
import { compact, day, money, NONE, num, pct, price as fmtPrice, roic, signed, times, tone } from "../format";
import { remember } from "../recent";
import type { N, Period, Report } from "../types";
import { titleCase } from "../titles";

const STEPS = ["Getting the quote and ten years of prices", "Reading financial statements", "Reading SEC filings", "Comparing with peers", "Building the cash-flow model"];

function Loading({ symbol }: { symbol: string }) {
  const [step, setStep] = useState(0);
  useEffect(() => {
    const timer = setInterval(() => setStep((s) => Math.min(s + 1, STEPS.length - 1)), 2500);
    return () => clearInterval(timer);
  }, []);
  return (
    <div className="loading" role="status">
      <div className="spinner" />
      <h2>Analyzing {symbol}</h2>
      <p>{STEPS[step]}…</p>
      <small>The first look at a company takes 5 to 30 seconds, or about a minute more if the server was asleep.</small>
    </div>
  );
}

export default function Stock() {
  const symbol = (useParams().symbol ?? "").toUpperCase();
  const [attempt, setAttempt] = useState(0);
  const [state, setState] = useState<{ symbol: string; report?: Report; error?: string }>(() => ({ symbol, report: savedReport(symbol) }));
  const report = state.symbol === symbol ? state.report ?? savedReport(symbol) : savedReport(symbol);
  const error = state.symbol === symbol ? state.error : undefined;

  useEffect(() => {
    document.title = `${symbol} | Analystick`;
    if (savedReport(symbol)) { remember(symbol); return; }
    const control = new AbortController();
    setState({ symbol });
    analyze(symbol, control.signal)
      .then((found) => { remember(symbol); setState({ symbol, report: found }); })
      .catch((e: Error) => { if (e.name !== "AbortError") setState({ symbol, error: e.message }); });
    return () => control.abort();
  }, [symbol, attempt]);

  if (error) {
    return (
      <div className="page narrow center">
        <h1 className="main-title">{symbol}</h1>
        <p className="error" role="alert">{error}</p>
        <p><button className="btn" onClick={() => setAttempt(attempt + 1)}>Try Again</button></p>
        <SymbolSearch />
      </div>
    );
  }
  return report ? <View key={report.symbol} r={report} /> : <Loading symbol={symbol} />;
}

const NAV: [string, string][] = [
  ["overview", "Overview"], ["swot", "SWOT"], ["summary", "Value & checks"], ["price", "Price"], ["business", "Business"], ["financials", "Financials"], ["rule-one", "Rule #1"], ["returns", "Returns & moat"],
  ["health", "Health"], ["capital", "Capital allocation"], ["value", "Valuation"], ["multiples", "Multiples"], ["classics", "Classic tests"],
  ["analysts", "Analysts"], ["owners", "Owners"], ["checklist", "My checklist"], ["news", "News"],
];

function View({ r }: { r: Report }) {
  const p = (v: N | undefined) => fmtPrice(v, r.currency);
  const m = (v: N | undefined) => money(v, r.currency);
  const v = r.verdict;
  const q = r.quote;
  const t = r.ttm;
  const sameAsLast = r.years.at(-1)?.period === t.period || r.years.at(-1)?.revenue === t.revenue;
  const periods = sameAsLast ? r.years : [...r.years, t];

  return (
    <div className="page">
      <SymbolSearch />
      <header className="stock-head">
        <div>
          <h1>{r.name} <span className="ticker">{r.symbol}</span></h1>
          <p className="muted">{[r.profile.sector, r.profile.industry, r.profile.country, r.profile.exchange].filter(Boolean).join(" · ")}</p>
        </div>
        <div className="head-price">
          <strong>{p(q.price)}</strong> <span className={tone(q.change)}>{signed(q.change, 2)} today</span>
          <small>Data from {new Date(r.generated_at).toLocaleString("en-GB", { dateStyle: "medium", timeStyle: "short" })}</small>
        </div>
      </header>
      <nav className="subnav" aria-label="Sections">
        {NAV.map(([id, name]) => <a key={id} href={`#${id}`} onClick={(e) => { e.preventDefault(); document.getElementById(id)?.scrollIntoView({ behavior: "smooth" }); }}>{titleCase(name)}</a>)}
      </nav>
      <Overview r={r} />
      {r.notes.length > 0 && <ul className="notes card">{r.notes.map((n) => <li key={n}>{n}</li>)}</ul>}

      <Swot r={r} />

      <Section id="summary" title="Value and checks" learn={["value-vs-price", "margin-of-safety", "confidence"]}>
        <div className="verdict">
          <div>
            <span className="stat-label">Price Against the Model</span>
            <strong className={`verdict-label ${v.upside !== null && Math.abs(v.upside) > 0.2 ? tone(v.upside) : ""}`}>{v.label}</strong>
            {v.value !== null && <p>The model gives {p(v.value)} a share, {signed(v.upside, 0)} from today's {p(q.price)}.</p>}
            <p className="muted">
              <Learn id="confidence">Confidence</Learn>: {v.confidence}{v.doubts.length > 0 && `, because of: ${v.doubts.join("; ")}`}.
              {v.methods.length > 0 && ` ${v.agree_up} of ${v.methods.length} methods give a value above the price.`}
            </p>
          </div>
          <div className="score-ring" aria-label={`Checks passed: ${r.scorecard.overall ?? "unknown"} out of 100`}>
            <svg viewBox="0 0 100 100" aria-hidden="true">
              <circle cx="50" cy="50" r="43" className="ring-back" />
              <circle cx="50" cy="50" r="43" className="ring" pathLength={100} strokeDasharray={`${r.scorecard.overall ?? 0} 100`} />
            </svg>
            <div><strong>{r.scorecard.overall ?? NONE}</strong><small>checks score</small></div>
          </div>
        </div>
        <ValueField price={q.price} format={p} rows={v.methods.map((x) => ({ name: x.name, low: x.value, high: x.value, mid: x.value }))} />
        <p className="learn-row"><span>Learn the methods:</span>{[...new Set(v.methods.map((x) => x.learn))].map((id) => <Learn key={id} id={id} />)}</p>
        {r.flags.length > 0 ? (
          <>
            <h3>Red Flags <Learn id="red-flags" /></h3>
            <ul className="flags">{r.flags.map((f) => <li key={f.title}><span aria-hidden="true">⚠</span><div><strong><Learn id={f.learn}>{titleCase(f.title)}</Learn></strong><p>{f.detail}</p></div></li>)}</ul>
          </>
        ) : <p className="muted">No <Learn id="red-flags">red flags</Learn> were found in the numbers this page checks.</p>}
        <h3>Scorecard</h3>
        <p className="muted">Each score is the share of checks passed. Open a group to see every check.</p>
        <div className="grid two">
          {r.scorecard.pillars.map((pillar) => (
            <details key={pillar.key} className="pillar">
              <summary>
                <span>{titleCase(pillar.name)}</span>
                <span className="meter" aria-hidden="true"><i style={{ width: `${pillar.score ?? 0}%` }} /></span>
                <b>{pillar.passed}/{pillar.rated}</b>
              </summary>
              <Checks checks={pillar.checks} currency={r.currency} />
            </details>
          ))}
        </div>
      </Section>

      <PriceSection r={r} p={p} />

      <Section id="business" title="The business" learn={["life-cycle", "lynch-categories", "process"]}>
        {r.profile.summary && <details><summary>What the Company Does</summary><p>{r.profile.summary}</p></details>}
        <div className="stats">
          <Stat label="Market value" value={m(q.market_cap)} learn="enterprise-value" />
          {!r.financial && <Stat label="Enterprise value" value={m(q.enterprise_value)} learn="enterprise-value" note="With debt, without cash" />}
          <Stat label="Employees" value={num(r.profile.employees, 0)} />
          <Stat label="Next earnings" value={day(q.next_earnings)} />
          <Stat label="Lynch type" value={r.lynch.name} note={r.lynch.why} learn="lynch-categories" />
          {r.life_cycle && <Stat label="Life-cycle stage" value={r.life_cycle.stage} learn="life-cycle" note={`Cash flow: operations ${m(r.life_cycle.cfo)}, investing ${m(r.life_cycle.cfi)}, financing ${m(r.life_cycle.cff)}`} />}
        </div>
        {r.profile.officers.length > 0 && <details><summary>Management</summary><ul>{r.profile.officers.map((o) => <li key={o.name}>{o.name}, {o.title}</li>)}</ul></details>}
        <div className="links">
          {r.profile.website && <a className="btn small" href={r.profile.website} target="_blank" rel="noreferrer">Company Website</a>}
          {r.links.map((l) => <a key={l.url} className="btn small" href={l.url} target="_blank" rel="noreferrer">{titleCase(l.name)}</a>)}
        </div>
      </Section>

      <Financials r={r} periods={periods} />
      <RuleOne r={r} />
      <Returns r={r} periods={periods} />
      <Health r={r} periods={periods} m={m} />
      <Capital r={r} m={m} periods={periods} />

      <Section id="value" title="Valuation" learn={r.financial ? ["pb-ratio", "roe", "wacc"] : ["dcf", "free-cash-flow", "wacc", "terminal-value"]}
        intro={r.financial
          ? "Banks and insurers use debt as raw material, so free cash flow is not meaningful. Their value depends on the return they earn on equity."
          : "A company is worth the cash it will produce, discounted for time and risk. The result depends heavily on the assumptions, so test them."}>
        {r.dcf && <DcfPanel report={r} dcf={r.dcf} />}
        {r.bank && <BankPanel r={r} p={p} />}
        {!r.dcf && !r.bank && <p>No model value is shown for this company. {r.property_trust ? "Look at P/FFO and peers below." : "The data was not sufficient."}</p>}
        <CostOfCapital r={r} />
      </Section>

      <Multiples r={r} p={p} />
      <Classics r={r} p={p} />
      <Analysts r={r} p={p} m={m} />
      <Owners r={r} m={m} />

      <Section id="checklist" title="My checklist" learn={["moat", "fisher", "outsiders", "process"]} intro="Numbers cannot answer these. Read the filings, then answer for yourself.">
        <Checklist symbol={r.symbol} />
      </Section>

      <Section id="news" title="News" learn={["second-level-thinking", "mr-market"]}>
        {r.news.length ? (
          <ul className="news">{r.news.map((n) => <li key={n.link}><a href={n.link} target="_blank" rel="noreferrer">{n.title}</a><small>{[n.publisher, day(n.date)].filter(Boolean).join(" · ")}</small></li>)}</ul>
        ) : <p className="muted">No news was found.</p>}
      </Section>
    </div>
  );
}

type Money = (v: N | undefined) => string;

function PriceSection({ r, p }: { r: Report; p: Money }) {
  if (!r.prices) return null;
  const x = r.prices;
  const driver = r.return_drivers.at(-1);
  return (
    <Section id="price" title="Price and returns" learn={["price-trend", "tsr", "risk"]}>
      <PriceChart prices={x} symbol={r.symbol} format={p} />
      <Table caption="Returns with dividends" head={["Return with dividends", ...x.returns.map((k) => k.label)]} rows={[
        [r.symbol, ...x.returns.map((k) => <span key={k.label} className={tone(k.stock)}>{signed(k.stock, 0)}</span>)],
        ["S&P 500", ...x.returns.map((k) => <span key={k.label} className={tone(k.benchmark)}>{signed(k.benchmark, 0)}</span>)],
      ]} />
      <div className="stats">
        <Stat label="52-week range" value={`${p(x.low_52w)} – ${p(x.high_52w)}`} />
        <Stat label="Largest fall in 5 years" value={pct(x.max_drawdown_5y, 0)} learn="risk" />
        <Stat label="Yearly volatility" value={pct(x.volatility, 0)} learn="risk" />
        <Stat label="Beta" value={num(r.quote.beta)} learn="beta" />
        <Stat label="Dividend yield" value={pct(r.quote.dividend_yield)} learn="tsr" />
        <Stat label="Buyback yield" value={pct(r.quote.buyback_yield)} learn="buybacks" />
      </div>
      {driver && (
        <>
          <h3>What Drove the Price Since {day(driver.from)} <Learn id="tsr" /></h3>
          <p>The price rose or fell {signed(driver.price)} a year. The parts below multiply to that number. Growth from sales is the most repeatable; growth from a higher multiple is not.</p>
          <SignedBars title="Yearly contribution" format={(n) => pct(n, 0)} items={[
            { name: "Sales growth", value: driver.sales }, { name: "Profit margin", value: driver.margin },
            { name: "Share count", value: driver.shares }, { name: "P/E multiple", value: driver.multiple },
          ]} />
          <p className="muted">P/E moved from {times(driver.pe_start)} to {times(driver.pe_now)}.</p>
        </>
      )}
    </Section>
  );
}

function Financials({ r, periods }: { r: Report; periods: Period[] }) {
  const c = compact;
  const lines: [ReactNode, (y: Period) => ReactNode][] = r.financial
    ? [["Revenue", (y) => c(y.revenue)], ["Growth", (y) => <i className={tone(y.revenue_growth)}>{signed(y.revenue_growth)}</i>], ["Net income", (y) => c(y.net_income)], ["Net margin", (y) => pct(y.net_margin)],
      ["EPS (diluted)", (y) => num(y.eps)], ["Total assets", (y) => c(y.total_assets)], ["Equity", (y) => c(y.equity)], ["Book value per share", (y) => num(y.bvps)],
      [<Learn key="r" id="roe">Return on equity</Learn>, (y) => pct(y.roe)], ["Shares", (y) => c(y.shares)]]
    : [["Revenue", (y) => c(y.revenue)], ["Growth", (y) => <i className={tone(y.revenue_growth)}>{signed(y.revenue_growth)}</i>], ["Gross margin", (y) => pct(y.gross_margin)], ["Operating income", (y) => c(y.operating_income)],
      ["Operating margin", (y) => pct(y.operating_margin)], ["Net income", (y) => c(y.net_income)], ["EPS (diluted)", (y) => num(y.eps)],
      ["Cash from operations", (y) => c(y.cfo)], ["Capital spending", (y) => c(y.capex)], [<Learn key="f" id="free-cash-flow">Free cash flow</Learn>, (y) => c(y.fcf)],
      [<Learn key="s" id="sbc">Stock-based pay</Learn>, (y) => c(y.sbc)], ["Cash and short-term", (y) => c(y.liquid_funds)], ["Debt with leases", (y) => c(y.debt)],
      ["Equity", (y) => c(y.equity)], ["Shares", (y) => c(y.shares)], [<Learn key="o" id="roic">ROIC</Learn>, (y) => (y.capital_light ? "n/m" : roic(y.roic))]];
  return (
    <Section id="financials" title="Financials" learn={["growth", "free-cash-flow", "earnings-quality", "operating-leverage"]}>
      <div className="grid two">
        <YearBars title={`Sales (${r.currency})`} rows={periods} series={[{ name: "Sales", value: (y) => y.revenue }]} format={c} />
        <YearBars title={`Profit (${r.currency})`} rows={periods} format={c} series={r.financial ? [{ name: "Net income", value: (y) => y.net_income }] : [{ name: "Operating income", value: (y) => y.operating_income }, { name: "Free cash flow", value: (y) => y.fcf }]} />
        <YearBars title={`Earnings per share (${r.currency})`} rows={periods} series={[{ name: "EPS", value: (y) => y.eps }]} format={(n) => num(n, 1)} />
        {!r.financial && <YearLines title="Margins" rows={periods} format={(n) => pct(n, 0)} series={[{ name: "Gross", value: (y) => y.gross_margin }, { name: "Operating", value: (y) => y.operating_margin }, { name: "Free cash flow", value: (y) => y.fcf_margin }]} />}
      </div>
      <h3>Growth a Year <Learn id="base-rates" /></h3>
      <Table caption="Growth rates" head={["", "1 year", "3 years", "5 years", "10 years"]} rows={r.growth.map((g) => [g.label, ...[g.y1, g.y3, g.y5, g.y10].map((n, i) => <span key={i} className={g.label === "Share count" ? "" : tone(n)}>{signed(n)}</span>)])} />
      {r.operating_leverage !== null && <p><Learn id="operating-leverage" />: in a typical year, a 1% change in sales came with a {num(r.operating_leverage, 1)}% change in operating income.</p>}
      <h3>Year by Year</h3>
      <Table caption="Financial statements" head={[r.currency, ...periods.map((y) => y.label)]} rows={lines.map(([name, show]) => [name, ...periods.map(show)])} />
      <p className="muted">TTM is the last twelve months, to {day(r.ttm.period)}. Recent years come from Yahoo Finance and older years from SEC filings.</p>
      {r.quarters.length > 0 && (
        <details><summary>Quarters</summary>
          <Table caption="Quarters" head={["Quarter to", ...r.quarters.map((k) => day(k.period))]} rows={[
            ["Revenue", ...r.quarters.map((k) => c(k.revenue))], ["Against last year", ...r.quarters.map((k) => signed(k.yoy))],
            ...(r.financial ? [] : [["Gross margin", ...r.quarters.map((k) => pct(k.gross_margin))], ["Operating margin", ...r.quarters.map((k) => pct(k.operating_margin))]]),
            ["EPS", ...r.quarters.map((k) => num(k.eps))],
          ]} />
        </details>
      )}
    </Section>
  );
}

function Returns({ r, periods }: { r: Report; periods: Period[] }) {
  if (r.financial) {
    return (
      <Section id="returns" title="Returns" learn={["roe", "moat"]} intro="For a bank or insurer, return on equity compared with the cost of equity shows whether it creates value.">
        <YearLines title="Return on equity" rows={periods} format={(n) => pct(n, 0)} series={[{ name: "Return on equity", value: (y) => y.roe }]} reference={{ value: r.cost_of_capital.cost_of_equity, label: `Cost of equity ${pct(r.cost_of_capital.cost_of_equity)}` }} />
      </Section>
    );
  }
  const t = r.ttm;
  const wacc = r.cost_of_capital.wacc;
  const moat = r.moat;
  const cap = (n: N | undefined) => (n === null || n === undefined ? n : Math.max(Math.min(n, 1), -1));
  const spread = t.roic != null ? t.roic - wacc : null;
  return (
    <Section id="returns" title="Returns and moat" learn={["roic", "dupont", "moat", "roiic", "reinvestment"]}
      intro={t.capital_light ? "Customers and suppliers fund the operation, so there is almost no invested capital to measure a return on. That is a strength."
        : t.roic != null ? `Each 100 invested in the operation earns ${t.roic > 1 ? "more than 100" : `about ${num(t.roic * 100, 0)}`} a year after tax. The capital costs about ${num(wacc * 100, 1)}. Growth creates value only while the first number is higher.` : undefined}>
      <div className="stats">
        <Stat label="ROIC" value={t.capital_light ? "Not measurable" : roic(t.roic)} learn="roic" tone={tone(spread)} note={spread !== null ? `${spread > 1 ? "Far above" : `${signed(spread)} against`} the cost of capital` : undefined} />
        <Stat label="ROIC without goodwill" value={roic(t.roic_ex_goodwill)} learn="acquisitions" note="The business without past deal prices" />
        <Stat label="ROIC with R&D as investment" value={roic(t.roic_rnd_adjusted)} learn="rnd-capitalization" />
        <Stat label="Margin after tax" value={pct(t.nopat_margin)} learn="dupont" />
        <Stat label="Capital turnover" value={times(t.capital_turnover)} learn="dupont" note="Sales per 1 of capital" />
        <Stat label="Return on new capital" value={roic(r.incremental.roiic)} learn="roiic" note="Last 3 years" />
        <Stat label="Profit reinvested" value={pct(r.incremental.reinvestment_rate, 0)} learn="reinvestment" note="Last 3 years" />
      </div>
      <YearLines title="Return on invested capital (cut at 100%)" rows={periods} format={(n) => pct(n, 0)} series={[{ name: "ROIC", value: (y) => cap(y.roic) }]} reference={{ value: wacc, label: `Cost of capital ${pct(wacc)}` }} />
      {moat && (
        <>
          <h3>Is There a Moat? {titleCase(moat.verdict)} <Learn id="moat" /></h3>
          <p>Return on capital was above the cost of capital in {moat.years_above_wacc} of {moat.years_measured} years. {moat.lean}</p>
          <Table caption="Margins against the industry" head={["", r.symbol, "Industry average"]} rows={[
            ["Gross margin", pct(moat.gross_margin), pct(moat.industry_gross_margin)], ["Operating margin", pct(moat.operating_margin), pct(moat.industry_operating_margin)],
          ]} />
          <p className="muted">Industry: {r.cost_of_capital.industry} (Damodaran, US companies). High past returns are evidence of a moat, not proof. Use the checklist below.</p>
        </>
      )}
      {r.one_dollar?.ratio != null && <p><Learn id="one-dollar-test" />: since {day(r.one_dollar.from)}, each 1 kept in the business came with {num(r.one_dollar.ratio)} of added market value.</p>}
    </Section>
  );
}

function Health({ r, periods, m }: { r: Report; periods: Period[]; m: Money }) {
  const t = r.ttm;
  if (r.financial) {
    return (
      <Section id="health" title="Financial health" learn={["financial-health", "roe"]}>
        <div className="stats">
          <Stat label="Equity to assets" value={pct(t.equity != null && t.total_assets ? t.equity / t.total_assets : null)} learn="financial-health" />
          <Stat label="Total assets" value={m(t.total_assets)} /><Stat label="Equity" value={m(t.equity)} />
        </div>
        <p className="muted">For a bank, also read the capital ratio (CET1), loan losses and deposit trends in its filings. Free sources do not provide them in a comparable form.</p>
      </Section>
    );
  }
  return (
    <Section id="health" title="Financial health" learn={["financial-health", "working-capital", "earnings-quality"]}>
      <div className="stats">
        <Stat label="Net debt" value={m(t.net_debt)} learn="financial-health" note={(t.net_debt ?? 0) < 0 ? "More cash than debt" : `${times(t.net_debt_to_ebitda)} EBITDA`} />
        <Stat label="Interest coverage" value={(t.interest_coverage ?? 0) > 99 ? ">99x" : times(t.interest_coverage)} learn="cost-of-debt" note="Operating income to interest" />
        <Stat label="Current ratio" value={times(t.current_ratio, 2)} learn="financial-health" />
        <Stat label="Cash conversion" value={pct(t.cash_conversion, 0)} learn="earnings-quality" note="Free cash flow to net income" />
        <Stat label="Cash cycle" value={t.ccc != null ? `${num(t.ccc, 0)} days` : NONE} learn="working-capital" note={t.ccc != null && t.ccc < 0 ? "Suppliers fund the business" : undefined} />
      </div>
      <div className="grid two">
        <YearLines title="Working capital, in days" rows={periods} format={(n) => num(n, 0)} series={[{ name: "To collect (DSO)", value: (y) => y.dso }, { name: "In stock (DSI)", value: (y) => y.dsi }, { name: "To pay (DPO)", value: (y) => y.dpo }]} />
        <YearBars title={`Cash and debt (${r.currency})`} rows={periods} format={compact} series={[{ name: "Cash and short-term", value: (y) => y.liquid_funds }, { name: "Debt with leases", value: (y) => y.debt }]} />
      </div>
    </Section>
  );
}

function Capital({ r, m, periods }: { r: Report; m: Money; periods: Period[] }) {
  const a = r.allocation;
  return (
    <Section id="capital" title="Capital allocation" learn={["capital-allocation", "buybacks", "sbc", "acquisitions", "outsiders"]} intro={`Where the money came from and went, ${a.from} to ${a.to}.`}>
      <div className="grid two">
        <SignedBars title={`Sources and uses (${r.currency})`} format={compact} items={[
          { name: "Operations", value: r.financial ? null : a.cfo }, { name: "Capital spending", value: a.capex }, { name: "Acquisitions", value: a.acquisitions },
          { name: "Dividends", value: a.dividends }, { name: "Buybacks", value: a.buybacks }, { name: "Shares issued", value: a.issuance }, { name: "Change in debt", value: r.financial ? null : a.debt_change },
        ]} />
        <YearBars title="Shares outstanding, diluted" rows={periods} series={[{ name: "Shares", value: (y) => y.shares }]} format={compact} />
      </div>
      <div className="stats">
        <Stat label="Share count a year" value={signed(a.share_change)} learn="buybacks" tone={tone(a.share_change !== null ? -a.share_change : null)} note={(a.share_change ?? 0) > 0 ? "Owners are diluted" : "Each share owns more"} />
        <Stat label="Paid to owners" value={pct(a.payout_of_fcf, 0)} learn="capital-allocation" note="Of free cash flow" />
        <Stat label="Stock pay" value={m(a.sbc)} learn="sbc" note={`${pct(r.ttm.sbc_to_sales)} of sales now`} />
        <Stat label="Buybacks to stock pay" value={times(a.buybacks_to_sbc)} learn="sbc" note="Below 1x only offsets pay" />
        <Stat label="Research (R&D)" value={m(a.rnd)} learn="rnd-capitalization" />
      </div>
    </Section>
  );
}

function BankPanel({ r, p }: { r: Report; p: Money }) {
  const b = r.bank!;
  const s = b.scenarios;
  return (
    <>
      <div className="stats">
        <Stat label="Bear case (25%)" value={p(s.bear.value_per_share)} note={`ROE ${pct(s.bear.roe)}`} learn="scenarios" />
        <Stat label="Base case (50%)" value={p(s.base.value_per_share)} note={`ROE ${pct(s.base.roe)}`} learn="scenarios" />
        <Stat label="Bull case (25%)" value={p(s.bull.value_per_share)} note={`ROE ${pct(s.bull.roe)}`} learn="scenarios" />
        <Stat label="Weighted value" value={p(b.expected.value)} note={signed(b.expected.upside)} tone={tone(b.expected.upside)} learn="expected-value" />
      </div>
      <Table caption="Return on equity model" head={["Step", "Value"]} rows={[
        ["Book value per share", p(b.book_per_share)], [<Learn key="a" id="roe">Normal return on equity</Learn>, pct(b.roe)], [<Learn key="b" id="wacc">Cost of equity</Learn>, pct(b.cost_of_equity)],
        ["Long-run growth", pct(b.growth)], [<Learn key="c" id="pb-ratio">Fair price to book</Learn>, times(s.base.justified_pb, 2)], ["Price to book now", times(b.current_pb, 2)],
        [<Learn key="d" id="reverse-dcf">Return on equity the price assumes</Learn>, pct(b.implied_roe)],
      ]} />
    </>
  );
}

function CostOfCapital({ r }: { r: Report }) {
  const c = r.cost_of_capital;
  return (
    <details>
      <summary>How the Discount Rate Was Built: {r.financial ? `Cost of Equity ${pct(c.cost_of_equity)}` : `WACC ${pct(c.wacc)}`}</summary>
      <Table caption="Discount rate" head={["Part", "Value", "Where it comes from"]} rows={[
        [<Learn key="1" id="wacc">Risk-free rate</Learn>, pct(c.risk_free, 2), `US Treasury 10-year, ${c.risk_free_date}`],
        [<Learn key="2" id="equity-risk-premium">Equity risk premium</Learn>, pct(c.erp, 2), `${c.erp_country}, Damodaran`],
        [<Learn key="3" id="beta">Beta</Learn>, num(c.beta), `Industry beta ${num(c.unlevered_beta)} without debt (${c.industry}), adjusted for debt. Measured from prices: ${num(c.observed_beta)}`],
        ["Cost of equity", pct(c.cost_of_equity, 2), "Risk-free + beta × premium"],
        ...(r.financial ? [] : [
          [<Learn key="4" id="cost-of-debt">Cost of debt</Learn>, pct(c.cost_of_debt, 2), `Risk-free + ${pct(c.credit_spread, 2)} for an estimated rating of ${c.rating}${c.rating_assumed ? " (assumed: no interest cost reported)" : ""}`],
          ["After tax", pct(c.after_tax_cost_of_debt, 2), `Tax rate ${pct(c.tax, 0)}`],
          ["Weights", `${pct(c.weight_equity, 0)} / ${pct(c.weight_debt, 0)}`, "Equity / debt, at market value"],
          ["WACC", pct(c.wacc, 2), `Industry average: ${pct(c.industry_wacc)}`],
          ["Long-run WACC", pct(c.mature_wacc, 2), "Beta moves halfway to 1 by year 10, as companies mature"],
        ]),
      ]} />
    </details>
  );
}

function Multiples({ r, p }: { r: Report; p: Money }) {
  const x = r.multiples;
  const c = x.company;
  const rows: [string, ReactNode, N | undefined, N | undefined, N | undefined][] = [
    ["pe", <Learn id="pe-ratio">P/E</Learn>, c.pe, x.medians.pe, x.own_history.pe], ["forward_pe", "Forward P/E", c.forward_pe, x.medians.forward_pe, null],
    ["ev_ebitda", <Learn id="ev-ebitda">EV/EBITDA</Learn>, c.ev_ebitda, x.medians.ev_ebitda, x.own_history.ev_ebitda], ["ev_sales", "EV/Sales", c.ev_sales, x.medians.ev_sales, null],
    ["pb", <Learn id="pb-ratio">P/B</Learn>, c.pb, x.medians.pb, x.own_history.pb], ["p_fcf", <Learn id="free-cash-flow">Price to Free Cash Flow</Learn>, c.p_fcf, null, null],
    ["p_ffo", "P/FFO", r.property_trust ? c.p_ffo : null, null, r.property_trust ? x.own_history.p_ffo : null], ["ev_nopat", "EV to profit after tax", c.ev_nopat, null, null],
  ];
  return (
    <Section id="multiples" title="Multiples" learn={["multiples", "pe-ratio", "ev-ebitda", "peg", "value-trap"]} intro={`${x.primary_name} is the most useful multiple here. ${x.primary_why}`}>
      <Table caption="Multiples" head={["", r.symbol, "Peer median", "Own 5-year median"]} rows={rows.filter((k) => k[2] || k[3]).map(([key, name, own, peer, past]) => [key === x.primary ? <strong key={key}>{name}</strong> : <span key={key}>{name}</span>, times(own), times(peer), times(past)])} />
      {x.implied.length > 0 && (
        <>
          <h3>Value at the Peers' Multiples</h3>
          <ValueField price={r.quote.price} format={p} rows={x.implied.map((i) => ({ name: i.name, low: i.value, high: i.value, mid: i.value }))} />
          <p className="muted">A company with better returns and growth deserves a higher multiple than its peers. Compare the last three columns below before you call it cheap or expensive.</p>
        </>
      )}
      {x.peers.length > 0 ? (
        <Table caption="Peers" head={["Peer", "Market value", "P/E", "Forward P/E", "EV/EBITDA", "EV/Sales", "P/B", "Sales growth", "Op. margin", "ROE"]} rows={[
          [<strong key="self">{r.symbol}</strong>, money(r.quote.market_cap, r.currency), times(c.pe), times(c.forward_pe), times(c.ev_ebitda), times(c.ev_sales), times(c.pb), signed(c.revenue_growth), pct(c.operating_margin), pct(c.roe, 0)],
          ...x.peers.map((k) => [<Link key={k.symbol} to={`/stock/${k.symbol}`} title={k.name}>{k.symbol}</Link>, money(k.market_cap, k.currency ?? "USD"), times(k.pe), times(k.forward_pe), times(k.ev_ebitda), times(k.ev_sales), times(k.pb), signed(k.revenue_growth), pct(k.operating_margin), pct(k.roe, 0)]),
        ]} />
      ) : <p className="muted">No peer list was available for this symbol.</p>}
      <p className="muted">Sales growth is the last full year for {r.symbol} and the latest quarter for peers.</p>
    </Section>
  );
}

function Classics({ r, p }: { r: Report; p: Money }) {
  const a = r.anchors;
  const g = r.greenblatt;
  const passed = r.graham.filter((c) => c.ok).length;
  return (
    <Section id="classics" title="Classic tests" learn={["graham-defensive", "graham-number", "magic-formula", "steady-state", "peg"]}>
      <div className="stats">
        <Stat label="Graham number" value={p(a.graham_number)} learn="graham-number" note="Strict: few modern companies pass" />
        <Stat label="Value with no growth" value={p(a.steady_state_value)} learn="steady-state" note={a.future_growth_share !== null ? (a.future_growth_share > 0 ? `${pct(a.future_growth_share, 0)} of the price pays for future growth` : "The price is below the no-growth value") : undefined} />
        <Stat label="PEG" value={times(a.peg, 2)} learn="peg" note={a.peg_growth !== null ? `Using ${pct(a.peg_growth, 0)} EPS growth` : undefined} />
        {g && <Stat label="Earnings yield (EBIT/EV)" value={pct(g.earnings_yield)} learn="magic-formula" note={`10-year Treasury: ${pct(r.cost_of_capital.risk_free)}`} />}
        {g && <Stat label="Greenblatt return on capital" value={roic(g.return_on_capital)} learn="magic-formula" />}
      </div>
      <h3>Graham's Test for the Defensive Investor: {passed} of {r.graham.length} <Learn id="graham-defensive" /></h3>
      <Checks checks={r.graham} currency={r.currency} />
    </Section>
  );
}

function Analysts({ r, p, m }: { r: Report; p: Money; m: Money }) {
  const a = r.analysts;
  const rec = a.recommendations;
  return (
    <Section id="analysts" title="Analyst expectations" learn={["analyst-estimates", "expectations", "base-rates"]} intro="The price already contains the consensus. You earn more than the market only when you are different and right.">
      <div className="stats">
        <Stat label="Average price target" value={p(a.target.mean)} note={a.target.mean ? `${signed(a.target.upside)}, ${num(a.target.count, 0)} analysts` : undefined} learn="analyst-estimates" />
        <Stat label="Target range" value={a.target.low ? `${p(a.target.low)} – ${p(a.target.high)}` : NONE} />
        {rec && <Stat label="Ratings" value={`${num((rec.strongBuy ?? 0) + (rec.buy ?? 0), 0)} buy · ${num(rec.hold, 0)} hold · ${num((rec.sell ?? 0) + (rec.strongSell ?? 0), 0)} sell`} />}
      </div>
      {a.estimates.length > 0 ? (
        <Table caption="Estimates" head={["", "Sales", "Growth", "EPS", "EPS range", "EPS growth", "EPS change in 90 days", "Raised / cut, 30 days"]} rows={a.estimates.map((e) => [
          e.label, m(e.revenue), signed(e.revenue_growth), p(e.eps), e.eps_low !== null ? `${num(e.eps_low)} – ${num(e.eps_high)}` : NONE, signed(e.eps_growth),
          <span key="r" className={tone(e.revision_90d)}>{signed(e.revision_90d)}</span>, `${num(e.up_30d, 0)} / ${num(e.down_30d, 0)}`,
        ])} />
      ) : <p className="muted">No analyst estimates were found.</p>}
      {a.surprises.length > 0 && (
        <><h3>Last Earnings Reports</h3>
          <Table caption="Earnings surprises" head={["Quarter to", "Expected EPS", "Reported EPS", "Surprise"]} rows={a.surprises.map((s) => [day(s.quarter), num(s.estimate), num(s.actual), <span key="s" className={tone(s.surprise)}>{signed(s.surprise)}</span>])} /></>
      )}
    </Section>
  );
}

function Owners({ r, m }: { r: Report; m: Money }) {
  const o = r.ownership;
  return (
    <Section id="owners" title="Owners and insiders" learn={["insiders", "short-selling"]}>
      <div className="stats">
        <Stat label="Owned by insiders" value={pct(o.insider_percent)} learn="insiders" />
        <Stat label="Owned by institutions" value={pct(o.institution_percent, 0)} />
        <Stat label="Insider buys, 6 months" value={num(o.buys_6m, 0)} note={o.bought_6m ? m(o.bought_6m) : undefined} learn="insiders" />
        <Stat label="Insider sales, 6 months" value={num(o.sells_6m, 0)} note={o.sold_6m ? m(o.sold_6m) : undefined} />
        <Stat label="Short interest" value={pct(o.short_float)} learn="short-selling" note={o.short_ratio !== null ? `${num(o.short_ratio, 1)} days to cover` : undefined} />
      </div>
      <p className="muted">Insiders sell for many reasons, such as taxes. Buying with their own money says more.</p>
      {o.transactions.length > 0 && <details><summary>Recent Insider Trades</summary><Table caption="Insider trades" head={["Date", "Name", "Role", "Type", "Shares", "Value"]} rows={o.transactions.map((t) => [day(t.date), t.name, t.role ?? NONE, t.kind, compact(t.shares), m(t.value)])} /></details>}
      {o.institutions.length > 0 && <details><summary>Largest Funds</summary><Table caption="Largest funds" head={["Fund", "Share of company", "Change in holding"]} rows={o.institutions.map((i) => [i.name, pct(i.percent), signed(i.change)])} /></details>}
    </Section>
  );
}
