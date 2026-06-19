# Homelab Sentry frontend

React 18 + TypeScript + Vite + MUI. Dark "git/system" theme per `docs/ui-design.md`.

## Develop

```bash
npm install
npm run dev      # → http://localhost:5173 (proxies /api + /ws to :8000)
```

Run alongside `sentry-api` (the backend). The Vite dev server proxies
`/api/*` and `/ws/*` to `http://localhost:8000`.

## Build

```bash
npm run build    # → dist/
```

Production image serves the built bundle via nginx, which also proxies
`/api` and `/ws` to the `sentry-api` container. See `Dockerfile` and
`nginx.conf`.

## Layout

```
src/
├── main.tsx            # entry
├── App.tsx             # routes
├── theme.ts            # git/system dark palette (mirrors ui-design.md)
├── auth.tsx            # AuthProvider + useAuth
├── api.ts              # fetch wrapper + endpoints
├── types.ts            # TypeScript mirrors of backend Pydantic schemas
├── useFeed.ts          # WebSocket hook
├── format.ts           # dayjs / number formatters
├── shell/
│   ├── AppShell.tsx    # sidebar nav + top bar + time-range picker
│   └── TimeRange.ts
├── pages/              # Overview, Live, Attackers, Blocks, Alerts,
│                       # Rules, Services, Audit, Settings, Login
└── components/         # PageHeader, StatCard, SeverityChip
```
