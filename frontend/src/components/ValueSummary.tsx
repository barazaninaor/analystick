import { pct, price as fmtPrice, signed, tone } from "../format";
import { ruleOneValue } from "../ruleone";
import { titleCase } from "../titles";
import type { N, Report } from "../types";

/** The section of the page with the full analysis behind each method. */
const place = (name: string): [string, string] =>
  name === "Average analyst target" ? ["analysts", "Analysts"] : name.startsWith("Peers on") || name.startsWith("Own ") ? ["multiples", "Multiples"] : ["value", "Valuation"];

/** One line for each method. The assumptions stay in the sections that the lines link to. */
export function ValueSummary({ r }: { r: Report }) {
  const price = r.quote.price;
  const { methods } = r.verdict;
  const rule = ruleOneValue(r.years, r.ttm.eps, price);
  const up = methods.filter((m) => m.upside > 0).length;
  const needs = r.dcf?.reverse.implied_growth ?? null;
  const row = (name: string, value: N, [id, section]: [string, string], note = "") => (
    <tr key={name}>
      <th scope="row">{titleCase(name)}{note && <small>{note}</small>}</th>
      <td>{fmtPrice(value, r.currency)}</td>
      <td className={value === null ? "" : tone(value - price)}>{value === null ? "–" : signed(value / price - 1, 0)}</td>
      <td><a href={`#${id}`} onClick={(e) => { e.preventDefault(); document.getElementById(id)?.scrollIntoView({ behavior: "smooth" }); }}>{section}</a></td>
    </tr>
  );
  return (
    <>
      <h3>Valuation Summary</h3>
      <div className="table-wrap" tabIndex={0} role="region" aria-label="Valuation summary">
        <table className="value-table">
          <thead><tr><th scope="col">Method</th><th scope="col">Value</th><th scope="col">Vs. Price</th><th scope="col">Full Analysis</th></tr></thead>
          <tbody>
            {methods.map((m) => row(m.name, m.value, place(m.name)))}
            {row("Rule #1 sticker price", rule?.sticker.sticker ?? null, ["rule-one", "Rule #1"], rule ? `At ${pct(rule.growth, 0)} growth, not part of the answer${r.property_trust ? ". Says little for property companies" : ""}` : "Needs profit and growth")}
          </tbody>
        </table>
      </div>
      <p className="muted">
        {methods.length > 0 && `${up} of ${methods.length} methods in the answer ${up === 1 ? "gives" : "give"} a value above the price. `}
        {needs !== null && `Today's price needs sales growth of about ${pct(needs, 0)} a year for ten years${rule?.needed != null ? `, or EPS growth of ${pct(rule.needed, 0)} by Rule #1` : ""}.`}
      </p>
    </>
  );
}
