import { useSyncExternalStore } from "react";

const KEY = "analystick:token";
const listeners = new Set<() => void>();

export const token = (): string | null => { try { return localStorage.getItem(KEY); } catch { return null; } };
export function setToken(value: string | null) {
  try { if (value) localStorage.setItem(KEY, value); else localStorage.removeItem(KEY); } catch { /* storage is blocked */ }
  listeners.forEach((tell) => tell());
}
function subscribe(tell: () => void) {
  listeners.add(tell);
  window.addEventListener("storage", tell); // logging out in one tab logs out the others
  return () => { listeners.delete(tell); window.removeEventListener("storage", tell); };
}
export const useLoggedIn = () => useSyncExternalStore(subscribe, () => token() !== null);
