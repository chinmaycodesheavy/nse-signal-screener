"use client";

import { useEffect, useState } from "react";
import { fetchFilingDetail } from "@/lib/api";
import { FilingDetail, SignalCard } from "@/lib/types";
import { PriceChart } from "./PriceChart";
import {
  AlertTriangle,
  CheckCircle2,
  ExternalLink,
  FileText,
  X,
} from "lucide-react";

interface EvidenceDrawerProps {
  card: SignalCard | null;
  onClose: () => void;
}

export function EvidenceDrawer({ card, onClose }: EvidenceDrawerProps) {
  const [detail, setDetail] = useState<FilingDetail | null>(null);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    if (!card) {
      setDetail(null);
      return;
    }
    let cancelled = false;
    setLoading(true);
    fetchFilingDetail(card.id)
      .then((res) => {
        if (!cancelled) setDetail(res);
      })
      .catch(() => {
        if (!cancelled) setDetail(null);
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [card]);

  if (!card) return null;

  const active = detail ?? card;
  const ex = active.extraction;
  const mc = active.market_context;

  return (
    <div className="fixed inset-0 z-50 flex justify-end bg-slate-900/40 backdrop-blur-[1px]">
      <div className="w-full max-w-xl bg-white h-full overflow-y-auto shadow-2xl border-l border-slate-200 flex flex-col">
        {/* Top bar */}
        <div className="sticky top-0 bg-white/95 backdrop-blur border-b border-slate-200 px-5 py-4 flex items-start justify-between gap-3 z-10">
          <div>
            <div className="flex items-center gap-2 text-xs font-semibold text-indigo-600">
              <span>{active.symbol}</span>
              <span className="text-slate-300">·</span>
              <span>{active.event_category.replace("_", " ")}</span>
            </div>
            <h2 className="text-base font-bold text-slate-900 mt-0.5">
              {active.company_name}
            </h2>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="p-1.5 rounded-lg hover:bg-slate-100 text-slate-500 cursor-pointer"
            aria-label="Close drawer"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        {/* Body */}
        <div className="p-5 space-y-6 flex-1">
          {/* Headline & Official PDF button */}
          <div className="space-y-3">
            <p className="text-sm font-semibold text-slate-800 leading-relaxed">
              {ex?.headline ?? active.raw_subject}
            </p>
            {active.pdf_url && (
              <a
                href={active.pdf_url}
                target="_blank"
                rel="noreferrer"
                className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg bg-slate-900 text-white text-xs font-semibold hover:bg-slate-800 transition"
              >
                <FileText className="w-3.5 h-3.5" />
                Open Official NSE PDF
                <ExternalLink className="w-3.5 h-3.5" />
              </a>
            )}
          </div>

          {/* Verbatim PDF Evidence Quote */}
          {ex?.evidence_quote && (
            <section className="space-y-2">
              <div className="flex items-center justify-between">
                <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-500">
                  Verbatim Filing Quote
                </h3>
                {active.quote_verified && (
                  <span className="inline-flex items-center gap-1 text-[11px] font-medium text-emerald-700">
                    <CheckCircle2 className="w-3.5 h-3.5" />
                    Verified in PDF{ex.evidence_page ? ` (Page ${ex.evidence_page})` : ""}
                  </span>
                )}
              </div>
              <blockquote className="border-l-4 border-indigo-500 bg-indigo-50/50 rounded-r-lg p-3.5 text-xs text-slate-700 leading-relaxed italic">
                &ldquo;{ex.evidence_quote}&rdquo;
              </blockquote>
            </section>
          )}

          {/* Key Takeaways & Watch-outs */}
          {ex && (
            <section className="grid grid-cols-1 gap-3">
              {ex.bullish_points.length > 0 && (
                <div className="rounded-lg border border-emerald-100 bg-emerald-50/40 p-3.5">
                  <h4 className="text-xs font-semibold text-emerald-800 mb-1.5">
                    Key Disclosure Facts
                  </h4>
                  <ul className="list-disc list-inside space-y-1 text-xs text-slate-700">
                    {ex.bullish_points.map((pt, i) => (
                      <li key={i}>{pt}</li>
                    ))}
                  </ul>
                </div>
              )}
              {ex.watchout_points.length > 0 && (
                <div className="rounded-lg border border-amber-100 bg-amber-50/50 p-3.5">
                  <h4 className="text-xs font-semibold text-amber-800 mb-1.5 inline-flex items-center gap-1">
                    <AlertTriangle className="w-3.5 h-3.5" />
                    Watch-outs / Caveats
                  </h4>
                  <ul className="list-disc list-inside space-y-1 text-xs text-slate-700">
                    {ex.watchout_points.map((pt, i) => (
                      <li key={i}>{pt}</li>
                    ))}
                  </ul>
                </div>
              )}
            </section>
          )}

          {/* 3-Month Price Chart */}
          <section className="space-y-2">
            <div className="flex items-center justify-between">
              <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-500">
                3-Month EOD Price Context (NSE Bhavcopy MCP)
              </h3>
              {mc?.fifty_two_week_high && mc?.fifty_two_week_low && (
                <span className="text-[11px] text-slate-400 tabular-nums">
                  52W: ₹{mc.fifty_two_week_low} – ₹{mc.fifty_two_week_high}
                </span>
              )}
            </div>
            {loading ? (
              <div className="h-52 rounded-lg bg-slate-100 animate-pulse" />
            ) : (
              <PriceChart candles={detail?.price_history ?? []} />
            )}
          </section>

          {/* Past Precedent Table */}
          {mc?.precedent_summary && mc.precedent_summary.events.length > 0 && (
            <section className="space-y-2">
              <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-500">
                Historical Precedent (Same Event Category)
              </h3>
              <div className="overflow-x-auto border border-slate-200 rounded-lg">
                <table className="w-full text-xs text-left">
                  <thead className="bg-slate-50 text-slate-500 border-b border-slate-200">
                    <tr>
                      <th className="py-2 px-3 font-medium">Date</th>
                      <th className="py-2 px-3 font-medium">Headline</th>
                      <th className="py-2 px-3 font-medium text-right">+1D</th>
                      <th className="py-2 px-3 font-medium text-right">+5D</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {mc.precedent_summary.events.map((ev) => (
                      <tr key={ev.filing_id}>
                        <td className="py-2 px-3 whitespace-nowrap text-slate-500 tabular-nums">
                          {ev.announced_date}
                        </td>
                        <td className="py-2 px-3 text-slate-700">{ev.headline}</td>
                        <td className="py-2 px-3 text-right font-medium tabular-nums">
                          {ev.return_1d_pct !== null ? `${ev.return_1d_pct > 0 ? "+" : ""}${ev.return_1d_pct}%` : "—"}
                        </td>
                        <td className="py-2 px-3 text-right font-medium tabular-nums">
                          {ev.return_5d_pct !== null ? `${ev.return_5d_pct > 0 ? "+" : ""}${ev.return_5d_pct}%` : "—"}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>
          )}
        </div>
      </div>
    </div>
  );
}
