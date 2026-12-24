const KEY = "analystick:recent";

export function recentSymbols(): string[] {
  try {
    const list = JSON.parse(localStorage.getItem(KEY) ?? "[]");
    return Array.isArray(list) ? list.filter((s) => typeof s === "string").slice(0, 8) : [];
  } catch { return []; }
}
export function remember(symbol: string) {
  try { localStorage.setItem(KEY, JSON.stringify([symbol, ...recentSymbols().filter((s) => s !== symbol)].slice(0, 8))); } catch { /* storage is optional */ }
}
