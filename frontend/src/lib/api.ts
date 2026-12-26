import { FeedResponse, FilingAskResponse, FilingDetail, TodayStats } from "./types";

const API_BASE =
  process.env.NEXT_PUBLIC_API_URL?.replace(/\/+$/, "") || "http://localhost:8000";

export interface FeedQuery {
  q?: string;
  category?: string;
  impact?: string;
  symbols?: string[];
  includeNoise?: boolean;
  limit?: number;
  offset?: number;
}

export async function fetchFeed(query: FeedQuery = {}): Promise<FeedResponse> {
  const params = new URLSearchParams();
  if (query.q && query.q.trim()) {
    params.set("q", query.q.trim());
  }
  if (query.category && query.category !== "ALL") {
    params.set("category", query.category);
  }
  if (query.impact && query.impact !== "ALL") {
    params.set("impact", query.impact);
  }
  if (query.symbols && query.symbols.length > 0) {
    params.set("symbols", query.symbols.join(","));
  }
  if (query.includeNoise) {
    params.set("include_noise", "true");
  }
  if (query.limit) {
    params.set("limit", String(query.limit));
  }
  if (query.offset) {
    params.set("offset", String(query.offset));
  }

  const res = await fetch(`${API_BASE}/api/v1/feed?${params.toString()}`, {
    cache: "no-store",
  });
  if (!res.ok) {
    throw new Error(`Failed to fetch feed (${res.status})`);
  }
  return res.json();
}

export async function fetchTodayStats(): Promise<TodayStats> {
  const res = await fetch(`${API_BASE}/api/v1/stats/today`, {
    cache: "no-store",
  });
  if (!res.ok) {
    throw new Error(`Failed to fetch stats (${res.status})`);
  }
  return res.json();
}

export async function fetchFilingDetail(id: string): Promise<FilingDetail> {
  const res = await fetch(`${API_BASE}/api/v1/filings/${encodeURIComponent(id)}`, {
    cache: "no-store",
  });
  if (!res.ok) {
    throw new Error(`Failed to fetch filing detail (${res.status})`);
  }
  return res.json();
}

export function getFilingPdfUrl(id: string): string {
  return `${API_BASE}/api/v1/filings/${encodeURIComponent(id)}/pdf`;
}

export async function askFilingAgent(
  id: string,
  question: string
): Promise<FilingAskResponse> {
  const res = await fetch(
    `${API_BASE}/api/v1/filings/${encodeURIComponent(id)}/ask`,
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question }),
    }
  );
  if (!res.ok) {
    const errText = await res.text().catch(() => "");
    throw new Error(errText || `MCP agent request failed (${res.status})`);
  }
  return res.json();
}
