# Relational design

Use UUID primary keys unless noted, timestamptz UTC, explicit campus_id on scoped roots and immutable creation timestamps. Check parent campus agreement with composite FKs. Separate backend-only schemas for private evidence, jobs and audit. Browser access to domain tables defaults to denied. API reads subject-filtered projections. Every mutable aggregate carries a revision.

| Relations | Keys, relationships and constraints |
|---|---|
| campuses, zones, zone_neighbors, collection_points | Zone and point belong to campus. Unique campus/name. Neighbor pair unique and unordered. Only active staffed points may be scheduled |
| auth.users, profiles, memberships | Profile PK/FK auth user ID. Membership PK (user,campus), role user/admin. Provision roles server-side. Settings include display name and locale |
| reports, photos | Author and zone FKs, kind lost/found, category, name, sanitized summary, event_start/end, time precision, status and revision. Check bounds and allowed kinds. Photo FK report, unique private object key, state, size, verified media type, derivative key, visibility, revision |
| evidence, private_evidence | FK report and optional source photo, source revision, field, typed value, confidence, provenance. Include extracted text and claimant-supplied secrets only in restricted records. Enforce evidence/photo/report agreement. Separate raw intake and purpose-limited verification keys |
| embeddings | Report FK, sanitized source reference, source revision, modality, space ID, vector(768). Unique (source, revision, modality, space). Validate finite nonzero normalized values. No protected source FK permitted |
| investigations, matches | Investigation unique report FK, state and last processed revision. Match has lost/found FKs, unique ordered-by-kind pair, latest revision tuple, scores, coverage, safe explanation, policy version and status. Validate opposite kinds, open state on publication, distinct authors and same campus under lock |
| claims, verification_sessions, questions, answers | Claim FK match and claimant, unique (match,claimant). Claimant must own lost report. Session FK claim and bound report revisions, one open session per claim. Questions bind session to protected evidence and a neutral prompt. Answer FK question, one final response per question. Additional proof is private and versioned |
| reservations, handovers | Reservation PK report_id and claim FK, two rows per approved claim. Handover FK claim/point, token digest, expiry, status, attempts, confirmed_by FK and receipt ID unique. Partial unique active handover per claim. Confirmation transaction closes both reports |
| notifications, audit_events | Recipient and safe event reference, unique (recipient,event,kind), nullable read_at. Append-only audit with campus, actor type/ID, action, aggregate ID, correlation ID, revision, time, visibility and safe payload. Retain candidate assessment history as structured restricted events |
| jobs, agent_executions, usage_reservations | Unique logical job key, payload references, state, run_after, lease_until and fence. Attempt FK job, unique (job,attempt), timing, mode, model, usage, outcome, error code. Reserve spend atomically against campus/day budget |
| idempotency_keys | PK (subject,route,key), request hash, expiry and committed resource/receipt reference. Reused key with different body conflicts. Never store plaintext pickup token here |

```mermaid
erDiagram
  CAMPUS ||--o{ MEMBERSHIP : scopes
  PROFILE ||--o{ MEMBERSHIP : has
  PROFILE ||--o{ REPORT : files
  REPORT ||--o{ PHOTO : contains
  REPORT ||--o{ EVIDENCE : describes
  REPORT ||--o{ PRIVATE_EVIDENCE : protects
  REPORT ||--o{ EMBEDDING : indexes
  REPORT ||--o| INVESTIGATION : opens
  REPORT ||--o{ MATCH : participates
  MATCH ||--o{ CLAIM : invites
  CLAIM ||--o{ VERIFICATION_SESSION : opens
  VERIFICATION_SESSION ||--o{ QUESTION : asks
  QUESTION ||--o| ANSWER : receives
  CLAIM ||--o{ RESERVATION : holds
  CLAIM ||--o{ HANDOVER : authorizes
  PROFILE ||--o{ NOTIFICATION : receives
  JOB ||--o{ AGENT_EXECUTION : records
```

Index reports(campus,kind,status,category,event_start), reports(author,created_at), both match FKs, claims(status,updated_at), notifications(recipient,read_at,created_at), events(aggregate_id,time,id) and jobs(state,run_after). At larger scale benchmark filtered recall before adding partition-local HNSW vector_cosine_ops per compatible space. Use exact scan as evaluation baseline. [pgvector indexing and filtering](https://github.com/pgvector/pgvector)

## Integrity and access

Submit report + investigation + first job together. Material edits supersede active sessions, invalidate stale scores and enqueue reprocessing. Before approving, lock both reports in UUID order, then relevant claims, recheck conflicts and reserve both reports. Staff must resolve competing claim evidence first. In confirmation lock in that same order, verify point, token, status, expiry and both reservations. Consume token, write receipt and events, fulfill claim, recover both reports, archive pairs, close investigations and enqueue notices atomically. Release reservations on revoke/expire. Expiry returns approved claim to review. A confirmed receipt and terminal report states prevent repeat recovery even after reservation cleanup.

Enable RLS on exposed tables. User reads own profile and notifications only, allowed profile fields through API. Reports belong to their author. Match/claim access follows active participation and redacted projections. No client grants on evidence, vector tables, job tables, answers, reservations or raw events. Enforce campus membership on admin queries. Use a non-owner API role with transaction-local verified subject/campus context and a narrow worker role. Reset context at transaction end. Avoid BYPASSRLS in request handlers. Storage signing uses a separate scoped backend capability. [Supabase RLS](https://supabase.com/docs/guides/database/postgres/row-level-security)

Use RESTRICT on roots referenced by active claims or receipts. Cascade ephemeral question/answer children only during approved purge. Anonymize actor references when accounts are removed. Purge media via an idempotent deletion queue and retry orphan cleanup. [Security](SECURITY.md) owns retention. Version SQL migrations with forward-compatible expand/backfill/contract steps, reconstruct from empty DB and test an upgrade from prior release. Back up before destructive migration and rehearse restore.
