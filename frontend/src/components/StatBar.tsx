"use client";

import { TodayStats } from "@/lib/types";
import { Activity, EyeOff, Radio, RefreshCw } from "lucide-react";

interface StatBarProps {
  stats: TodayStats | null;
  loading: boolean;
  onRefresh: () => void;
}

function formatRelativeTime(iso: string | null): string {
  if (!iso) return "Not synced yet";
  const diffMs = Date.now() - new Date(iso).getTime();
  const mins = Math.max(0, Math.floor(diffMs / 60000));
  if (mins < 1) return "Just now";
  if (mins < 60) return `${mins}m ago`;
  const hrs = Math.floor(mins / 60);
  if (hrs < 24) return `${hrs}h ago`;
  return `${Math.floor(hrs / 24)}d ago`;
}

export function StatBar({ stats, loading, onRefresh }: StatBarProps) {
  return (
    <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-4 shadow-xs flex flex-col md:flex-row md:items-center md:justify-between gap-4">
      <div className="flex flex-wrap items-center gap-3 sm:gap-6">
        <div className="flex items-center gap-2">
          <Activity className="w-4 h-4 text-slate-400" />
          <span className="text-xs uppercase tracking-wide text-slate-500 dark:text-slate-400 font-medium">
            Scanned
          </span>
          <span className="text-lg font-semibold text-slate-900 dark:text-slate-100 tabular-nums">
            {stats ? stats.scanned_today : "—"}
          </span>
        </div>

        <span className="text-slate-300 dark:text-slate-700 hidden sm:inline">→</span>

        <div className="flex items-center gap-2">
          <EyeOff className="w-4 h-4 text-slate-400" />
          <span className="text-xs uppercase tracking-wide text-slate-500 dark:text-slate-400 font-medium">
            Noise Hidden
          </span>
          <span className="text-lg font-semibold text-slate-600 dark:text-slate-300 tabular-nums">
            {stats ? stats.noise_hidden_today : "—"}
          </span>
        </div>

        <span className="text-slate-300 dark:text-slate-700 hidden sm:inline">→</span>

        <div className="flex items-center gap-2">
          <Radio className="w-4 h-4 text-emerald-600 dark:text-emerald-400" />
          <span className="text-xs uppercase tracking-wide text-emerald-700 dark:text-emerald-400 font-semibold">
            High-Signal
          </span>
          <span className="text-lg font-bold text-emerald-700 dark:text-emerald-400 tabular-nums">
            {stats ? stats.signals_today : "—"}
          </span>
        </div>
      </div>

      <div className="flex items-center gap-3 text-xs text-slate-500 dark:text-slate-400">
        <span>
          Updated:{" "}
          <strong className="text-slate-700 dark:text-slate-200 font-medium">
            {formatRelativeTime(stats?.last_updated_at ?? null)}
          </strong>
        </span>
        <button
          type="button"
          onClick={onRefresh}
          disabled={loading}
          className="inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg border border-slate-200 dark:border-slate-700 hover:bg-slate-50 dark:hover:bg-slate-800 text-slate-700 dark:text-slate-200 font-medium transition disabled:opacity-50 cursor-pointer"
        >
          <RefreshCw className={`w-3.5 h-3.5 ${loading ? "animate-spin" : ""}`} />
          Refresh
        </button>
      </div>
    </div>
  );
}
