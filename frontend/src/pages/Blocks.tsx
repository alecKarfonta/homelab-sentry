import { useState } from "react";
import useSWR from "swr";
import {
  Alert,
  Box,
  Button,
  Card,
  Checkbox,
  Dialog,
  DialogActions,
  DialogContent,
  DialogTitle,
  FormControl,
  FormControlLabel,
  Radio,
  RadioGroup,
  Stack,
  Table,
  TableBody,
  TableCell,
  TableContainer,
  TableHead,
  TableRow,
  TextField,
  Typography,
} from "@mui/material";
import { PageHeader } from "../components/PageHeader";
import { SeverityChip } from "../components/SeverityChip";
import { api } from "../api";
import { fmtRelative, fmtTime, palette } from "../format";
import type { BlockPublic, ServicePublic } from "../types";

const STATUSES = ["pending_apply", "active", "pending_remove", "expired", "failed"];

export function BlocksPage() {
  const { data: services } = useSWR("services", api.listServices);
  const { data: blocks, mutate } = useSWR("blocks", () =>
    api.listBlocks({ status: ["pending_apply", "active", "failed"] })
  );

  const [dialogOpen, setDialogOpen] = useState(false);

  const onUnblock = async (b: BlockPublic) => {
    await api.unblock(b.id);
    await mutate();
  };

  const pending = (blocks?.items || []).filter((b) => b.status === "pending_apply");
  const failed = (blocks?.items || []).filter((b) => b.status === "failed");
  const active = (blocks?.items || []).filter((b) => b.status === "active");

  return (
    <Box>
      <PageHeader
        title="Blocks"
        description={`${active.length} active · ${pending.length} pending · ${failed.length} failed`}
        actions={<Button variant="contained" onClick={() => setDialogOpen(true)}>+ block IP</Button>}
      />
      {failed.length > 0 && (
        <Alert severity="error" variant="outlined" sx={{ mb: 2 }}>
          {failed.length} block(s) failed enforcement. See Services → enforcement health.
        </Alert>
      )}
      <Card sx={{ mb: 2 }}>
        <TableContainer>
          <Table size="small">
            <TableHead>
              <TableRow>
                <TableCell>IP</TableCell>
                <TableCell>service</TableCell>
                <TableCell>severity</TableCell>
                <TableCell>reason</TableCell>
                <TableCell>source</TableCell>
                <TableCell>expires</TableCell>
                <TableCell>status</TableCell>
                <TableCell align="right">action</TableCell>
              </TableRow>
            </TableHead>
            <TableBody>
              {[...pending, ...active, ...failed].map((b) => {
                const svc = (services || []).find((s) => s.id === b.service_id);
                return (
                  <TableRow key={b.id} hover>
                    <TableCell sx={{ fontFamily: "'JetBrains Mono', monospace" }}>{b.client_ip}</TableCell>
                    <TableCell>{svc?.name || b.service_id}</TableCell>
                    <TableCell><SeverityChip severity={b.severity} /></TableCell>
                    <TableCell sx={{ maxWidth: 280, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                      {b.reason}
                    </TableCell>
                    <TableCell>
                      <Box
                        component="span"
                        sx={{
                          fontFamily: "'JetBrains Mono', monospace",
                          fontSize: "0.625rem",
                          padding: "1px 4px",
                          borderRadius: 2,
                          color: b.source === "auto" ? palette.info : palette.textMuted,
                          border: `1px solid ${b.source === "auto" ? palette.info : palette.border}`,
                        }}
                      >
                        {b.source}
                      </Box>
                    </TableCell>
                    <TableCell sx={{ fontFamily: "'JetBrains Mono', monospace", color: palette.textMuted }}>
                      {b.expires_at ? fmtRelative(b.expires_at) : "never"}
                    </TableCell>
                    <TableCell>
                      <StatusBadge status={b.status} />
                    </TableCell>
                    <TableCell align="right">
                      {b.status !== "pending_remove" && b.status !== "expired" && (
                        <Button size="small" variant="outlined" onClick={() => onUnblock(b)}>
                          unblock
                        </Button>
                      )}
                    </TableCell>
                  </TableRow>
                );
              })}
              {(blocks?.items || []).length === 0 && (
                <TableRow>
                  <TableCell colSpan={8}>
                    <Typography variant="body2" sx={{ p: 3, textAlign: "center" }}>
                      No active blocks.
                    </Typography>
                  </TableCell>
                </TableRow>
              )}
            </TableBody>
          </Table>
        </TableContainer>
      </Card>
      <BlockDialog
        open={dialogOpen}
        services={services || []}
        onClose={() => setDialogOpen(false)}
        onCreated={async () => {
          await mutate();
          setDialogOpen(false);
        }}
      />
    </Box>
  );
}

function StatusBadge({ status }: { status: string }) {
  const c =
    status === "active" ? palette.ok :
    status === "pending_apply" ? palette.warn :
    status === "failed" ? palette.err :
    status === "pending_remove" ? palette.info :
    palette.textMuted;
  return (
    <Box
      component="span"
      sx={{
        fontFamily: "'JetBrains Mono', monospace",
        fontSize: "0.625rem",
        color: c,
        border: `1px solid ${c}`,
        padding: "1px 4px",
        borderRadius: 2,
      }}
    >
      {status}
    </Box>
  );
}

function BlockDialog({
  open,
  services,
  onClose,
  onCreated,
}: {
  open: boolean;
  services: ServicePublic[];
  onClose: () => void;
  onCreated: () => void;
}) {
  const [ip, setIp] = useState("");
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [ttl, setTtl] = useState<number>(24);
  const [reason, setReason] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  const toggle = (id: string) => {
    setSelected((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  };

  const onSubmit = async () => {
    setLoading(true);
    setError("");
    try {
      const everywhere = selected.size === 0 || selected.size === services.length;
      await api.createBlock({
        ip,
        service_ids: everywhere ? [] : Array.from(selected),
        everywhere,
        ttl_hours: ttl === 0 ? null : ttl,
        reason,
      });
      setIp("");
      setReason("");
      setSelected(new Set());
      onCreated();
    } catch (e) {
      setError(e instanceof Error ? e.message : "block failed");
    } finally {
      setLoading(false);
    }
  };

  return (
    <Dialog open={open} onClose={onClose} fullWidth maxWidth="sm">
      <DialogTitle>Block IP</DialogTitle>
      <DialogContent>
        <Stack spacing={2} sx={{ mt: 1 }}>
          {error && <Alert severity="error" variant="outlined">{error}</Alert>}
          <TextField
            label="IP / CIDR"
            value={ip}
            onChange={(e) => setIp(e.target.value)}
            placeholder="164.92.107.174"
            required
            sx={{ fontFamily: "'JetBrains Mono', monospace" }}
          />
          <Box>
            <Typography variant="h6" sx={{ mb: 1 }}>Apply to</Typography>
            <Stack direction="row" spacing={1} flexWrap="wrap" gap={1}>
              {services.map((s) => (
                <FormControlLabel
                  key={s.id}
                  control={<Checkbox size="small" checked={selected.has(s.id)} onChange={() => toggle(s.id)} />}
                  label={s.name}
                  slotProps={{ typography: { variant: "body2" } }}
                />
              ))}
              {services.length === 0 && (
                <Typography variant="body2">All services (none configured)</Typography>
              )}
            </Stack>
            {services.length > 0 && (
              <Typography variant="caption" sx={{ color: palette.textMuted, mt: 0.5, display: "block" }}>
                Empty selection = block everywhere.
              </Typography>
            )}
          </Box>
          <Box>
            <Typography variant="h6" sx={{ mb: 1 }}>Duration</Typography>
            <FormControl>
              <RadioGroup row value={ttl} onChange={(e) => setTtl(Number(e.target.value))}>
                <FormControlLabel value={1} control={<Radio size="small" />} label="1h" />
                <FormControlLabel value={24} control={<Radio size="small" />} label="24h" />
                <FormControlLabel value={168} control={<Radio size="small" />} label="7d" />
                <FormControlLabel value={0} control={<Radio size="small" />} label="never" />
              </RadioGroup>
            </FormControl>
          </Box>
          <TextField
            label="Reason (required)"
            value={reason}
            onChange={(e) => setReason(e.target.value)}
            required
            multiline
            rows={2}
          />
        </Stack>
      </DialogContent>
      <DialogActions>
        <Button onClick={onClose}>Cancel</Button>
        <Button
          variant="contained"
          onClick={onSubmit}
          disabled={!ip || !reason || loading}
        >
          {loading ? "Applying…" : "Block"}
        </Button>
      </DialogActions>
    </Dialog>
  );
}
