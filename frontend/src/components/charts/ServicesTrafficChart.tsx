/**
 * Multi-line chart for comparing traffic across services over time.
 * Each line colored by the service's palette color.
 */
import { useMemo } from "react";
import {
  Box,
  Typography,
} from "@mui/material";
import {
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { palette } from "../../theme";
import { fmtCompact, fmtTime } from "../../format";
import type { ServiceTrafficPoint } from "../../types";

export function ServicesTrafficChart({ data }: { data: ServiceTrafficPoint[] }) {
  // Pivot: rows = bucket ts, columns = service name.
  const seriesByService = useMemo(() => {
    const m = new Map<string, { color: string; points: Map<number, number> }>();
    for (const p of data) {
      if (!m.has(p.name)) {
        m.set(p.name, { color: p.color, points: new Map() });
      }
      m.get(p.name)!.points.set(new Date(p.ts).getTime(), p.count);
    }
    return m;
  }, [data]);

  const buckets = useMemo(() => {
    const s = new Set<number>();
    for (const sp of seriesByService.values()) {
      for (const ts of sp.points.keys()) s.add(ts);
    }
    return Array.from(s).sort((a, b) => a - b);
  }, [seriesByService]);

  const chartData = useMemo(
    () =>
      buckets.map((ts) => {
        const row: Record<string, number | string> = { ts };
        for (const [name, sp] of seriesByService) {
          row[name] = sp.points.get(ts) ?? 0;
        }
        return row;
      }),
    [buckets, seriesByService]
  );

  if (buckets.length === 0) {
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
        <Typography variant="body2">No traffic in window.</Typography>
      </Box>
    );
  }

  return (
    <ResponsiveContainer width="100%" height="100%">
      <LineChart data={chartData} margin={{ top: 4, right: 4, bottom: 4, left: 0 }}>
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
          tickFormatter={(v) => fmtCompact(Number(v))}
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
        {Array.from(seriesByService.entries()).map(([name, sp]) => (
          <Line
            key={name}
            type="monotone"
            dataKey={name}
            stroke={sp.color}
            strokeWidth={1.5}
            dot={false}
            isAnimationActive={false}
          />
        ))}
      </LineChart>
    </ResponsiveContainer>
  );
}
