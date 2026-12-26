"use client";

import { useCallback, useEffect, useState } from "react";
import { fetchFeed, fetchTodayStats } from "@/lib/api";
import { EventCategory, SignalCard as SignalCardType, TodayStats } from "@/lib/types";
import { loadWatchlist, saveWatchlist } from "@/lib/watchlist";
import { StatBar } from "@/components/StatBar";
import { FilterBar } from "@/components/FilterBar";
import { SignalCard } from "@/components/SignalCard";
import { EvidenceDrawer } from "@/components/EvidenceDrawer";
import { WatchlistModal } from "@/components/WatchlistModal";
import { ThemeToggle } from "@/components/ThemeToggle";
import { Sparkles } from "lucide-react";

export default function HomePage() {
  const [items, setItems] = useState<SignalCardType[]>([]);
  const [stats, setStats] = useState<TodayStats | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [searchQuery, setSearchQuery] = useState("");
  const [debouncedQuery, setDebouncedQuery] = useState("");
  const [category, setCategory] = useState<EventCategory>("ALL");
  const [watchlistOnly, setWatchlistOnly] = useState(false);
  const [includeNoise, setIncludeNoise] = useState(false);
  const [watchlist, setWatchlist] = useState<string[]>([]);

  const [selectedCard, setSelectedCard] = useState<SignalCardType | null>(null);
  const [watchlistOpen, setWatchlistOpen] = useState(false);

  useEffect(() => {
    setWatchlist(loadWatchlist());
  }, []);

  useEffect(() => {
    const timer = setTimeout(() => setDebouncedQuery(searchQuery), 250);
    return () => clearTimeout(timer);
  }, [searchQuery]);

  const loadData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [feedRes, statsRes] = await Promise.all([
        fetchFeed({
          q: debouncedQuery,
          category,
          includeNoise,
          symbols: watchlistOnly ? watchlist : undefined,
          limit: 40,
        }),
        fetchTodayStats(),
      ]);
      setItems(feedRes.items);
      setStats(statsRes);
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Could not reach backend API. Make sure FastAPI is running on port 8000."
      );
    } finally {
      setLoading(false);
    }
  }, [debouncedQuery, category, includeNoise, watchlistOnly, watchlist]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const handleSaveWatchlist = (next: string[]) => {
    setWatchlist(saveWatchlist(next));
  };

  const handleToggleWatchlist = (symbol: string) => {
    const exists = watchlist.includes(symbol);
    const next = exists
      ? watchlist.filter((s) => s !== symbol)
      : [...watchlist, symbol];
    handleSaveWatchlist(next);
  };

  return (
    <main className="max-w-5xl mx-auto px-4 py-8 space-y-6">
      {/* Header */}
      <header className="space-y-1.5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-indigo-50 dark:bg-indigo-950/60 text-indigo-700 dark:text-indigo-300 text-xs font-semibold border border-indigo-100 dark:border-indigo-800/80">
            <Sparkles className="w-3.5 h-3.5" />
            Powered by Official NSE MCP
          </div>
          <div className="flex items-center gap-3">
            <a
              href="https://github.com/chinmaycodesheavy/nse-signal-screener"
              target="_blank"
              rel="noreferrer"
              className="text-xs font-medium text-slate-500 dark:text-slate-400 hover:text-indigo-600 dark:hover:text-indigo-400 transition"
            >
              Built by <span className="font-semibold text-slate-800 dark:text-slate-200">Chinmay Anand</span> ↗
            </a>
            <ThemeToggle />
          </div>
        </div>
        <h1 className="text-2xl sm:text-3xl font-extrabold tracking-tight text-slate-900 dark:text-slate-50">
          NSE Filing Signal vs. Noise Screener
        </h1>
        <p className="text-sm text-slate-600 dark:text-slate-400 max-w-2xl">
          Filters routine compliance spam from NSE corporate announcements, extracts structured
          facts with verbatim PDF citations, and pairs every signal with live &amp; historical
          market context.
        </p>
      </header>

      {/* Top Stat Bar */}
      <StatBar stats={stats} loading={loading} onRefresh={loadData} />

      {/* Filters */}
      <FilterBar
        searchQuery={searchQuery}
        onSearchChange={setSearchQuery}
        category={category}
        onCategoryChange={setCategory}
        watchlistOnly={watchlistOnly}
        onWatchlistOnlyChange={setWatchlistOnly}
        watchlistCount={watchlist.length}
        onOpenWatchlist={() => setWatchlistOpen(true)}
        includeNoise={includeNoise}
        onIncludeNoiseChange={setIncludeNoise}
      />

      {/* Feed Content */}
      {error ? (
        <div className="rounded-xl border border-rose-200 dark:border-rose-900/60 bg-rose-50 dark:bg-rose-950/40 p-5 text-sm text-rose-700 dark:text-rose-300">
          <p className="font-semibold">Unable to load filings</p>
          <p className="text-xs mt-1 text-rose-600 dark:text-rose-400">{error}</p>
        </div>
      ) : loading && items.length === 0 ? (
        <div className="space-y-3">
          {[1, 2, 3].map((n) => (
            <div
              key={n}
              className="h-36 rounded-xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 animate-pulse"
            />
          ))}
        </div>
      ) : watchlistOnly && watchlist.length === 0 ? (
        <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-8 text-center space-y-3">
          <p className="text-sm font-semibold text-slate-800 dark:text-slate-100">Your watchlist is empty</p>
          <p className="text-xs text-slate-500 dark:text-slate-400">
            Add NSE tickers to filter the feed down to only the companies you track.
          </p>
          <button
            type="button"
            onClick={() => setWatchlistOpen(true)}
            className="px-4 py-2 rounded-lg bg-slate-900 dark:bg-indigo-600 text-white text-xs font-semibold hover:bg-slate-800 dark:hover:bg-indigo-500 cursor-pointer"
          >
            Add Tickers
          </button>
        </div>
      ) : items.length === 0 ? (
        <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-8 text-center space-y-2">
          <p className="text-sm font-semibold text-slate-800 dark:text-slate-100">No matching filings found</p>
          <p className="text-xs text-slate-500 dark:text-slate-400">
            Try switching categories or enabling &ldquo;Show hidden compliance noise&rdquo; to inspect
            filtered filings.
          </p>
        </div>
      ) : (
        <section className="space-y-3">
          {items.map((card) => (
            <SignalCard
              key={card.id}
              card={card}
              inWatchlist={watchlist.includes(card.symbol)}
              onToggleWatchlist={handleToggleWatchlist}
              onSelect={setSelectedCard}
            />
          ))}
        </section>
      )}

      {/* Drawers & Modals */}
      <EvidenceDrawer card={selectedCard} onClose={() => setSelectedCard(null)} />
      <WatchlistModal
        open={watchlistOpen}
        symbols={watchlist}
        onClose={() => setWatchlistOpen(false)}
        onSave={handleSaveWatchlist}
      />
    </main>
  );
}
