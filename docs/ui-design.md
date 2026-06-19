# UI Design

What the Homelab Sentry dashboard looks like, what's on each screen, and how every interaction works. The aesthetic is a dark, "operations console" feel — high information density, color used sparingly to signal severity, no chrome competing with data.

Visual language is MUI in a custom dark theme, matching the homelab's existing apps (stocker's admin panel uses the same palette) so Sentry feels native alongside them.

---

## Design principles

1. **Data first.** Every pixel either shows data or navigates to data. No marketing-style hero sections, no large empty cards. Density is a feature.
2. **Time is the primary axis.** Almost every view is "what happened in this window." Time-range pickers are persistent and consistent across screens.
3. **Severity color is reserved.** Green/yellow/orange/red mean specific things everywhere. We don't use red for non-severity UI (no red CTA buttons).
4. **One click to action.** Blocking an IP, acking an alert, suppressing a rule — all one click from where you see the thing. Modals are for *input*, not for *confirmation* (we use optimistic UI + undo toasts instead).
5. **Live by default.** The dashboard is real-time (WebSocket fan-out of events/signals). Pausing the feed is explicit and obvious.
6. **Boring patterns.** Tables, filters, time-series charts. Custom visualizations only when nothing standard works — and even then, only if the value is clear.

---

## Color palette

```ts
const sentry = {
  bg:          '#0A0E1A',  // app background
  bgCard:      '#131722',  // cards, panels
  bgHover:     '#1A1E2E',  // row hover
  border:      '#2A2E39',
  borderLight: '#363A45',
  text:        '#D1D4DC',
  textMuted:   '#787B86',

  // severity (the only "warm" colors used at scale)
  info:        '#2962FF',  // blue
  low:         '#26a69a',  // teal-green
  medium:      '#FF9800',  // orange
  high:        '#F44336',  // red
  critical:    '#D500F9',  // magenta — reserved for top-tier, distinguishable from high

  // semantic
  ok:          '#26a69a',
  warn:        '#FF9800',
  err:         '#F44336',

  // accents
  accent:      '#2962FF',
};
```

---

## Layout

App shell:

```
┌────────────────────────────────────────────────────────────────────┐
│ [logo] Homelab Sentry     [time range: 24h ▼]  [🔴 live]  [⚙] [👤] │  ← top bar, persistent
├──────────┬─────────────────────────────────────────────────────────┤
│ Overview │                                                         │
│ Live     │                                                         │
│ Attackers│                                                         │
│ Blocks   │              (main content area)                        │
│ Alerts   │                                                         │
│ Rules    │                                                         │
│ Services │                                                         │
│ Audit    │                                                         │
│ Settings │                                                         │
└──────────┴─────────────────────────────────────────────────────────┘
```

- Top bar: brand, global time-range picker (5m / 1h / 24h / 7d / 30d / custom), live indicator (pulsing dot when WebSocket feed is active; click to pause), settings, user menu.
- Left nav: vertical icon+label, collapsible to icon-only on narrow screens. Active route indicated by accent-colored left border.
- Main content: scrollable, max-width constraint for readability on wide displays.

---

## Screens

### 1. Overview

The landing page. Answers "what's the state of my homelab security right now?"

```
┌─────────────────────────────────────────────────────────────────────┐
│  Overview                                          [Last 24h ▼]      │
├─────────────────────────────────────────────────────────────────────┤
│  ┌────────┐ ┌────────┐ ┌────────┐ ┌────────┐ ┌────────┐ ┌────────┐ │
│  │ 12.4k  │ │   47   │ │   9    │ │   2    │ │  98    │ │  100   │ │
│  │ events │ │ signals│ │ blocked│ │ firing │ │ health │ │ enforce│ │
│  │  24h   │ │  24h   │ │  IPs   │ │ alerts │ │ score  │ │  lag   │ │
│  └────────┘ └────────┘ └────────┘ └────────┘ └────────┘ └────────┘ │
│                                                                     │
│  ┌──────────────────────────────────┐ ┌───────────────────────────┐│
│  │ Events per minute (last 24h)     │ │ Top attacker IPs (24h)    ││
│  │  [area chart, colored by signal  ]│ │  [horizontal bar list]    ││
│  │  severity, stacked]              │ │  164.92.107.174  ████ 47  ││
│  │                                  │ │  138.68.86.32    ████ 31  ││
│  │                                  │ │  ...                      ││
│  └──────────────────────────────────┘ └───────────────────────────┘│
│                                                                     │
│  ┌──────────────────────────────────┐ ┌───────────────────────────┐│
│  │ Attack categories (24h donut)    │ │ Services status           ││
│  │  [donut: cve-probe 47%,          ]│ │  ● stocker   ok  2.1k/m   ││
│  │   scanner-ua 31%, wp 18%, ...]   │ │  ● grafana   ok   140/m   ││
│  │                                  │ │  ● gitea     degraded ⚠   ││
│  └──────────────────────────────────┘ └───────────────────────────┘│
│                                                                     │
│  Recent critical/high signals (last 10)                             │
│  ┌────────────────────────────────────────────────────────────────┐│
│  │ 18:34  high   164.92.107.174  /.env            stocker  [blk ▼]││
│  │ 18:34  high   138.68.86.32    /actuator/env    stocker  [blk ▼]││
│  │ ...                                                            ││
│  └────────────────────────────────────────────────────────────────┘│
└─────────────────────────────────────────────────────────────────────┘
```

**Stat cards** (top row):
- **Events** — total normalized requests in window. Subtext: rate vs previous window ("+12% vs prev 24h").
- **Signals** — rule matches. Subtext: breakdown by severity.
- **Blocked IPs** — currently active blocks (across all services). Subtext: pending count.
- **Firing alerts** — unacknowledged alerts. Pulses red if > 0.
- **Health score** — 0–100 composite (enforcement lag, ingest lag, recent critical signals). < 80 turns the card orange.
- **Enforcement lag p95** — wall-clock from block.create to applied. Should be < 5s; turns red above 30s.

**Events-per-minute chart** — stacked area, x-axis time, y-axis count, colored by signal severity (so a scanner wave looks like a red/orange spike on top of blue baseline). Click a region to zoom the time range.

**Top attackers** — horizontal bars. Click an IP → drill into the IP detail drawer.

**Attack categories** — donut. Click a slice → filters the signals table to that category.

**Services status** — list with health dot, current event rate, last reload success. "degraded" turns the dot orange and the row sorts to the top.

**Recent critical/high signals** — table preview; "view all" jumps to Live.

### 2. Live

Real-time stream of events/signals. The screen you keep open.

```
┌──────────────────────────────────────────────────────────────────────┐
│ Live feed                       [paused ▶] [filter: high+ ▼] [clear] │
├──────────────────────────────────────────────────────────────────────┤
│                                                                      │
│  18:34:12 ▌ high    164.92.107.174   GET /.env           stocker     │
│           │ cve-probe-path                                              │
│           │ evidence: matched "/.env"                                  │
│           │ [block IP ▼] [view IP ▼] [suppress rule ▼]                 │
│                                                                      │
│  18:34:13 ▌ high    138.68.86.32     GET /actuator/env   stocker     │
│           ...                                                        │
│                                                                      │
│  18:34:14 ▌ info    38.95.22.22      GET /api/tokens/...  stocker    │
│           │ (allowed: power-user polling)                            │
│                                                                      │
└──────────────────────────────────────────────────────────────────────┘
```

- Each event is a card with: time, severity stripe (colored left border), IP, method+path, service, rule that matched (if any), evidence.
- Inline actions per card: block IP (with service-scope dropdown), drill into IP detail, suppress this rule.
- Filter chips at top: severity (multi-select), service (multi-select), rule (multi-select), "signals only" toggle, "blocked IPs only" toggle, free-text search on path/IP/UA.
- Pause button stops the feed (so you can read it under load); a banner reminds you it's paused and shows the count of missed events.
- Auto-scroll toggle (default on while paused-off).
- Virtualized list — handles thousands of events without jank.

### 3. Attackers

Per-IP view. The investigation tool.

```
┌──────────────────────────────────────────────────────────────────────┐
│ Top attackers                                  [Last 24h ▼] [export] │
├──────────────────────────────────────────────────────────────────────┤
│                                                                      │
│  Search: [164.92...              ] [filter: blocked only ▼]          │
│                                                                      │
│  ┌────────────────────────────────────────────────────────────────┐ │
│  │ IP              Hits  Signals  Last   Status    Action          │ │
│  ├────────────────────────────────────────────────────────────────┤ │
│  │ 164.92.107.174   31   6 high   2m ago ●blocked  [details ▼]    │ │
│  │ 138.68.86.32     31   6 high   2m ago ●blocked  [details ▼]    │ │
│  │ 2a06:98c0:..    118   1 med    3m ago ○watch    [block ▼]      │ │
│  │ 38.95.22.22    4894    0 —     now   ✓allowed  [details ▼]    │ │
│  └────────────────────────────────────────────────────────────────┘ │
└──────────────────────────────────────────────────────────────────────┘
```

Status column: red filled circle (blocked on some/all services), half circle (blocked on some), orange outline (flagged but not blocked), green check (allowlisted or no signals).

Action menu per row adapts to status:
- Allowed/watched IP → "Block on... [service checkboxes]" / "Block everywhere"
- Blocked IP → "Unblock on... [service checkboxes]" / "Unblock everywhere" / "Extend TTL"

Clicking a row opens the **IP detail drawer**:

```
┌────────────────────────────────────────────────────────┐
│ 164.92.107.164                            [×]          │
│ DigitalOcean · Frankfurt, DE · ASN 14061              │
│ Status: blocked on stocker (auto, expires in 23h)     │
│                                                        │
│ ┌─ Activity (24h) ─────────────────────────────────┐  │
│ │ [sparkline of requests/hour]                     │  │
│ │ 31 requests, 6 high signals, first 18:34:12      │  │
│ └──────────────────────────────────────────────────┘  │
│                                                        │
│ ┌─ Top paths probed ───────────────────────────────┐  │
│ │ /.env                              ████ 6         │  │
│ │ /.git/config                       ███  4         │  │
│ │ /actuator/env                      ██   3         │  │
│ └──────────────────────────────────────────────────┘  │
│                                                        │
│ ┌─ Signals (6) ────────────────────────────────────┐  │
│ │ high  cve-probe-path      18:34:12  /.env        │  │
│ │ high  scanner-useragent   18:34:12               │  │
│ │ ...                                              │  │
│ └──────────────────────────────────────────────────┘  │
│                                                        │
│ ┌─ Peer IPs in coordinated cluster (8) ────────────┐  │
│ │ 138.68.86.32  167.99.181.249  ...                │  │
│ │ [block all peers]                                │  │
│ └──────────────────────────────────────────────────┘  │
│                                                        │
│ [Block everywhere ▼]  [Add note]  [Allowlist]         │
└────────────────────────────────────────────────────────┘
```

Key elements:
- ASN / geo enrichment at the top — context for "who is this?"
- Activity sparkline — at-a-glance pattern (one spike vs sustained)
- Top paths probed — the most diagnostic view, surfaces what kind of attack
- Signals list — every rule match, click for evidence
- Peer IPs (from `scanner-burst-coordinated` rule) — and one-click "block all peers" since coordinated scans move together
- Actions at the bottom: scope-aware block menu, allowlist (with the lockout-prevention prompt if it's your IP), add an admin note (audit-logged)

### 4. Blocks

The active block list, with full lifecycle visibility.

```
┌──────────────────────────────────────────────────────────────────────┐
│ Active blocks                                  [+ block IP]           │
├──────────────────────────────────────────────────────────────────────┤
│                                                                      │
│  Filter: [all ▼] [all services ▼] [any source ▼]                    │
│                                                                      │
│  IP              Services     Reason            Expires   Source     │
│  164.92.107.174  stocker      cve-probe-path    23h       auto       │
│  138.68.86.32    all          scanner-ua        29d       auto       │
│  91.92.241.196   grafana      manual: "cred..   never     admin      │
│                                                                      │
│  ┌─ Pending enforcement (1) ───────────────────────────────────────┐│
│  │ gitea   203.0.113.5   pending_apply   last error: reload failed ││
│  └─────────────────────────────────────────────────────────────────┘│
│                                                                      │
│  Enforcement health:                                                │
│   stocker   ✓ last reload 2s ago, lag p95 1.2s                      │
│   grafana   ✓ last reload 4s ago, lag p95 1.8s                      │
│   gitea     ⚠ last reload 3m ago, FAILED: nginx reload exited 1     │
└──────────────────────────────────────────────────────────────────────┘
```

- "Pending enforcement" section surfaces blocks that haven't applied yet — must be visible, not buried.
- "Enforcement health" footer shows per-service reload status. A red row here is the most important thing on the page.

**Block dialog** (`+ block IP`):

```
┌──────────────────────────────────────────────────────┐
│ Block IP                                              │
│                                                       │
│ IP / CIDR                                             │
│ [164.92.107.174            ]   or [upload list]      │
│                                                       │
│ Apply to                                              │
│ ☑ stocker    ☑ grafana    ☐ gitea    ☑ everywhere    │
│                                                       │
│ Duration                                              │
│ ( ) 1 hour   ( ) 24 hours   (•) 7 days   ( ) forever │
│                                                       │
│ Reason (required)                                     │
│ [Coordinated /.env probe cluster                  ]   │
│                                                       │
│ ⚠ This IP is in your allowlist. Are you sure?        │
│                                                       │
│                            [Cancel]  [Block]          │
└──────────────────────────────────────────────────────┘
```

The lockout-prevention warning fires *before* the dialog closes, with a "show me why" expandable explaining which allowlist entry matched.

### 5. Alerts

```
┌──────────────────────────────────────────────────────────────────────┐
│ Alerts                            [show: firing ▼] [ack all critical] │
├──────────────────────────────────────────────────────────────────────┤
│                                                                      │
│  ● CRIT  Scanner wave: 9 IPs coordinated /.env probe    18:34  stocker│
│         47 high signals in 12s. Peers: 164.92... 138.68...          │
│         [ack] [block all peers] [view signals]                       │
│                                                                      │
│  ● HIGH  164.92.107.174 probed /.env                    18:34  stocker│
│         [ack] [block IP] [view IP]                                   │
│                                                                      │
│  ○ resolved  WP scanner wave on grafana                 12h ago      │
│                                                                      │
└──────────────────────────────────────────────────────────────────────┘
```

- Firing alerts sort by severity then recency. Critical pulses.
- Ack collapses an alert (records in audit log) without resolving it; resolves happen automatically when signals stop.
- "Block X" inline actions are scoped to the alert's IP(s)/service(s).
- Resolved alerts grey out and fall to the bottom.

**Alert toast** (top-right, real-time): appears when a new firing alert arrives, with severity-colored border, brief title, and quick action buttons. Auto-dismisses after 10s unless critical (critical stays until clicked).

### 6. Rules

Manage detection rules and tune thresholds.

```
┌──────────────────────────────────────────────────────────────────────┐
│ Detection rules                                  [+ new custom rule]  │
├──────────────────────────────────────────────────────────────────────┤
│                                                                      │
│  Category: [all ▼]   Enabled: [all ▼]                                │
│                                                                      │
│  cve-probe-path                              [on ●]   47 hits 24h   │
│   Flags known exploit paths (/.env, /.git, /actuator, ...)           │
│   Severity: high · Auto-block: 24h · Alert: yes                      │
│   [edit params] [test against history] [disable]                     │
│                                                                      │
│  scanner-useragent                           [on ●]   31 hits 24h   │
│   Flags known scanner UAs (l9scan, nikto, ...)                       │
│   ...                                                                │
│                                                                      │
│  rate-burst-ip                               [on ●]    0 hits 24h   │
│   Flags IPs with high request + path diversity                       │
│   Severity: medium · Auto-block: off (configurable)                  │
│   Thresholds: 60 req/60s AND 20 distinct paths                       │
│   [edit params ▼]                                                    │
│                                                                      │
└──────────────────────────────────────────────────────────────────────┘
```

- Per-rule hit count grounds the question "is this rule even doing anything?"
- Edit-params opens a drawer with a form generated from `rules.params_schema`.
- "Test against history" backfills the rule over the 30-day hot window and shows what it *would* have signaled — for evaluating threshold changes safely.

### 7. Services

Configured services with health, throughput, and per-service drill-downs.

```
┌──────────────────────────────────────────────────────────────────────┐
│ Services                                          [+ add service]     │
├──────────────────────────────────────────────────────────────────────┤
│                                                                      │
│  ● stocker    nginx_file         ok    2.1k events/h  9 blocks      │
│   Log: /var/log/nginx/stocker.log                                   │
│   Enforcement: nginx_deny_conf · last reload 2s ago · lag 1.2s p95   │
│   [view events] [view blocks] [edit] [test reload]                   │
│                                                                      │
│  ● grafana    nginx_docker       ok     140 events/h  2 blocks      │
│   ...                                                                │
│                                                                      │
│  ● gitea      nginx_file         degraded ⚠                         │
│   Enforcement: FAILED — last reload 3m ago: nginx reload exited 1    │
│   [view error] [retry reload] [edit]                                 │
│                                                                      │
└──────────────────────────────────────────────────────────────────────┘
```

"Test reload" runs the enforcement worker in dry-run mode: renders the file to a temp path, runs `nginx -t`, reports the result, *doesn't* actually reload. For validating config changes safely.

### 8. Audit

Append-only audit log. Filters by actor, action, target, time.

```
┌──────────────────────────────────────────────────────────────────────┐
│ Audit log                                                            │
├──────────────────────────────────────────────────────────────────────┤
│  Time              Actor      Action              Target             │
│  18:34:15  system  rule       block.create        164.92.107.174     │
│            (cve-probe-path)   severity=high        stocker            │
│                                                                       │
│  18:34:14  alec@.. user       alert.ack           scanner-wave-...   │
│  18:30:02  system  rule       block.expire        91.92.241.196      │
│  18:25:11  alec@.. user       rule.disable        scanner-useragent  │
│                                                                       │
└──────────────────────────────────────────────────────────────────────┘
```

Clicking a row expands the `before`/`after` JSON. Export to CSV/JSON for offline review.

### 9. Settings

- Account / password / API tokens
- Notifications (Slack/Discord/email/webhook URLs)
- Allowlist management (IPs/CIDRs that bypass rules)
- Geo-IP database status
- Data retention settings
- Theme (dark only for v1)

---

## Real-time mechanism

- **WebSocket** on `/ws/feed`: server pushes new events, signals, block-state changes, alert state changes.
- **Backpressure:** if the client can't keep up, the server drops low-severity events (preserving high/critical) and sends a `lag` message. Client shows a subtle "feed lagged, showing N/M events" indicator.
- **Reconnect** with exponential backoff; on reconnect, client requests a backfill from its last-received sequence id.
- **Toast notifications** ride a separate `/ws/alerts` channel so they fire even if the main feed is paused.

---

## Empty states and loading

- **No services configured:** friendly "Add your first service" CTA with a sample `services.yaml` snippet.
- **No events yet (just installed):** "Waiting for events… we're tailing your logs. Try loading your service in another tab."
- **Loading tables:** skeleton rows, not spinners — keeps layout stable.
- **Errors:** inline banners with retry buttons; never modal-blocking.

---

## Accessibility

- Keyboard navigation everywhere; every interactive element has a visible focus ring.
- Severity indicated by *both* color and label (not color alone).
- Tables have proper `<th scope>`, charts have text fallbacks, all actions have aria-labels.
- Respects `prefers-reduced-motion` (pauses the live-feed pulse, toast slide-ins).

---

## Anti-patterns explicitly rejected

- **Carousel of dashboards.** Static screens, navigable.
- **Giant counters with count-up animations.** Show the number; animation adds nothing.
- **Dark red destructive buttons in primary positions.** Destructive actions are in overflow menus; we don't want muscle-memory clicking "delete block" while meaning to do something else.
- **Confirmation modals for reversible actions.** Optimistic UI + undo toast (5s window) is faster and respects the operator's flow. Modals reserved for genuinely destructive/irreversible things (deleting a service, dropping history).
- **"AI summary" widgets.** Out of scope for v1; the data should speak for itself.
