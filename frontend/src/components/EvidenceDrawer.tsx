"use client";

import { useEffect, useState } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { askFilingAgent, fetchFilingDetail, getFilingPdfUrl } from "@/lib/api";
import { FilingAskResponse, FilingDetail, SignalCard } from "@/lib/types";
import { PriceChart } from "./PriceChart";
import {
  Bot,
  CheckCircle2,
  ExternalLink,
  FileText,
  Loader2,
  Send,
  Wrench,
  X,
} from "lucide-react";

const STARTER_QUESTIONS = [
  "Compare 6M performance vs Nifty 50 and check recent corporate actions",
  "Analyze volatility, 20D volume trend, and current India VIX market mood",
  "Check 52-week high/low range and whether any split/bonus distorts it",
];

interface EvidenceDrawerProps {
  card: SignalCard | null;
  onClose: () => void;
}

export function EvidenceDrawer({ card, onClose }: EvidenceDrawerProps) {
  const [detail, setDetail] = useState<FilingDetail | null>(null);
  const [loading, setLoading] = useState(false);

  const [question, setQuestion] = useState("");
  const [asking, setAsking] = useState(false);
  const [askError, setAskError] = useState<string | null>(null);
  const [askResult, setAskResult] = useState<FilingAskResponse | null>(null);

  useEffect(() => {
    setQuestion("");
    setAskError(null);
    setAskResult(null);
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

  const handleAsk = async (promptText: string) => {
    const trimmed = promptText.trim();
    if (!trimmed || asking) return;
    setQuestion(trimmed);
    setAsking(true);
    setAskError(null);
    try {
      const res = await askFilingAgent(active.id, trimmed);
      setAskResult(res);
    } catch (err) {
      setAskError(
        err instanceof Error ? err.message : "Could not reach NSE MCP agent."
      );
    } finally {
      setAsking(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex justify-end bg-slate-900/50 backdrop-blur-[1px]">
      <div className="w-full max-w-xl bg-white dark:bg-slate-900 h-full overflow-y-auto shadow-2xl border-l border-slate-200 dark:border-slate-800 flex flex-col">
        {/* Top bar */}
        <div className="sticky top-0 bg-white/95 dark:bg-slate-900/95 backdrop-blur border-b border-slate-200 dark:border-slate-800 px-5 py-4 flex items-start justify-between gap-3 z-10">
          <div>
            <div className="flex items-center gap-2 text-xs font-semibold text-indigo-600 dark:text-indigo-400">
              <span>{active.symbol}</span>
              <span className="text-slate-300 dark:text-slate-700">·</span>
              <span>{active.event_category.replace("_", " ")}</span>
              {active.pdf_truncated && (
                <span className="px-2 py-0.5 rounded-full bg-amber-50 dark:bg-amber-950/60 text-amber-800 dark:text-amber-300 border border-amber-200 dark:border-amber-800 text-[10px] font-medium">
                  Smart-Ranked Top 10 Pages
                </span>
              )}
            </div>
            <h2 className="text-base font-bold text-slate-900 dark:text-slate-50 mt-0.5">
              {active.company_name}
            </h2>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="p-1.5 rounded-lg hover:bg-slate-100 dark:hover:bg-slate-800 text-slate-500 dark:text-slate-400 cursor-pointer"
            aria-label="Close drawer"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        {/* Body */}
        <div className="p-5 space-y-6 flex-1">
          {/* Headline & Official PDF button */}
          <div className="space-y-3">
            <p className="text-sm font-semibold text-slate-800 dark:text-slate-100 leading-relaxed">
              {ex?.headline ?? active.raw_subject}
            </p>
            {active.pdf_url && (
              <a
                href={getFilingPdfUrl(active.id)}
                target="_blank"
                rel="noreferrer"
                className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg bg-slate-900 dark:bg-slate-100 text-white dark:text-slate-900 text-xs font-semibold hover:bg-slate-800 dark:hover:bg-slate-200 transition"
              >
                <FileText className="w-3.5 h-3.5" />
                Open Official NSE PDF
                <ExternalLink className="w-3.5 h-3.5" />
              </a>
            )}
          </div>

          {/* Agentic NSE MCP Deep Dive */}
          <section className="rounded-xl border border-indigo-200 dark:border-indigo-900/80 bg-indigo-50/40 dark:bg-indigo-950/30 p-4 space-y-3">
            <div className="flex items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <Bot className="w-4 h-4 text-indigo-600 dark:text-indigo-400" />
                <h3 className="text-xs font-bold uppercase tracking-wide text-indigo-900 dark:text-indigo-200">
                  Live NSE MCP Agent Deep Dive
                </h3>
              </div>
              <span className="text-[10px] font-medium text-indigo-600 dark:text-indigo-300 bg-white dark:bg-slate-900 px-2 py-0.5 rounded-full border border-indigo-100 dark:border-indigo-800">
                10 Live NSE Tools
              </span>
            </div>

            <div className="flex flex-wrap gap-1.5">
              {STARTER_QUESTIONS.map((q) => (
                <button
                  key={q}
                  type="button"
                  disabled={asking}
                  onClick={() => handleAsk(q)}
                  className="text-left text-[11px] px-2.5 py-1.5 rounded-lg bg-white dark:bg-slate-900 hover:bg-indigo-50 dark:hover:bg-indigo-950/60 text-slate-700 dark:text-slate-200 border border-indigo-100 dark:border-indigo-900/70 transition disabled:opacity-50 cursor-pointer"
                >
                  {q}
                </button>
              ))}
            </div>

            <form
              onSubmit={(e) => {
                e.preventDefault();
                handleAsk(question);
              }}
              className="flex gap-2"
            >
              <input
                type="text"
                value={question}
                onChange={(e) => setQuestion(e.target.value)}
                placeholder={`Ask NSE MCP anything about ${active.symbol}...`}
                className="flex-1 px-3 py-2 text-xs bg-white dark:bg-slate-950 text-slate-900 dark:text-slate-100 rounded-lg border border-indigo-200 dark:border-indigo-900 focus:outline-none focus:ring-2 focus:ring-indigo-500/30"
              />
              <button
                type="submit"
                disabled={asking || question.trim().length < 3}
                className="inline-flex items-center gap-1 px-3 py-2 rounded-lg bg-indigo-600 text-white text-xs font-semibold hover:bg-indigo-700 disabled:opacity-50 cursor-pointer"
              >
                {asking ? (
                  <Loader2 className="w-3.5 h-3.5 animate-spin" />
                ) : (
                  <Send className="w-3.5 h-3.5" />
                )}
                Ask
              </button>
            </form>

            {asking && (
              <div className="flex items-center gap-2 text-xs text-indigo-700 dark:text-indigo-300 py-1">
                <Loader2 className="w-3.5 h-3.5 animate-spin" />
                Agent is dynamically calling NSE MCP tools...
              </div>
            )}

            {askError && (
              <div className="text-xs text-rose-700 dark:text-rose-300 bg-rose-50 dark:bg-rose-950/50 border border-rose-200 dark:border-rose-900 rounded-lg p-2.5">
                {askError}
              </div>
            )}

            {askResult && (
              <div className="bg-white dark:bg-slate-950/90 rounded-lg border border-indigo-100 dark:border-indigo-900/70 p-4 space-y-3 shadow-2xs">
                <div className="text-xs text-slate-700 dark:text-slate-200 leading-relaxed space-y-2">
                  <ReactMarkdown
                    remarkPlugins={[remarkGfm]}
                    components={{
                      h1: ({ children }) => (
                        <h4 className="text-sm font-bold text-slate-900 dark:text-slate-50 mt-3 first:mt-0">
                          {children}
                        </h4>
                      ),
                      h2: ({ children }) => (
                        <h4 className="text-[13px] font-bold text-slate-900 dark:text-slate-50 mt-3 first:mt-0">
                          {children}
                        </h4>
                      ),
                      h3: ({ children }) => (
                        <h5 className="text-xs font-bold text-indigo-950 dark:text-indigo-200 mt-3 first:mt-0">
                          {children}
                        </h5>
                      ),
                      p: ({ children }) => (
                        <p className="text-xs text-slate-700 dark:text-slate-300 leading-relaxed">{children}</p>
                      ),
                      ul: ({ children }) => (
                        <ul className="list-disc pl-4 space-y-1 text-xs text-slate-700 dark:text-slate-300">
                          {children}
                        </ul>
                      ),
                      ol: ({ children }) => (
                        <ol className="list-decimal pl-4 space-y-1 text-xs text-slate-700 dark:text-slate-300">
                          {children}
                        </ol>
                      ),
                      li: ({ children }) => <li className="leading-relaxed">{children}</li>,
                      strong: ({ children }) => (
                        <strong className="font-semibold text-slate-900 dark:text-slate-50">{children}</strong>
                      ),
                      code: ({ children }) => (
                        <code className="px-1 py-0.5 rounded bg-slate-100 dark:bg-slate-800 text-indigo-700 dark:text-indigo-300 font-mono text-[11px]">
                          {children}
                        </code>
                      ),
                      hr: () => <hr className="border-slate-200 dark:border-slate-800 my-2.5" />,
                      table: ({ children }) => (
                        <div className="overflow-x-auto my-2 border border-slate-200 dark:border-slate-800 rounded-lg">
                          <table className="w-full text-[11px] text-left">{children}</table>
                        </div>
                      ),
                      thead: ({ children }) => (
                        <thead className="bg-slate-50 dark:bg-slate-900 text-slate-600 dark:text-slate-300 border-b border-slate-200 dark:border-slate-800">
                          {children}
                        </thead>
                      ),
                      th: ({ children }) => (
                        <th className="py-1.5 px-2.5 font-semibold">{children}</th>
                      ),
                      td: ({ children }) => (
                        <td className="py-1.5 px-2.5 border-t border-slate-100 dark:border-slate-800 tabular-nums">
                          {children}
                        </td>
                      ),
                    }}
                  >
                    {askResult.answer}
                  </ReactMarkdown>
                </div>

                {askResult.tools_called.length > 0 && (
                  <div className="border-t border-slate-100 dark:border-slate-800 pt-2.5 space-y-1.5">
                    <div className="flex items-center gap-1.5 text-[11px] font-semibold text-slate-500 dark:text-slate-400">
                      <Wrench className="w-3 h-3" />
                      NSE MCP Tools Called ({askResult.tools_called.length}) ·{" "}
                      <span className="font-normal text-slate-400 dark:text-slate-500">
                        {askResult.model_used}
                      </span>
                    </div>
                    <div className="flex flex-wrap gap-1.5">
                      {askResult.tools_called.map((t, idx) => {
                        const argSummary = Object.entries(t.arguments || {})
                          .map(([k, v]) => `${k}=${String(v)}`)
                          .join(", ");
                        return (
                          <span
                            key={`${t.tool_name}-${idx}`}
                            title={t.result_preview}
                            className="inline-flex items-center gap-1 px-2 py-0.5 rounded bg-slate-100 dark:bg-slate-900 text-slate-700 dark:text-slate-300 text-[10px] font-mono border border-slate-200 dark:border-slate-700"
                          >
                            <span className="text-indigo-600 dark:text-indigo-400 font-semibold">{t.server}</span>:
                            {t.tool_name}({argSummary})
                          </span>
                        );
                      })}
                    </div>
                  </div>
                )}
              </div>
            )}
          </section>

          {/* Verbatim PDF Evidence Quote */}
          {ex?.evidence_quote && (
            <section className="space-y-2">
              <div className="flex items-center justify-between">
                <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-500 dark:text-slate-400">
                  Verbatim Filing Quote
                </h3>
                {active.quote_verified && (
                  <span className="inline-flex items-center gap-1 text-[11px] font-medium text-emerald-700 dark:text-emerald-400">
                    <CheckCircle2 className="w-3.5 h-3.5" />
                    Verified in PDF{ex.evidence_page ? ` (Page ${ex.evidence_page})` : ""}
                  </span>
                )}
              </div>
              <blockquote className="border-l-4 border-indigo-500 bg-indigo-50/50 dark:bg-indigo-950/30 rounded-r-lg p-3.5 text-xs text-slate-700 dark:text-slate-300 leading-relaxed italic">
                &ldquo;{ex.evidence_quote}&rdquo;
              </blockquote>
            </section>
          )}

          {/* Key Disclosure Facts */}
          {ex && ex.bullish_points.length > 0 && (
            <section className="rounded-lg border border-emerald-100 dark:border-emerald-900/60 bg-emerald-50/40 dark:bg-emerald-950/30 p-3.5">
              <h4 className="text-xs font-semibold text-emerald-800 dark:text-emerald-300 mb-1.5">
                Key Disclosure Facts
              </h4>
              <ul className="list-disc list-inside space-y-1 text-xs text-slate-700 dark:text-slate-300">
                {ex.bullish_points.map((pt, i) => (
                  <li key={i}>{pt}</li>
                ))}
              </ul>
            </section>
          )}

          {/* 3-Month Price Chart */}
          <section className="space-y-2">
            <div className="flex items-center justify-between">
              <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-500 dark:text-slate-400">
                3-Month EOD Price Context (NSE Bhavcopy MCP)
              </h3>
              {mc?.fifty_two_week_high && mc?.fifty_two_week_low && (
                <span className="text-[11px] text-slate-400 tabular-nums">
                  52W: ₹{mc.fifty_two_week_low} – ₹{mc.fifty_two_week_high}
                </span>
              )}
            </div>
            {loading ? (
              <div className="h-52 rounded-lg bg-slate-100 dark:bg-slate-800 animate-pulse" />
            ) : (
              <PriceChart candles={detail?.price_history ?? []} />
            )}
          </section>

          {/* Past Precedent Table */}
          {mc?.precedent_summary && mc.precedent_summary.events.length > 0 && (
            <section className="space-y-2">
              <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-500 dark:text-slate-400">
                Historical Precedent (Same Event Category)
              </h3>
              <div className="overflow-x-auto border border-slate-200 dark:border-slate-800 rounded-lg">
                <table className="w-full text-xs text-left">
                  <thead className="bg-slate-50 dark:bg-slate-950 text-slate-500 dark:text-slate-400 border-b border-slate-200 dark:border-slate-800">
                    <tr>
                      <th className="py-2 px-3 font-medium">Date</th>
                      <th className="py-2 px-3 font-medium">Headline</th>
                      <th className="py-2 px-3 font-medium text-right">+1D</th>
                      <th className="py-2 px-3 font-medium text-right">+5D</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                    {mc.precedent_summary.events.map((ev) => (
                      <tr key={ev.filing_id}>
                        <td className="py-2 px-3 whitespace-nowrap text-slate-500 dark:text-slate-400 tabular-nums">
                          {ev.announced_date}
                        </td>
                        <td className="py-2 px-3 text-slate-700 dark:text-slate-200">{ev.headline}</td>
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
