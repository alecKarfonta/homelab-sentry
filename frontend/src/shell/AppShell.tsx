import { useState, type ReactNode } from "react";
import { Link, Outlet, useLocation } from "react-router-dom";
import {
  Avatar,
  Box,
  Chip,
  Drawer,
  IconButton,
  List,
  ListItem,
  ListItemButton,
  ListItemIcon,
  ListItemText,
  Menu,
  MenuItem,
  Toolbar,
  Tooltip,
  Typography,
  Select,
  MenuItem as MuiMenuItem,
  AppBar,
} from "@mui/material";
import DashboardIcon from "@mui/icons-material/Dashboard";
import BoltIcon from "@mui/icons-material/Bolt";
import PersonOffIcon from "@mui/icons-material/PersonOff";
import BlockIcon from "@mui/icons-material/Block";
import NotificationsActiveIcon from "@mui/icons-material/NotificationsActive";
import RuleIcon from "@mui/icons-material/Rule";
import DnsIcon from "@mui/icons-material/Dns";
import ListAltIcon from "@mui/icons-material/ListAlt";
import SettingsIcon from "@mui/icons-material/Settings";
import LogoutIcon from "@mui/icons-material/Logout";
import FiberManualRecordIcon from "@mui/icons-material/FiberManualRecord";
import MenuIcon from "@mui/icons-material/Menu";
import PolicyIcon from "@mui/icons-material/Policy";
import InsightsIcon from "@mui/icons-material/Insights";

import { palette } from "../theme";
import { useAuth } from "../auth";
import { useFeed } from "../useFeed";
import { TimeRangeContext, type TimeRangeMinutes } from "./TimeRange";

const NAV_WIDTH = 200;

const NAV_ITEMS = [
  { to: "/", label: "Overview", icon: <DashboardIcon fontSize="small" /> },
  { to: "/live", label: "Live", icon: <BoltIcon fontSize="small" /> },
  { to: "/analytics", label: "Analytics", icon: <InsightsIcon fontSize="small" /> },
  { to: "/attackers", label: "Attackers", icon: <PersonOffIcon fontSize="small" /> },
  { to: "/blocks", label: "Blocks", icon: <BlockIcon fontSize="small" /> },
  { to: "/alerts", label: "Alerts", icon: <NotificationsActiveIcon fontSize="small" /> },
  { to: "/rules", label: "Rules", icon: <RuleIcon fontSize="small" /> },
  { to: "/scans", label: "Scans", icon: <PolicyIcon fontSize="small" /> },
  { to: "/services", label: "Services", icon: <DnsIcon fontSize="small" /> },
  { to: "/audit", label: "Audit", icon: <ListAltIcon fontSize="small" /> },
  { to: "/settings", label: "Settings", icon: <SettingsIcon fontSize="small" /> },
];

const TIME_RANGES: { value: TimeRangeMinutes; label: string }[] = [
  { value: 5, label: "5m" },
  { value: 60, label: "1h" },
  { value: 360, label: "6h" },
  { value: 1440, label: "24h" },
  { value: 10080, label: "7d" },
  { value: 43200, label: "30d" },
];

export function AppShell() {
  const { user, logout } = useAuth();
  const { messages, connected } = useFeed("alerts");
  const location = useLocation();
  const [minutes, setMinutes] = useState<TimeRangeMinutes>(1440);
  const [anchorEl, setAnchorEl] = useState<HTMLElement | null>(null);
  const [mobileOpen, setMobileOpen] = useState(false);

  const firingAlerts = messages.filter(
    (m): m is { type: "alert"; severity: string; status: string } =>
      typeof m === "object" && m !== null && (m as { type?: string }).type === "alert"
  );

  const drawer = (
    <Box sx={{ height: "100%", display: "flex", flexDirection: "column" }}>
      <Toolbar sx={{ minHeight: "48px !important", px: 2 }}>
        <Typography
          variant="overline"
          sx={{
            color: palette.textMuted,
            fontFamily: "'JetBrains Mono', monospace",
            fontWeight: 500,
          }}
        >
          homelab-sentry
        </Typography>
      </Toolbar>
      <List dense disablePadding sx={{ flex: 1 }}>
        {NAV_ITEMS.map((item) => {
          const active =
            item.to === "/" ? location.pathname === "/" : location.pathname.startsWith(item.to);
          return (
            <ListItem key={item.to} disablePadding>
              <ListItemButton
                component={Link}
                to={item.to}
                selected={active}
                sx={{ py: 0.75, pl: 1.5 }}
              >
                <ListItemIcon sx={{ minWidth: 28, color: active ? palette.info : palette.textMuted }}>
                  {item.icon}
                </ListItemIcon>
                <ListItemText
                  primary={item.label}
                  primaryTypographyProps={{ fontSize: "0.8125rem", fontWeight: active ? 500 : 400 }}
                />
              </ListItemButton>
            </ListItem>
          );
        })}
      </List>
      <Box sx={{ px: 2, py: 1.5, borderTop: `1px solid ${palette.border}` }}>
        <Typography variant="caption" sx={{ color: palette.textMuted, fontFamily: "'JetBrains Mono', monospace" }}>
          v0.1.0 · {new Date().getFullYear()}
        </Typography>
      </Box>
    </Box>
  );

  return (
    <TimeRangeContext.Provider value={{ minutes, setMinutes }}>
      <Box sx={{ display: "flex", minHeight: "100vh" }}>
        <AppBar position="fixed" sx={{ zIndex: (t) => t.zIndex.drawer + 1 }}>
          <Toolbar>
            <IconButton
              color="inherit"
              edge="start"
              onClick={() => setMobileOpen((v) => !v)}
              sx={{ mr: 1, display: { md: "none" } }}
              size="small"
            >
              <MenuIcon fontSize="small" />
            </IconButton>
            <Typography variant="h6" sx={{ fontFamily: "'JetBrains Mono', monospace", fontWeight: 500 }}>
              homelab<span style={{ color: palette.info }}>-</span>sentry
            </Typography>

            <Box sx={{ flex: 1 }} />

            <Box sx={{ display: "flex", alignItems: "center", gap: 1.5 }}>
              <Select
                size="small"
                value={minutes}
                onChange={(e) => setMinutes(Number(e.target.value) as TimeRangeMinutes)}
                sx={{
                  "& .MuiSelect-select": { py: 0.5, px: 1, fontFamily: "'JetBrains Mono', monospace", fontSize: "0.75rem" },
                }}
              >
                {TIME_RANGES.map((r) => (
                  <MuiMenuItem key={r.value} value={r.value} sx={{ fontFamily: "'JetBrains Mono', monospace", fontSize: "0.8125rem" }}>
                    last {r.label}
                  </MuiMenuItem>
                ))}
              </Select>

              <Tooltip title={connected ? "Live feed connected" : "Reconnecting…"}>
                <Chip
                  icon={
                    <FiberManualRecordIcon
                      sx={{
                        fontSize: 10,
                        color: connected ? palette.ok : palette.err,
                        animation: connected ? "pulse 2s ease-in-out infinite" : "none",
                        "@keyframes pulse": {
                          "0%,100%": { opacity: 1 },
                          "50%": { opacity: 0.3 },
                        },
                      }}
                    />
                  }
                  label={connected ? "LIVE" : "OFFLINE"}
                  size="small"
                  variant="outlined"
                  sx={{
                    borderColor: connected ? palette.ok : palette.err,
                    color: connected ? palette.ok : palette.err,
                    fontWeight: 500,
                  }}
                />
              </Tooltip>

              {firingAlerts.length > 0 && (
                <Tooltip title={`${firingAlerts.length} new alert(s)`}>
                  <Chip
                    label={firingAlerts.length}
                    size="small"
                    sx={{
                      backgroundColor: palette.err,
                      color: "#fff",
                      border: "none",
                      fontWeight: 600,
                      minWidth: 22,
                      height: 22,
                    }}
                  />
                </Tooltip>
              )}

              <Tooltip title={user?.email || ""}>
                <IconButton onClick={(e) => setAnchorEl(e.currentTarget)} size="small">
                  <Avatar sx={{ width: 28, height: 28, bgcolor: palette.info, fontSize: 13 }}>
                    {(user?.email || "?")[0].toUpperCase()}
                  </Avatar>
                </IconButton>
              </Tooltip>
              <Menu anchorEl={anchorEl} open={Boolean(anchorEl)} onClose={() => setAnchorEl(null)}>
                <MenuItem component={Link} to="/settings" onClick={() => setAnchorEl(null)}>
                  <SettingsIcon fontSize="small" sx={{ mr: 1 }} /> Settings
                </MenuItem>
                <MenuItem onClick={logout}>
                  <LogoutIcon fontSize="small" sx={{ mr: 1 }} /> Sign out
                </MenuItem>
              </Menu>
            </Box>
          </Toolbar>
        </AppBar>

        <Box component="nav" sx={{ width: { md: NAV_WIDTH }, flexShrink: { md: 0 } }}>
          <Drawer
            variant="temporary"
            open={mobileOpen}
            onClose={() => setMobileOpen(false)}
            ModalProps={{ keepMounted: true }}
            sx={{
              display: { xs: "block", md: "none" },
              "& .MuiDrawer-paper": { width: NAV_WIDTH, boxSizing: "border-box" },
            }}
          >
            {drawer}
          </Drawer>
          <Drawer
            variant="permanent"
            sx={{
              display: { xs: "none", md: "block" },
              "& .MuiDrawer-paper": { width: NAV_WIDTH, boxSizing: "border-box" },
            }}
            open
          >
            {drawer}
          </Drawer>
        </Box>

        <Box component="main" sx={{ flexGrow: 1, p: 3, width: { md: `calc(100% - ${NAV_WIDTH}px)` } }}>
          <Toolbar />
          <Outlet />
        </Box>
      </Box>
    </TimeRangeContext.Provider>
  );
}

export type { ReactNode };
