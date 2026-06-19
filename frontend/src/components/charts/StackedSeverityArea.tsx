/**
 * Stacked area chart, one series per severity (info/low/medium/high/critical).
 *
 * Used by Overview + Analytics to show event volume with severity stacking —
 * a scanner wave shows as a red/orange spike on top of the blue baseline.
 */
import { useMemo } from "react";
import {
  Area,
  AreaChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { palette, severityColor } from "../../theme";
import { fmtTime } from "../../format";
import type { SeverityTimeBucket } from "../../types";

const ORDER = ["info", "low", "medium", "high", "critical"] as const;

export function StackedSeverityArea({ data }: { data: SeverityTimeBucket[] }) {
  const chartData = useMemo(
    () =>
      data.map((b) => ({
        ts: new Date(b.ts).getTime(),
        info: b.info,
        low: b.low,
        medium: b.medium,
        high: b.high,
        critical: b.critical,
      })),
    [data]
  );

  return (
    <ResponsiveContainer width="100%" height="100%">
      <AreaChart data={chartData} margin={{ top: 4, right: 4, bottom: 4, left: 0 }}>
        <defs>
          {ORDER.map((s) => (
            <linearGradient key={s} id={`grad-${s}`} x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor={severityColor(s)} stopOpacity={0.7} />
              <stop offset="100%" stopColor={severityColor(s)} stopOpacity={0.15} />
            </linearGradient>
          ))}
        </defs>
        <CartesianGrid stroke={palette.border} strokeDasharray="3 3" vertical={false} />
        <XAxis
          dataKey="ts"
          type="number"
          scale="time"
          domain={["auto", "auto"]}
          tickFormatter={(t) => fmtTime(new Date(t).toISOString())}
          stroke={palette.textMuted}
          tick={{ fontSize: 10, fontFamily: "'JetBrains Mono', monospace" }}
          tickLine={false}
        />
        <YAxis
          stroke={palette.textMuted}
          tick={{ fontSize: 10, fontFamily: "'JetBrains Mono', monospace" }}
          tickLine={false}
          width={36}
          allowDecimals={false}
        />
        <Tooltip
          contentStyle={{
            background: palette.bgCard,
            border: `1px solid ${palette.borderLight}`,
            borderRadius: 4,
            fontFamily: "'JetBrains Mono', monospace",
            fontSize: 12,
          }}
          labelFormatter={(t) => fmtTime(new Date(Number(t)).toISOString())}
        />
        {ORDER.map((s) => (
          <Area
            key={s}
            type="monotone"
            dataKey={s}
            stackId="1"
            stroke={severityColor(s)}
            strokeWidth={1.2}
            fill={`url(#grad-${s})`}
            isAnimationActive={false}
          />
        ))}
      </AreaChart>
    </ResponsiveContainer>
  );
}
