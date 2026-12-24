import { useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { search } from "../api";
import { companies, resolve, suggest, type Match } from "../symbols";

export function SymbolSearch({ autoFocus = false }: { autoFocus?: boolean }) {
  const navigate = useNavigate();
  const [text, setText] = useState("");
  const [matches, setMatches] = useState<Match[]>([]);
  const [active, setActive] = useState(-1);
  const [open, setOpen] = useState(false);
  const box = useRef<HTMLFormElement>(null);

  useEffect(() => {
    const query = text.trim();
    setActive(-1);
    if (!query) { setMatches([]); return; }
    const control = new AbortController();
    let timer: ReturnType<typeof setTimeout> | undefined;
    companies().then((list) => {
      if (control.signal.aborted) return;
      const known = suggest(list, query);
      setMatches(known);
      if (query.length < 2 || known.length >= 8) return;
      // Few US companies fit, so also ask for shares listed in other countries.
      timer = setTimeout(() => {
        search(query, control.signal).then((found) => setMatches([...known, ...suggest(found, query).filter((m) => !known.some((k) => k.symbol === m.symbol))].slice(0, 8))).catch(() => {});
      }, 250);
    });
    return () => { clearTimeout(timer); control.abort(); };
  }, [text]);

  useEffect(() => {
    const outside = (event: MouseEvent) => { if (!box.current?.contains(event.target as Node)) setOpen(false); };
    document.addEventListener("mousedown", outside);
    return () => document.removeEventListener("mousedown", outside);
  }, []);

  const go = (symbol: string) => {
    if (!symbol.trim()) return;
    setText(""); setOpen(false);
    navigate(`/stock/${encodeURIComponent(symbol.trim().toUpperCase())}`);
  };
  const shown = open && matches.length > 0;

  return (
    <form
      ref={box} className="search" role="search"
      onSubmit={(event) => { event.preventDefault(); go(active >= 0 ? matches[active].symbol : resolve(matches, text)); }}
    >
      <input
        value={text} autoFocus={autoFocus} placeholder="Symbol or company, for example AAPL" aria-label="Stock symbol or company name"
        role="combobox" aria-expanded={shown} aria-controls="matches" autoComplete="off" spellCheck={false}
        onFocus={() => { setOpen(true); void companies(); }}
        onChange={(event) => { setText(event.target.value); setOpen(true); }}
        onKeyDown={(event) => {
          if (event.key === "Escape") setOpen(false);
          if (!shown || (event.key !== "ArrowDown" && event.key !== "ArrowUp")) return;
          event.preventDefault();
          const step = event.key === "ArrowDown" ? 1 : -1;
          setActive((active + step + matches.length + (active < 0 && step < 0 ? 1 : 0)) % matches.length);
        }}
      />
      <button className="btn" type="submit">Analyze</button>
      {shown && (
        <ul id="matches" role="listbox">
          {matches.map((match, index) => (
            <li key={match.symbol} role="option" aria-selected={index === active} onMouseDown={() => go(match.symbol)}>
              <strong>{match.symbol}</strong><span>{match.name}</span><small>{match.exchange}</small>
            </li>
          ))}
        </ul>
      )}
    </form>
  );
}
