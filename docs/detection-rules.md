# Detection Rules

The catalog of what Homelab Sentry flags, why, and with what severity. Every rule is a small Python class that consumes `http_events` (and optionally `rule_state`) and emits `signals`. This doc defines the rule *intent* and default parameters — the metadata that lives in the `rules` table.

The catalog is grounded in real signal: the 24h log investigation that motivated this project surfaced concrete examples of every category here.

---

## Rule design principles

1. **Match on evidence, not vibes.** Every rule cites what it matched (path, UA substring, threshold) in `signal.evidence`. The UI shows this; the alert body includes it. No opaque "suspicious" verdicts.
2. **Stateful when needed, stateless when possible.** A scanner UA match is stateless (one event → one signal). A "5 401s in 60s" rule needs a counter. Stateful rules persist counters in `rule_state` so worker restarts don't reset.
3. **Severity is contextual, not fixed.** A `/wp-admin` probe is `medium`. The same probe from an IP that also probed `/.env` 30s ago is `high` (correlation). Rules may upgrade severity based on `rule_state`.
4. **Auto-block defaults are conservative.** Blocking is reversible (TTL-bounded, audit-logged, manually overridable) but it *is* an availability impact on a real IP. Rules auto-block only when false-positive cost is low (CVE probes, scanner UAs) or evidence is overwhelming (rate bursts well above legitimate use).
5. **Tunable, not magic.** Every threshold is a rule param, editable from the UI without code changes. Defaults are documented here.
6. **Composable.** A scanner wave should fire `scanner_ua` + `cve_probe` for the same IP; both signals are recorded. Aggregation into a single alert happens at the alert layer, not in rules.

---

## Categories at a glance

| Category | v1 | v2 | v3 | Auto-block by default? |
|---|---|---|---|---|
| CVE / exploit-path probes | ✅ | | | yes (short TTL) |
| Scanner user-agents | ✅ | | | yes (short TTL) |
| Suspicious-path allowlist | ✅ | | | yes (short TTL) |
| Rate / burst | ✅ | | | optional (configurable) |
| Auth-abuse (4xx clusters) | | ✅ | | yes (medium TTL) |
| Geo anomalies | | ✅ | | per-rule |
| Correlation rules | | ✅ | | inherits |
| TLS / SNI anomalies | | | ✅ | per-rule |
| Payload heuristics | | | ✅ | per-rule |

---

## v1 Rule catalog

### `cve-probe-path`

**Intent:** Flag requests for paths that exist only because of a known exploit or scanner template.

**Default severity:** `high`
**Auto-block:** yes
**Default TTL:** 24h
**Params:**
- `paths`: a set of path prefixes/literals (editable). Defaults (curated from real-world scanner noise):

```
/.env                    /.env.local             /.env.production        /.git/config
/.git/HEAD               /.DS_Store              /.vscode/sftp.json      /.aws/credentials
/wp-admin/               /wp-login.php           /xmlrpc.php             /wp-includes/
/admin                   /administrator          /phpmyadmin             /phpinfo.php
/info.php                /console/               /debug/default/view     /actuator
/actuator/env            /actuator/health        /server-status          /server-info
/telescope/requests      /trace.axd              /elmah.axd              /v2/_catalog
/api/v1/secrets          /ecp/Current/exporttool /login.action           /solr/admin
/manager/html            /jmx-console            /jenkins/script         /struts/webconsole
/CGI-bin                 /cgi-sys                /shell                  /backdoor
/___proxy_subdomain_whm  /___proxy_subdomain_cpanel /cpanel              /whm
/druid/index.html        /api/graphql            /graphql                /graphql/api
```

**Match semantics:** path prefix match (case-sensitive — these are case-sensitive on real servers anyway). Query string ignored. Trailing-slash-tolerant.

**Evidence:** `{"matched_path": "/.env", "matched_pattern": "/.env"}`

**Why high + auto-block:** these paths have no legitimate use on essentially any homelab service. FP rate ≈ 0. The motivating scan hit 9 of these from one IP in 12 seconds — exactly the signal we want.

---

### `cve-probe-wordpress`

**Intent:** Specifically flag WordPress attacks. WP scanner traffic is overwhelming in volume on the public web and entirely irrelevant to non-WP services.

**Default severity:** `medium`
**Auto-block:** yes
**Default TTL:** 7d (long — these attackers never stop)
**Params:** `path_prefixes: ["/wp-admin", "/wp-login", "/wp-content", "/wp-includes", "/xmlrpc.php"]`

**Evidence:** the matched path. If `referer` matches `http://...wp-admin...` (the WP install probe pattern we saw 118×), evidence includes `{"referer_indicates_wp_scan": true}` and severity auto-upgrades to `high`.

**Why separated from generic cve-probe:** longer TTL, separate dashboard breakdown (so you can see "X% of my noise is WP scanners" vs other CVE noise), and easier to whitelist on a service that *is* WordPress.

---

### `scanner-useragent`

**Intent:** Flag requests identifying themselves as known scanners / attack tools in the UA string.

**Default severity:** `high`
**Auto-block:** yes
**Default TTL:** 30d
**Params:** `user_agent_substrings` (editable list). Default entries grounded in observed traffic:

```
l9scan             leakix             masscan            nmap
nikto              sqlmap             dirbuster          gobuster
wpscan             nuclei             zgrab              crawler-ns
acunetix           nessus             openvas            hydra
metasploit         curl/7             (note: curl alone is too broad; we use the version-less-ping form)
```

**Match:** case-insensitive substring match on the full UA.

**Evidence:** `{"matched_substring": "l9scan", "user_agent": "Mozilla/5.0 (l9scan/2.0...)"}`

**Caveat:** `l9scan` rotates UA fingerprints between runs (we saw 5+ variants in one burst). The rule matches on the `l9scan` token specifically, which appears in all of them because LeakIX self-identifies for responsible scanning.

---

### `suspicious-useragent-notprovided`

**Intent:** Catch the WordPress `wp-admin` probe that used the *referer* as its UA — `"http://stockastic.us/wp-admin/install.php?step=1"`. These tooling bugs are reliable abuse fingerprints.

**Default severity:** `medium`
**Auto-block:** no (correlated-only — see `correlation-multi-signal`)
**Params:** regex matching UA strings that are URLs, file paths, or other obviously-not-browser shapes.

---

### `rate-burst-ip`

**Intent:** One IP making requests at a rate no human could. Catch floods that don't trip a specific signature.

**Default severity:** `medium`
**Auto-block:** configurable (default: no — many power users legitimately poll, see the AAPL price-poller in the motivating investigation)
**Params:**
- `window_seconds`: 60
- `request_threshold`: 60  (1 req/sec sustained)
- `distinct_paths_threshold`: 20  (so we don't trip on a single legit poller; we trip on someone walking the site)

**Match:** both conditions — `>= request_threshold requests` AND `>= distinct_paths_threshold distinct paths` in the window.

**State:** sliding window counters in `rule_state[ip]`. Implemented as a decayed counter or a bounded ring buffer; never an unbounded list.

**Evidence:** `{"window_seconds": 60, "request_count": 87, "distinct_paths": 34, "top_paths": [...]}`

**Why two conditions:** the stocker power user we saw was hitting `/api/tokens/balance` and `/api/stocks/AAPL/current-price` on a fixed schedule — high request count, *low* distinct path count. They should not be blocked. A crawler hits high count *and* high distinct-path count. The dual threshold separates them.

---

### `scanner-burst-coordinated`

**Intent:** Multiple IPs hitting the same set of unusual paths within a short window — the distributed-scan signature (the LeakIX burst hit 9 IPs × 31 identical requests in ~12 seconds).

**Default severity:** `high`
**Auto-block:** yes, applied to *all* participating IPs
**Default TTL:** 30d
**Params:**
- `window_seconds`: 120
- `min_distinct_ips`: 3
- `min_distinct_paths_probed`: 5  (paths flagged by `cve-probe-path`)
- `jaccard_threshold`: 0.6  (path overlap between IPs)

**Match:** looks at recent `cve-probe-path` signals, clusters by path set similarity; if cluster ≥ 3 IPs with ≥ 0.6 Jaccard overlap in the window, emits a coordinated-scan signal per IP.

**Evidence:** `{"cluster_size": 9, "peer_ips": [...], "shared_paths": [...], "jaccard": 0.89}`

**Why this is a separate rule:** a single scanner IP might be brief or NAT'd behind a legit gateway; a *coordinated* burst across IPs is unambiguous and the TTL should be longer.

---

### `unknown-path-200-not-spa`

**Intent:** catch the "SPA shell returned for everything" footgun from the motivating investigation — where nginx serves `index.html` with 200 for any path. *This is informational* (not block-worthy) but useful as a service misconfiguration signal.

**Default severity:** `info`
**Auto-block:** no
**Params:** `known_asset_prefixes` (configurable per service): `/static/`, `/assets/`, `/_next/`, `/api/`.

**Match:** request path is not under a known asset prefix AND not `/` AND response is `200` AND `bytes_sent < 4096` (looks like a shell).

**Use:** surfaces in a "service health / hardening" panel, not the threat feed.

---

## v2 Rules (planned)

### `auth-abuse-4xx-cluster`

**Intent:** repeated 401/403 from one IP on auth endpoints within a window. Credential stuffing signature.

**Params:**
- `auth_path_prefixes`: `["/api/auth", "/login", "/api/tokens/login", "/oauth"]`
- `window_seconds`: 300
- `failure_threshold`: 20

**Default severity:** `high`
**Auto-block:** yes
**Default TTL:** 6h

**State:** per-IP failure counter (reset on success).

### `auth-abuse-credential-spray`

**Intent:** 401s against a single login endpoint but with high *username diversity* — classic spray.

**Params:** correlation of failed-auth events by `(ip, username)` within a window, threshold on distinct usernames.

### `geo-anomaly`

**Intent:** request from a country/ASN in a denylist (sanctioned countries, known bulletproof hosting ASNs). Requires a geo-IP enrichment step (MaxMind GeoLite2 free, or IPinfo).

**Params:** `deny_countries: ["..."]`, `deny_asns: ["..."]`, per-service overrides (grafana might be open globally, gitea admin only from home).

**Default severity:** `medium`, auto-block configurable.

### `correlation-multi-signal`

**Intent:** an IP that's tripped ≥ N distinct rules in the last hour gets escalated. The force-multiplier rule.

**Params:** `distinct_rules_threshold`: 2, `window_minutes`: 60.

**Effect:** upgrades existing blocks to a longer TTL and emits a `critical` alert. (Per data-model invariant: severity never silently downgrades.)

### `tor-exit-node`

**Intent:** request from a known Tor exit. Not necessarily malicious — informational by default, but useful context. Optional auto-block per service.

**Data:** daily fetch of the Tor exit list, stored in `rule_state`.

---

## v3 Rules (vision)

### `sni-mismatch`

TLS SNI doesn't match `Host` header — often indicates scanning or domain-fronting.

### `tls-fingerprint-known-bad`

JA3/JA4 fingerprint matching known-malicious tooling. Requires a TLS-terminating proxy position (Sentry-as-proxy in v3).

### `payload-sqli-xss`

Lightweight payload heuristics on query strings — `UNION SELECT`, `<script>`, etc. NOT a WAF, just an indicator that complements metadata-based rules.

### `behavioral-baseline`

Per-IP/per-service learned baseline (rate, path distribution, hour-of-day) via simple stats; flag large deviations. Tunable sensitivity.

---

## Thresholds and tuning

All thresholds above are **defaults**. The `rules.params` column in the DB holds per-deployment overrides, edited via UI. Validation:

- Every param has a declared type and (where relevant) min/max in `rules.params_schema` (JSON Schema).
- The UI form is generated from `params_schema`, so editing is type-safe.
- Changes are audit-logged.

**Backfilling after rule changes:** when a new rule is added or a threshold tightened, the rule engine can replay historical `http_events` (from the 30-day hot window) through the new rule. This populates signals retroactively so the dashboard immediately reflects the new view. Replay is opt-in (button in the UI) and rate-limited.

---

## Whitelisting

Two layers:

1. **Service-level allowlist** (`services.allow_paths`, `services.allow_ips`): paths or IPs that should never trip rules on this service. E.g. `/healthz` from your uptime monitor's IP.
2. **Global allowlist** (`config/allowlist.yaml`): IPs (your home, your VPN egress) that bypass all rules. Maintained in version control.

Allowlist checks happen *before* rule evaluation. An allowed request is still recorded as an `http_event` (for visibility) but produces no signals.

---

## What we deliberately don't do

- **No regex on response bodies.** We work on metadata. Bodies are noisy, expensive, and rarely the right signal for homelab-scale abuse.
- **No ML anomaly detection in v1/v2.** Threshold rules with good defaults beat a model you can't explain to yourself when it false-positives on your own traffic.
- **No "threat score" single number.** Multi-dimensional signal (severity, category, evidence) is more actionable than a 0–100 score that obscures why.
- **No auto-blocking on `info`/`low` signals.** Low-severity signal volume is high; auto-blocking on it would block legit crawlers (ClaudeBot, etc.) and create churn. They surface in the UI for manual review.
