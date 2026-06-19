import { useEffect, useState, type ReactNode } from "react";
import {
  Alert,
  Box,
  Button,
  Checkbox,
  Chip,
  Drawer,
  FormControl,
  FormControlLabel,
  IconButton,
  MenuItem,
  Select,
  Stack,
  Switch,
  TextField,
  Tooltip,
  Typography,
  Divider,
} from "@mui/material";
import CloseIcon from "@mui/icons-material/Close";
import RestoreIcon from "@mui/icons-material/Restore";
import { api } from "../api";
import { palette, severityColor } from "../theme";
import type {
  RuleOverrides,
  RulePublic,
  RuleUpdateBody,
  Severity,
} from "../types";

interface ParamSpec {
  type?: string;
  minimum?: number;
  maximum?: number;
  description?: string;
  default?: unknown;
  items?: { type?: string };
}

const SEVERITIES: Severity[] = ["info", "low", "medium", "high", "critical"];
const TTL_PRESETS = [
  { value: 1, label: "1 hour" },
  { value: 24, label: "24 hours" },
  { value: 168, label: "7 days" },
  { value: 720, label: "30 days" },
];

export function RuleEditDrawer({
  rule,
  onClose,
  onSaved,
}: {
  rule: RulePublic | null;
  onClose: () => void;
  onSaved: () => void;
}) {
  const [severity, setSeverity] = useState<Severity>("high");
  const [autoBlock, setAutoBlock] = useState(false);
  const [alert, setAlert] = useState(false);
  const [ttlHours, setTtlHours] = useState(24);
  const [params, setParams] = useState<Record<string, unknown>>({});
  const [isEnabled, setIsEnabled] = useState(true);
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    if (!rule) return;
    const ov = rule.overrides || {};
    setSeverity(ov.severity ?? rule.default_severity);
    setAutoBlock(ov.auto_block ?? rule.default_auto_block);
    setAlert(ov.alert ?? rule.default_alert);
    setTtlHours(ov.ttl_hours ?? rule.default_ttl_hours);
    setParams({ ...(rule.params || {}) });
    setIsEnabled(rule.is_enabled);
    setError("");
  }, [rule]);

  if (!rule) return null;

  const paramSpecs = ((rule.params_schema || {}) as { properties?: Record<string, ParamSpec> }).properties || {};

  const hasOverride = (key: keyof RuleOverrides) =>
    rule.overrides && rule.overrides[key] !== undefined;

  const onSubmit = async () => {
    setSaving(true);
    setError("");
    const body: RuleUpdateBody = {
      is_enabled: isEnabled,
      severity,
      auto_block: autoBlock,
      alert,
      ttl_hours: ttlHours,
      params,
    };
    try {
      await api.updateRule(rule.id, body);
      onSaved();
    } catch (e) {
      setError(e instanceof Error ? e.message : "save failed");
    } finally {
      setSaving(false);
    }
  };

  const onReset = async () => {
    setSaving(true);
    setError("");
    try {
      await api.resetRule(rule.id);
      onSaved();
    } catch (e) {
      setError(e instanceof Error ? e.message : "reset failed");
    } finally {
      setSaving(false);
    }
  };

  return (
    <Drawer
      anchor="right"
      open={Boolean(rule)}
      onClose={onClose}
      sx={{ "& .MuiDrawer-paper": { width: { xs: "100%", sm: 480, md: 540 }, p: 0 } }}
    >
      <DrawerHeader
        title={rule.slug}
        subtitle={rule.name}
        onClose={onClose}
        right={
          <Tooltip title="Reset to defaults">
            <IconButton size="small" onClick={onReset} disabled={saving}>
              <RestoreIcon fontSize="small" />
            </IconButton>
          </Tooltip>
        }
      />
      <Box sx={{ p: 2, overflowY: "auto" }}>
        <Typography variant="body2" sx={{ mb: 2, maxWidth: 460 }}>
          {rule.description}
        </Typography>
        <Stack
          direction="row"
          spacing={0.5}
          alignItems="center"
          sx={{ mb: 2, flexWrap: "wrap", gap: 1 }}
        >
          <Chip
            label={`category: ${rule.category}`}
            size="small"
            variant="outlined"
            sx={{ fontFamily: "'JetBrains Mono', monospace", fontSize: "0.625rem", height: 20 }}
          />
          <Chip
            label={`${rule.hits_24h} hits / 24h`}
            size="small"
            variant="outlined"
            sx={{
              fontFamily: "'JetBrains Mono', monospace",
              fontSize: "0.625rem",
              height: 20,
              color: rule.hits_24h > 0 ? palette.warn : palette.textMuted,
              borderColor: rule.hits_24h > 0 ? palette.warn : palette.border,
            }}
          />
        </Stack>

        {error && (
          <Alert severity="error" variant="outlined" sx={{ mb: 2 }}>
            {error}
          </Alert>
        )}

        <SectionLabel>Behavior</SectionLabel>
        <FormControlLabel
          control={<Switch checked={isEnabled} onChange={(_, v) => setIsEnabled(v)} size="small" />}
          label={
            <Typography variant="body2">
              rule {isEnabled ? "enabled" : "disabled"}
            </Typography>
          }
          sx={{ mb: 1 }}
        />

        <Stack direction="row" spacing={1.5} alignItems="center" sx={{ mb: 1 }}>
          <Typography variant="body2" sx={{ minWidth: 88 }}>
            severity
          </Typography>
          <Select
            size="small"
            value={severity}
            onChange={(e) => setSeverity(e.target.value as Severity)}
            sx={{
              flex: 1,
              "& .MuiSelect-select": {
                color: severityColor(severity),
                fontFamily: "'JetBrains Mono', monospace",
                textTransform: "uppercase",
                fontWeight: 500,
              },
            }}
          >
            {SEVERITIES.map((s) => (
              <MenuItem
                key={s}
                value={s}
                sx={{
                  fontFamily: "'JetBrains Mono', monospace",
                  textTransform: "uppercase",
                  color: severityColor(s),
                  fontSize: "0.75rem",
                }}
              >
                {s}
              </MenuItem>
            ))}
          </Select>
          <OverrideBadge active={hasOverride("severity")} />
        </Stack>

        <ToggleRow
          label="auto-block matching IPs"
          helper={
            autoBlock
              ? `Matches produce a block; expires after ${ttlHours}h`
              : "Matches are recorded but never block automatically"
          }
          checked={autoBlock}
          onChange={setAutoBlock}
          overridden={hasOverride("auto_block")}
          defaultValue={rule.default_auto_block}
        />

        <ToggleRow
          label="raise alerts"
          helper={
            alert
              ? "Matches are deduplicated into an alert (firing → UI toast + future channels)"
              : "Matches will not produce alerts"
          }
          checked={alert}
          onChange={setAlert}
          overridden={hasOverride("alert")}
          defaultValue={rule.default_alert}
        />

        {autoBlock && (
          <Stack direction="row" spacing={1.5} alignItems="center" sx={{ mb: 1 }}>
            <Typography variant="body2" sx={{ minWidth: 88 }}>
              block TTL
            </Typography>
            <Select
              size="small"
              value={TTL_PRESETS.find((p) => p.value === ttlHours) ? ttlHours : "custom"}
              onChange={(e) => {
                const v = e.target.value;
                if (typeof v === "number") setTtlHours(v);
              }}
              sx={{ flex: 1 }}
            >
              {TTL_PRESETS.map((p) => (
                <MenuItem key={p.value} value={p.value}>
                  {p.label}
                </MenuItem>
              ))}
              <MenuItem value="custom">custom ({ttlHours}h)</MenuItem>
            </Select>
            <OverrideBadge active={hasOverride("ttl_hours")} />
          </Stack>
        )}

        {Object.keys(paramSpecs).length > 0 && (
          <>
            <Divider sx={{ my: 2 }} />
            <SectionLabel>Thresholds</SectionLabel>
            <Stack spacing={1.5}>
              {Object.entries(paramSpecs).map(([key, spec]) => (
                <ParamField
                  key={key}
                  name={key}
                  spec={spec}
                  value={params[key]}
                  onChange={(v) => setParams((prev) => ({ ...prev, [key]: v }))}
                />
              ))}
            </Stack>
          </>
        )}
      </Box>
      <Box
        sx={{
          p: 1.5,
          borderTop: `1px solid ${palette.border}`,
          display: "flex",
          justifyContent: "flex-end",
          gap: 1,
          backgroundColor: palette.bg,
        }}
      >
        <Button onClick={onClose}>Cancel</Button>
        <Button variant="contained" onClick={onSubmit} disabled={saving}>
          {saving ? "Saving…" : "Save"}
        </Button>
      </Box>
    </Drawer>
  );
}

function DrawerHeader({
  title,
  subtitle,
  onClose,
  right,
}: {
  title: string;
  subtitle?: string;
  onClose: () => void;
  right?: ReactNode;
}) {
  return (
    <Box
      sx={{
        p: 2,
        borderBottom: `1px solid ${palette.border}`,
        display: "flex",
        alignItems: "center",
        gap: 1,
      }}
    >
      <Box sx={{ flex: 1, minWidth: 0 }}>
        <Typography
          sx={{ fontFamily: "'JetBrains Mono', monospace", fontWeight: 500, fontSize: "1rem" }}
        >
          {title}
        </Typography>
        {subtitle && (
          <Typography variant="caption" sx={{ color: palette.textMuted }}>
            {subtitle}
          </Typography>
        )}
      </Box>
      {right}
      <IconButton onClick={onClose} size="small">
        <CloseIcon fontSize="small" />
      </IconButton>
    </Box>
  );
}

function SectionLabel({ children }: { children: ReactNode }) {
  return (
    <Typography
      variant="overline"
      sx={{ color: palette.textMuted, display: "block", mb: 1, mt: 0.5 }}
    >
      {children}
    </Typography>
  );
}

function OverrideBadge({ active }: { active: boolean }) {
  if (!active) return null;
  return (
    <Tooltip title="Overridden from default">
      <Chip
        label="override"
        size="small"
        sx={{
          fontFamily: "'JetBrains Mono', monospace",
          fontSize: "0.625rem",
          height: 18,
          color: palette.warn,
          borderColor: palette.warn,
        }}
        variant="outlined"
      />
    </Tooltip>
  );
}

function ToggleRow({
  label,
  helper,
  checked,
  onChange,
  overridden,
  defaultValue,
}: {
  label: string;
  helper: string;
  checked: boolean;
  onChange: (v: boolean) => void;
  overridden: boolean;
  defaultValue: boolean;
}) {
  return (
    <Box
      sx={{
        p: 1,
        mb: 1,
        border: `1px solid ${palette.border}`,
        borderRadius: 4,
        backgroundColor: palette.bg,
      }}
    >
      <Stack direction="row" spacing={1} alignItems="center">
        <Switch checked={checked} onChange={(_, v) => onChange(v)} size="small" />
        <Typography variant="body2" sx={{ fontWeight: 500 }}>
          {label}
        </Typography>
        <Box sx={{ flex: 1 }} />
        {overridden && (
          <Tooltip title={`Default: ${defaultValue ? "on" : "off"}`}>
            <Chip
              label="override"
              size="small"
              sx={{
                fontFamily: "'JetBrains Mono', monospace",
                fontSize: "0.625rem",
                height: 18,
                color: palette.warn,
                borderColor: palette.warn,
              }}
              variant="outlined"
            />
          </Tooltip>
        )}
      </Stack>
      <Typography variant="caption" sx={{ color: palette.textMuted, mt: 0.5, display: "block" }}>
        {helper}
      </Typography>
    </Box>
  );
}

function ParamField({
  name,
  spec,
  value,
  onChange,
}: {
  name: string;
  spec: ParamSpec;
  value: unknown;
  onChange: (v: unknown) => void;
}) {
  const type = spec.type;
  const label = (
    <Stack direction="row" spacing={0.5} alignItems="center">
      <Typography component="span" sx={{ fontFamily: "'JetBrains Mono', monospace", fontSize: "0.75rem" }}>
        {name}
      </Typography>
      <Typography component="span" variant="caption" sx={{ color: palette.textMuted }}>
        {type}
      </Typography>
    </Stack>
  );

  if (type === "integer" || type === "number") {
    return (
      <TextField
        label={label as unknown as string}
        type="number"
        size="small"
        fullWidth
        value={value ?? spec.default ?? ""}
        inputProps={{
          min: spec.minimum,
          max: spec.maximum,
          step: type === "integer" ? 1 : "any",
        }}
        onChange={(e) => {
          const n = type === "integer" ? parseInt(e.target.value, 10) : parseFloat(e.target.value);
          onChange(Number.isNaN(n) ? undefined : n);
        }}
        helperText={spec.description}
      />
    );
  }

  if (type === "boolean") {
    return (
      <FormControl fullWidth size="small">
        <FormControlLabel
          control={<Checkbox checked={Boolean(value)} onChange={(_, v) => onChange(v)} size="small" />}
          label={label}
        />
      </FormControl>
    );
  }

  if (type === "array") {
    const arr = Array.isArray(value) ? value : [];
    return (
      <TextField
        label={label as unknown as string}
        size="small"
        fullWidth
        multiline
        minRows={3}
        value={arr.join("\n")}
        onChange={(e) => {
          const items = e.target.value.split("\n").filter((s) => s !== "");
          onChange(items);
        }}
        helperText={spec.description || `one item per line · ${arr.length} item(s)`}
        sx={{ "& .MuiInputBase-input": { fontFamily: "'JetBrains Mono', monospace", fontSize: "0.75rem" } }}
      />
    );
  }

  // default: string
  return (
    <TextField
      label={label as unknown as string}
      size="small"
      fullWidth
      value={(value as string) ?? ""}
      onChange={(e) => onChange(e.target.value)}
      helperText={spec.description}
    />
  );
}
