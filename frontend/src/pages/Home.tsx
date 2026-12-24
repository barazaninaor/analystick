import { useEffect } from "react";
import { Link } from "react-router-dom";
import { SymbolSearch } from "../components/SymbolSearch";
import { recentSymbols } from "../recent";
import { titleCase } from "../titles";

const PARTS = [
  ["Is it a good business?", "Return on capital, moat, margins, growth and ten years of statements.", "roic"],
  ["Is it healthy and honest?", "Debt, cash flow, working capital, stock pay, dilution and red flags.", "red-flags"],
  ["What is it worth?", "A cash-flow model you can edit, peers, history, and what the price already assumes.", "dcf"],
  ["What does everyone else think?", "Analysts, estimate changes, insiders, funds, short sellers and news.", "expectations"],
];

export function Home() {
  useEffect(() => { document.title = "Analystick"; }, []);
  const recent = recentSymbols();
  return (
    <div className="page home">
      <h1 className="main-title">Understand any Stock</h1>
      <p className="lead">Type a symbol. You get the full analysis, and every part links to a lesson that explains it.</p>
      <SymbolSearch autoFocus />
      <div className="chips">
        <span>{recent.length ? "Recent" : "Try"}</span>
        {(recent.length ? recent : ["AAPL", "NVDA", "COST", "JPM", "TEVA", "TSM"]).map((s) => <Link key={s} to={`/stock/${s}`}>{s}</Link>)}
      </div>
      <div className="grid four">
        {PARTS.map(([title, text, topic]) => (
          <Link key={title} to={`/knowledge#${topic}`} className="card hover">
            <h3>{titleCase(title)}</h3><p>{text}</p>
          </Link>
        ))}
      </div>
    </div>
  );
}
