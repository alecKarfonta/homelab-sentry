/**
 * Day-of-week × hour-of-day heatmap. Renders as a 7×24 CSS-grid table to keep
 * the bundle small (no d3/heatmap-lib dep). Color intensity by count.
 */
import { Box, Typography } from "@mui/material";
import { palette } from "../../theme";
import { fmtCompact } from "../../format";
import type { HourDayHeatCell } from "../../types";

const DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];

export function Heatmap({
  cells,
  emptyHint = "No signal activity in window.",
}: {
  cells: HourDayHeatCell[];
  emptyHint?: string;
}) {
  // Build 7x24 matrix.
  const grid: number[][] = Array.from({ length: 7 }, () => Array(24).fill(0));
  let max = 0;
  for (const c of cells) {
    grid[c.day_of_week][c.hour] = c.count;
    if (c.count > max) max = c.count;
  }

  if (max === 0) {
    return (
      <Box sx={{ display: "grid", placeItems: "center", height: "100%", minHeight: 120 }}>
        <Typography variant="body2" sx={{ color: palette.textMuted }}>
          {emptyHint}
        </Typography>
      </Box>
    );
  }

  return (
    <Box
      sx={{
        display: "grid",
        gridTemplateColumns: "28px repeat(24, 1fr)",
        gap: "2px",
        fontFamily: "'JetBrains Mono', monospace",
        fontSize: "0.625rem",
      }}
    >
      <Box />
      {Array.from({ length: 24 }, (_, h) => (
        <Box
          key={h}
          sx={{
            textAlign: "center",
            color: palette.textMuted,
            pb: 0.5,
          }}
        >
          {h % 3 === 0 ? `${h}` : ""}
        </Box>
      ))}
      {grid.map((row, dow) => (
        <Box key={dow} sx={{ display: "contents" }}>
          <Box sx={{ color: palette.textMuted, pr: 1, textAlign: "right", alignSelf: "center" }}>
            {DAYS[dow]}
          </Box>
          {row.map((count, h) => {
            const intensity = max > 0 ? count / max : 0;
            // 0 → bg, otherwise interpolate from low/info to high.
            const color = heatColor(intensity);
            return (
              <Box
                key={h}
                title={`${DAYS[dow]} ${String(h).padStart(2, "0")}:00 — ${count} signals`}
                sx={{
                  height: 22,
                  backgroundColor: color,
                  border: `1px solid ${palette.border}`,
                  borderRadius: "2px",
                }}
              />
            );
          })}
        </Box>
      ))}
      <Box sx={{ gridColumn: "1 / -1", display: "flex", alignItems: "center", gap: 1, mt: 1 }}>
        <Typography variant="caption" sx={{ color: palette.textMuted }}>
          0
        </Typography>
        <Box
          sx={{
            height: 8,
            flex: 1,
            maxWidth: 200,
            background: `linear-gradient(to right, ${palette.bgCard}, ${palette.low}, ${palette.medium}, ${palette.high})`,
            borderRadius: 2,
            border: `1px solid ${palette.border}`,
          }}
        />
        <Typography variant="caption" sx={{ color: palette.textMuted }}>
          {fmtCompact(max)}/cell
        </Typography>
      </Box>
    </Box>
  );
}

function heatColor(t: number): string {
  if (t <= 0) return palette.bgCard;
  // Blend palette.low → medium → high as intensity grows.
  if (t < 0.33) {
    return mix(palette.bgCard, palette.low, t / 0.33);
  }
  if (t < 0.66) {
    return mix(palette.low, palette.medium, (t - 0.33) / 0.33);
  }
  return mix(palette.medium, palette.high, (t - 0.66) / 0.34);
}

function mix(a: string, b: string, t: number): string {
  const pa = parse(a);
  const pb = parse(b);
  const r = Math.round(pa[0] + (pb[0] - pa[0]) * t);
  const g = Math.round(pa[1] + (pb[1] - pa[1]) * t);
  const bl = Math.round(pa[2] + (pb[2] - pa[2]) * t);
  return `rgb(${r}, ${g}, ${bl})`;
}

function parse(hex: string): [number, number, number] {
  const h = hex.replace("#", "");
  return [
    parseInt(h.slice(0, 2), 16),
    parseInt(h.slice(2, 4), 16),
    parseInt(h.slice(4, 6), 16),
  ];
}
