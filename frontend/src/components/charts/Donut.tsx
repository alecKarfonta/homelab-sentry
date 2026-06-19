/**
 * Donut chart with a configurable color map and percent + total in the center.
 */
import { useMemo } from "react";
import { Cell, Pie, PieChart, ResponsiveContainer, Tooltip } from "recharts";
import { Box, Typography } from "@mui/material";
import { palette } from "../../theme";
import { fmtCompact } from "../../format";

export interface DonutSlice {
  label: string;
  value: number;
  color: string;
}

export function Donut({
  data,
  emptyHint = "No data.",
}: {
  data: DonutSlice[];
  emptyHint?: string;
}) {
  const total = useMemo(() => data.reduce((s, d) => s + d.value, 0), [data]);
  if (total === 0) {
    return (
      <Box sx={{ display: "grid", placeItems: "center", height: "100%", minHeight: 120 }}>
        <Typography variant="body2" sx={{ color: palette.textMuted }}>
          {emptyHint}
        </Typography>
      </Box>
    );
  }
  return (
    <Box sx={{ position: "relative", width: "100%", height: "100%", minHeight: 160 }}>
      <ResponsiveContainer width="100%" height="100%">
        <PieChart>
          <Pie
            data={data}
            dataKey="value"
            nameKey="label"
            innerRadius="58%"
            outerRadius="80%"
            paddingAngle={2}
            stroke={palette.bgCard}
          >
            {data.map((d) => (
              <Cell key={d.label} fill={d.color} />
            ))}
          </Pie>
          <Tooltip
            contentStyle={{
              background: palette.bgCard,
              border: `1px solid ${palette.borderLight}`,
              fontFamily: "'JetBrains Mono', monospace",
              fontSize: 12,
              borderRadius: 4,
            }}
            formatter={(v: number, _n, p) => {
              const pct = total > 0 ? ((v / total) * 100).toFixed(1) : "0";
              return [`${v} (${pct}%)`, (p as { payload: { label: string } }).payload.label];
            }}
          />
        </PieChart>
      </ResponsiveContainer>
      <Box
        sx={{
          position: "absolute",
          inset: 0,
          display: "flex",
          flexDirection: "column",
          alignItems: "center",
          justifyContent: "center",
          pointerEvents: "none",
        }}
      >
        <Typography
          sx={{
            fontFamily: "'JetBrains Mono', monospace",
            fontSize: "1.4rem",
            fontWeight: 600,
            lineHeight: 1,
          }}
        >
          {fmtCompact(total)}
        </Typography>
        <Typography variant="caption" sx={{ color: palette.textMuted }}>
          total
        </Typography>
      </Box>
    </Box>
  );
}
