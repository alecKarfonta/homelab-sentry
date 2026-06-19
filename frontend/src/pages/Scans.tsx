import { useEffect, useMemo, useState } from "react";
import useSWR, { useSWRConfig } from "swr";
import {
  Alert,
  Box,
  Button,
  Card,
  CardContent,
  Chip,
  Dialog,
  DialogActions,
  DialogContent,
  DialogTitle,
  LinearProgress,
  Stack,
  Table,
  TableBody,
  TableCell,
  TableContainer,
  TableHead,
  TableRow,
  TextField,
  ToggleButton,
  ToggleButtonGroup,
  Tooltip,
  Typography,
} from "@mui/material";
import { PageHeader } from "../components/PageHeader";
import { SeverityChip } from "../components/SeverityChip";
import { api } from "../api";
import { useFeed } from "../useFeed";
import { fmtRelative, fmtTime, palette, severityColor } from "../format";
import type { ScanCheckName, ScanFindingPublic, ScanRunPublic, Severity } from "../types";

const CHECKS: ScanCheckName[] = ["http_probe", "port_scan", "tls"];
const STATUS_COLOR: Record<string, string> = {
  pending: palette.textMuted,
  running: palette.info,
  completed: palette.ok,
  failed: palette.err,
  cancelled: palette.textMuted,
};

export function ScansPage() {
  const { mutate: globalMutate } = useSWRConfig();
  const { data: runsResp, mutate: mutateRuns } = useSWR(
    "scan-runs",
    () => api.listScanRuns({ limit: 50 }),
    { refreshInterval: 4000 }
  );
  const runs: ScanRunPublic[] = runsResp?.items || [];

  const { data: findingsResp, mutate: mutateFindings } = useSWR(
    "scan-findings",
    () => api.listScanFindings({ limit: 200 }),
    { refreshInterval: 6000 }
  );
  const allFindings: ScanFindingPublic[] = findingsResp?.items || [];

  const [dialogOpen, setDialogOpen] = useState(false);
  const [selectedRun, setSelectedRun] = useState<string | null>(null);
  const [severityFilter, setSeverityFilter] = useState<Severity[]>([]);

  // Live updates via WebSocket: refetch on scan events.
  const { messages } = useFeed("alerts");
  useEffect(() => {
    const latest = messages.at(-1) as { type?: string } | undefined;
    if (latest && typeof latest.type === "string" && latest.type.startsWith("scan.")) {
      mutateRuns();
      mutateFindings();
      globalMutate("scan-runs");
      globalMutate("scan-findings");
    }
  }, [messages, mutateRuns, mutateFindings, globalMutate]);

  const visibleFindings = useMemo(() => {
    const filtered = selectedRun
      ? allFindings.filter((f) => f.run_id === selectedRun)
      : allFindings;
    if (severityFilter.length === 0) return filtered;
    return filtered.filter((f) => severityFilter.includes(f.severity));
  }, [allFindings, selectedRun, severityFilter]);

  const running = runs.find((r) => r.status === "running" || r.status === "pending");

  return (
    <Box>
      <PageHeader
        title="Scans"
        description="Periodic + on-demand exposure scans of your services"
        actions={
          <Stack direction="row" spacing={1}>
            {running && (
              <Button
                size="small"
                variant="outlined"
                color="error"
                onClick={async () => {
                  await api.cancelScan(running.id);
                  await mutateRuns();
                }}
              >
                cancel running
              </Button>
            )}
            <Button
              size="small"
              variant="contained"
              onClick={() => setDialogOpen(true)}
            >
              + run scan
            </Button>
          </Stack>
        }
      />

      {running && (
        <Card sx={{ mb: 1.5 }}>
          <CardContent sx={{ py: 1.25, "&:last-child": { pb: 1.25 } }}>
            <Stack direction="row" spacing={1.5} alignItems="center">
              <Typography variant="body2" sx={{ fontFamily: "'JetBrains Mono', monospace" }}>
                {running.status === "running" ? "▶" : "…"} {running.id.slice(0, 8)}
              </Typography>
              <Typography variant="caption" sx={{ color: palette.textMuted, fontFamily: "'JetBrains Mono', monospace" }}>
                {running.targets_done}/{running.targets_total} targets · {running.findings_count} finding(s)
              </Typography>
              <Box sx={{ flex: 1 }}>
                <LinearProgress
                  variant="determinate"
                  value={
                    running.targets_total === 0
                      ? 0
                      : (running.targets_done / running.targets_total) * 100
                  }
                  sx={{
                    height: 6,
                    borderRadius: 3,
                    backgroundColor: palette.border,
                    "& .MuiLinearProgress-bar": { backgroundColor: palette.info },
                  }}
                />
              </Box>
            </Stack>
          </CardContent>
        </Card>
      )}

      <Stack direction="row" spacing={1.5} alignItems="flex-start">
        <Card sx={{ flex: 1, minWidth: 0 }}>
          <CardContent sx={{ py: 1, "&:last-child": { pb: 1 } }}>
            <Typography variant="h6" sx={{ px: 1, py: 0.5 }}>Run history</Typography>
            <TableContainer>
              <Table size="small">
                <TableHead>
                  <TableRow>
                    <TableCell>when</TableCell>
                    <TableCell>trigger</TableCell>
                    <TableCell>status</TableCell>
                    <TableCell>progress</TableCell>
                    <TableCell align="right">findings</TableCell>
                    <TableCell>targets</TableCell>
                    <TableCell>checks</TableCell>
                  </TableRow>
                </TableHead>
                <TableBody>
                  {runs.map((r) => (
                    <TableRow
                      key={r.id}
                      hover
                      selected={selectedRun === r.id}
                      onClick={() =>
                        setSelectedRun((cur) => (cur === r.id ? null : r.id))
                      }
                      sx={{ cursor: "pointer" }}
                    >
                      <TableCell sx={{ fontFamily: "'JetBrains Mono', monospace", color: palette.textMuted, whiteSpace: "nowrap" }}>
                        {fmtTime(r.ts)}
                        <Box component="span" sx={{ ml: 0.5, color: palette.textMuted, opacity: 0.7 }}>
                          ({fmtRelative(r.ts)})
                        </Box>
                      </TableCell>
                      <TableCell>
                        <Box
                          component="span"
                          sx={{
                            fontFamily: "'JetBrains Mono', monospace",
                            fontSize: "0.625rem",
                            color: r.triggered_by === "manual" ? palette.warn : palette.textMuted,
                            border: `1px solid ${r.triggered_by === "manual" ? palette.warn : palette.border}`,
                            padding: "1px 4px",
                            borderRadius: 2,
                          }}
                        >
                          {r.triggered_by}
                        </Box>
                      </TableCell>
                      <TableCell>
                        <Box component="span" sx={{ fontFamily: "'JetBrains Mono', monospace", color: STATUS_COLOR[r.status], fontSize: "0.75rem" }}>
                          {r.status}
                        </Box>
                      </TableCell>
                      <TableCell sx={{ fontFamily: "'JetBrains Mono', monospace", color: palette.textMuted, fontSize: "0.75rem" }}>
                        {r.targets_done}/{r.targets_total}
                      </TableCell>
                      <TableCell align="right" sx={{ fontFamily: "'JetBrains Mono', monospace" }}>
                        {r.findings_count > 0 ? (
                          <span style={{ color: r.findings_count > 5 ? palette.err : palette.warn }}>
                            {r.findings_count}
                          </span>
                        ) : (
                          <span style={{ color: palette.textMuted }}>0</span>
                        )}
                      </TableCell>
                      <TableCell sx={{ fontFamily: "'JetBrains Mono', monospace", color: palette.textMuted, fontSize: "0.75rem", maxWidth: 200, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                        {r.targets.join(", ") || "—"}
                      </TableCell>
                      <TableCell>
                        <Stack direction="row" spacing={0.5}>
                          {r.checks.map((c) => (
                            <Chip
                              key={c}
                              label={c}
                              size="small"
                              variant="outlined"
                              sx={{ fontFamily: "'JetBrains Mono', monospace", fontSize: "0.625rem", height: 18 }}
                            />
                          ))}
                        </Stack>
                      </TableCell>
                    </TableRow>
                  ))}
                  {runs.length === 0 && (
                    <TableRow>
                      <TableCell colSpan={7}>
                        <Typography variant="body2" sx={{ p: 3, textAlign: "center" }}>
                          No scans run yet. Click <strong>+ run scan</strong> above to start one.
                        </Typography>
                      </TableCell>
                    </TableRow>
                  )}
                </TableBody>
              </Table>
            </TableContainer>
          </CardContent>
        </Card>
      </Stack>

      <Card sx={{ mt: 1.5 }}>
        <CardContent sx={{ py: 1, "&:last-child": { pb: 1 } }}>
          <Stack direction="row" spacing={1.5} alignItems="center" sx={{ px: 1, py: 0.5, mb: 0.5 }}>
            <Typography variant="h6" sx={{ flex: 1 }}>
              Findings{selectedRun ? ` · ${selectedRun.slice(0, 8)}` : " · all runs"}
            </Typography>
            {selectedRun && (
              <Button size="small" onClick={() => setSelectedRun(null)}>
                clear filter
              </Button>
            )}
            <ToggleButtonGroup
              size="small"
              value={severityFilter}
              onChange={(_, v) => setSeverityFilter(v as Severity[])}
            >
              {(["critical", "high", "medium", "low", "info"] as Severity[]).map((s) => (
                <ToggleButton
                  key={s}
                  value={s}
                  sx={{
                    px: 1,
                    py: 0.25,
                    fontSize: "0.625rem",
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
          </Stack>
          <TableContainer>
            <Table size="small">
              <TableHead>
                <TableRow>
                  <TableCell>severity</TableCell>
                  <TableCell>check</TableCell>
                  <TableCell>target</TableCell>
                  <TableCell>finding</TableCell>
                  <TableCell>when</TableCell>
                </TableRow>
              </TableHead>
              <TableBody>
                {visibleFindings.map((f) => (
                  <TableRow key={f.id} hover>
                    <TableCell><SeverityChip severity={f.severity} /></TableCell>
                    <TableCell>
                      <Box
                        component="span"
                        sx={{
                          fontFamily: "'JetBrains Mono', monospace",
                          fontSize: "0.625rem",
                          color: palette.info,
                          border: `1px solid ${palette.border}`,
                          padding: "1px 4px",
                          borderRadius: 2,
                        }}
                      >
                        {f.check}
                      </Box>
                    </TableCell>
                    <TableCell sx={{ fontFamily: "'JetBrains Mono', monospace" }}>{f.target}</TableCell>
                    <TableCell>
                      <Box>
                        <Box component="span" sx={{ color: palette.text }}>{f.title}</Box>
                        {f.detail && (
                          <Box
                            component="div"
                            sx={{
                              color: palette.textMuted,
                              fontSize: "0.75rem",
                              mt: 0.25,
                              maxWidth: 600,
                            }}
                          >
                            {f.detail}
                          </Box>
                        )}
                      </Box>
                    </TableCell>
                    <TableCell sx={{ fontFamily: "'JetBrains Mono', monospace", color: palette.textMuted, whiteSpace: "nowrap" }}>
                      <Tooltip title={f.ts}>
                        <span>{fmtRelative(f.ts)}</span>
                      </Tooltip>
                    </TableCell>
                  </TableRow>
                ))}
                {visibleFindings.length === 0 && (
                  <TableRow>
                    <TableCell colSpan={5}>
                      <Typography variant="body2" sx={{ p: 3, textAlign: "center" }}>
                        {allFindings.length === 0
                          ? "No findings yet."
                          : "No findings match the current filter."}
                      </Typography>
                    </TableCell>
                  </TableRow>
                )}
              </TableBody>
            </Table>
          </TableContainer>
        </CardContent>
      </Card>

      <TriggerScanDialog
        open={dialogOpen}
        onClose={() => setDialogOpen(false)}
        onTriggered={async () => {
          await mutateRuns();
          await globalMutate("scan-runs");
          setDialogOpen(false);
        }}
      />
    </Box>
  );
}

function TriggerScanDialog({
  open,
  onClose,
  onTriggered,
}: {
  open: boolean;
  onClose: () => void;
  onTriggered: () => void;
}) {
  const [targetsText, setTargetsText] = useState("");
  const [derivedTargets, setDerivedTargets] = useState<string[]>([]);
  const [checks, setChecks] = useState<ScanCheckName[]>([...CHECKS]);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  // Pre-fill the hint with the targets that would be used if left empty.
  useEffect(() => {
    if (!open) return;
    api
      .scanTargets()
      .then((r) => setDerivedTargets(r.targets))
      .catch(() => setDerivedTargets([]));
  }, [open]);

  const submit = async () => {
    setError("");
    setLoading(true);
    try {
      const targets = targetsText
        .split(/[\s,]+/)
        .map((s) => s.trim())
        .filter(Boolean);
      await api.triggerScan({
        targets: targets.length > 0 ? targets : undefined,
        checks,
      });
      onTriggered();
    } catch (e) {
      setError(e instanceof Error ? e.message : "scan trigger failed");
    } finally {
      setLoading(false);
    }
  };

  return (
    <Dialog open={open} onClose={onClose} fullWidth maxWidth="sm">
      <DialogTitle>Run scan</DialogTitle>
      <DialogContent>
        <Stack spacing={2} sx={{ mt: 1 }}>
          {error && <Alert severity="error" variant="outlined">{error}</Alert>}
          <TextField
            label="Targets (one per line / comma-separated)"
            placeholder="stockastic.us&#10;grafana.example.com"
            value={targetsText}
            onChange={(e) => setTargetsText(e.target.value)}
            multiline
            rows={3}
            helperText={
              derivedTargets.length > 0
                ? `Leave empty to use derived targets: ${derivedTargets.join(", ")}`
                : "Leave empty to use targets derived from your configured services."
            }
            sx={{ "& .MuiInputBase-input": { fontFamily: "'JetBrains Mono', monospace", fontSize: "0.8125rem" } }}
          />
          <Box>
            <Typography variant="h6" sx={{ mb: 0.5 }}>Checks</Typography>
            <ToggleButtonGroup
              value={checks}
              onChange={(_, v) => setChecks(v as ScanCheckName[])}
              size="small"
            >
              {CHECKS.map((c) => (
                <ToggleButton
                  key={c}
                  value={c}
                  sx={{
                    fontFamily: "'JetBrains Mono', monospace",
                    fontSize: "0.75rem",
                  }}
                >
                  {c}
                </ToggleButton>
              ))}
            </ToggleButtonGroup>
            <Typography variant="caption" sx={{ display: "block", color: palette.textMuted, mt: 1 }}>
              <strong>http_probe</strong>: probes a curated list of exploit paths for non-404 responses.<br />
              <strong>port_scan</strong>: TCP connect scan on common ports (web, ssh, db, redis, …).<br />
              <strong>tls</strong>: validates the cert chain + expiry on :443.
            </Typography>
          </Box>
          <Alert severity="info" variant="outlined">
            Targets are scanned <strong>from the worker's network</strong>. For internet
            exposure tests, run from outside the homelab. Findings persist and feed the
            dashboard regardless of where the scan originates.
          </Alert>
        </Stack>
      </DialogContent>
      <DialogActions>
        <Button onClick={onClose}>Cancel</Button>
        <Button variant="contained" onClick={submit} disabled={loading || checks.length === 0}>
          {loading ? "Queuing…" : "Run scan"}
        </Button>
      </DialogActions>
    </Dialog>
  );
}
