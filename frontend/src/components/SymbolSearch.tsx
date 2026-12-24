import { useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { search, type Match } from "../api";

export function SymbolSearch({ autoFocus = false }: { autoFocus?: boolean }) {
  const navigate = useNavigate();
  const [text, setText] = useState("");
  const [matches, setMatches] = useState<Match[]>([]);
  const [active, setActive] = useState(-1);
  const [open, setOpen] = useState(false);
  const box = useRef<HTMLFormElement>(null);

  useEffect(() => {
    const query = text.trim();
    if (query.length < 2) { setMatches([]); return; }
    const control = new AbortController();
    const timer = setTimeout(() => {
      search(query, control.signal).then((found) => { setMatches(found); setActive(-1); }).catch(() => {});
    }, 250);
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
      onSubmit={(event) => { event.preventDefault(); go(active >= 0 ? matches[active].symbol : text); }}
    >
      <input
        value={text} autoFocus={autoFocus} placeholder="Symbol or company, for example AAPL" aria-label="Stock symbol or company name"
        role="combobox" aria-expanded={shown} aria-controls="matches" autoComplete="off" spellCheck={false}
        onFocus={() => setOpen(true)}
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
