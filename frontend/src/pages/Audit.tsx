import { useState } from "react";
import useSWR from "swr";
import {
  Box,
  Card,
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
import { api } from "../api";
import { fmtTime, palette } from "../format";

export function AuditPage() {
  const [action, setAction] = useState("");
  const { data: audit } = useSWR(["audit", action], () =>
    api.listAudit({ limit: 200, action: action || undefined })
  );

  return (
    <Box>
      <PageHeader
        title="Audit log"
        description="Append-only record of every state-changing action"
        actions={
          <TextField
            placeholder="filter by action…"
            value={action}
            onChange={(e) => setAction(e.target.value)}
            size="small"
            sx={{ width: 220 }}
          />
        }
      />
      <Card>
        <TableContainer>
          <Table size="small">
            <TableHead>
              <TableRow>
                <TableCell>time</TableCell>
                <TableCell>actor</TableCell>
                <TableCell>kind</TableCell>
                <TableCell>action</TableCell>
                <TableCell>target</TableCell>
                <TableCell>after</TableCell>
              </TableRow>
            </TableHead>
            <TableBody>
              {(audit?.items || []).map((a) => (
                <TableRow key={a.id} hover>
                  <TableCell sx={{ fontFamily: "'JetBrains Mono', monospace", color: palette.textMuted, whiteSpace: "nowrap" }}>
                    {fmtTime(a.ts)}
                  </TableCell>
                  <TableCell sx={{ fontFamily: "'JetBrains Mono', monospace" }}>
                    {a.actor_user_id ? a.actor_user_id.slice(0, 8) : "system"}
                  </TableCell>
                  <TableCell>
                    <Box
                      component="span"
                      sx={{
                        fontFamily: "'JetBrains Mono', monospace",
                        fontSize: "0.625rem",
                        padding: "1px 4px",
                        borderRadius: 2,
                        color: a.actor_kind === "rule" ? palette.info : a.actor_kind === "system" ? palette.textMuted : palette.warn,
                        border: `1px solid ${palette.border}`,
                      }}
                    >
                      {a.actor_kind}
                    </Box>
                  </TableCell>
                  <TableCell sx={{ fontFamily: "'JetBrains Mono', monospace" }}>{a.action}</TableCell>
                  <TableCell sx={{ fontFamily: "'JetBrains Mono', monospace", color: palette.textMuted }}>
                    {a.target_type}/{a.target_id.slice(0, 8)}
                  </TableCell>
                  <TableCell sx={{ fontFamily: "'JetBrains Mono', monospace", fontSize: "0.75rem", color: palette.textMuted, maxWidth: 400, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                    {Object.keys(a.after || {}).length > 0 ? JSON.stringify(a.after) : "—"}
                  </TableCell>
                </TableRow>
              ))}
              {(!audit || audit.items.length === 0) && (
                <TableRow>
                  <TableCell colSpan={6}>
                    <Typography variant="body2" sx={{ p: 3, textAlign: "center" }}>
                      No audit entries yet.
                    </Typography>
                  </TableCell>
                </TableRow>
              )}
            </TableBody>
          </Table>
        </TableContainer>
      </Card>
    </Box>
  );
}
