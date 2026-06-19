import { Navigate, Route, Routes } from "react-router-dom";
import { AppShell } from "./shell/AppShell";
import { Login } from "./pages/Login";
import { useAuth } from "./auth";
import { OverviewPage } from "./pages/Overview";
import { LivePage } from "./pages/Live";
import { AttackersPage } from "./pages/Attackers";
import { BlocksPage } from "./pages/Blocks";
import { AlertsPage } from "./pages/Alerts";
import { RulesPage } from "./pages/Rules";
import { ScansPage } from "./pages/Scans";
import { AnalyticsPage } from "./pages/Analytics";
import { ServicesPage } from "./pages/Services";
import { AuditPage } from "./pages/Audit";
import { SettingsPage } from "./pages/Settings";
import { CircularProgress, Box } from "@mui/material";

function RequireAuth({ children }: { children: JSX.Element }) {
  const { user, loading } = useAuth();
  if (loading) {
    return (
      <Box display="flex" alignItems="center" justifyContent="center" minHeight="100vh">
        <CircularProgress size={24} />
      </Box>
    );
  }
  if (!user) return <Navigate to="/login" replace />;
  return children;
}

export function App() {
  return (
    <Routes>
      <Route path="/login" element={<Login />} />
      <Route
        path="/"
        element={
          <RequireAuth>
            <AppShell />
          </RequireAuth>
        }
      >
        <Route index element={<OverviewPage />} />
        <Route path="live" element={<LivePage />} />
        <Route path="attackers" element={<AttackersPage />} />
        <Route path="blocks" element={<BlocksPage />} />
        <Route path="alerts" element={<AlertsPage />} />
        <Route path="rules" element={<RulesPage />} />
        <Route path="scans" element={<ScansPage />} />
        <Route path="analytics" element={<AnalyticsPage />} />
        <Route path="services" element={<ServicesPage />} />
        <Route path="audit" element={<AuditPage />} />
        <Route path="settings" element={<SettingsPage />} />
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}
