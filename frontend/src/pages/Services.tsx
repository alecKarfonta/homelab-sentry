import useSWR from "swr";
import {
  Box,
  Card,
  CardContent,
  Chip,
  Stack,
  Typography,
} from "@mui/material";
import { PageHeader } from "../components/PageHeader";
import { api } from "../api";
import { fmtCompact, fmtNumber, palette } from "../format";

export function ServicesPage() {
  const { data: services } = useSWR("services", api.listServices);
  const { data: health } = useSWR("services-health", () => api.servicesHealth(60), {
    refreshInterval: 15000,
  });

  return (
    <Box>
      <PageHeader title="Services" description="Configured services (v1: read-only)" />
      <Stack spacing={1}>
        {(services || []).map((s) => {
          const h = (health || []).find((x) => x.service_id === s.id);
          const ok = h?.last_reload_ok !== false;
          return (
            <Card key={s.id}>
              <CardContent sx={{ py: 1.5, "&:last-child": { pb: 1.5 } }}>
                <Stack direction="row" spacing={1.5} alignItems="center">
                  <Box
                    component="span"
                    sx={{
                      width: 8,
                      height: 8,
                      borderRadius: "50%",
                      backgroundColor: ok ? palette.ok : palette.err,
                      boxShadow: `0 0 6px ${ok ? palette.ok : palette.err}88`,
                    }}
                  />
                  <Box sx={{ flex: 1, minWidth: 0 }}>
                    <Stack direction="row" spacing={1} alignItems="center">
                      <Typography sx={{ fontFamily: "'JetBrains Mono', monospace", fontWeight: 500, fontSize: "0.9rem" }}>
                        {s.name}
                      </Typography>
                      <Chip
                        label={s.log_source_type}
                        size="small"
                        variant="outlined"
                        sx={{ fontFamily: "'JetBrains Mono', monospace", fontSize: "0.625rem", height: 20 }}
                      />
                      <Chip
                        label={s.enforcement_type}
                        size="small"
                        variant="outlined"
                        sx={{ fontFamily: "'JetBrains Mono', monospace", fontSize: "0.625rem", height: 20 }}
                      />
                    </Stack>
                    {s.description && (
                      <Typography variant="body2" sx={{ mt: 0.25 }}>{s.description}</Typography>
                    )}
                  </Box>
                  <Box sx={{ textAlign: "right" }}>
                    <Typography sx={{ fontFamily: "'JetBrains Mono', monospace", fontSize: "0.9rem" }}>
                      {fmtCompact(h?.events_1h ?? 0)}/h
                    </Typography>
                    <Typography variant="caption" sx={{ color: palette.textMuted, fontFamily: "'JetBrains Mono', monospace" }}>
                      {fmtNumber(h?.blocks ?? 0)} blocks
                    </Typography>
                  </Box>
                </Stack>
                {h?.last_error && (
                  <Typography variant="caption" sx={{ color: palette.err, mt: 1, display: "block", fontFamily: "'JetBrains Mono', monospace" }}>
                    ⚠ {h.last_error}
                  </Typography>
                )}
              </CardContent>
            </Card>
          );
        })}
        {(!services || services.length === 0) && (
          <Card>
            <CardContent>
              <Typography variant="body2" sx={{ py: 3, textAlign: "center" }}>
                No services configured. Edit <code>config/services.yaml</code> and restart the worker.
              </Typography>
            </CardContent>
          </Card>
        )}
      </Stack>
    </Box>
  );
}
