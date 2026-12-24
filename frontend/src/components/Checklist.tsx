import { useState } from "react";
import { CHECKLIST } from "../knowledge/checklist";
import { Learn } from "./ui";
import { titleCase } from "../titles";

type Answer = "yes" | "no" | "unsure";
interface Saved { answers: Record<string, Answer>; notes: string }
const key = (symbol: string) => `analystick:checklist:${symbol}`;

function load(symbol: string): Saved {
  try {
    const saved = JSON.parse(localStorage.getItem(key(symbol)) ?? "null");
    if (saved && typeof saved.answers === "object" && saved.answers) return { answers: saved.answers, notes: String(saved.notes ?? "") };
  } catch { /* start empty */ }
  return { answers: {}, notes: "" };
}

/** Questions that numbers cannot answer. Mount with key={symbol}. */
export function Checklist({ symbol }: { symbol: string }) {
  const [state, setState] = useState(() => load(symbol));
  const update = (next: Saved) => {
    setState(next);
    try { localStorage.setItem(key(symbol), JSON.stringify(next)); } catch { /* storage is optional */ }
  };
  const values = Object.values(state.answers);
  const total = CHECKLIST.reduce((sum, group) => sum + group.items.length, 0);
  return (
    <>
      <p className="muted">{values.length} of {total} answered, {values.filter((v) => v === "yes").length} yes. Saved in this browser only.</p>
      {CHECKLIST.map((group) => (
        <details key={group.title}>
          <summary>{titleCase(group.title)} <small>{group.items.filter((i) => state.answers[i.id]).length}/{group.items.length}</small></summary>
          <p><Learn id={group.learn} /></p>
          <ul className="questions">
            {group.items.map((item) => (
              <li key={item.id}>
                <span id={`q-${item.id}`}>{item.text}</span>
                <div className="toggle" role="group" aria-labelledby={`q-${item.id}`}>
                  {(["yes", "no", "unsure"] as const).map((answer) => (
                    <button key={answer} aria-pressed={state.answers[item.id] === answer} onClick={() => {
                      const answers = { ...state.answers };
                      if (answers[item.id] === answer) delete answers[item.id]; else answers[item.id] = answer;
                      update({ ...state, answers });
                    }}>{answer[0].toUpperCase() + answer.slice(1)}</button>
                  ))}
                </div>
              </li>
            ))}
          </ul>
        </details>
      ))}
      <label className="notes-box">
        <span>My thesis in two minutes: why this company, what must go right, what would prove me wrong</span>
        <textarea rows={5} value={state.notes} onChange={(event) => update({ ...state, notes: event.target.value })} />
      </label>
    </>
  );
}
