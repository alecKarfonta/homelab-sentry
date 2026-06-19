import { Box, Card, CardContent, Grid, Stack, Typography } from "@mui/material";
import useSWR from "swr";
import {
  Cell,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
} from "recharts";
import { PageHeader } from "../components/PageHeader";
import { StatCard } from "../components/StatCard";
import { SeverityChip } from "../components/SeverityChip";
import {
  ChartCard,
  LeaderBars,
  Sparkline,
  StackedSeverityArea,
} from "../components/charts";
import { useTimeRange } from "../shell/TimeRange";
import { api } from "../api";
import { fmtCompact, fmtNumber, fmtTime, palette } from "../format";
import type { ServiceHealth, SignalPublic } from "../types";

export function OverviewPage() {
  const { minutes } = useTimeRange();
  const { data: stats } = useSWR(["overview", minutes], () => api.overview(minutes), {
    refreshInterval: 5000,
  });
  const { data: sevBuckets } = useSWR(
    ["events-severity", minutes],
    () => api.eventsBySeverity(minutes, minutes >= 1440 ? 30 : 10),
    { refreshInterval: 15000 }
  );
  const { data: sevShort } = useSWR(
    ["events-severity-short"],
    () => api.eventsBySeverity(60, 5),
    { refreshInterval: 10000 }
  );
  // Mini sparkline series: total events per bucket over the last hour.
  const sparkData = (sevShort || []).map((b) => b.info + b.low + b.medium + b.high + b.critical);
  const { data: attackers } = useSWR(["attackers", minutes], () => api.topAttackers(minutes, 8), {
    refreshInterval: 15000,
  });
  const { data: categories } = useSWR(["categories", minutes], () => api.attackCategories(minutes), {
    refreshInterval: 30000,
  });
  const { data: servicesHealth } = useSWR(["services-health"], () => api.servicesHealth(60), {
    refreshInterval: 15000,
  });
  const { data: recentSignals } = useSWR(
    ["recent-signals", minutes],
    () => api.listSignals({ limit: 10, severity: ["high", "critical"] }),
    { refreshInterval: 10000 }
  );

  const totalCat = (categories || []).reduce((s, c) => s + c.count, 0) || 1;

  // Per-service sparkline data.
  const servicesWithSpark = useServiceSparks(servicesHealth || []);

  return (
    <Box>
      <PageHeader
        title="Overview"
        description={`State of homelab security · last ${fmtMinutes(minutes)}`}
      />
      <Grid container spacing={1.5} sx={{ mb: 2 }}>
        <Grid item xs={6} md={2}>
          <StatCard label="events" value={fmtCompact(stats?.events_24h ?? 0)} sub="in window" />
        </Grid>
        <Grid item xs={6} md={2}>
          <StatCard label="signals" value={fmtCompact(stats?.signals_24h ?? 0)} accent={palette.warn} />
        </Grid>
        <Grid item xs={6} md={2}>
          <StatCard
            label="blocked IPs"
            value={fmtNumber(stats?.active_blocks ?? 0)}
            sub={`${stats?.pending_blocks ?? 0} pending`}
            accent={palette.high}
          />
        </Grid>
        <Grid item xs={6} md={2}>
          <StatCard
            label="firing alerts"
            value={fmtNumber(stats?.firing_alerts ?? 0)}
            alert={(stats?.firing_alerts ?? 0) > 0}
          />
        </Grid>
        <Grid item xs={6} md={2}>
          <StatCard
            label="health"
            value={`${stats?.health_score ?? 100}`}
            accent={
              (stats?.health_score ?? 100) >= 80
                ? palette.ok
                : (stats?.health_score ?? 100) >= 50
                ? palette.warn
                : palette.err
            }
          />
        </Grid>
        <Grid item xs={6} md={2}>
          <StatCard
            label="enforce lag p95"
            value={stats?.enforcement_lag_p95_seconds != null ? `${stats.enforcement_lag_p95_seconds.toFixed(1)}s` : "—"}
          />
        </Grid>
      </Grid>

      <Grid container spacing={1.5}>
        <Grid item xs={12} md={8}>
          <ChartCard
            title="events by severity"
            subtitle={`Stacked · last ${fmtMinutes(minutes)} · scanner waves show as red spikes`}
            height={280}
          >
            <StackedSeverityArea data={sevBuckets || []} />
          </ChartCard>
        </Grid>
        <Grid item xs={12} md={4}>
          <Card sx={{ height: 280 }}>
            <CardContent>
              <Typography variant="h6" sx={{ mb: 1 }}>Top attackers</Typography>
              <LeaderBars
                valueLabel="signals"
                emptyHint="No attacker activity in window."
                rows={(attackers || []).map((a) => ({
                  label: a.client_ip,
                  value: a.signals,
                  color: a.blocked ? palette.err : palette.warn,
                  href: `/attackers?ip=${encodeURIComponent(a.client_ip)}`,
                  badge: a.blocked ? "blocked" : undefined,
                  badgeColor: a.blocked ? palette.err : undefined,
                }))}
              />
            </CardContent>
          </Card>
        </Grid>

        <Grid item xs={12} md={4}>
          <Card sx={{ height: 240 }}>
            <CardContent>
              <Typography variant="h6" sx={{ mb: 1 }}>Attack categories</Typography>
              {(categories || []).length === 0 ? (
                <Typography variant="body2" sx={{ py: 4, textAlign: "center" }}>
                  No signals yet.
                </Typography>
              ) : (
                <ResponsiveContainer width="100%" height={170}>
                  <PieChart>
                    <Pie
                      data={categories}
                      dataKey="count"
                      nameKey="category"
                      innerRadius={36}
                      outerRadius={64}
                      paddingAngle={2}
                    >
                      {(categories || []).map((c) => (
                        <Cell
                          key={c.category}
                          fill={CATEGORY_COLORS[c.category] || palette.textMuted}
                          stroke={palette.bgCard}
                        />
                      ))}
                    </Pie>
                    <Tooltip
                      contentStyle={{
                        background: palette.bgCard,
                        border: `1px solid ${palette.borderLight}`,
                        fontFamily: "'JetBrains Mono', monospace",
                        fontSize: 12,
                      }}
                      formatter={(v: number, _n, p) =>
                        [`${v} (${((v / totalCat) * 100).toFixed(0)}%)`, (p as { payload: { category: string } }).payload.category]
                      }
                    />
                  </PieChart>
                </ResponsiveContainer>
              )}
            </CardContent>
          </Card>
        </Grid>
        <Grid item xs={12} md={4}>
          <Card sx={{ height: 240 }}>
            <CardContent>
              <Typography variant="h6" sx={{ mb: 1 }}>Services</Typography>
              <Stack spacing={0.5} sx={{ maxHeight: 170, overflowY: "auto" }}>
                {(servicesHealth || []).map((s) => {
                  const spark = servicesWithSpark[s.service_id] || [];
                  return (
                    <Box
                      key={s.service_id}
                      sx={{
                        display: "flex",
                        alignItems: "center",
                        gap: 1,
                        py: 0.5,
                        borderBottom: `1px solid ${palette.border}`,
                        fontFamily: "'JetBrains Mono', monospace",
                        fontSize: "0.75rem",
                      }}
                    >
                      <Box
                        component="span"
                        sx={{
                          width: 6,
                          height: 6,
                          borderRadius: "50%",
                          backgroundColor: s.last_reload_ok === false ? palette.err : palette.ok,
                        }}
                      />
                      <Box sx={{ minWidth: 80 }}>{s.name}</Box>
                      <Box sx={{ flex: 1 }} />
                      <Sparkline values={spark} width={70} height={16} />
                      <Box sx={{ color: palette.textMuted, minWidth: 44, textAlign: "right" }}>
                        {fmtCompact(s.events_1h)}/h
                      </Box>
                      {s.blocks > 0 && (
                        <Box sx={{ color: palette.warn }}>{s.blocks} blk</Box>
                      )}
                    </Box>
                  );
                })}
                {(!servicesHealth || servicesHealth.length === 0) && (
                  <Typography variant="body2" sx={{ py: 2, textAlign: "center" }}>
                    No services configured.
                  </Typography>
                )}
              </Stack>
            </CardContent>
          </Card>
        </Grid>
        <Grid item xs={12} md={4}>
          <Card sx={{ height: 240 }}>
            <CardContent>
              <Typography variant="h6" sx={{ mb: 1 }}>Recent high/critical</Typography>
              <Stack spacing={0.5} sx={{ maxHeight: 170, overflowY: "auto" }}>
                {(recentSignals?.items || []).map((s: SignalPublic) => (
                  <Box
                    key={s.id}
                    sx={{
                      display: "flex",
                      alignItems: "center",
                      gap: 1,
                      py: 0.5,
                      borderBottom: `1px solid ${palette.border}`,
                      fontSize: "0.75rem",
                      fontFamily: "'JetBrains Mono', monospace",
                    }}
                  >
                    <span style={{ color: palette.textMuted }}>{fmtTime(s.ts)}</span>
                    <SeverityChip severity={s.severity} />
                    <span style={{ color: palette.text }}>{s.client_ip}</span>
                    <span style={{ color: palette.textMuted, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                      {s.message}
                    </span>
                  </Box>
                ))}
                {(!recentSignals || recentSignals.items.length === 0) && (
                  <Typography variant="body2" sx={{ py: 2, textAlign: "center" }}>
                    No high-severity signals in window.
                  </Typography>
                )}
              </Stack>
            </CardContent>
          </Card>
        </Grid>
      </Grid>
    </Box>
  );
}

const CATEGORY_COLORS: Record<string, string> = {
  cve_probe: palette.high,
  scanner_ua: palette.medium,
  auth_abuse: palette.critical,
  rate_burst: palette.low,
  geo: palette.info,
  custom: palette.textMuted,
};

function fmtMinutes(m: number): string {
  if (m < 60) return `${m}m`;
  if (m < 1440) return `${m / 60}h`;
  if (m < 10080) return `${m / 1440}d`;
  return `${m / 10080}w`;
}

/**
 * Per-service traffic sparkline series — last hour of buckets.
 * Returns map of service_id → number[] (events per 5-min bucket).
 */
function useServiceSparks(services: ServiceHealth[]): Record<string, number[]> {
  const { data } = useSWR(
    services.length > 0 ? "svc-spark" : null,
    () => api.servicesTraffic(60, 5),
    { refreshInterval: 15000 }
  );
  const out: Record<string, number[]> = {};
  for (const s of services) {
    out[s.service_id] = (data || [])
      .filter((p) => p.service_id === s.service_id)
      .map((p) => p.count);
  }
  return out;
}
