import { Chip } from "@mui/material";
import { palette, severityColor } from "../theme";
import type { Severity } from "../types";

const ORDER: Severity[] = ["critical", "high", "medium", "low", "info"];

export function SeverityChip({ severity, rank }: { severity: Severity; rank?: number }) {
  const c = severityColor(severity);
  return (
    <Chip
      size="small"
      label={severity.toUpperCase()}
      sx={{
        color: c,
        borderColor: c,
        backgroundColor: "transparent",
        fontWeight: 600,
        fontFamily: "'JetBrains Mono', monospace",
        fontSize: "0.625rem",
        letterSpacing: "0.04em",
      }}
    />
  );
}

export function SeverityDot({ severity }: { severity: Severity }) {
  const c = severityColor(severity);
  return (
    <span
      style={{
        display: "inline-block",
        width: 8,
        height: 8,
        borderRadius: "50%",
        backgroundColor: c,
        marginRight: 6,
        verticalAlign: "middle",
        boxShadow: `0 0 6px ${c}88`,
      }}
    />
  );
}

export const SEVERITY_ORDER = ORDER;
export { palette };
