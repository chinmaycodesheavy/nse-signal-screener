"use client";

import { SignalCard as SignalCardType } from "@/lib/types";
import {
  ArrowRight,
  Bookmark,
  BookmarkCheck,
  CheckCircle2,
  TrendingDown,
  TrendingUp,
} from "lucide-react";

const CATEGORY_STYLES: Record<string, string> = {
  ORDER_WIN: "bg-emerald-50 text-emerald-700 border-emerald-200",
  CAPEX: "bg-blue-50 text-blue-700 border-blue-200",
  ACQUISITION: "bg-purple-50 text-purple-700 border-purple-200",
  PROMOTER: "bg-amber-50 text-amber-800 border-amber-200",
  REGULATORY: "bg-rose-50 text-rose-700 border-rose-200",
  EARNINGS: "bg-indigo-50 text-indigo-700 border-indigo-200",
  CORPORATE_ACTION: "bg-cyan-50 text-cyan-700 border-cyan-200",
  OTHER: "bg-slate-100 text-slate-600 border-slate-200",
};

interface SignalCardProps {
  card: SignalCardType;
  inWatchlist: boolean;
  onToggleWatchlist: (symbol: string) => void;
  onSelect: (card: SignalCardType) => void;
}

function formatIST(iso: string): string {
  try {
    return new Date(iso).toLocaleString("en-IN", {
      timeZone: "Asia/Kolkata",
      day: "2-digit",
      month: "short",
      hour: "2-digit",
      minute: "2-digit",
    });
  } catch {
    return iso;
  }
}

export function SignalCard({
  card,
  inWatchlist,
  onToggleWatchlist,
  onSelect,
}: SignalCardProps) {
  const mc = card.market_context;
  const ex = card.extraction;
  const catStyle = CATEGORY_STYLES[card.event_category] ?? CATEGORY_STYLES.OTHER;
  const isUp = (mc?.day_change_pct ?? 0) >= 0;

  if (!card.is_signal) {
    return (
      <div className="bg-slate-100/80 border border-dashed border-slate-300 rounded-xl p-4 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2 opacity-80">
        <div>
          <div className="flex items-center gap-2 text-xs">
            <span className="px-2 py-0.5 rounded bg-slate-200 text-slate-600 font-semibold">
              NOISE HIDDEN
            </span>
            <span className="font-semibold text-slate-700">{card.symbol}</span>
            <span className="text-slate-400">·</span>
            <span className="text-slate-500">{formatIST(card.announced_at)} IST</span>
          </div>
          <p className="text-sm text-slate-600 mt-1 line-clamp-1">{card.raw_subject}</p>
          {card.noise_reason && (
            <p className="text-xs text-slate-400 mt-0.5">Reason: {card.noise_reason}</p>
          )}
        </div>
        {card.pdf_url && (
          <a
            href={card.pdf_url}
            target="_blank"
            rel="noreferrer"
            className="text-xs text-slate-500 hover:text-slate-800 underline shrink-0"
          >
            PDF ↗
          </a>
        )}
      </div>
    );
  }

  return (
    <article className="bg-white border border-slate-200 hover:border-slate-300 rounded-xl p-5 shadow-xs hover:shadow-sm transition flex flex-col gap-3">
      {/* Header row */}
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-2">
          <span className={`px-2.5 py-0.5 rounded-full text-[11px] font-semibold border ${catStyle}`}>
            {card.event_category.replace("_", " ")}
          </span>
          {card.impact_level === "HIGH" && (
            <span className="px-2 py-0.5 rounded-full text-[11px] font-semibold bg-slate-900 text-white">
              HIGH IMPACT
            </span>
          )}
          {card.quote_verified && (
            <span className="inline-flex items-center gap-1 text-[11px] text-emerald-700 font-medium">
              <CheckCircle2 className="w-3.5 h-3.5" />
              PDF Verified
            </span>
          )}
        </div>
        <span className="text-xs text-slate-400 tabular-nums">
          {formatIST(card.announced_at)} IST
        </span>
      </div>

      {/* Company + Live NSE MCP Price Row */}
      <div className="flex flex-col sm:flex-row sm:items-baseline sm:justify-between gap-2">
        <div>
          <h2 className="text-base font-bold text-slate-900">
            {card.company_name}{" "}
            <span className="text-sm font-semibold text-indigo-600">({card.symbol})</span>
          </h2>
          <p className="text-sm text-slate-700 mt-1 font-medium leading-snug">
            {ex?.headline ?? card.raw_subject}
          </p>
        </div>

        {mc && mc.ltp !== null ? (
          <div className="flex items-center sm:flex-col sm:items-end gap-2 sm:gap-0.5 shrink-0">
            <div className="text-base font-bold text-slate-900 tabular-nums">
              ₹{mc.ltp.toLocaleString("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}
            </div>
            <div className="flex items-center gap-1.5 text-xs font-medium tabular-nums">
              <span
                className={`inline-flex items-center gap-0.5 ${
                  isUp ? "text-emerald-600" : "text-rose-600"
                }`}
              >
                {isUp ? <TrendingUp className="w-3.5 h-3.5" /> : <TrendingDown className="w-3.5 h-3.5" />}
                {isUp ? "+" : ""}
                {mc.day_change_pct?.toFixed(2)}%
              </span>
              {mc.volume_multiple_20d !== null && (
                <span className="text-slate-400">
                  ·{" "}
                  <strong
                    className={
                      mc.volume_multiple_20d >= 2 ? "text-amber-600" : "text-slate-600"
                    }
                  >
                    {mc.volume_multiple_20d.toFixed(1)}x vol
                  </strong>
                </span>
              )}
            </div>
          </div>
        ) : (
          <span className="text-xs text-slate-400 italic shrink-0">
            Market context pending
          </span>
        )}
      </div>

      {/* Extracted Facts & Technicals */}
      <div className="bg-slate-50 rounded-lg p-3 text-xs text-slate-600 space-y-1.5 border border-slate-100">
        {(ex?.deal_value_cr || ex?.counterparty || ex?.timeline) && (
          <div className="flex flex-wrap gap-x-4 gap-y-1 text-slate-700">
            {ex.deal_value_cr !== null && (
              <span>
                <strong>Deal Size:</strong> ₹{ex.deal_value_cr.toLocaleString("en-IN")} Cr
              </span>
            )}
            {ex.timeline && (
              <span>
                <strong>Timeline:</strong> {ex.timeline}
              </span>
            )}
            {ex.counterparty && (
              <span>
                <strong>Counterparty:</strong> {ex.counterparty}
              </span>
            )}
          </div>
        )}

        {mc && (
          <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
            <span className="font-semibold text-slate-500">NSE MCP Technicals:</span>
            {mc.pct_from_52w_high !== null && (
              <span>{Math.abs(mc.pct_from_52w_high).toFixed(1)}% below 52W High</span>
            )}
            {mc.above_50_dma !== null && (
              <span className={mc.above_50_dma ? "text-emerald-700" : "text-rose-600"}>
                · {mc.above_50_dma ? "Above" : "Below"} 50 DMA
              </span>
            )}
            {mc.above_200_dma !== null && (
              <span className={mc.above_200_dma ? "text-emerald-700" : "text-rose-600"}>
                · {mc.above_200_dma ? "Above" : "Below"} 200 DMA
              </span>
            )}
          </div>
        )}

        {mc?.precedent_summary && mc.precedent_summary.count > 0 && (
          <div>
            <span className="font-semibold text-slate-500">Past Precedent:</span>{" "}
            Avg{" "}
            <strong>
              {mc.precedent_summary.avg_1d_pct !== null
                ? `${mc.precedent_summary.avg_1d_pct >= 0 ? "+" : ""}${mc.precedent_summary.avg_1d_pct}%`
                : "N/A"}{" "}
              (1D)
            </strong>
            ,{" "}
            <strong>
              {mc.precedent_summary.avg_5d_pct !== null
                ? `${mc.precedent_summary.avg_5d_pct >= 0 ? "+" : ""}${mc.precedent_summary.avg_5d_pct}%`
                : "N/A"}{" "}
              (5D)
            </strong>{" "}
            across {mc.precedent_summary.count} prior similar filing(s)
          </div>
        )}
      </div>

      {/* Footer Actions */}
      <div className="flex items-center justify-between pt-1">
        <button
          type="button"
          onClick={() => onSelect(card)}
          className="inline-flex items-center gap-1.5 text-xs font-semibold text-indigo-600 hover:text-indigo-800 cursor-pointer"
        >
          View PDF Evidence &amp; 3M Chart
          <ArrowRight className="w-3.5 h-3.5" />
        </button>

        <button
          type="button"
          onClick={() => onToggleWatchlist(card.symbol)}
          className={`inline-flex items-center gap-1 px-2.5 py-1 rounded-lg text-xs font-medium border transition cursor-pointer ${
            inWatchlist
              ? "bg-indigo-50 text-indigo-700 border-indigo-200"
              : "bg-white text-slate-600 border-slate-200 hover:bg-slate-50"
          }`}
        >
          {inWatchlist ? (
            <>
              <BookmarkCheck className="w-3.5 h-3.5" />
              Watching
            </>
          ) : (
            <>
              <Bookmark className="w-3.5 h-3.5" />
              Watchlist
            </>
          )}
        </button>
      </div>
    </article>
  );
}
