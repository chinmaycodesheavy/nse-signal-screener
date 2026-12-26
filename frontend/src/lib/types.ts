export type EventCategory =
  | "ALL"
  | "ORDER_WIN"
  | "CAPEX"
  | "ACQUISITION"
  | "PROMOTER"
  | "REGULATORY"
  | "EARNINGS"
  | "CORPORATE_ACTION"
  | "OTHER";

export type ImpactLevel = "ALL" | "HIGH" | "MEDIUM" | "LOW" | "NOISE";

export interface FilingExtraction {
  headline: string;
  deal_value_cr: number | null;
  counterparty: string | null;
  timeline: string | null;
  bullish_points: string[];
  watchout_points: string[];
  evidence_quote: string;
  evidence_page: number | null;
}

export interface PrecedentEvent {
  filing_id: string;
  announced_date: string;
  headline: string;
  return_1d_pct: number | null;
  return_5d_pct: number | null;
}

export interface PrecedentSummary {
  count: number;
  avg_1d_pct: number | null;
  avg_5d_pct: number | null;
  events: PrecedentEvent[];
}

export interface MarketContext {
  ltp: number | null;
  day_change_pct: number | null;
  volume_multiple_20d: number | null;
  pct_from_52w_high: number | null;
  fifty_two_week_high: number | null;
  fifty_two_week_low: number | null;
  above_50_dma: boolean | null;
  above_200_dma: boolean | null;
  precedent_summary: PrecedentSummary | null;
  enriched_at: string | null;
}

export interface SignalCard {
  id: string;
  symbol: string;
  company_name: string;
  announced_at: string;
  raw_subject: string;
  raw_category: string;
  pdf_url: string | null;
  is_signal: boolean;
  filter_stage: string;
  event_category: string;
  impact_level: string;
  noise_reason: string | null;
  extraction: FilingExtraction | null;
  quote_verified: boolean;
  pdf_truncated: boolean;
  market_context: MarketContext | null;
}

export interface EodCandle {
  trade_date: string;
  open: number;
  high: number;
  low: number;
  close: number;
  volume: number;
}

export interface FilingDetail extends SignalCard {
  price_history: EodCandle[];
}

export interface FeedResponse {
  items: SignalCard[];
  next_cursor: string | null;
  total_returned: number;
}

export interface TodayStats {
  scanned_today: number;
  noise_hidden_today: number;
  signals_today: number;
  last_updated_at: string | null;
}

export interface ToolCallTrace {
  tool_name: string;
  server: string;
  arguments: Record<string, unknown>;
  result_preview: string;
}

export interface FilingAskResponse {
  answer: string;
  tools_called: ToolCallTrace[];
  model_used: string;
}
