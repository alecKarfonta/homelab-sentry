import { useState } from "react";
import useSWR, { useSWRConfig } from "swr";
import {
  Box,
  Button,
  Card,
  CardContent,
  Chip,
  Stack,
  Switch,
  Tooltip,
  Typography,
} from "@mui/material";
import TuneIcon from "@mui/icons-material/Tune";
import { PageHeader } from "../components/PageHeader";
import { SeverityChip } from "../components/SeverityChip";
import { RuleEditDrawer } from "../components/RuleEditDrawer";
import { api } from "../api";
import { palette } from "../format";
import type { RulePublic } from "../types";

export function RulesPage() {
  const { mutate: globalMutate } = useSWRConfig();
  const { data: rules, mutate } = useSWR("rules", api.listRules, {
    refreshInterval: 30000,
  });
  const [editing, setEditing] = useState<RulePublic | null>(null);

  const toggle = async (r: RulePublic, enabled: boolean) => {
    // Optimistic; refetch on success.
    await api.updateRule(r.id, { is_enabled: enabled });
    await mutate();
    await globalMutate("rules");
  };

  const refresh = async () => {
    await mutate();
    await globalMutate("rules");
    setEditing(null);
  };

  const grouped: Record<string, RulePublic[]> = {};
  (rules || []).forEach((r) => {
    const k = r.category;
    if (!grouped[k]) grouped[k] = [];
    grouped[k].push(r);
  });

  return (
    <Box>
      <PageHeader
        title="Detection rules"
        description="Auto-ban behavior + thresholds · click any rule to tune"
      />
      <Stack spacing={1.5}>
        {Object.entries(grouped).map(([cat, items]) => (
          <Box key={cat}>
            <Typography variant="h6" sx={{ mb: 0.75, mt: 1 }}>
              {cat}
            </Typography>
            <Stack spacing={1}>
              {items.map((r) => {
                const effectiveSeverity = r.overrides?.severity ?? r.default_severity;
                const effectiveAutoBlock = r.overrides?.auto_block ?? r.default_auto_block;
                const effectiveAlert = r.overrides?.alert ?? r.default_alert;
                const hasOverrides = r.overrides && Object.keys(r.overrides).length > 0;
                return (
                  <Card key={r.id}>
                    <CardContent sx={{ py: 1.5, "&:last-child": { pb: 1.5 } }}>
                      <Stack direction="row" spacing={1.5} alignItems="center">
                        <Box sx={{ flex: 1, minWidth: 0 }}>
                          <Stack direction="row" spacing={1} alignItems="center" sx={{ flexWrap: "wrap", gap: 0.5 }}>
                            <Typography
                              sx={{
                                fontFamily: "'JetBrains Mono', monospace",
                                fontWeight: 500,
                                fontSize: "0.9rem",
                              }}
                            >
                              {r.slug}
                            </Typography>
                            <SeverityChip severity={effectiveSeverity} />
                            {effectiveAutoBlock && (
                              <Chip
                                label="auto-block"
                                size="small"
                                sx={{
                                  borderColor: palette.high,
                                  color: palette.high,
                                  fontFamily: "'JetBrains Mono', monospace",
                                  fontSize: "0.625rem",
                                  height: 20,
                                }}
                                variant="outlined"
                              />
                            )}
                            {effectiveAlert && (
                              <Chip
                                label="alert"
                                size="small"
                                sx={{
                                  borderColor: palette.warn,
                                  color: palette.warn,
                                  fontFamily: "'JetBrains Mono', monospace",
                                  fontSize: "0.625rem",
                                  height: 20,
                                }}
                                variant="outlined"
                              />
                            )}
                            {hasOverrides && (
                              <Tooltip title="Has overrides from defaults — open to review / reset">
                                <Chip
                                  label="modified"
                                  size="small"
                                  sx={{
                                    borderColor: palette.info,
                                    color: palette.info,
                                    fontFamily: "'JetBrains Mono', monospace",
                                    fontSize: "0.625rem",
                                    height: 20,
                                  }}
                                  variant="outlined"
                                />
                              </Tooltip>
                            )}
                            {r.hits_24h > 0 && (
                              <Chip
                                label={`${r.hits_24h} hits/24h`}
                                size="small"
                                sx={{
                                  borderColor: palette.border,
                                  color: palette.textMuted,
                                  fontFamily: "'JetBrains Mono', monospace",
                                  fontSize: "0.625rem",
                                  height: 20,
                                }}
                                variant="outlined"
                              />
                            )}
                          </Stack>
                          <Typography variant="body2" sx={{ mt: 0.5, maxWidth: 700 }}>
                            {r.description}
                          </Typography>
                          <Typography
                            variant="caption"
                            sx={{
                              color: palette.textMuted,
                              fontFamily: "'JetBrains Mono', monospace",
                              mt: 0.25,
                              display: "block",
                            }}
                          >
                            {summarizeThresholds(r)}
                          </Typography>
                        </Box>
                        <Stack direction="row" spacing={1} alignItems="center">
                          <Button
                            size="small"
                            variant="outlined"
                            startIcon={<TuneIcon fontSize="small" />}
                            onClick={() => setEditing(r)}
                          >
                            edit
                          </Button>
                          <Tooltip title={r.is_enabled ? "Disable rule" : "Enable rule"}>
                            <Switch
                              checked={r.is_enabled}
                              onChange={(_, v) => toggle(r, v)}
                              size="small"
                            />
                          </Tooltip>
                        </Stack>
                      </Stack>
                    </CardContent>
                  </Card>
                );
              })}
            </Stack>
          </Box>
        ))}
        {(!rules || rules.length === 0) && (
          <Card>
            <CardContent>
              <Typography variant="body2" sx={{ py: 3, textAlign: "center" }}>
                No rules seeded yet — restart the worker to bootstrap defaults.
              </Typography>
            </CardContent>
          </Card>
        )}
      </Stack>
      <RuleEditDrawer
        rule={editing}
        onClose={() => setEditing(null)}
        onSaved={refresh}
      />
    </Box>
  );
}

function summarizeThresholds(r: RulePublic): string {
  const parts: string[] = [];
  const params = r.params || {};
  for (const [k, v] of Object.entries(params)) {
    if (Array.isArray(v)) {
      parts.push(`${k}=[${v.length} item${v.length === 1 ? "" : "s"}]`);
    } else {
      parts.push(`${k}=${String(v)}`);
    }
  }
  const ttlHours = r.overrides?.ttl_hours ?? r.default_ttl_hours;
  parts.push(`ttl=${ttlHours}h`);
  return parts.join(" · ");
}
