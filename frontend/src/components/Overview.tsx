import { price as fmtPrice, signed } from "../format";
import type { Report, SwotPoint } from "../types";
import { Learn, Section } from "./ui";
import { ValueSummary } from "./ValueSummary";

const ANSWERS = { yes: "Yes, by these tests", maybe: "Maybe", no: "Not at today's price", unknown: "Cannot tell" };
const BUSINESS = { good: "Good", mixed: "Mixed", weak: "Weak" };
const PRICE = { low: "Low", fair: "No clear gap", high: "High" };

export function Overview({ r }: { r: Report }) {
  if (!r.overview) return null;
  const { opportunity: o, points } = r.overview;
  const p = (v: number | null) => fmtPrice(v, r.currency);
  const answer = o.answer === "no" && o.business !== "good" ? "No, by these tests" : ANSWERS[o.answer];
  return (
    <Section id="overview" title="Is it a good opportunity?" learn={["value-vs-price", "margin-of-safety", "value-trap"]}>
      <div className={`answer ${o.answer}`}>
        <strong>{answer}</strong>
        <p>{o.title}.{o.limits.length > 0 && ` Watch: ${o.limits.join(", ")}.`}</p>
      </div>
      <div className="stats answer-stats">
        <div className="stat"><span className="stat-label">Business</span><span className="stat-value">{o.business ? BUSINESS[o.business] : "Unknown"}</span>{o.business_score !== null && <span className="stat-note">{o.business_score} of 100 in quality, growth and health</span>}</div>
        <div className="stat"><span className="stat-label">Price</span><span className="stat-value">{o.price ? PRICE[o.price] : "Unknown"}</span>{o.value !== null && <span className="stat-note">{p(r.quote.price)} now, {p(o.value)} {o.modelled ? "in the model" : "in the middle method"} ({signed(o.upside, 0)})</span>}</div>
        <div className="stat"><span className="stat-label">Price with a Margin of Safety</span><span className="stat-value">{o.wanted_price === null ? "Unknown" : p(o.wanted_price)}</span><span className="stat-note">Leaves 25% upside to the estimated value</span></div>
        <div className="stat"><span className="stat-label"><Learn id="confidence">Confidence</Learn></span><span className="stat-value">{r.verdict.confidence}</span><span className="stat-note">{r.verdict.doubts[0] ? `Because of ${r.verdict.doubts[0]}` : "No large doubts in the data"}</span></div>
      </div>
      <ValueSummary r={r} />
      {points.length > 0 && (
        <>
          <h3>Most Important Points</h3>
          <ul className="points">
            {points.map((x) => (
              <li key={x.text}>
                <span className={`mark ${x.tone === "good" ? "yes" : "no"}`} role="img" aria-label={x.tone === "good" ? "Good" : "Risk"}>{x.tone === "good" ? "+" : "−"}</span>
                <span>{x.text} <Learn id={x.learn}>Learn</Learn></span>
              </li>
            ))}
          </ul>
        </>
      )}
      <p className="muted">Fixed rules on public numbers. They do not know your goals or your situation, so this is not investment advice.</p>
    </Section>
  );
}

const PARTS = [
  ["strengths", "Strengths", "Inside the Company"], ["weaknesses", "Weaknesses", "Inside the Company"],
  ["opportunities", "Opportunities", "Outside and Ahead"], ["threats", "Threats", "Outside and Ahead"],
] as const;

export function Swot({ r }: { r: Report }) {
  if (!r.overview) return null;
  const list = (points: SwotPoint[]) => points.length
    ? <ul>{points.map((x) => <li key={x.text}>{x.general && <em>General for the sector: </em>}{x.text} {!x.general && <Learn id={x.learn}>Learn</Learn>}</li>)}</ul>
    : <p className="muted">The numbers show nothing clear here.</p>;
  return (
    <Section id="swot" title="SWOT" learn={["swot", "moat", "red-flags"]}>
      <div className="swot">
        {PARTS.map(([key, name, where]) => (
          <div key={key} className={key}><h3>{name} <small>{where}</small></h3>{list(r.overview!.swot[key])}</div>
        ))}
      </div>
      <p className="muted">Built from the numbers. Products, lawsuits, rivals and management plans are not in it, so add them after you read the annual report.</p>
    </Section>
  );
}
