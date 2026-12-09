# Engineering decisions and external dependencies

Phase 1 design record, 9 December 2026. The choices below are implementation targets. Account entitlement, integration behavior and performance require a later smoke test.

| Decision | Reason and consequence |
|---|---|
| React, Vite, TypeScript, Tailwind CSS, React Router, Motion, Lucide | Static SPA, typed contracts, accessible reusable components. Recharts for later measured trends. Evidence graph starts as a list. Avoid adding a layout engine to the MVP |
| Python 3.12, FastAPI, Pydantic, psycopg, Pytest | One language for domain logic, validated provider results and a worker with direct transaction control. Generate frontend types from OpenAPI. Vitest, Testing Library and Playwright cover UI contracts and journeys |
| Supabase Auth, PostgreSQL + pgvector, private Storage | One persistence model in local and hosted modes. SQL migrations own constraints and RLS. Postgres jobs give atomic dispatch and avoid a broker |
| Two process types, one deployable codebase | Explicit state machine supports resumption and audit. Four specialized agents share scoped tools and optional models. No agent framework required |
| Hosted Supabase Free plan with local API, worker and Vite | Real Auth, PostgreSQL + pgvector and private Storage without Docker Desktop or Windows virtualization. Local Python/Vite processes connect over TLS. Earlier local Docker Supabase option was superseded due to Windows configuration issues. Apply SQL migrations Docker-free via `tools/migrate.py` and `tools/node_modules/.bin/supabase`. [Hosted CLI workflows](https://supabase.com/docs/guides/deployment/managing-environments) |
| Static web on Vercel, FastAPI web service and continuous worker on Render, separate live Supabase project | Set SPA fallback for deep links, HTTPS, explicit origins and region close to database. Run migrations once before compatible rollout, monitor worker heartbeat and restore previous application version on failure. Sleeping compute can delay investigations. Local demo takes priority. [Vercel Vite](https://vercel.com/docs/frameworks/frontend/vite) · [Render workers](https://render.com/docs/background-workers) |
| Retain installed Node 26.14.0 for first locked build | It exceeds Vite's published 22.12+ floor. Verify plugin engine ranges and clean npm ci/build in Phase 2 before pinning the exact release. Use supported Node 24 LTS if a selected plugin excludes 26. Python 3.12.8 satisfies the checked SDK metadata. [Vite requirements](https://vite.dev/guide/) · [Node release lines](https://nodejs.org/en/about/previous-releases) · [Google SDK metadata](https://pypi.org/project/google-genai/) |

## AI provider contract

Use Google's google-genai Python SDK behind extract, embed, phrase_questions and assess methods. Candidate generation model gemini-3.8-flash is listed by Google. Request image/text input and schema-constrained JSON, then independently validate semantics, facts and visibility. Model selection is backend configuration. Confirm account model listing, image input, schema subset, limits, acceptable latency and one successful structured call before enabling live mode. [Model catalog](https://ai.google.dev/gemini-api/docs/models) · [Structured responses](https://ai.google.dev/gemini-api/docs/structured-output)

Select gemini-embedding-2 with 768 requested dimensions for text and sanitized JPEG/PNG. Google documents a shared multimodal space, default 3072 dimensions and configurable output. Enforce dimension, nonzero norm and space identity on every response. Individual image and text requests preserve component attribution. Demo embeddings use a distinct fixture namespace and can never mix with live data. Pin actual provider revision where exposed, store adapter profile and rerun the labelled suite on changes. [Embedding capabilities and dimensions](https://ai.google.dev/gemini-api/docs/embeddings)

## Configuration inventory

| Scope | Names | Provisioning |
|---|---|---|
| Browser public | VITE_APP_MODE, VITE_API_BASE_URL, VITE_SUPABASE_URL, VITE_SUPABASE_PUBLISHABLE_KEY | Blank in credential-free `/demo` mode; hosted development project values in `apps/web/.env` for `/app` |
| API runtime | SUPABASE_URL, SUPABASE_PUBLISHABLE_KEY, WEB_ORIGIN | Hosted Supabase project URL, publishable key and local Vite origin in `apps/api/.env`; no privileged secrets in API HTTP runtime |
| Operator tooling | SUPABASE_PROJECT_REF, SUPABASE_ACCESS_TOKEN, SUPABASE_DB_PASSWORD, SUPABASE_SECRET_KEY, DATABASE_URL | Git-ignored `tools/.env` only, for Docker-free migrations, synthetic dev seeding and hosted acceptance tests |
| Future worker and live AI | APP_MODE, CAMPUS_ID, STORAGE_BUCKET, HANDOVER_HMAC_KEY, GEMINI_API_KEY | Added in later phases; AI key required only in live mode. Codex/agent credentials confer no application entitlement |
| Provider and limits | GENERATION_MODEL, EMBEDDING_MODEL, EMBEDDING_DIM, EMBEDDING_SPACE_VERSION, DAILY_AI_BUDGET, MAX_CONCURRENT_AI, MODEL_TIMEOUT_SECONDS | Reject incompatible spaces, invalid caps and missing live configuration. Record model settings per execution |
| Deployment | Service accounts for Vercel, Render, hosted Supabase and eligible Gemini project | Needed only for selected hosted/live path. Keep deployment tokens in hosting secret manager |

## Cost and outstanding decisions

Demo incurs zero external inference calls. Live estimate per 100 reports with one approved image each and 20 claims: budget for 100 extraction calls, up to 200 text/image embedding requests and up to 40 question/assessment calls before retries. Multiply measured input/output/media units by the selected model's unit prices. Add storage of originals/derivatives, egress, DB capacity, API and continuous worker hours. Capture usage by phase and model, cap initial live concurrency at 2, require an operator-set daily monetary cap and reserve maximum estimated call cost before dispatch. No free-tier entitlement or fixed bill assumed. Rate limits depend on project and tier. [Google pricing](https://ai.google.dev/gemini-api/docs/pricing) · [Usage limits](https://ai.google.dev/gemini-api/docs/rate-limits)

Campus sponsor should review single-campus membership, staffed collection points, reviewer coverage, privacy/retention policy, approved provider data terms and live spending ceiling. Revisit recall on look-alike items, reviewer workload for media release and false notification thresholds after the pilot. Verify hosted Supabase Free plan quotas, provider region and quotas, SDK lock compatibility and hosting plans before implementation milestones that depend on them.
