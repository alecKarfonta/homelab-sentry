import { useEffect, useMemo, useState } from "react";
import { useSearchParams } from "react-router-dom";
import useSWR from "swr";
import {
  Box,
  Button,
  Card,
  CardContent,
  Chip,
  Drawer,
  IconButton,
  Stack,
  Table,
  TableBody,
  TableCell,
  TableContainer,
  TableHead,
  TableRow,
  TextField,
  Tooltip,
  Typography,
} from "@mui/material";
import CloseIcon from "@mui/icons-material/Close";
import BlockIcon from "@mui/icons-material/Block";
import { PageHeader } from "../components/PageHeader";
import { useTimeRange } from "../shell/TimeRange";
import { api } from "../api";
import { fmtNumber, fmtRelative, fmtTime, isInCidrs, palette } from "../format";
import type { AttackerRow } from "../types";

export function AttackersPage() {
  const { minutes } = useTimeRange();
  const [search, setSearch] = useState("");
  const [blockedOnly, setBlockedOnly] = useState(false);
  const [selectedIp, setSelectedIp] = useState<string | null>(null);
  const [params, setParams] = useSearchParams();

  // Pre-fill from ?ip=
  useEffect(() => {
    const ip = params.get("ip");
    if (ip) setSelectedIp(ip);
  }, [params]);

  const { data: attackers } = useSWR(
    ["attackers", minutes],
    () => api.topAttackers(minutes, 100),
    { refreshInterval: 15000 }
  );
  const { data: systemInfo } = useSWR("system-info", () => api.systemInfo(), {
    refreshInterval: 60000,
  });
  const allowlist = systemInfo?.allowlist_networks ?? [];

  const { external, internal } = useMemo(() => {
    const ext: AttackerRow[] = [];
    const intl: AttackerRow[] = [];
    for (const a of attackers || []) {
      if (isInCidrs(a.client_ip, allowlist)) {
        intl.push(a);
      } else {
        ext.push(a);
      }
    }
    // Apply search/blocked filters to external (the actionable set).
    const filterFn = (a: AttackerRow) => {
      if (search && !a.client_ip.includes(search)) return false;
      if (blockedOnly && !a.blocked) return false;
      return true;
    };
    return { external: ext.filter(filterFn), internal: intl.filter(filterFn) };
  }, [attackers, allowlist, search, blockedOnly]);

  const onRowClick = (ip: string) => {
    setSelectedIp(ip);
    setParams({ ip });
  };

  return (
    <Box>
      <PageHeader
        title="Attackers"
        description={`Per-IP activity · last ${fmtMins(minutes)}`}
        actions={
          <Stack direction="row" spacing={1}>
            <TextField
              placeholder="filter by IP…"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              size="small"
              sx={{ width: 220 }}
            />
            <Button
              size="small"
              variant={blockedOnly ? "contained" : "outlined"}
              color={blockedOnly ? "error" : "inherit"}
              onClick={() => setBlockedOnly((v) => !v)}
            >
              blocked only
            </Button>
          </Stack>
        }
      />

      <AttackerTable
        title="External attackers"
        subtitle="Outside the allowlist — actionable threats"
        rows={external}
        onRowClick={onRowClick}
        onBlock={onRowClick}
        emptyHint="No external attacker activity matches the current filter."
        accent={palette.err}
      />

      {internal.length > 0 && (
        <Box sx={{ mt: 3 }}>
          <AttackerTable
            title="Internal / Allowlisted"
            subtitle={`Localhost, LAN, or VPN — generates signals for visibility but never auto-blocked (${allowlist.join(", ") || "none"})`}
            rows={internal}
            onRowClick={onRowClick}
            onBlock={onRowClick}
            emptyHint="No allowlisted activity in window."
            accent={palette.info}
            dimmed
          />
        </Box>
      )}

      <IpDrawer
        ip={selectedIp}
        onClose={() => {
          setSelectedIp(null);
          setParams({});
        }}
      />
    </Box>
  );
}

function AttackerTable({
  title,
  subtitle,
  rows,
  onRowClick,
  onBlock,
  emptyHint,
  accent,
  dimmed = false,
}: {
  title: string;
  subtitle: string;
  rows: AttackerRow[];
  onRowClick: (ip: string) => void;
  onBlock: (ip: string) => void;
  emptyHint: string;
  accent: string;
  dimmed?: boolean;
}) {
  return (
    <Card>
      <Box
        sx={{
          px: 2,
          py: 1,
          borderBottom: `1px solid ${palette.border}`,
          display: "flex",
          alignItems: "center",
          gap: 1,
        }}
      >
        <Box
          component="span"
          sx={{ width: 8, height: 8, borderRadius: "50%", backgroundColor: accent, flexShrink: 0 }}
        />
        <Box sx={{ flex: 1 }}>
          <Typography
            variant="h6"
            sx={{
              fontFamily: "'JetBrains Mono', monospace",
              fontSize: "0.8rem",
              fontWeight: 600,
              letterSpacing: "0.04em",
              textTransform: "uppercase",
            }}
          >
            {title}
          </Typography>
          <Typography variant="caption" sx={{ color: palette.textMuted }}>
            {subtitle}
          </Typography>
        </Box>
        <Chip
          size="small"
          label={`${rows.length}`}
          sx={{
            fontFamily: "'JetBrains Mono', monospace",
            fontSize: "0.7rem",
            color: palette.textMuted,
            border: `1px solid ${palette.border}`,
          }}
          variant="outlined"
        />
      </Box>
      <TableContainer>
        <Table size="small">
          <TableHead>
            <TableRow>
              <TableCell>IP</TableCell>
              <TableCell align="right">hits</TableCell>
              <TableCell align="right">signals</TableCell>
              <TableCell>last seen</TableCell>
              <TableCell>status</TableCell>
              <TableCell align="right">action</TableCell>
            </TableRow>
          </TableHead>
          <TableBody>
            {rows.map((a: AttackerRow) => (
              <TableRow
                key={a.client_ip}
                hover
                onClick={() => onRowClick(a.client_ip)}
                sx={{ cursor: "pointer", opacity: dimmed ? 0.75 : 1 }}
              >
                <TableCell sx={{ fontFamily: "'JetBrains Mono', monospace" }}>{a.client_ip}</TableCell>
                <TableCell align="right" sx={{ fontFamily: "'JetBrains Mono', monospace" }}>
                  {fmtNumber(a.hits)}
                </TableCell>
                <TableCell align="right" sx={{ fontFamily: "'JetBrains Mono', monospace" }}>
                  {fmtNumber(a.signals)}
                </TableCell>
                <TableCell sx={{ fontFamily: "'JetBrains Mono', monospace", color: palette.textMuted }}>
                  {fmtRelative(a.last_seen)}
                </TableCell>
                <TableCell>
                  <StatusPill blocked={a.blocked} allowlisted={dimmed} />
                </TableCell>
                <TableCell align="right">
                  <Tooltip title={dimmed ? "Allowlisted — cannot block" : "Block IP"}>
                    <span>
                      <IconButton
                        size="small"
                        disabled={dimmed}
                        onClick={(e) => {
                          e.stopPropagation();
                          onBlock(a.client_ip);
                        }}
                      >
                        <BlockIcon fontSize="small" />
                      </IconButton>
                    </span>
                  </Tooltip>
                </TableCell>
              </TableRow>
            ))}
            {rows.length === 0 && (
              <TableRow>
                <TableCell colSpan={6}>
                  <Typography variant="body2" sx={{ p: 3, textAlign: "center" }}>
                    {emptyHint}
                  </Typography>
                </TableCell>
              </TableRow>
            )}
          </TableBody>
        </Table>
      </TableContainer>
    </Card>
  );
}

function StatusPill({ blocked, allowlisted = false }: { blocked: boolean; allowlisted?: boolean }) {
  if (allowlisted) {
    return (
      <Chip
        size="small"
        label="● allowlisted"
        sx={{
          borderColor: palette.info,
          color: palette.info,
          fontFamily: "'JetBrains Mono', monospace",
          fontSize: "0.625rem",
        }}
        variant="outlined"
      />
    );
  }
  if (blocked) {
    return (
      <Chip
        size="small"
        label="● blocked"
        sx={{
          borderColor: palette.err,
          color: palette.err,
          fontFamily: "'JetBrains Mono', monospace",
          fontSize: "0.625rem",
        }}
        variant="outlined"
      />
    );
  }
  return (
    <Chip
      size="small"
      label="○ watch"
      sx={{
        borderColor: palette.warn,
        color: palette.warn,
        fontFamily: "'JetBrains Mono', monospace",
        fontSize: "0.625rem",
      }}
      variant="outlined"
    />
  );
}

function IpDrawer({ ip, onClose }: { ip: string | null; onClose: () => void }) {
  const { data: signals } = useSWR(
    ip ? ["ip-signals", ip] : null,
    () => api.listSignals({ client_ip: ip!, limit: 50 })
  );
  const { data: blocks } = useSWR(
    ip ? ["ip-blocks", ip] : null,
    () => api.listBlocks({ client_ip: ip! })
  );

  return (
    <Drawer
      anchor="right"
      open={Boolean(ip)}
      onClose={onClose}
      sx={{ "& .MuiDrawer-paper": { width: { xs: "100%", sm: 460 }, p: 0 } }}
    >
      <Box sx={{ p: 2, borderBottom: `1px solid ${palette.border}`, display: "flex", justifyContent: "space-between", alignItems: "center" }}>
        <Box>
          <Typography variant="h3" sx={{ fontFamily: "'JetBrains Mono', monospace" }}>
            {ip || ""}
          </Typography>
          <Typography variant="caption" sx={{ color: palette.textMuted, fontFamily: "'JetBrains Mono', monospace" }}>
            {blocks && (blocks.items || []).length > 0 ? "blocked" : "not blocked"}
          </Typography>
        </Box>
        <IconButton onClick={onClose} size="small">
          <CloseIcon fontSize="small" />
        </IconButton>
      </Box>
      <Box sx={{ p: 2 }}>
        <Typography variant="h6" sx={{ mb: 1 }}>Signals</Typography>
        <Stack spacing={0.5}>
          {(signals?.items || []).map((s) => (
            <Box
              key={s.id}
              sx={{
                p: 1,
                border: `1px solid ${palette.border}`,
                borderRadius: 4,
                fontFamily: "'JetBrains Mono', monospace",
                fontSize: "0.75rem",
                display: "flex",
                gap: 1,
                alignItems: "flex-start",
              }}
            >
              <span style={{ color: palette.textMuted, minWidth: 56 }}>{fmtTime(s.ts)}</span>
              <span style={{ color: s.severity === "critical" || s.severity === "high" ? palette.err : palette.text }}>
                {s.severity}
              </span>
              <span style={{ flex: 1 }}>{s.message}</span>
            </Box>
          ))}
          {(!signals || signals.items.length === 0) && (
            <Typography variant="body2" sx={{ py: 2, textAlign: "center" }}>
              No signals for this IP.
            </Typography>
          )}
        </Stack>
      </Box>
    </Drawer>
  );
}

function fmtMins(m: number): string {
  if (m < 60) return `${m}m`;
  if (m < 1440) return `${m / 60}h`;
  return `${m / 1440}d`;
}
