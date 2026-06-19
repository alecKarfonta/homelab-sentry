/**
 * Stacked bar chart of alerts over time, one segment per status.
 */
import { useMemo } from "react";
import { Box, Typography } from "@mui/material";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { palette } from "../../theme";
import { fmtTime } from "../../format";
import type { AlertsOverTimeBucket } from "../../types";

export function AlertsOverTimeChart({ data }: { data: AlertsOverTimeBucket[] }) {
  const chartData = useMemo(
    () =>
      data.map((b) => ({
        ts: new Date(b.ts).getTime(),
        firing: b.firing,
        acknowledged: b.acknowledged,
        resolved: b.resolved,
      })),
    [data]
  );
  if (chartData.length === 0) {
    return (
      <Box
        sx={{
          display: "grid",
          placeItems: "center",
          height: "100%",
          minHeight: 120,
          color: palette.textMuted,
        }}
      >
        <Typography variant="body2">No alerts in window.</Typography>
      </Box>
    );
  }
  return (
    <ResponsiveContainer width="100%" height="100%">
      <BarChart data={chartData} margin={{ top: 4, right: 4, bottom: 4, left: 0 }}>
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
          width={28}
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
        <Bar dataKey="resolved" stackId="a" fill={palette.low} isAnimationActive={false} />
        <Bar dataKey="acknowledged" stackId="a" fill={palette.info} isAnimationActive={false} />
        <Bar dataKey="firing" stackId="a" fill={palette.high} isAnimationActive={false} />
      </BarChart>
    </ResponsiveContainer>
  );
}
