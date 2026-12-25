import { useMemo, useState, type ReactNode } from "react";
import { NONE, num, pct, price as fmtPrice, roic } from "../format";
import {
  average, cagr, changes, FCF_TO_DEBT, fcfToDebt, FAST_GROWTH, firstBasis, futurePe, GOOD_GROWTH, growthChoices, MEASURES, median, MIN_RETURN,
  simpleRoic, stickerPrice, type Basis,
} from "../ruleone";
import type { N, Period, Report } from "../types";
import { YearBars } from "./charts";
import { Learn, Section } from "./ui";
import { titleCase, titled } from "../titles";

const SPANS = [10, 5, 3];
const hue = (v: N, good: number) => (v === null ? "" : v >= good ? "da-pos" : "da-neg");
/** From or to a loss a percentage says nothing, so only the direction is shown by color. */
const change = (g: N, before: number, now: number) => (g === null ? NONE : before <= 0 || now <= 0 ? "n/m" : g > 9.99 ? ">999%" : pct(g));
const list = (years: Period[], pick: (y: Period) => N | undefined) => years.map((y) => pick(y) ?? null);

function Frame({ title, first, years, spans = true, children }: { title: string; first: string; years: Period[]; spans?: boolean; children: ReactNode }) {
  return (
    <>
      <h3 className="da-title">{titleCase(title)}</h3>
      <div className="da-wrap" tabIndex={0} role="region" aria-label={title}>
        <table className="da-table">
          <thead><tr>
            <th scope="col">{titleCase(first)}</th>{years.map((y) => <th key={y.period} scope="col">{y.label}</th>)}
            {SPANS.map((n) => <th key={n} scope="col" className="da-avg">{spans ? `${n}Y` : ""}</th>)}
          </tr></thead>
          <tbody>{children}</tbody>
        </table>
      </div>
    </>
  );
}

const Row = ({ label, cells, spans = [null, null, null], kind = "da-main" }: { label: ReactNode; cells: ReactNode[]; spans?: ReactNode[]; kind?: string }) => (
  <tr className={kind}><th scope="row">{titled(label)}</th>{cells.map((c, i) => <td key={i}>{c}</td>)}{spans.map((c, i) => <td key={`s${i}`}>{c}</td>)}</tr>
);
const Gap = ({ years }: { years: Period[] }) => <tr className="da-gap" aria-hidden="true"><td colSpan={years.length + 4} /></tr>;

/** A value row and its growth row. Ten percent a year is Phil Town's line between green and red. */
function Growing({ label, values, show, good = GOOD_GROWTH, box = false }: { label: ReactNode; values: N[]; show: (v: N) => string; good?: number; box?: boolean }) {
  return (
    <>
      <Row label={label} cells={values.map(show)} kind={box ? "da-main da-box-top" : "da-main"} />
      <Row label="Growth" kind={box ? "da-growth da-box-bottom" : "da-growth"}
        cells={changes(values).map((g, i) => (i ? <span className={hue(g, good)}>{change(g, values[i - 1]!, values[i]!)}</span> : ""))}
        spans={SPANS.map((n) => { const g = cagr(values, n); return <span key={n} className={hue(g, good)}>{pct(g)}</span>; })} />
    </>
  );
}

export function RuleOne({ r }: { r: Report }) {
  const years = r.years.slice(-11);
  const largest = Math.max(...years.map((y) => Math.abs(y.revenue ?? 0)));
  const [scale, unit] = largest >= 1e12 ? [1e9, "Billions"] : [1e6, "Millions"];
  const amount = (v: N | undefined) => (v == null ? NONE : num(v / scale, largest < 1e9 ? 1 : 0));
  const two = (v: N) => num(v);
  const returns = list(years, r.financial ? (y) => y.roe : simpleRoic);
  const debt = list(years, (y) => y.long_term_debt);
  const cover = list(years, fcfToDebt);
  const strong = MEASURES.map(([key]) => cagr(list(years, (y) => y[key]), 10)).concat(average(returns, 10));
  const rated = strong.filter((v) => v !== null);

  const table = (
    <>
      <Frame title="Growth & Performance" first={`Metric (${unit})`} years={years}>
        <Row label={<Learn id={r.financial ? "roe" : "roic"}>{r.financial ? "ROE" : "ROIC"}</Learn>} kind="da-roic" cells={returns.map(roic)} spans={SPANS.map((n) => roic(average(returns, n)))} />
        <Gap years={years} />
        <Growing label="Book Value Per Share" values={list(years, (y) => y.bvps)} show={two} />
        <Growing label="Earnings Per Share" values={list(years, (y) => y.eps)} show={two} />
        <Growing label="Revenue" values={list(years, (y) => y.revenue)} show={amount} />
        {!r.financial && <Growing label={<Learn id="free-cash-flow">Free Cash Flow</Learn>} values={list(years, (y) => y.fcf)} show={amount} />}
      </Frame>
      {!r.financial && (
        <Frame title="Debt & Liquidity" first={`Metric (${unit})`} years={years} spans={false}>
          <Row label="Long-Term Debt" cells={debt.map(amount)} />
          <Row label={<Learn id="rule-one">Free Cash Flow to Debt</Learn>} cells={cover.map((v, i) => <span key={i} className={hue(v, FCF_TO_DEBT)}>{two(v)}</span>)} />
        </Frame>
      )}
      <Frame title="Margins & Profitability" first={`Metric (${unit})`} years={years}>
        <Growing box good={0} label="Revenue" values={list(years, (y) => y.revenue)} show={amount} />
        <Gap years={years} />
        {!r.financial && <Growing good={0} label="Gross Profit" values={list(years, (y) => y.gross_profit)} show={amount} />}
        {!r.financial && <Growing good={0} label="Operating Profit" values={list(years, (y) => y.operating_income)} show={amount} />}
        <Growing good={0} label="Net Income" values={list(years, (y) => y.net_income)} show={amount} />
        <Gap years={years} />
        {([["Gross Margin", "gross_margin"], ["Operating Margin", "operating_margin"], ["Profit Margin", "net_margin"]] as const)
          .filter(([, key]) => !r.financial || key === "net_margin")
          .map(([label, key]) => { const v = list(years, (y) => y[key]); return <Row key={key} label={label} cells={v.map((x) => pct(x))} spans={SPANS.map((n) => pct(average(v, n)))} />; })}
      </Frame>
    </>
  );

  return (
    <Section id="rule-one" title="Rule #1 (Phil Town)" learn={["rule-one", "sticker-price", "moat", "margin-of-safety"]}
      intro={<>A strong business grows its {r.financial ? "numbers" : "big five numbers"} by at least 10% a year for ten years. {rated.length > 0 && <strong>{rated.filter((v) => v! >= GOOD_GROWTH).length} of {rated.length} {rated.length < strong.length ? "measurable numbers" : "numbers"} pass here.</strong>}</>}>
      {table}
      <p className="muted">Fiscal years only. 10Y, 5Y and 3Y are growth per year for amounts and averages for {r.financial ? "ROE" : "ROIC"} and margins. “–” means the data is missing, or the start or end is negative, so no growth rate exists. “n/m” is a change from or to a loss: green is better, red is worse.{!r.financial && years.some((y) => (y.equity ?? 0) < 0) && " Equity was negative in some years, usually after buybacks or losses. That makes ROIC look higher than the business really earns."}</p>
      <StickerCard key={r.symbol} r={r} years={years} />
      <h3 className="da-title">Visual Trend Analysis</h3>
      <div className="grid three">
        <YearBars title={r.financial ? "Return on Equity" : "Return on Invested Capital"} rows={years} format={(v) => pct(v, 0)} series={[{ name: "Return", value: (y) => (r.financial ? y.roe : simpleRoic(y)) }]} />
        <YearBars title="Book Value Per Share" rows={years} format={(v) => num(v, 1)} series={[{ name: "Book value", value: (y) => y.bvps }]} />
        <YearBars title="Earnings Per Share" rows={years} format={(v) => num(v, 1)} series={[{ name: "EPS", value: (y) => y.eps }]} />
        <YearBars title={`Revenue (${unit})`} rows={years} format={amount} series={[{ name: "Revenue", value: (y) => y.revenue }]} />
        {!r.financial && <YearBars title={`Free Cash Flow (${unit})`} rows={years} format={amount} series={[{ name: "Free cash flow", value: (y) => y.fcf }]} />}
        {!r.financial && <YearBars title={`Long-Term Debt (${unit})`} rows={years} format={amount} series={[{ name: "Debt", value: (y) => y.long_term_debt }]} />}
      </div>
    </Section>
  );
}

function StickerCard({ r, years }: { r: Report; years: Period[] }) {
  const choices = useMemo(() => growthChoices(years), [years]);
  const usualPe = median(years.slice(-10).map((y) => y.pe));
  const estimate = (label: string) => r.analysts.estimates.find((e) => e.label === label);
  const [thisYear, nextYear] = [estimate("This year"), estimate("Next year")];

  const measures = MEASURES.filter(([key]) => key !== "fcf" || !r.financial);
  const past: Choice[] = [...measures, ["median", "Median of all"] as [Basis, string]].map(([key, name]) => {
    const { rate, span } = choices[key];
    return { key, name, value: rate, note: rate === null ? "not defined" : key === "median" && span === 5 ? "5 or 10 years" : `last ${span} years` };
  });
  const forecasts: Choice[] = [
    { key: "a-eps5", name: "EPS, next 5 years", value: r.analysts.eps_next_5y ?? null, note: "a year" },
    { key: "a-eps0", name: "EPS, this year", value: thisYear?.eps_growth ?? null, note: "one year only" },
    { key: "a-eps1", name: "EPS, next year", value: nextYear?.eps_growth ?? null, note: "one year only" },
    { key: "a-rev0", name: "Revenue, this year", value: thisYear?.revenue_growth ?? null, note: "one year only" },
    { key: "a-rev1", name: "Revenue, next year", value: nextYear?.revenue_growth ?? null, note: "one year only" },
  ];
  const profits: Choice[] = [
    { key: "ttm", name: "Last 12 months", value: r.ttm.eps ?? null, note: "reported" },
    { key: "eps0", name: "This year", value: thisYear?.eps ?? null, note: "analysts" },
    { key: "eps1", name: "Next year", value: nextYear?.eps ?? null, note: "analysts" },
  ];

  const [growthKey, setGrowthKey] = useState<string>(() => firstBasis(choices));
  const [peKey, setPeKey] = useState("double");
  const [epsKey, setEpsKey] = useState("ttm");
  const [typedGrowth, setTypedGrowth] = useState<string | null>(null);
  const [typedPe, setTypedPe] = useState<string | null>(null);
  const read = (text: string) => (text.trim() === "" || !Number.isFinite(Number(text)) ? null : Number(text));
  const pick = (list: Choice[], key: string) => list.find((c) => c.key === key)?.value ?? null;

  const typed = typedGrowth === null ? null : read(typedGrowth);
  const growth = typedGrowth !== null ? (typed === null ? null : typed / 100) : pick([...past, ...forecasts], growthKey);
  const multiples: Choice[] = [
    { key: "double", name: "Twice the growth", value: growth !== null && growth > 0 ? futurePe(growth) : null, note: "Rule #1" },
    { key: "usual", name: "Usual P/E", value: usualPe, note: "median, past years" },
    { key: "forward", name: "Forward P/E", value: r.multiples.company.forward_pe ?? null, note: "analysts, next year" },
  ];
  const pe = typedPe !== null ? read(typedPe) : pick(multiples, peKey);
  const eps = pick(profits, epsKey);
  const now = r.quote.price;
  const s = stickerPrice(eps, growth, pe, now);
  const p = (v: N | undefined) => fmtPrice(v, r.currency);
  const status = !s ? null : now <= s.mos ? ["BELOW MARGIN OF SAFETY PRICE", "da-pos"] : now <= s.sticker ? ["BELOW STICKER PRICE", "da-pos"] : ["ABOVE STICKER PRICE", "da-neg"];
  const why = eps === null || eps <= 0 ? epsKey === "ttm" ? "The company has no profit in the last twelve months, so this method cannot value it from past results." : "Analysts expect no profit in this year, so this method cannot value it."
    : growth === null || growth <= 0 ? "There is no positive growth rate to use. Pick another measure or type your own." : "Type a P/E above zero.";

  return (
    <div className="da-sticker">
      <div className="da-card">
        <h4>Sticker Price</h4>
        <table>
          <tbody>
            <tr><th scope="row">{{ ttm: "Current EPS (Last 12 Months)", eps0: "EPS This Year (Analysts)", eps1: "EPS Next Year (Analysts)" }[epsKey]}</th><td>{p(eps)}</td></tr>
            <tr><th scope="row"><label htmlFor="r1-growth">Growth Rate, %</label></th><td><input id="r1-growth" inputMode="decimal" value={typedGrowth ?? (growth === null ? "" : (growth * 100).toFixed(1))} onChange={(e) => setTypedGrowth(e.target.value)} /></td></tr>
            <tr><th scope="row"><label htmlFor="r1-pe">Future P/E</label></th><td><input id="r1-pe" inputMode="decimal" value={typedPe ?? (pe === null ? "" : pe.toFixed(1))} onChange={(e) => setTypedPe(e.target.value)} /></td></tr>
            <tr><th scope="row">Minimum Yearly Return</th><td>{pct(MIN_RETURN, 0)}</td></tr>
            <tr><th scope="row">EPS in 10 Years</th><td>{p(s?.futureEps)}</td></tr>
            <tr><th scope="row">Share Price in 10 Years</th><td>{p(s?.futurePrice)}</td></tr>
            <tr className="da-total"><th scope="row"><Learn id="sticker-price">STICKER PRICE</Learn></th><td>{p(s?.sticker)}</td></tr>
            <tr className="da-mos"><th scope="row">Margin of Safety Price (Half)</th><td>{p(s?.mos)}</td></tr>
            <tr><th scope="row">Current Market Price</th><td>{p(now)}</td></tr>
            {status && <tr><th scope="row">Status</th><td className={status[1]}>{status[0]}</td></tr>}
            {s && <tr><th scope="row"><Learn id="sticker-price">Payback Time</Learn></th><td>{s.payback === null ? "Over 40 years" : `${num(s.payback, 1)} years`}</td></tr>}
          </tbody>
        </table>
        {!s && <p className="error" role="status">{why}</p>}
      </div>
      <div>
        <h4>Choose the Numbers</h4>
        <p>Click a number to put it in the table, or type your own there. Growth is the assumption that matters most.</p>
        <Choices title="Growth in the Past" list={past} show={pct} chosen={typedGrowth === null ? growthKey : null} choose={(key) => { setGrowthKey(key); setTypedGrowth(null); }} />
        <Choices title={<>Growth Expected by <Learn id="analyst-estimates">Analysts</Learn></>} list={forecasts} show={pct} chosen={typedGrowth === null ? growthKey : null} choose={(key) => { setGrowthKey(key); setTypedGrowth(null); }} />
        <Choices title="Future P/E" list={multiples} show={(v) => num(v, 1)} chosen={typedPe === null ? peKey : null} choose={(key) => { setPeKey(key); setTypedPe(null); }} />
        <Choices title="Starting EPS" list={profits} show={p} chosen={epsKey} choose={setEpsKey} />
        {growth !== null && growth > FAST_GROWTH && (
          <p className="watch"><strong>High growth:</strong> this assumes {pct(growth)} a year for ten years. Very few companies grow faster than {pct(FAST_GROWTH, 0)} for that long, and the sticker price is very sensitive to it.</p>
        )}
        <ul>
          <li>The table starts from {firstBasis(choices) === "bvps" ? "the growth of book value per share" : "the median growth, because book value per share is negative or did not grow"}, and a future P/E of twice the growth rate.</li>
          <li>A forecast for one year is not a rate for ten years. After a very weak or very strong year it can be far from normal.</li>
          <li>Large buybacks shrink book value, so for such companies the book value rate says little about the business.</li>
        </ul>
      </div>
    </div>
  );
}

interface Choice { key: string; name: string; value: N; note: string }

function Choices({ title, list, show, chosen, choose }: { title: ReactNode; list: Choice[]; show: (v: N) => string; chosen: string | null; choose: (key: string) => void }) {
  return (
    <fieldset className="da-group">
      <legend>{title}</legend>
      <div className="da-choices">
        {list.map((c) => (
          <button key={c.key} type="button" aria-pressed={chosen === c.key} disabled={c.value === null} onClick={() => choose(c.key)}>
            <span>{titleCase(c.name)}</span><b>{show(c.value)}</b><small>{c.value === null ? "no data" : c.note}</small>
          </button>
        ))}
      </div>
    </fieldset>
  );
}
