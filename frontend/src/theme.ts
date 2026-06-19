import { createTheme, type ThemeOptions, alpha } from "@mui/material/styles";
import "@fontsource/inter/400.css";
import "@fontsource/inter/500.css";
import "@fontsource/inter/600.css";
import "@fontsource/jetbrains-mono/400.css";
import "@fontsource/jetbrains-mono/500.css";

/**
 * Color tokens — copied verbatim from docs/ui-design.md so the palette stays
 * in sync with the design doc.
 */
export const palette = {
  bg: "#0A0E1A",
  bgCard: "#131722",
  bgHover: "#1A1E2E",
  border: "#2A2E39",
  borderLight: "#363A45",
  text: "#D1D4DC",
  textMuted: "#787B86",

  info: "#2962FF",
  low: "#26a69a",
  medium: "#FF9800",
  high: "#F44336",
  critical: "#D500F9",

  ok: "#26a69a",
  warn: "#FF9800",
  err: "#F44336",
  accent: "#2962FF",
} as const;

export const SEVERITY_RANK: Record<string, number> = {
  info: 1,
  low: 2,
  medium: 3,
  high: 4,
  critical: 5,
};

export function severityColor(s: string): string {
  switch (s) {
    case "info": return palette.info;
    case "low": return palette.low;
    case "medium": return palette.medium;
    case "high": return palette.high;
    case "critical": return palette.critical;
    default: return palette.textMuted;
  }
}

export const theme = createTheme({
  palette: {
    mode: "dark",
    primary: { main: palette.accent, contrastText: "#fff" },
    secondary: { main: palette.low, contrastText: "#0A0E1A" },
    error: { main: palette.err },
    warning: { main: palette.warn },
    success: { main: palette.ok },
    info: { main: palette.info },
    background: {
      default: palette.bg,
      paper: palette.bgCard,
    },
    text: {
      primary: palette.text,
      secondary: palette.textMuted,
    },
    divider: palette.border,
  },
  shape: { borderRadius: 4 },
  typography: {
    fontFamily: "'Inter', -apple-system, BlinkMacSystemFont, sans-serif",
    fontSize: 13,
    h1: { fontSize: "1.75rem", fontWeight: 600, letterSpacing: "-0.02em" },
    h2: { fontSize: "1.4rem", fontWeight: 600, letterSpacing: "-0.02em" },
    h3: { fontSize: "1.15rem", fontWeight: 600, letterSpacing: "-0.01em" },
    h4: { fontSize: "1rem", fontWeight: 600, letterSpacing: 0, textTransform: "none" },
    h5: { fontSize: "0.9rem", fontWeight: 600, letterSpacing: "0.02em", textTransform: "uppercase", color: palette.textMuted },
    h6: { fontSize: "0.8rem", fontWeight: 600, letterSpacing: "0.04em", textTransform: "uppercase", color: palette.textMuted },
    body1: { fontSize: "0.8125rem", lineHeight: 1.5 },
    body2: { fontSize: "0.75rem", lineHeight: 1.5, color: palette.textMuted },
    caption: { fontSize: "0.6875rem", letterSpacing: "0.02em" },
    button: { textTransform: "none", fontWeight: 500, fontSize: "0.8125rem" },
    overline: {
      fontFamily: "'JetBrains Mono', monospace",
      fontSize: "0.6875rem",
      letterSpacing: "0.08em",
      textTransform: "uppercase",
      fontWeight: 500,
    },
  } as ThemeOptions["typography"],
  components: {
    MuiCssBaseline: {
      styleOverrides: {
        body: { backgroundColor: palette.bg },
        "*": { scrollbarColor: `${palette.borderLight} transparent`, scrollbarWidth: "thin" },
        "::-webkit-scrollbar": { width: 10, height: 10 },
        "::-webkit-scrollbar-thumb": { background: palette.borderLight, borderRadius: 5 },
        "::-webkit-scrollbar-track": { background: "transparent" },
      },
    },
    MuiPaper: {
      styleOverrides: {
        root: {
          backgroundImage: "none",
          backgroundColor: palette.bgCard,
          border: `1px solid ${palette.border}`,
        },
      },
    },
    MuiCard: {
      styleOverrides: {
        root: {
          backgroundImage: "none",
          backgroundColor: palette.bgCard,
          border: `1px solid ${palette.border}`,
          borderRadius: 4,
        },
      },
      defaultProps: { elevation: 0 },
    },
    MuiAppBar: {
      styleOverrides: {
        root: {
          backgroundColor: palette.bg,
          backgroundImage: "none",
          borderBottom: `1px solid ${palette.border}`,
          color: palette.text,
        },
      },
      defaultProps: { elevation: 0, color: "transparent" },
    },
    MuiToolbar: { styleOverrides: { root: { minHeight: 48, paddingLeft: 12, paddingRight: 12 } } },
    MuiButton: {
      styleOverrides: {
        root: { borderRadius: 4, paddingInline: 12 },
        outlined: {
          borderColor: palette.borderLight,
          "&:hover": { borderColor: palette.info, backgroundColor: alpha(palette.info, 0.08) },
        },
        contained: { "&:hover": { filter: "brightness(1.1)" } },
      },
    },
    MuiChip: {
      styleOverrides: {
        root: {
          fontFamily: "'JetBrains Mono', monospace",
          fontSize: "0.6875rem",
          height: 22,
          borderRadius: 3,
          border: `1px solid ${palette.borderLight}`,
          backgroundColor: "transparent",
        },
        outlined: { borderColor: palette.borderLight },
      },
    },
    MuiTableCell: {
      styleOverrides: {
        root: {
          borderBottom: `1px solid ${palette.border}`,
          fontSize: "0.8125rem",
          padding: "8px 12px",
        },
        head: {
          fontFamily: "'JetBrains Mono', monospace",
          fontSize: "0.6875rem",
          textTransform: "uppercase",
          letterSpacing: "0.06em",
          color: palette.textMuted,
          fontWeight: 500,
          backgroundColor: palette.bg,
        },
      },
    },
    MuiTableRow: {
      styleOverrides: {
        root: {
          "&:hover": { backgroundColor: palette.bgHover + " !important" },
        },
      },
    },
    MuiTextField: {
      defaultProps: { size: "small", variant: "outlined" },
    },
    MuiOutlinedInput: {
      styleOverrides: {
        root: {
          fontFamily: "'JetBrains Mono', monospace",
          fontSize: "0.8125rem",
          backgroundColor: palette.bg,
          "& .MuiOutlinedInput-notchedOutline": { borderColor: palette.border },
          "&:hover .MuiOutlinedInput-notchedOutline": { borderColor: palette.borderLight },
          "&.Mui-focused .MuiOutlinedInput-notchedOutline": { borderColor: palette.info },
        },
      },
    },
    MuiSelect: {
      styleOverrides: {
        select: { paddingTop: 6, paddingBottom: 6 },
      },
    },
    MuiListItemButton: {
      styleOverrides: {
        root: {
          borderRadius: 0,
          "&.Mui-selected": {
            backgroundColor: alpha(palette.info, 0.12),
            borderLeft: `2px solid ${palette.info}`,
          },
          "&.Mui-selected:hover": {
            backgroundColor: alpha(palette.info, 0.18),
          },
        },
      },
    },
    MuiDrawer: {
      styleOverrides: {
        paper: {
          backgroundColor: palette.bg,
          borderRight: `1px solid ${palette.border}`,
          backgroundImage: "none",
        },
      },
    },
    MuiTooltip: {
      styleOverrides: {
        tooltip: {
          backgroundColor: palette.bgCard,
          border: `1px solid ${palette.borderLight}`,
          color: palette.text,
          fontSize: "0.75rem",
          fontFamily: "'JetBrains Mono', monospace",
        },
        arrow: { color: palette.bgCard },
      },
    },
    MuiAlert: {
      styleOverrides: {
        root: { borderRadius: 4, fontFamily: "'JetBrains Mono', monospace", fontSize: "0.8125rem" },
      },
    },
    MuiSnackbar: { styleOverrides: { root: { zIndex: 1500 } } },
    MuiDivider: { styleOverrides: { root: { borderColor: palette.border } } },
    MuiTabs: {
      styleOverrides: {
        indicator: { backgroundColor: palette.info },
      },
    },
    MuiTab: {
      styleOverrides: {
        root: { textTransform: "none", minHeight: 40, fontSize: "0.8125rem" },
      },
    },
  },
});

export type Theme = typeof theme;
