import type { ReactNode } from "react";
import { Link } from "react-router-dom";
import { byKind } from "../format";
import { topicTitle } from "../knowledge/topics";
import type { Check } from "../types";
import { titleCase, titled } from "../titles";

/** Link to one topic on the Knowledge page. */
export const Learn = ({ id, children }: { id: string; children?: ReactNode }) => (
  <Link className="learn" to={`/knowledge#${id}`} title={`Learn: ${topicTitle(id)}`}>{children ?? topicTitle(id)}</Link>
);

export function Section({ id, title, learn, intro, children }: { id: string; title: string; learn: string[]; intro?: ReactNode; children: ReactNode }) {
  return (
    <section id={id} className="card section">
      <header>
        <h2>{titleCase(title)}</h2>
        <div className="learn-row"><span>Learn:</span>{learn.map((topic) => <Learn key={topic} id={topic} />)}</div>
      </header>
      {intro && <p className="intro">{intro}</p>}
      {children}
    </section>
  );
}

export const Stat = ({ label, value, note, learn, tone = "" }: { label: string; value: ReactNode; note?: ReactNode; learn?: string; tone?: string }) => (
  <div className="stat">
    <span className="stat-label">{learn ? <Learn id={learn}>{titled(label)}</Learn> : titled(label)}</span>
    <span className={`stat-value ${tone}`}>{value}</span>
    {note && <span className="stat-note">{note}</span>}
  </div>
);

const MARK = { yes: ["✓", "Pass"], no: ["✕", "Fail"], none: ["?", "No data"] } as const;

export const Checks = ({ checks, currency }: { checks: Check[]; currency: string }) => (
  <ul className="checks">
    {checks.map((check) => {
      const state = check.ok === null ? "none" : check.ok ? "yes" : "no";
      return (
        <li key={check.label}>
          <span className={`mark ${state}`} role="img" aria-label={MARK[state][1]}>{MARK[state][0]}</span>
          <Learn id={check.learn}>{titleCase(check.label)}</Learn>
          <strong>{byKind(check.value, check.kind, currency)}</strong>
          <small>{check.target}</small>
        </li>
      );
    })}
  </ul>
);

export function Table({ head, rows, caption }: { head: ReactNode[]; rows: ReactNode[][]; caption?: string }) {
  return (
    <div className="table-wrap" tabIndex={0} role="region" aria-label={caption ?? "Table"}>
      <table>
        <thead><tr>{head.map((cell, i) => <th key={i} scope="col">{titled(cell)}</th>)}</tr></thead>
        <tbody>{rows.map((row, i) => <tr key={i}>{row.map((cell, j) => (j ? <td key={j}>{cell}</td> : <th key={j} scope="row">{titled(cell)}</th>))}</tr>)}</tbody>
      </table>
    </div>
  );
}
