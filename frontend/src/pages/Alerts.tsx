import useSWR, { useSWRConfig } from "swr";
import {
  Box,
  Button,
  Card,
  CardContent,
  Chip,
  Stack,
  Typography,
} from "@mui/material";
import { PageHeader } from "../components/PageHeader";
import { SeverityChip } from "../components/SeverityChip";
import { api } from "../api";
import { fmtRelative, fmtTime, palette, severityColor } from "../format";

export function AlertsPage() {
  const { mutate: globalMutate } = useSWRConfig();
  const { data: alerts, mutate } = useSWR("alerts", () =>
    api.listAlerts({ status: ["firing", "acknowledged"], limit: 200 })
  );

  const onAck = async (id: string) => {
    await api.ackAlert(id);
    await mutate();
  };
  const onAckAll = async () => {
    await api.ackAllAlerts();
    await mutate();
    await globalMutate("alerts");
  };

  const firing = (alerts?.items || []).filter((a) => a.status === "firing");
  const acked = (alerts?.items || []).filter((a) => a.status === "acknowledged");

  return (
    <Box>
      <PageHeader
        title="Alerts"
        description={`${firing.length} firing · ${acked.length} acknowledged`}
        actions={
          firing.length > 0 && (
            <Button variant="outlined" onClick={onAckAll}>ack all firing</Button>
          )
        }
      />
      <Stack spacing={1}>
        {firing.length === 0 && acked.length === 0 && (
          <Card>
            <CardContent>
              <Typography variant="body2" sx={{ py: 3, textAlign: "center" }}>
                No active alerts.
              </Typography>
            </CardContent>
          </Card>
        )}
        {[...firing, ...acked].map((a) => {
          const c = severityColor(a.severity);
          return (
            <Card key={a.id} sx={{ borderLeft: `3px solid ${c}` }}>
              <CardContent sx={{ py: 1.5, "&:last-child": { pb: 1.5 } }}>
                <Stack direction="row" spacing={1.5} alignItems="center">
                  <SeverityChip severity={a.severity} />
                  <Box sx={{ flex: 1, minWidth: 0 }}>
                    <Typography sx={{ fontSize: "0.875rem", fontWeight: 500 }}>
                      {a.title}
                    </Typography>
                    <Typography variant="caption" sx={{ color: palette.textMuted, fontFamily: "'JetBrains Mono', monospace" }}>
                      {fmtTime(a.ts)} · last signal {fmtRelative(a.last_signal_ts)} · {a.client_ip || "—"}
                    </Typography>
                  </Box>
                  {a.status === "firing" ? (
                    <Button size="small" variant="outlined" onClick={() => onAck(a.id)}>
                      ack
                    </Button>
                  ) : (
                    <Chip
                      label="acked"
                      size="small"
                      variant="outlined"
                      sx={{ color: palette.textMuted, borderColor: palette.border, fontFamily: "'JetBrains Mono', monospace" }}
                    />
                  )}
                </Stack>
              </CardContent>
            </Card>
          );
        })}
      </Stack>
    </Box>
  );
}
