"use client";

import { EodCandle } from "@/lib/types";
import {
  Area,
  AreaChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

interface PriceChartProps {
  candles: EodCandle[];
}

export function PriceChart({ candles }: PriceChartProps) {
  if (!candles || candles.length === 0) {
    return (
      <div className="h-48 flex items-center justify-center rounded-lg border border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-slate-950/60 text-xs text-slate-400">
        No cached 3-month EOD candles available yet for this symbol.
      </div>
    );
  }

  const data = candles.map((c) => ({
    date: c.trade_date.slice(5), // MM-DD
    close: c.close,
    volume: c.volume,
  }));

  const minClose = Math.min(...candles.map((c) => c.close));
  const maxClose = Math.max(...candles.map((c) => c.close));
  const pad = Math.max(1, (maxClose - minClose) * 0.08);

  return (
    <div className="h-52 w-full">
      <ResponsiveContainer width="100%" height="100%">
        <AreaChart data={data} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
          <defs>
            <linearGradient id="priceFill" x1="0" y1="0" x2="0" y2="1">
              <stop offset="5%" stopColor="#4f46e5" stopOpacity={0.22} />
              <stop offset="95%" stopColor="#4f46e5" stopOpacity={0.0} />
            </linearGradient>
          </defs>
          <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" vertical={false} />
          <XAxis
            dataKey="date"
            tick={{ fontSize: 10, fill: "#64748b" }}
            tickLine={false}
            axisLine={false}
            minTickGap={20}
          />
          <YAxis
            domain={[Math.floor(minClose - pad), Math.ceil(maxClose + pad)]}
            tick={{ fontSize: 10, fill: "#64748b" }}
            tickLine={false}
            axisLine={false}
            width={48}
            tickFormatter={(v) => `₹${v}`}
          />
          <Tooltip
            contentStyle={{
              fontSize: "12px",
              borderRadius: "8px",
              border: "1px solid #e2e8f0",
            }}
            formatter={(value: number) => [`₹${value.toFixed(2)}`, "Close"]}
          />
          <Area
            type="monotone"
            dataKey="close"
            stroke="#4f46e5"
            strokeWidth={2}
            fill="url(#priceFill)"
          />
        </AreaChart>
      </ResponsiveContainer>
    </div>
  );
}
