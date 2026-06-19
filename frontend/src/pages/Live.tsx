import { useEffect, useRef, useState } from "react";
import {
  Box,
  Button,
  Card,
  CardContent,
  Chip,
  Stack,
  ToggleButton,
  ToggleButtonGroup,
  Typography,
} from "@mui/material";
import { PageHeader } from "../components/PageHeader";
import { SeverityChip } from "../components/SeverityChip";
import { useFeed } from "../useFeed";
import { fmtTime, palette, severityColor } from "../format";
import type { Severity, SignalPublic } from "../types";

type FeedMsg = { type: "signal" } & Partial<SignalPublic> | { type: "event" } & Record<string, unknown> | { type: string };

const SEVERITY_ORDER: Severity[] = ["info", "low", "medium", "high", "critical"];

export function LivePage() {
  const { messages, connected, lagged } = useFeed("feed");
  const [paused, setPaused] = useState(false);
  const [severityFilter, setSeverityFilter] = useState<Severity[]>(["medium", "high", "critical"]);
  const [autoScroll, setAutoScroll] = useState(true);
  const [missed, setMissed] = useState(0);
  const bufferRef = useRef<FeedMsg[]>([]);
  const [visible, setVisible] = useState<FeedMsg[]>([]);
  const scrollRef = useRef<HTMLDivElement | null>(null);

  // Append incoming messages to buffer.
  useEffect(() => {
    if (paused) {
      setMissed((m) => m + 1);
      return;
    }
    if (messages.length === 0) return;
    // messages is the cumulative list from the hook; grab just the newest additions.
    const seen = bufferRef.current.length;
    const fresh = messages.slice(seen) as FeedMsg[];
    bufferRef.current = [...bufferRef.current, ...fresh].slice(-2000);
    // We render only signal+event messages, filtered by severity.
    const filtered = bufferRef.current.filter(passesFilter);
    setVisible(filtered.slice(-500));
    setMissed(0);
  }, [messages, paused, severityFilter]);

  // Autoscroll.
  useEffect(() => {
    if (autoScroll && scrollRef.current && !paused) {
      scrollRef.current.scrollTop = scrollRef.current.scrollHeight;
    }
  }, [visible, autoScroll, paused]);

  const passesFilter = (m: FeedMsg) => {
    if (m.type !== "signal" && m.type !== "event") return false;
    if (m.type === "event") return severityFilter.length === 0 || true; // events pass if any severity
    const sev = (m as { severity?: Severity }).severity;
    if (!sev) return false;
    return severityFilter.length === 0 ? true : severityFilter.includes(sev);
  };

  return (
    <Box>
      <PageHeader
        title="Live feed"
        description="Real-time event + signal stream"
        actions={
          <Stack direction="row" spacing={1} alignItems="center">
            <Chip
              size="small"
              variant="outlined"
              label={connected ? "connected" : "reconnecting…"}
              sx={{
                borderColor: connected ? palette.ok : palette.warn,
                color: connected ? palette.ok : palette.warn,
                fontFamily: "'JetBrains Mono', monospace",
              }}
            />
            <Button
              size="small"
              variant={paused ? "contained" : "outlined"}
              color={paused ? "warning" : "inherit"}
              onClick={() => setPaused((p) => !p)}
            >
              {paused ? "▶ resume" : "⏸ pause"}
            </Button>
            <ToggleButtonGroup
              size="small"
              value={severityFilter}
              onChange={(_, v) => setSeverityFilter(v as Severity[])}
            >
              {SEVERITY_ORDER.map((s) => (
                <ToggleButton
                  key={s}
                  value={s}
                  sx={{
                    px: 1,
                    py: 0.25,
                    fontSize: "0.6875rem",
                    fontFamily: "'JetBrains Mono', monospace",
                    color: severityColor(s),
                    borderColor: severityColor(s),
                    "&.Mui-selected": { backgroundColor: `${severityColor(s)}22` },
                  }}
                >
                  {s}
                </ToggleButton>
              ))}
            </ToggleButtonGroup>
            <ToggleButton
              size="small"
              value="autoscroll"
              selected={autoScroll}
              onChange={() => setAutoScroll((v) => !v)}
              sx={{ px: 1, fontSize: "0.6875rem" }}
            >
              ⤓ follow
            </ToggleButton>
          </Stack>
        }
      />
      {paused && missed > 0 && (
        <Box sx={{ mb: 1, p: 1, backgroundColor: `${palette.warn}22`, border: `1px solid ${palette.warn}`, borderRadius: 4 }}>
          <Typography variant="caption" sx={{ color: palette.warn, fontFamily: "'JetBrains Mono', monospace" }}>
            ⏸ paused · {missed} event(s) hidden
          </Typography>
        </Box>
      )}
      {lagged && (
        <Box sx={{ mb: 1, p: 1, backgroundColor: `${palette.warn}11`, borderRadius: 4 }}>
          <Typography variant="caption" sx={{ color: palette.warn, fontFamily: "'JetBrains Mono', monospace" }}>
            ⚠ feed is lagging, server dropped low-severity events
          </Typography>
        </Box>
      )}
      <Card>
        <CardContent sx={{ p: 0 }}>
          <Box ref={scrollRef} sx={{ maxHeight: "calc(100vh - 220px)", overflowY: "auto" }}>
            {visible.length === 0 ? (
              <Typography variant="body2" sx={{ p: 3, textAlign: "center" }}>
                Waiting for events… we're tailing your logs.
              </Typography>
            ) : (
              visible.slice().reverse().map((m, i) => <FeedRow key={i} msg={m} />)
            )}
          </Box>
        </CardContent>
      </Card>
    </Box>
  );
}

function FeedRow({ msg }: { msg: FeedMsg }) {
  if (msg.type === "signal") {
    const s = msg as Partial<SignalPublic> & { type: string };
    return (
      <Box
        sx={{
          px: 2,
          py: 1,
          borderBottom: `1px solid ${palette.border}`,
          borderLeft: `3px solid ${severityColor(s.severity || "info")}`,
          display: "flex",
          alignItems: "flex-start",
          gap: 1.5,
          fontFamily: "'JetBrains Mono', monospace",
          fontSize: "0.8125rem",
        }}
      >
        <Box sx={{ color: palette.textMuted, minWidth: 64, pt: 0.25 }}>
          {fmtTime(s.ts)}
        </Box>
        <SeverityChip severity={(s.severity || "info") as Severity} />
        <Box sx={{ flex: 1, minWidth: 0 }}>
          <Box>
            <Box component="span" sx={{ color: palette.info }}>{s.client_ip}</Box>
            <Box component="span" sx={{ color: palette.textMuted }}> · </Box>
            <Box component="span" sx={{ color: palette.text }}>{s.message}</Box>
          </Box>
          {s.evidence && Object.keys(s.evidence).length > 0 && (
            <Box sx={{ color: palette.textMuted, fontSize: "0.75rem", mt: 0.25 }}>
              {JSON.stringify(s.evidence)}
            </Box>
          )}
        </Box>
      </Box>
    );
  }
  if (msg.type === "event") {
    const e = msg as Record<string, unknown>;
    return (
      <Box
        sx={{
          px: 2,
          py: 0.75,
          borderBottom: `1px solid ${palette.border}`,
          borderLeft: `3px solid ${palette.border}`,
          display: "flex",
          alignItems: "center",
          gap: 1.5,
          fontFamily: "'JetBrains Mono', monospace",
          fontSize: "0.75rem",
          color: palette.textMuted,
        }}
      >
        <Box sx={{ minWidth: 64 }}>{fmtTime(e.ts as string)}</Box>
        <Box sx={{ color: palette.textMuted, minWidth: 40 }}>{String(e.method || "GET")}</Box>
        <Box sx={{ color: palette.text }}>{String(e.path || "/")}</Box>
        <Box sx={{ flex: 1 }} />
        <Box>{String(e.client_ip || "")}</Box>
        <Box sx={{ color: Number(e.status) >= 500 ? palette.err : Number(e.status) >= 400 ? palette.warn : palette.ok }}>
          {String(e.status || "")}
        </Box>
      </Box>
    );
  }
  return null;
}
