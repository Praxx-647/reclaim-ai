# System architecture

One Python domain package powers two processes. FastAPI authenticates requests and commits commands. A continuously running worker leases durable PostgreSQL jobs. An inactive browser never interrupts investigation. Supabase provides the same database, identity and private storage interfaces in both modes.

```mermaid
flowchart LR
  UI[React web client] --> AUTH[Supabase Auth]
  UI -->|Bearer token and polling| API[FastAPI]
  API -->|Scoped transactions| DB[(Postgres and pgvector)]
  API -->|Authorized media| MEDIA[Private Storage]
  WORK[Python worker] -->|Leases and atomic results| DB
  WORK --> MEDIA
  WORK --> AD[Provider adapter]
  AD -->|Live| G[Gemini API]
  AD -->|Demo| F[Local synthetic fixtures]
```

## Proposed layout at implementation

```text
apps/web/src/
  app/                 router, session, navigation
  features/            reports, investigations, verification, recovery, administration
  components/          accessible shared controls and design tokens
  api/                 typed transport and response projections
apps/api/
  app/http/            routes, authentication and request schemas
  app/domain/          transitions, policies, scoring and authorization
  app/agents/          four bounded agent handlers
  app/workflows/       dispatcher, leases, reconciliation
  app/adapters/        Postgres, storage, Gemini and fixture providers
  tests/               unit, contract and database integration
supabase/migrations/   ordered SQL for schema, policies and indexes
tests/e2e/             browser journeys
tests/fixtures/        synthetic identities, media, labels and provider outputs
docs/                  reviewed specifications
```

Use npm lockfile, Python 3.12 virtual environment with a pinned transitive dependency lock, and versioned CLI configuration in `tools/`. Record exact versions and Windows startup commands in root `README.md`. Do not require Docker, WSL or local PostgreSQL services: run FastAPI, the future Python worker and Vite locally while connecting to the designated hosted Supabase project over TLS. Keep the credential-free `/demo` fixture workspace isolated from the authenticated `/app` workspace. Apply migrations Docker-free via `tools/migrate.py` after previewing against the confirmed project reference, and seed only synthetic `@example.invalid` records in the development project. Bind local dev servers to loopback, and use separate Supabase projects and object buckets for development and production. Readiness checks hosted Auth/service connectivity over TLS, and operator acceptance tests check migrated schema revision and private bucket isolation. Monitor worker heartbeat separately in Phase 6+. Live AI startup requires configured models and secrets.

## Candidate generation

On each committed evidence revision, search open opposite-kind reports from the same campus, excluding self-authored pairs. Union top 30 by text cosine, top 30 by compatible visual or cross-modal search, and up to 30 category/zone/time candidates as a sparse-data backstop. Permit unknown and related categories. Use exact pgvector queries at campus demo scale. Rank the union after deduplication. Search both directions using one canonical lost/found key. Record model, revision, retrieval channels and scoring policy. Periodically reconcile missed revision events.

Use sanitized descriptions and separately approved photo derivatives. Store individual normalized text and image vectors. Compare like modalities in one space. For cross-modal recall use text against image only for a verified joint-space model. Cross-modal retrieval supplies candidates only. Score visual similarity only when both sides have approved images, using the maximum over at most three images per report. A text-only adapter disables visual retrieval and comparison. Split indexes by provider, model revision, dimension, preprocessing and purpose. Re-embed into a new namespace before switching. Never embed protected details or unreviewed raw user text.

## Scoring policy v1 (experimental)

| Component | Weight | Value in [0,1] |
|---|---:|---|
| Semantic | .30 | Clamp text cosine to [0,1] |
| Visual | .30 | Clamp image cosine to [0,1] |
| Physical | .20 | Weighted fraction of comparable known attributes agreeing. Prefer object type, then brand/model, then colour/material |
| Location | .10 | Same zone 1, adjacent .7, elsewhere on campus .25. Unknown absent |
| Time | .10 | Compatible interval within 24h scores 1, within 7 days .7, later .3. Respect reported uncertainty |

Initial formula is clamp(sum of available weighted scores / available weight − contradiction penalty, 0, 1). Log coverage before renormalization. Require two independent evidence families, including semantic, visual or physical identity evidence, and available weight ≥ .40 to notify. Attributes copied into both text and structured fields count once toward independence. Time and zone alone cannot qualify. Apply .20 penalty per reliable incompatible brand/model or material, capped at .40. Mutually exclusive confirmed item types or a confirmed find before the earliest possible loss suppress notification. Ambiguous timing widens the interval. Incompatible campuses are excluded. Unknown values neither agree nor contradict. At score ≥ .78 notify, .60–.78 exclusive of upper bound retain for review, otherwise suppress. Tie-break by coverage then stable pair ID. Recheck revisions and report eligibility before publishing. Explain available components, missing evidence, deductions, coverage and relevant safe sources. Ranking triggers inquiry. Claim authorization follows its own evidence rules.

## Delivery and failure boundaries

Poll case activity every 3 seconds while visible and active, back off to 30 seconds when idle, resume from event cursor and pause in hidden tabs. Persistent inbox covers disconnected clients. API never waits for a model response. Changes to a report invalidate prior work based on its revision. Worker retries and human authorization are specified in [workflow](AGENT_WORKFLOW.md). Hosting, SDK evidence and cost assumptions are in [decisions](DECISIONS.md).
