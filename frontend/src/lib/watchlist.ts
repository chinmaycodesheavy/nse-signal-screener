const STORAGE_KEY = "nse_screener_watchlist_v1";

export function loadWatchlist(): string[] {
  if (typeof window === "undefined") return [];
  try {
    const raw = window.localStorage.getItem(STORAGE_KEY);
    if (!raw) return [];
    const parsed = JSON.parse(raw);
    if (!Array.isArray(parsed)) return [];
    return parsed
      .map((s) => String(s).trim().toUpperCase())
      .filter(Boolean);
  } catch {
    return [];
  }
}

export function saveWatchlist(symbols: string[]): string[] {
  const unique = Array.from(
    new Set(symbols.map((s) => s.trim().toUpperCase()).filter(Boolean))
  );
  if (typeof window !== "undefined") {
    window.localStorage.setItem(STORAGE_KEY, JSON.stringify(unique));
  }
  return unique;
}
