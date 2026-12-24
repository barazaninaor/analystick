import { useEffect, useState } from "react";
import { customDcf, type CustomDcf } from "../api";
import { compact, money, num, pct, price as fmtPrice, roic, signed, times, tone } from "../format";
import type { Assumptions, Dcf, Grid, Report } from "../types";
import { ValueField, YearBars } from "./charts";
import { Learn, Stat, Table } from "./ui";
import { titleCase } from "../titles";

type Key = "growth_1" | "growth_2" | "growth_limit" | "margin_target" | "wacc" | "terminal_growth" | "ronic" | "sales_to_capital" | "tax_target";
const FIELDS: { key: Key; label: string; hint: string; learn: string; percent: boolean; step: number }[] = [
  { key: "growth_1", label: "Sales growth, year 1", hint: "Next 12 months", learn: "growth", percent: true, step: 1 },
  { key: "growth_2", label: "Sales growth, year 2", hint: "Then it fades", learn: "base-rates", percent: true, step: 1 },
  { key: "growth_limit", label: "Growth cap in year 3", hint: "Points above long-run growth", learn: "base-rates", percent: true, step: 1 },
  { key: "margin_target", label: "Operating margin, year 5 on", hint: "Before tax", learn: "dupont", percent: true, step: 1 },
  { key: "wacc", label: "Discount rate (WACC)", hint: "Required return", learn: "wacc", percent: true, step: 0.25 },
  { key: "terminal_growth", label: "Long-run growth", hint: "After year 10", learn: "terminal-value", percent: true, step: 0.25 },
  { key: "ronic", label: "Return on new capital", hint: "After year 10", learn: "terminal-value", percent: true, step: 1 },
  { key: "sales_to_capital", label: "Sales per unit of capital", hint: "Higher needs less investment", learn: "reinvestment", percent: false, step: 0.1 },
  { key: "tax_target", label: "Tax rate, year 5 on", hint: "Long-run rate", learn: "free-cash-flow", percent: true, step: 1 },
];
const shown = (value: number, percent: boolean) => String(Number((percent ? value * 100 : value).toFixed(2)));
const initial = (a: Assumptions) => Object.fromEntries(FIELDS.map((f) => [f.key, shown(a[f.key], f.percent)])) as Record<Key, string>;

function Sensitivity({ title, grid, rowName, columnName, price, currency }: { title: string; grid: Grid; rowName: string; columnName: string; price: number; currency: string }) {
  return (
    <div>
      <h4>{titleCase(title)}</h4>
      <Table
        caption={title}
        head={[`${rowName} \\ ${columnName}`, ...grid.columns.map((c) => pct(c))]}
        rows={grid.rows.map((r, i) => [pct(r), ...grid.values[i].map((v, j) => <span key={j} className={v === null ? "" : v >= price ? "up" : "down"}>{fmtPrice(v, currency)}</span>)])}
      />
    </div>
  );
}

export function DcfPanel({ report, dcf }: { report: Report; dcf: Dcf }) {
  const { currency, symbol } = report;
  const price = report.quote.price;
  const [text, setText] = useState(() => initial(dcf.assumptions));
  const [custom, setCustom] = useState<CustomDcf | null>(null);
  const [error, setError] = useState("");
  const start = initial(dcf.assumptions);
  const changed = FIELDS.filter((f) => text[f.key] !== start[f.key]);

  useEffect(() => {
    if (!changed.length) { setCustom(null); setError(""); return; }
    const changes: Partial<Assumptions> = {};
    for (const field of changed) {
      const value = Number(text[field.key]);
      if (!text[field.key].trim() || !Number.isFinite(value)) { setError(`${field.label} needs a number.`); return; }
      changes[field.key] = field.percent ? value / 100 : value;
    }
    const control = new AbortController();
    const timer = setTimeout(() => {
      customDcf(symbol, changes, control.signal)
        .then((result) => { setCustom(result); setError(""); })
        .catch((e: Error) => { if (e.name !== "AbortError") setError(e.message); });
    }, 350);
    return () => { clearTimeout(timer); control.abort(); };
    // `changed` is derived from text and the report
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [text, symbol]);

  const result = custom?.result ?? dcf.result;
  const a = custom?.assumptions ?? dcf.assumptions;
  const { bear, base, bull } = dcf.scenarios;
  const e = dcf.expected;
  const r = dcf.reverse;
  const show = (v: number) => fmtPrice(v, currency);

  return (
    <>
      <div className="stats">
        <Stat label="Bear case (25%)" learn="scenarios" value={show(bear.value_per_share)} note={signed(e.bear_return)} tone={tone(e.bear_return)} />
        <Stat label="Base case (50%)" learn="scenarios" value={show(base.value_per_share)} note={signed(base.value_per_share / price - 1)} tone={tone(base.value_per_share / price - 1)} />
        <Stat label="Bull case (25%)" learn="scenarios" value={show(bull.value_per_share)} note={signed(e.bull_return)} tone={tone(e.bull_return)} />
        <Stat label="Weighted value" learn="expected-value" value={show(e.value)} note={`${signed(e.upside)} against the price`} tone={tone(e.upside)} />
        <Stat label="Reward to risk" learn="expected-value" value={times(e.reward_to_risk)} note={e.breakeven_probability !== null ? `Pays off if bull beats bear over ${pct(e.breakeven_probability, 0)} of the time` : "The price lies outside the bear to bull range"} />
      </div>
      <ValueField price={price} format={show} rows={[
        { name: "Cash-flow model", low: bear.value_per_share, high: bull.value_per_share, mid: base.value_per_share },
        ...report.verdict.methods.slice(1).map((m) => ({ name: m.name, low: m.value, high: m.value, mid: m.value })),
      ]} />

      <h3>What the Price Already Assumes <Learn id="reverse-dcf" /></h3>
      <p>
        {r.implied_growth !== null
          ? <>To be worth {show(price)}, sales must grow <strong>{pct(r.implied_growth)} a year for 10 years</strong> at the base-case margin. The base case has {pct(r.base_growth)}. </>
          : <>No growth rate between -25% and 60% a year explains today's price with these margins. </>}
        {r.implied_margin !== null
          ? <>With base-case growth, the operating margin would have to be <strong>{pct(r.implied_margin)}</strong>, against {pct(r.base_margin)} in the model.</>
          : <>No operating margin below 90% explains the price at base-case growth.</>}
      </p>

      <h3>Change the Assumptions Yourself <Learn id="dcf" /></h3>
      <div className="editor">
        <div className="editor-fields">
          {FIELDS.map((f) => (
            <label key={f.key}>
              <span><Learn id={f.learn}>{f.label}</Learn></span>
              <span className="input"><input type="number" step={f.step} value={text[f.key]} onChange={(event) => setText({ ...text, [f.key]: event.target.value })} />{f.percent ? "%" : "x"}</span>
              <small>{f.hint}</small>
            </label>
          ))}
        </div>
        <div className="editor-result" aria-live="polite">
          <span>{changed.length ? "Your value per share" : "Base case value per share"}</span>
          <strong>{show(result.value_per_share)}</strong>
          <span className={tone(result.value_per_share / price - 1)}>{signed(result.value_per_share / price - 1)} against {show(price)}</span>
          {error && <p className="error" role="alert">{error}</p>}
          <button className="btn small" disabled={!changed.length} onClick={() => setText(start)}>Reset</button>
        </div>
      </div>
      {dcf.notes.length > 0 && <ul className="notes">{dcf.notes.map((n) => <li key={n}>{n}</li>)}</ul>}

      <YearBars title={`Free cash flow in the model (${currency})`} rows={result.rows.map((row) => ({ ...row, label: `Y${row.year}` }))} series={[{ name: "Free cash flow", value: (row) => row.fcff }]} format={compact} />
      <details>
        <summary>Show the Full Calculation</summary>
        <Table
          caption="Cash-flow model by year"
          head={["Year", ...result.rows.map((row) => row.year)]}
          rows={[
            ["Sales growth", ...result.rows.map((row) => pct(row.growth))],
            ["Sales", ...result.rows.map((row) => compact(row.revenue))],
            ["Operating margin", ...result.rows.map((row) => pct(row.margin))],
            ["Profit after tax", ...result.rows.map((row) => compact(row.nopat))],
            ["Reinvestment", ...result.rows.map((row) => compact(-row.reinvestment))],
            ["Free cash flow", ...result.rows.map((row) => compact(row.fcff))],
            ["Discount rate", ...result.rows.map((row) => pct(row.discount_rate))],
            ["Present value", ...result.rows.map((row) => compact(row.present_value))],
            ["Implied ROIC", ...result.rows.map((row) => roic(row.implied_roic))],
          ]}
        />
        <Table
          caption="From operations to value per share" head={["Step", "Amount"]}
          rows={[
            ["Value of years 1 to 10", money(result.pv_explicit, currency)],
            [<Learn key="t" id="terminal-value">Value after year 10</Learn>, `${money(result.terminal_pv, currency)} (${pct(result.terminal_share, 0)} of the total)`],
            ["Enterprise value", money(result.enterprise_value, currency)],
            ["+ Cash and investments", money(a.cash + a.other_assets, currency)],
            ["− Debt, leases and minorities", money(-(a.debt + a.minority), currency)],
            ["Equity value", money(result.equity_value, currency)],
            ["Diluted shares", compact(a.shares)],
            ["Value per share", show(result.value_per_share)],
            ["Final value to operating profit", times(result.terminal_ev_to_ebit)],
          ]}
        />
      </details>
      <div className="grid two">
        <Sensitivity title="Discount rate and long-run growth" grid={dcf.sensitivity.wacc_growth} rowName="Growth" columnName="WACC" price={price} currency={currency} />
        <Sensitivity title="Margin and year-2 growth" grid={dcf.sensitivity.margin_growth} rowName="Growth" columnName="Margin" price={price} currency={currency} />
      </div>
      <p className="muted">Green cells are above today's price of {show(price)}. Share count used: {num(a.shares / 1e6, 0)}M.</p>
    </>
  );
}
