import { Grid, Box, Link as MuiLink, Chip, Stack, Typography } from "@mui/material";
import { Link } from "react-router-dom";
import useSWR from "swr";
import { PageHeader } from "../components/PageHeader";
import {
  AlertsOverTimeChart,
  ChartCard,
  Donut,
  Heatmap,
  LeaderBars,
  ServicesTrafficChart,
  StackedSeverityArea,
} from "../components/charts";
import { useTimeRange } from "../shell/TimeRange";
import { api } from "../api";
import { fmtNumber, palette, severityColor } from "../format";

const CATEGORY_COLORS: Record<string, string> = {
  cve_probe: palette.high,
  scanner_ua: palette.medium,
  auth_abuse: palette.critical,
  rate_burst: palette.low,
  geo: palette.info,
  custom: palette.textMuted,
};

export function AnalyticsPage() {
  const { minutes } = useTimeRange();

  const { data: sev } = useSWR(["ev-sev", minutes], () => api.eventsBySeverity(minutes, 15), {
    refreshInterval: 30000,
  });
  const { data: heatmap } = useSWR(
    ["heat", minutes],
    () => api.attacksHeatmap(Math.max(minutes, 10080)),
    { refreshInterval: 60000 }
  );
  const { data: leaders } = useSWR(["leaders", minutes], () => api.attackLeaders(minutes, 12), {
    refreshInterval: 30000,
  });
  const { data: cats } = useSWR(["cats", minutes], () => api.attackCategories(minutes), {
    refreshInterval: 30000,
  });
  const { data: servicesTraffic } = useSWR(
    ["svc-traffic", minutes],
    () => api.servicesTraffic(Math.min(minutes, 1440), 5),
    { refreshInterval: 30000 }
  );
  const { data: alerts } = useSWR(
    ["alerts-time", Math.max(Math.ceil(minutes / 1440), 1)],
    () => api.alertsOverTime(Math.max(Math.ceil(minutes / 1440), 1)),
    { refreshInterval: 60000 }
  );
  const { data: statusBd } = useSWR(["status-bd", minutes], () => api.statusBreakdown(minutes), {
    refreshInterval: 30000,
  });
  const { data: countries } = useSWR(
    ["countries", minutes],
    () => api.topCountries(minutes, 10),
    { refreshInterval: 60000 }
  );

  const catDonut = (cats || []).map((c) => ({
    label: c.category,
    value: c.count,
    color: CATEGORY_COLORS[c.category] || palette.textMuted,
  }));

  return (
    <Box>
      <PageHeader
        title="Analytics"
        description={`Events · attacks · alerts · traffic — last ${humanRange(minutes)}`}
      />
      <Grid container spacing={1.5}>
        {/* Big stacked severity area — the headline */}
        <Grid item xs={12}>
          <ChartCard
            title="events by severity"
            subtitle="One bar per severity; spikes highlight scanner waves"
            height={300}
          >
            <StackedSeverityArea data={sev || []} />
          </ChartCard>
        </Grid>

        {/* Heatmap — temporal patterns */}
        <Grid item xs={12} md={8}>
          <ChartCard
            title="attack heatmap"
            subtitle="Signals by day-of-week × hour-of-day · last 7d"
            height={260}
          >
            <Heatmap cells={heatmap || []} />
          </ChartCard>
        </Grid>

        {/* Status breakdown donut */}
        <Grid item xs={12} md={4}>
          <ChartCard title="http status classes" height={260}>
            <Box sx={{ height: "70%" }}>
              <Donut
                data={(statusBd || []).map((s) => ({
                  label: s.cls,
                  value: s.count,
                  color:
                    s.cls === "2xx"
                      ? palette.ok
                      : s.cls === "3xx"
                      ? palette.info
                      : s.cls === "4xx"
                      ? palette.warn
                      : s.cls === "5xx"
                      ? palette.err
                      : palette.textMuted,
                }))}
                emptyHint="No events yet."
              />
            </Box>
            <Stack direction="row" spacing={1} justifyContent="center" sx={{ mt: 1, flexWrap: "wrap", gap: 0.5 }}>
              {(statusBd || []).map((s) => (
                <Chip
                  key={s.cls}
                  size="small"
                  label={`${s.cls} ${s.pct}%`}
                  variant="outlined"
                  sx={{ fontFamily: "'JetBrains Mono', monospace", fontSize: "0.625rem", height: 18 }}
                />
              ))}
            </Stack>
          </ChartCard>
        </Grid>

        {/* Attackers leaderboard */}
        <Grid item xs={12} md={6}>
          <ChartCard
            title="top attackers"
            subtitle={`By signal count · last ${humanRange(minutes)}`}
            height={260}
          >
            <LeaderBars
              valueLabel="signals"
              rows={(leaders || []).map((a) => ({
                label: a.client_ip,
                value: a.signals,
                color: severityColor(a.severity_max || "medium"),
                href: `/attackers?ip=${encodeURIComponent(a.client_ip)}`,
                badge: a.blocked ? "blocked" : a.severity_max || undefined,
                badgeColor: a.blocked ? palette.err : severityColor(a.severity_max || "medium"),
              }))}
            />
          </ChartCard>
        </Grid>

        {/* Categories donut */}
        <Grid item xs={12} md={6}>
          <ChartCard
            title="attack categories"
            subtitle={`Breakdown · last ${humanRange(minutes)}`}
            height={260}
          >
            <Box sx={{ height: "100%" }}>
              <Donut data={catDonut} emptyHint="No signals yet." />
            </Box>
            <Stack direction="row" spacing={1} justifyContent="center" sx={{ mt: -3, flexWrap: "wrap", gap: 0.5 }}>
              {(cats || []).map((c) => (
                <Chip
                  key={c.category}
                  size="small"
                  label={
                    <span style={{ color: CATEGORY_COLORS[c.category] || palette.textMuted }}>
                      ● {c.category}
                    </span>
                  }
                  variant="outlined"
                  sx={{ fontFamily: "'JetBrains Mono', monospace", fontSize: "0.625rem", height: 18 }}
                />
              ))}
            </Stack>
          </ChartCard>
        </Grid>

        {/* Services traffic comparison */}
        <Grid item xs={12} md={8}>
          <ChartCard
            title="service traffic"
            subtitle="Per-service request rate · last hour"
            height={260}
          >
            <ServicesTrafficChart data={servicesTraffic || []} />
          </ChartCard>
        </Grid>

        {/* Top countries (informational until geo enrichment lands) */}
        <Grid item xs={12} md={4}>
          <ChartCard
            title="top countries"
            subtitle="By event count · populated once geo-IP enrichment lands"
            height={260}
          >
            <LeaderBars
              valueLabel="events"
              emptyHint="No geo enrichment configured yet."
              rows={(countries || []).map((c) => ({
                label: c.country,
                value: c.count,
                color: palette.info,
              }))}
            />
          </ChartCard>
        </Grid>

        {/* Alerts over time */}
        <Grid item xs={12}>
          <ChartCard
            title="alerts over time"
            subtitle={`Firing vs acknowledged vs resolved · last ${Math.max(
              Math.ceil(minutes / 1440),
              1
            )}d`}
            height={220}
          >
            <AlertsOverTimeChart data={alerts || []} />
          </ChartCard>
        </Grid>
      </Grid>

      <Box sx={{ mt: 2, textAlign: "center" }}>
        <Typography variant="caption" sx={{ color: palette.textMuted, fontFamily: "'JetBrains Mono', monospace" }}>
          Showing {fmtNumber(sev?.length || 0)} time bucket(s) ·{" "}
          <MuiLink component={Link} to="/live" sx={{ color: palette.info }}>
            view live feed →
          </MuiLink>
        </Typography>
      </Box>
    </Box>
  );
}

function humanRange(minutes: number): string {
  if (minutes < 60) return `${minutes}m`;
  if (minutes < 1440) return `${minutes / 60}h`;
  if (minutes < 10080) return `${minutes / 1440}d`;
  return `${minutes / 10080}w`;
}
