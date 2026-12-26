"use client";

import { EventCategory } from "@/lib/types";
import { Bookmark, Eye, Search, X } from "lucide-react";

const CATEGORIES: { value: EventCategory; label: string }[] = [
  { value: "ALL", label: "All Signals" },
  { value: "ORDER_WIN", label: "Order Wins" },
  { value: "CAPEX", label: "Capex" },
  { value: "ACQUISITION", label: "M&A / JV" },
  { value: "PROMOTER", label: "Promoter" },
  { value: "REGULATORY", label: "Regulatory" },
  { value: "EARNINGS", label: "Earnings" },
  { value: "CORPORATE_ACTION", label: "Corp Actions" },
];

interface FilterBarProps {
  searchQuery: string;
  onSearchChange: (q: string) => void;
  category: EventCategory;
  onCategoryChange: (c: EventCategory) => void;
  watchlistOnly: boolean;
  onWatchlistOnlyChange: (v: boolean) => void;
  watchlistCount: number;
  onOpenWatchlist: () => void;
  includeNoise: boolean;
  onIncludeNoiseChange: (v: boolean) => void;
}

export function FilterBar({
  searchQuery,
  onSearchChange,
  category,
  onCategoryChange,
  watchlistOnly,
  onWatchlistOnlyChange,
  watchlistCount,
  onOpenWatchlist,
  includeNoise,
  onIncludeNoiseChange,
}: FilterBarProps) {
  return (
    <div className="flex flex-col gap-3">
      {/* Search input */}
      <div className="relative">
        <Search className="w-4 h-4 text-slate-400 absolute left-3.5 top-1/2 -translate-y-1/2 pointer-events-none" />
        <input
          type="text"
          value={searchQuery}
          onChange={(e) => onSearchChange(e.target.value)}
          placeholder="Search by NSE ticker, company name, or keyword (e.g. PIIND, GST, resignation, order)..."
          className="w-full pl-10 pr-9 py-2.5 text-sm bg-white dark:bg-slate-900 text-slate-900 dark:text-slate-100 border border-slate-200 dark:border-slate-800 rounded-xl shadow-xs placeholder:text-slate-400 dark:placeholder:text-slate-500 focus:outline-none focus:ring-2 focus:ring-indigo-500/30 focus:border-indigo-500 transition"
        />
        {searchQuery && (
          <button
            type="button"
            onClick={() => onSearchChange("")}
            className="absolute right-3 top-1/2 -translate-y-1/2 p-0.5 rounded hover:bg-slate-100 dark:hover:bg-slate-800 text-slate-400 hover:text-slate-600 dark:hover:text-slate-200 cursor-pointer"
            aria-label="Clear search"
          >
            <X className="w-4 h-4" />
          </button>
        )}
      </div>

      <div className="flex flex-wrap items-center gap-2">
        {CATEGORIES.map((cat) => {
          const active = category === cat.value;
          return (
            <button
              key={cat.value}
              type="button"
              onClick={() => onCategoryChange(cat.value)}
              className={`px-3 py-1.5 rounded-full text-xs font-medium transition cursor-pointer ${
                active
                  ? "bg-slate-900 dark:bg-indigo-600 text-white shadow-xs"
                  : "bg-white dark:bg-slate-900 text-slate-600 dark:text-slate-300 border border-slate-200 dark:border-slate-800 hover:border-slate-300 dark:hover:border-slate-700 hover:text-slate-900 dark:hover:text-white"
              }`}
            >
              {cat.label}
            </button>
          );
        })}
      </div>

      <div className="flex flex-wrap items-center justify-between gap-3 pt-1">
        <div className="flex items-center gap-2">
          <div className="inline-flex rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-0.5 text-xs">
            <button
              type="button"
              onClick={() => onWatchlistOnlyChange(false)}
              className={`px-3 py-1 rounded-md font-medium transition cursor-pointer ${
                !watchlistOnly
                  ? "bg-slate-900 dark:bg-indigo-600 text-white"
                  : "text-slate-600 dark:text-slate-300 hover:text-slate-900 dark:hover:text-white"
              }`}
            >
              All NSE
            </button>
            <button
              type="button"
              onClick={() => onWatchlistOnlyChange(true)}
              className={`px-3 py-1 rounded-md font-medium transition cursor-pointer ${
                watchlistOnly
                  ? "bg-slate-900 dark:bg-indigo-600 text-white"
                  : "text-slate-600 dark:text-slate-300 hover:text-slate-900 dark:hover:text-white"
              }`}
            >
              My Watchlist ({watchlistCount})
            </button>
          </div>

          <button
            type="button"
            onClick={onOpenWatchlist}
            className="inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 hover:bg-slate-50 dark:hover:bg-slate-800 text-xs font-medium text-slate-700 dark:text-slate-200 cursor-pointer"
          >
            <Bookmark className="w-3.5 h-3.5 text-indigo-600 dark:text-indigo-400" />
            Edit Watchlist
          </button>
        </div>

        <label className="inline-flex items-center gap-2 text-xs text-slate-600 dark:text-slate-400 cursor-pointer select-none">
          <input
            type="checkbox"
            checked={includeNoise}
            onChange={(e) => onIncludeNoiseChange(e.target.checked)}
            className="rounded border-slate-300 dark:border-slate-700 text-slate-900 dark:text-indigo-500 focus:ring-slate-900"
          />
          <Eye className="w-3.5 h-3.5 text-slate-400" />
          Show hidden compliance noise
        </label>
      </div>
    </div>
  );
}
