import { Box, Typography } from "@mui/material";
import { palette } from "../theme";

export function StatCard({
  label,
  value,
  sub,
  accent,
  alert,
}: {
  label: string;
  value: string | number;
  sub?: string;
  accent?: string;
  alert?: boolean;
}) {
  return (
    <Box
      sx={{
        p: 1.5,
        backgroundColor: palette.bgCard,
        border: `1px solid ${alert ? palette.err : palette.border}`,
        borderLeft: accent ? `2px solid ${accent}` : undefined,
        borderRadius: 4,
        minWidth: 0,
      }}
    >
      <Typography
        variant="overline"
        sx={{ color: palette.textMuted, display: "block", lineHeight: 1 }}
      >
        {label}
      </Typography>
      <Typography
        sx={{
          fontFamily: "'JetBrains Mono', monospace",
          fontSize: "1.4rem",
          fontWeight: 600,
          color: alert ? palette.err : palette.text,
          mt: 0.5,
          lineHeight: 1,
        }}
      >
        {value}
      </Typography>
      {sub && (
        <Typography variant="caption" sx={{ color: palette.textMuted, mt: 0.5, display: "block" }}>
          {sub}
        </Typography>
      )}
    </Box>
  );
}
