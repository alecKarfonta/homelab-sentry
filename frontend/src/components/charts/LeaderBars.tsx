/**
 * Horizontal leader bars — for top-N lists (top attackers, top paths, etc).
 * Pure CSS so the bundle stays small.
 */
import { Box, Link as MuiLink, Tooltip, Typography } from "@mui/material";
import { palette } from "../../theme";
import { fmtCompact } from "../../format";

export interface LeaderRow {
  label: string;
  value: number;
  color?: string;
  href?: string;
  badge?: string;
  badgeColor?: string;
}

export function LeaderBars({
  rows,
  emptyHint = "No data in window.",
  valueLabel = "hits",
}: {
  rows: LeaderRow[];
  emptyHint?: string;
  valueLabel?: string;
}) {
  if (rows.length === 0) {
    return (
      <Box sx={{ py: 2, textAlign: "center" }}>
        <Typography variant="body2" sx={{ color: palette.textMuted }}>
          {emptyHint}
        </Typography>
      </Box>
    );
  }
  const max = Math.max(...rows.map((r) => r.value), 1);
  return (
    <Box sx={{ display: "flex", flexDirection: "column", gap: 0.5 }}>
      {rows.map((r) => {
        const pct = (r.value / max) * 100;
        const barColor = r.color || palette.info;
        return (
          <Box
            key={r.label}
            sx={{
              display: "grid",
              gridTemplateColumns: "minmax(120px, 1fr) minmax(80px, 2fr) auto",
              gap: 1,
              alignItems: "center",
              fontFamily: "'JetBrains Mono', monospace",
              fontSize: "0.75rem",
              py: 0.25,
            }}
          >
            <Box
              sx={{
                overflow: "hidden",
                textOverflow: "ellipsis",
                whiteSpace: "nowrap",
                color: palette.text,
              }}
            >
              {r.href ? (
                <MuiLink href={r.href} sx={{ color: palette.text, fontFamily: "inherit", fontSize: "inherit" }}>
                  {r.label}
                </MuiLink>
              ) : (
                r.label
              )}
            </Box>
            <Tooltip title={`${r.value} ${valueLabel}`}>
              <Box
                sx={{
                  height: 10,
                  backgroundColor: palette.bg,
                  border: `1px solid ${palette.border}`,
                  borderRadius: 2,
                  position: "relative",
                  overflow: "hidden",
                }}
              >
                <Box
                  sx={{
                    position: "absolute",
                    inset: 0,
                    width: `${pct}%`,
                    backgroundColor: barColor,
                    transition: "width 0.3s ease",
                  }}
                />
              </Box>
            </Tooltip>
            <Box sx={{ display: "flex", alignItems: "center", gap: 0.5, minWidth: 70, justifyContent: "flex-end" }}>
              {r.badge && (
                <Box
                  component="span"
                  sx={{
                    fontSize: "0.625rem",
                    padding: "1px 4px",
                    borderRadius: 2,
                    color: r.badgeColor || palette.textMuted,
                    border: `1px solid ${r.badgeColor || palette.border}`,
                  }}
                >
                  {r.badge}
                </Box>
              )}
              <Box component="span" sx={{ color: palette.textMuted }}>
                {fmtCompact(r.value)}
              </Box>
            </Box>
          </Box>
        );
      })}
    </Box>
  );
}
