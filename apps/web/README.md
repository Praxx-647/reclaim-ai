# RECLAIM frontend

Run from C:\Projects\reclaim-ai\apps\web with Node 26.14.0 and npm 11.21.3.

```powershell
npm.cmd ci
npm.cmd run dev -- --host 127.0.0.1
```

Open http://127.0.0.1:5173 for the landing page or /demo for the synthetic workspace. Vite prints its actual port if 5173 is occupied. VITE_APP_MODE defaults to demo. The environment example contains only public configuration. Fonts and SVG illustrations ship locally.

## Checks

```powershell
npm.cmd run typecheck
npm.cmd run lint
npm.cmd run build
npm.cmd test
```

Playwright starts Vite on port 4175 and uses installed Microsoft Edge by default. Set BROWSER_CHANNEL=chrome to use installed Google Chrome. The suite writes desktop and mobile captures under test-results/screenshots. Production preview uses npm.cmd run preview after the build.

## Routes and data

Public routes are /, /login and /register. Workspace routes under /demo include the overview, /intake, /reports/lost/new, /reports/found/new, /reports, /reports/:id, /investigations, /investigations/:id, /matches, /matches/:id, /claims/:id, /recovery/:id, /notifications, /settings and /reviewer. Choose the synthetic reviewer in Settings. Start with case RC-1048 and candidate MT-240.

The typed service in src/domain.ts separates the UI from the in-memory adapter in src/api. Fixture media is illustrated. The adapter discards selected photos, private details and answers. Reloading restores the seed dataset. Sign-in forms make no credential requests. The reviewer switch changes presentation only. Verification submission changes a fixture to pending review. Approval, rejection and collection are read-only examples.

For Phase 3, implement a server-backed adapter with verified sessions, scoped response projections, revision-aware writes and pagination. Connect profile and one report read end to end first. Keep /demo isolated and retain its fixture adapter for regression tests. Production decisions, private upload handling, score calculation and recovery authorization belong on the backend.
