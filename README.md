# RECLAIM — Report. Investigate. Verify. Recover.

An autonomous multi-agent campus Lost & Found platform built for **Prompt Wars — The Lost & Found Detective**.

RECLAIM connects lost and found reports using multimodal item analysis, semantic embeddings, hybrid spatial-temporal scoring, neutral ownership verification questions, human reviewer authorization, and single-use counter handover receipts.

---

## Architecture Overview

```mermaid
flowchart LR
  UI[React + Vite UI<br/>Cinematic Minimalism] -->|Bearer JWT| API[FastAPI Backend]
  UI --> AUTH[Supabase Auth]
  API -->|Scoped Queries & Transactions| DB[(Hosted Supabase PostgreSQL + pgvector)]
  API -->|EXIF-Stripped Private Media & 60s Signed URLs| STORAGE[Private Supabase Storage]
  WORKER[Persistent Job Worker<br/>FOR UPDATE SKIP LOCKED] -->|Leases & Atomic Commits| DB
  WORKER --> STORAGE
  WORKER --> AGENTS[4 Specialized Agents<br/>Intelligence · Detective · Verification · Recovery]
  AGENTS -->|Live Mode| GEMINI[Google Gemini SDK<br/>Multimodal + 768d Embeddings]
  AGENTS -->|Fallback Mode| DET[Deterministic Heuristic Adapter]
```

### Agent Responsibilities

1. **Intelligence Agent** (`apps/api/app/agents.py` → `run_intelligence_agent`)
   - Triggered on report submission via `workflow_jobs` (`intelligence` task).
   - Reads sanitized descriptions and private photos (EXIF/GPS stripped via Pillow), extracts structured attributes (`item_type`, `brand`, `colour`, `material`, `distinctive_notes`, keeping ambiguous fields as `unknown`), stores `evidence_observations`, generates 768-dimensional normalized text/image embeddings in `report_embeddings`, records a persisted `audit_events` entry, and atomically queues the Detective agent.
2. **Detective Agent** (`apps/api/app/agents.py` → `run_detective_agent` & `scoring.py`)
   - Triggered after Intelligence and scans open opposite-kind reports on the same campus in both directions (excluding self-authored pairs).
   - Computes hybrid match scores across 5 weighted components:
     - **Description / Semantic** (`30%`): Cosine similarity over 768-d embeddings
     - **Image / Visual** (`30%`): Cosine similarity when both sides have compatible image vectors (excluded from denominator when missing)
     - **Physical features** (`20%`): Category, colour, material, brand, and token overlap
     - **Location** (`10%`): Campus zone graph (`1.0` same zone, `0.7` adjacent, `0.25` elsewhere)
     - **Time** (`10%`): Temporal compatibility (`<= 24h` = `1.0`, `<= 7d` = `0.7`, `> 7d` = `0.3`; found before lost applies contradiction penalty and suppresses invitation)
   - Upserts `reclaim_internal.matches`, updates investigation stage (`matched` vs `watching`), and triggers Recovery notifications for eligible (`>= 78`) candidates.
3. **Verification Agent** (`apps/api/app/agents.py` → `start_verification_claim`, `submit_verification_answers`)
   - Generates 1–2 neutral ownership questions bound to withheld `private_evidence` (with a secret-leak guard preventing expected answers from entering question prompts).
   - Assesses claimant answers against withheld evidence (`consistent`, `uncertain`, `mismatch`) and routes the claim to the human reviewer queue without exposing private finder details to the claimant.
4. **Recovery Agent** (`apps/api/app/agents.py` → `run_recovery_match_notification`, `decide_claim`, `issue_handover_token`, `confirm_handover`)
   - Creates deduplicated match, approval, rejection, and closure notifications.
   - Stages scheduled counter pickups after human reviewer approval (`POST /v1/admin/claims/{id}/decision`).
   - Issues one-time pickup tokens (storing only keyed HMAC-SHA256 digests) and executes atomic handover confirmation (`POST /v1/admin/handovers/{id}/confirm`), issuing a single `receipt_id` and closing both lost and found reports as `recovered` / `closed`.

---

## Core Features

- **Live Workspace (`/app`) & Isolated Fallback Demo (`/demo`)**:
  - `/app` connects to real Supabase Auth, FastAPI, PostgreSQL + pgvector, and private Supabase Storage (`reclaim-evidence` bucket).
  - `/demo` preserves a credential-free, clearly labelled synthetic fixture workspace for offline walkthroughs.
- **Private Media Security**:
  - JPEG/PNG only (`<= 8 MiB`, `<= 16 MP`), EXIF/GPS stripped and re-encoded server-side, stored in a private bucket (`storage.objects` RLS denies `anon`/`authenticated`), and served only via short-lived (`60 s`) authorized signed URLs.
- **Row-Level Security & Server Authorization**:
  - `reclaim_internal.*` tables are revoked from `public`, `anon`, and `authenticated`.
  - Staff decisions and handover confirmations enforce `role === 'admin'`, campus membership, and conflict-of-interest checks (authors cannot review or confirm their own reports).

---

## Windows Setup & Runbook

### Verified Toolchain Versions

- Python `3.12.8` (`apps/api/.venv`)
- Node.js `26.14.0` / npm `11.21.3`
- Supabase CLI `3.5.0` (Docker-free via `tools/node_modules/.bin/supabase`)

### 1. Environment Files (Git-Ignored)

1. `apps/web/.env` (from [apps/web/.env.example](apps/web/.env.example)):
   - `VITE_APP_MODE=demo`
   - `VITE_SUPABASE_URL=https://<project_ref>.supabase.co`
   - `VITE_SUPABASE_PUBLISHABLE_KEY=sb_publishable_...`
   - `VITE_API_BASE_URL=http://127.0.0.1:8000`
2. `apps/api/.env` (from [apps/api/.env.example](apps/api/.env.example)):
   - `SUPABASE_URL=https://<project_ref>.supabase.co`
   - `SUPABASE_PUBLISHABLE_KEY=sb_publishable_...`
   - `WEB_ORIGIN=http://127.0.0.1:5173`
   - `DATABASE_URL=<session-pooler-uri-port-5432>` *(required for Phases 4–8 intake, matching, verification, recovery)*
   - `SUPABASE_SECRET_KEY=sb_secret_...` *(required for private storage upload/signing)*
   - `HANDOVER_HMAC_KEY=<random-server-secret>` *(recommended for pickup token digests)*
   - `GEMINI_API_KEY=<google-ai-studio-key>` *(optional; enables live Gemini multimodal extraction, 768-d embeddings, and question phrasing; when absent, backend uses clearly labelled `deterministic_fallback`)*
3. `tools/.env` (from [tools/.env.example](tools/.env.example) — operator-only):
   - `SUPABASE_PROJECT_REF`, `SUPABASE_ACCESS_TOKEN`, `SUPABASE_DB_PASSWORD`, `SUPABASE_SECRET_KEY`, `DATABASE_URL`

### 2. Migrate & Seed Hosted Supabase (Docker-Free)

```powershell
apps\api\.venv\Scripts\python tools\migrate.py preview --project-ref <project_ref>
apps\api\.venv\Scripts\python tools\migrate.py apply --project-ref <project_ref>
apps\api\.venv\Scripts\python tools\seed.py seed --project-ref <project_ref>
```

### 3. Start Backend + Embedded Worker & Frontend

Terminal 1 (FastAPI + background job worker):
```powershell
cd C:\Projects\reclaim-ai\apps\api
.venv\Scripts\python -m uvicorn app.main:create_app --factory --host 127.0.0.1 --port 8000
```

Terminal 2 (Vite frontend):
```powershell
cd C:\Projects\reclaim-ai\apps\web
npm.cmd run dev -- --host 127.0.0.1 --port 5173
```

Open `http://127.0.0.1:5173/login` for the live workspace (`/app`) or `http://127.0.0.1:5173/demo` for the synthetic fallback demo.

---

## Verification & Screenshots

```powershell
# Backend unit tests (no credentials required)
cd C:\Projects\reclaim-ai\apps\api
.venv\Scripts\python -m pytest -v tests\test_foundation.py tests\test_mvp_domain.py

# Hosted integration + E2E workflow + Playwright browser acceptance
$env:RECLAIM_TEST_PROJECT_REF="<project_ref>"
.venv\Scripts\python -m pytest -v tests\test_hosted.py tests\test_hosted_workflow.py

# Frontend static checks & 12 browser tests (generates desktop 1440px and mobile 390px screenshots under apps/web/test-results/screenshots/)
cd C:\Projects\reclaim-ai\apps\web
npm.cmd run typecheck
npx eslint src tests hosted-tests
npm.cmd run build
npm.cmd test
```

Playwright captures desktop (`1440px`) and mobile (`390px`) screenshots in `apps/web/test-results/screenshots/` (`landing-*.png`, `dashboard-*.png`, `submission-*.png`, `dossier-*.png`, `comparison-*.png`; gitignored).

---

## Cloud Deployment (Vercel Hobby — Both Frontend & Backend, Zero Card)

- **Backend API + Bounded Worker (`apps/api`)**: Configured via [apps/api/index.py](apps/api/index.py), [apps/api/pyproject.toml](apps/api/pyproject.toml), [apps/api/vercel.json](apps/api/vercel.json), and [apps/api/requirements.txt](apps/api/requirements.txt). When `VERCEL` is set, the infinite `run_worker_loop` is disabled and `POST /v1/reports` / `POST /v1/reports/{id}/submit` run bounded `drain_ready_jobs(cfg, max_jobs=4, recover_leases=True)` synchronously, with opportunistic lease-recovery catch-up on `GET /v1/investigations/{id}`.
- **Frontend (`apps/web`)**: Configured via [apps/web/vercel.json](apps/web/vercel.json) with SPA rewrites to `/index.html` for `/app`, `/demo`, `/login`, `/register`, and deep links.
- **Alternative (Render Free Web Service)**: [render.yaml](render.yaml) is preserved if deploying the backend on Render with in-process background worker polling.

---

## Known Limitations

- **Serverless worker boundaries (Vercel Hobby)**: Under serverless execution, there is no continuous 24/7 background loop; investigations run bounded (`max_jobs=4`) when triggered by report submission and opportunistically recover expired leases (`max_jobs=2`) when viewing an active investigation. Cold starts add ~1–3 s on idle Python invocations, and long batch re-evaluations across many historical reports are not run in a single request.

- **Live Gemini API execution**: Requires `GEMINI_API_KEY` in `apps/api/.env`. Without it, `ai.py` runs in `deterministic_fallback` mode and explicitly labels events and workspace metadata accordingly.
- **Hosted Supabase Free-plan email delivery**: Built-in confirmation emails are rate-limited without custom SMTP; synthetic dev accounts in `tools/seed.py` and hosted tests use pre-confirmed `@example.invalid` users via the Auth Admin API.
- **Deferred post-MVP scope**: Interactive evidence network graphs, hotspot maps, Recharts analytics dashboards, custom SMTP notifications, and cloud hosting deployment (Vercel/Render) are deferred until after the hackathon MVP gate.
