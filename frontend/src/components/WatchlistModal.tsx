"use client";

import { useState } from "react";
import { Plus, X } from "lucide-react";

interface WatchlistModalProps {
  open: boolean;
  symbols: string[];
  onClose: () => void;
  onSave: (symbols: string[]) => void;
}

export function WatchlistModal({
  open,
  symbols,
  onClose,
  onSave,
}: WatchlistModalProps) {
  const [input, setInput] = useState("");

  if (!open) return null;

  const handleAdd = (e: React.FormEvent) => {
    e.preventDefault();
    const parts = input
      .split(/[\s,]+/)
      .map((s) => s.trim().toUpperCase())
      .filter(Boolean);
    if (parts.length > 0) {
      onSave([...symbols, ...parts]);
      setInput("");
    }
  };

  const handleRemove = (sym: string) => {
    onSave(symbols.filter((s) => s !== sym));
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4">
      <div className="bg-white dark:bg-slate-900 rounded-xl border border-slate-200 dark:border-slate-800 shadow-xl w-full max-w-md p-5 space-y-4">
        <div className="flex items-center justify-between">
          <div>
            <h2 className="text-base font-bold text-slate-900 dark:text-slate-100">My NSE Watchlist</h2>
            <p className="text-xs text-slate-500 dark:text-slate-400">
              Saved locally in your browser — no login required.
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="p-1 rounded-lg hover:bg-slate-100 dark:hover:bg-slate-800 text-slate-500 dark:text-slate-400 cursor-pointer"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        <form onSubmit={handleAdd} className="flex gap-2">
          <input
            type="text"
            value={input}
            onChange={(e) => setInput(e.target.value)}
            placeholder="Add tickers (e.g. RELIANCE, KEC, INFY)"
            className="flex-1 px-3 py-2 text-xs rounded-lg bg-white dark:bg-slate-950 text-slate-900 dark:text-slate-100 border border-slate-300 dark:border-slate-700 focus:outline-none focus:ring-2 focus:ring-indigo-500 uppercase"
          />
          <button
            type="submit"
            className="inline-flex items-center gap-1 px-3 py-2 rounded-lg bg-slate-900 dark:bg-indigo-600 text-white text-xs font-semibold hover:bg-slate-800 dark:hover:bg-indigo-500 cursor-pointer"
          >
            <Plus className="w-3.5 h-3.5" />
            Add
          </button>
        </form>

        <div className="flex flex-wrap gap-2 min-h-12">
          {symbols.length === 0 ? (
            <p className="text-xs text-slate-400 dark:text-slate-500">
              No symbols added yet. Add tickers above or click &ldquo;Watchlist&rdquo; on any card.
            </p>
          ) : (
            symbols.map((sym) => (
              <span
                key={sym}
                className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full bg-indigo-50 dark:bg-indigo-950/60 text-indigo-700 dark:text-indigo-300 text-xs font-semibold border border-indigo-200 dark:border-indigo-800"
              >
                {sym}
                <button
                  type="button"
                  onClick={() => handleRemove(sym)}
                  className="hover:text-rose-600 dark:hover:text-rose-400 cursor-pointer"
                >
                  <X className="w-3 h-3" />
                </button>
              </span>
            ))
          )}
        </div>
      </div>
    </div>
  );
}
