import { useState, type FormEvent } from "react";
import {
  Alert,
  Box,
  Button,
  Card,
  CardContent,
  Divider,
  Stack,
  TextField,
  Typography,
} from "@mui/material";
import { PageHeader } from "../components/PageHeader";
import { api } from "../api";
import { useAuth } from "../auth";
import { palette } from "../format";

export function SettingsPage() {
  const { user } = useAuth();
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [next2, setNext2] = useState("");
  const [error, setError] = useState("");
  const [success, setSuccess] = useState(false);
  const [loading, setLoading] = useState(false);

  const onSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError("");
    setSuccess(false);
    if (next !== next2) {
      setError("New passwords do not match.");
      return;
    }
    if (next.length < 8) {
      setError("Password must be at least 8 characters.");
      return;
    }
    setLoading(true);
    try {
      await api.changePassword({ current_password: current, new_password: next });
      setSuccess(true);
      setCurrent("");
      setNext("");
      setNext2("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Password change failed");
    } finally {
      setLoading(false);
    }
  };

  return (
    <Box>
      <PageHeader title="Settings" description="v1 scope: account only" />
      <Stack spacing={1.5}>
        <Card>
          <CardContent>
            <Typography variant="h6" sx={{ mb: 1.5 }}>Account</Typography>
            <Typography variant="body2" sx={{ mb: 1.5, fontFamily: "'JetBrains Mono', monospace" }}>
              email <span style={{ color: palette.text }}>{user?.email}</span><br />
              role <span style={{ color: palette.text }}>{user?.role}</span>
            </Typography>
            <Divider sx={{ my: 1.5 }} />
            <Typography variant="h6" sx={{ mb: 1 }}>Change password</Typography>
            {error && <Alert severity="error" variant="outlined" sx={{ mb: 1.5 }}>{error}</Alert>}
            {success && <Alert severity="success" variant="outlined" sx={{ mb: 1.5 }}>Password changed.</Alert>}
            <Box component="form" onSubmit={onSubmit}>
              <Stack spacing={1.5} sx={{ maxWidth: 400 }}>
                <TextField
                  label="Current password"
                  type="password"
                  value={current}
                  onChange={(e) => setCurrent(e.target.value)}
                  required
                  autoComplete="current-password"
                />
                <TextField
                  label="New password"
                  type="password"
                  value={next}
                  onChange={(e) => setNext(e.target.value)}
                  required
                  autoComplete="new-password"
                />
                <TextField
                  label="Confirm new password"
                  type="password"
                  value={next2}
                  onChange={(e) => setNext2(e.target.value)}
                  required
                  autoComplete="new-password"
                />
                <Button type="submit" variant="contained" disabled={loading} sx={{ alignSelf: "flex-start" }}>
                  {loading ? "Saving…" : "Save"}
                </Button>
              </Stack>
            </Box>
          </CardContent>
        </Card>

        <Card>
          <CardContent>
            <Typography variant="h6" sx={{ mb: 1 }}>v2 / v3 settings (locked)</Typography>
            <Typography variant="body2" component="div">
              The following are documented for forward-compatibility but not implemented in v1:
              <ul style={{ margin: "0.5rem 0", paddingLeft: "1.25rem", color: palette.textMuted }}>
                <li>Notifications (Slack / Discord / email / webhook)</li>
                <li>Allowlist UI (edit <code>config/services.yaml</code> or <code>.env</code> ALLOWLIST_IPS)</li>
                <li>Geo-IP database status</li>
                <li>Data retention tuning (env-driven in v1)</li>
                <li>Theme (dark only)</li>
              </ul>
            </Typography>
          </CardContent>
        </Card>
      </Stack>
    </Box>
  );
}
