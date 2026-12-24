export interface Match { symbol: string; name: string; exchange: string | null }

const plain = (text: string) => text.toLowerCase().normalize("NFD").replace(/[\u0300-\u036f'’]/g, "").replace(/[^\p{L}\p{N}]+/gu, " ").trim();
// Nearly every company has one of these, so they only count when they open the name.
const COMMON = new Set("inc corp corporation co company ltd limited llc lp plc nv sa ag se holding holdings group the of and for de".split(" "));

/** 0 = exact symbol, 1 = symbol or name starts with the text, 2 = a later word starts with it, null = no match. */
export function rank(match: Match, text: string): number | null {
  const typed = text.trim().toLowerCase().replace(/^(\w+)\.([ab])$/, "$1-$2");
  const query = plain(text);
  if (!query) return null;
  const symbol = match.symbol.toLowerCase();
  if (symbol === typed) return 0;
  const name = plain(match.name);
  if (symbol.startsWith(typed) || name.startsWith(query)) return 1;
  const words = name.split(" ");
  return words.some((word, i) => i > 0 && !COMMON.has(word) && words.slice(i).join(" ").startsWith(query)) ? 2 : null;
}

/** Keeps the order of the list (largest company first) inside each rank. */
export function suggest(list: Match[], text: string, limit = 8): Match[] {
  const groups: Match[][] = [[], [], []];
  const seen = new Set<string>();
  for (const match of list) {
    const level = rank(match, text);
    if (level === null || seen.has(match.symbol)) continue;
    seen.add(match.symbol);
    groups[level].push(match);
  }
  return groups.flat().slice(0, limit);
}

/** Enter without choosing: "apple" opens AAPL, but anything that may be a symbol opens as typed. */
export function resolve(matches: Match[], text: string): string {
  const first = matches[0];
  const query = plain(text);
  const exact = matches.find((m) => rank(m, text) === 0);
  if (exact) return exact.symbol;
  if (first && (query.includes(" ") && !text.includes(".") || plain(first.name).split(" ")[0] === query)) return first.symbol;
  return text;
}

let loading: Promise<Match[]> | undefined;
export function companies(): Promise<Match[]> {
  loading ??= fetch(`${import.meta.env.BASE_URL}symbols.json`)
    .then((r) => { if (!r.ok) throw new Error("No list"); return r.json(); })
    .then((rows: [string, string, string][]) => rows.map(([symbol, name, exchange]) => ({ symbol, name, exchange })))
    .catch(() => { loading = undefined; return []; });
  return loading;
}

/** Symbols from free text: spaces, commas, tabs or the lines of a copied spreadsheet column. */
export const symbolList = (text: string): string[] =>
  [...new Set(text.toUpperCase().split(/[^A-Z0-9.^=-]+/).filter((s) => /[A-Z0-9]/.test(s)))];
