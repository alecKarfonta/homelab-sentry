/**
 * Card shell for charts — title row + content area, themed.
 */
import { Box, Card, CardContent, Stack, Typography } from "@mui/material";
import type { ReactNode } from "react";
import { palette } from "../../theme";

export function ChartCard({
  title,
  subtitle,
  actions,
  children,
  height = 240,
  pad = true,
}: {
  title?: string;
  subtitle?: string;
  actions?: ReactNode;
  children: ReactNode;
  height?: number | string;
  pad?: boolean;
}) {
  return (
    <Card sx={{ height: typeof height === "number" ? height : undefined }}>
      {(title || actions) && (
        <CardContent
          sx={{
            py: 1,
            px: 1.5,
            borderBottom: `1px solid ${palette.border}`,
            "&:last-child": { pb: 1 },
          }}
        >
          <Stack direction="row" alignItems="center" spacing={1}>
            <Box sx={{ flex: 1, minWidth: 0 }}>
              {title && (
                <Typography
                  variant="h6"
                  sx={{
                    fontFamily: "'JetBrains Mono', monospace",
                    fontSize: "0.7rem",
                    fontWeight: 500,
                    letterSpacing: "0.04em",
                    textTransform: "uppercase",
                    color: palette.textMuted,
                  }}
                >
                  {title}
                </Typography>
              )}
              {subtitle && (
                <Typography variant="caption" sx={{ color: palette.textMuted }}>
                  {subtitle}
                </Typography>
              )}
            </Box>
            {actions}
          </Stack>
        </CardContent>
      )}
      <Box sx={{ p: pad ? 1.5 : 0, height: typeof height === "number" ? height - 40 : height, overflow: "hidden" }}>
        {children}
      </Box>
    </Card>
  );
}
