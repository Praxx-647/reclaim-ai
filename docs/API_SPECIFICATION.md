# HTTP contracts

Version domain paths under /v1. JSON fields use snake_case, UUIDs, UTC ISO timestamps and explicit nullable values. Unknown write fields fail validation. Lists accept cursor and limit (1–50, default 20) and return {items,next_cursor}. Read models allowlist fields for the actor. Times are localized by the UI. All authenticated routes require verified bearer token and current campus membership. Roles below add object checks. Anonymous cannot enumerate reports.

## Shared behavior applying to each row

GET is safe and repeatable, default 120/min per subject. Domain commands default 30/min, require Idempotency-Key and return the original resource reference on replay for 24h. Mismatched payload returns 409. PATCH additionally requires If-Match revision (412 stale). Transitions with stale/ineligible state return 409. Creation returns 201, queued work 202, reads and updates 200 unless specified. Errors use {code,message,request_id,field_errors?}. Apply 400 malformed, 401 invalid session, 403 forbidden capability, 404 hidden or absent object, 422 semantic validation, 429 with Retry-After, 503 transient dependency failure. All limits are initial campus policy. Public health has an IP limit. Review/confirmation also require recent authenticated admin session. No general worker command endpoint.

## Identity

Use the Supabase Auth client against its configured Auth base. Provider-native schemas, throttling, token rotation and error envelopes apply to these four routes. Never retry credential exchange automatically. Registration returns a generic check-email message when confirmation is required.

| Method and provider path | Access and request | Result and validation |
|---|---|---|
| POST /signup | Anonymous, email/password | Confirmation or session per project policy. Validate email and password policy, throttle by IP/email |
| POST /token?grant_type=password | Anonymous, email/password | Session, generic invalid credentials |
| POST /token?grant_type=refresh_token | Session holder, refresh_token | Rotated session. Serialize refresh per browser |
| POST /logout | Signed in, bearer | End session, clear browser memory. Expired tokens require fresh login |

## Domain routes

Each path below follows /v1. Owner means author of the specified report. Reviewer means campus admin assigned to the case. Participant receives a role-specific projection.

| Method and path | Actor, request and validation | Response / effect |
|---|---|---|
| GET /me | Signed in | Profile, campus, capabilities, preferences |
| PATCH /me | Self, display_name and/or locale allowlist | Updated profile. Reject role or campus fields |
| GET /campus/locations | Member, current campus | Selectable zones and staffed points |
| POST /reports | Member, kind lost/found, optional draft fields | Own draft ID and revision |
| GET /reports | Member, own kind/status filters | Own report summaries |
| GET /reports/{id} | Owner or reviewer | Authorized draft/detail, media states |
| PATCH /reports/{id} | Owner, allowed intake fields incl. private_details, valid time interval; draft or editable open | New revision. Invalidate affected decisions and queue open report investigation |
| POST /reports/{id}/photos | Owner, multipart JPEG/PNG to API. 3 photos/report, 8 MiB each, 10/min | 201 private media ID and validation state. 413 size, 415 type. Quarantine before acceptance |
| GET /photos/{id}/access | Owner/reviewer or invited owner with approved derivative. Check purpose and revision | Short-lived URL to permitted object, no-store. Otherwise 404 |
| POST /reports/{id}/submit | Owner, expected revision, all required intake fields and accepted found photo | 202 report and investigation IDs, first job |
| POST /reports/{id}/cancel | Owner, revision, optional reason code | Cancel and invalidate pending work, 409 if reserved |
| GET /investigations | Member own, reviewer assigned, optional status | Paged dossiers |
| GET /investigations/{id} | Owner or reviewer | Current status, safe evidence, candidate references, claim/recovery stages |
| GET /investigations/{id}/events | Same scope, after cursor, limit | Ordered persisted action summaries and next cursor for polling |
| GET /matches | Participant, optional investigation ID | Authorized invitations or own status |
| GET /matches/{id} | Participant or reviewer | Comparison projections, approved media IDs, component scores, absent evidence, deductions and safe explanation |
| POST /matches/{id}/claims | Invited lost-report owner, current match revision. 3/day/actor | 201 claim/session or 409 stale, closed or duplicate |
| GET /claims/{id} | Claimant or reviewer | Stage, safe feedback, allowed next actions |
| GET /claims/{id}/questions | Claimant, active session | Session revision and neutral question IDs/prompts only |
| POST /claims/{id}/answers | Claimant, session revision and complete array of question_id/text, ≤500 characters each | 202 assessing. Reject duplicate/foreign questions or prior final submission |
| POST /claims/{id}/proof | Claimant, needs_evidence, bounded text and session revision | 202 reassessment, private proof ref |
| POST /claims/{id}/withdraw | Claimant, pending claim, revision | Withdrawn claim and invalidated session |
| GET /notifications | Recipient only, unread filter | Inbox summaries, target IDs and read timestamps |
| PATCH /notifications/{id} | Recipient, read=true | Set read_at once |
| GET /handovers/{id} | Approved claimant, finder or reviewer | Point, pickup window, status and receipt when complete. Token excluded |
| POST /handovers/{id}/token | Approved claimant, scheduled pickup, recent login, 3/hour | One-time display of opaque token. Explicit rotation invalidates previous token. Replay returns status only, never secret |
| POST /admin/handovers/{id}/confirm | Assigned staff admin at point, token and revision, 5 failed attempts/handover | Receipt after atomic redemption. Wrong/expired → generic conflict. Same successful command returns original receipt |
| GET /admin/cases | Campus admin, status/assignment filters | Paged case queue and assigned reviewer |
| POST /admin/cases/{id}/assign | Campus admin, reviewer_id in campus, reason | Assigned reviewer, audit event |
| POST /admin/cases/{id}/invalidate | Reviewer, reason and revision | Invalid report, closed investigation. Revoke active reservation first |
| GET /admin/claims | Campus admin, state/flags filters | Review queue with minimal case references |
| GET /admin/claims/{id}/evidence | Assigned reviewer, purpose required | Restricted observations, answers and provenance. Audit access, no-store |
| POST /admin/claims/{id}/decision | Reviewer, revision, approve/reject/request_proof/revoke, reason; approval requires point and future pickup window | Updated claim, authorized handover reference if approved. 409 unresolved conflict or expired evidence |
| GET /admin/operations | Campus admin, bounded time range | Job health, safe failure codes, usage, unresolved counts, recovery and latency aggregates |
| POST /admin/jobs/{id}/retry | Campus admin, dead job, reason. 5/min | 202 bounded requeue or 409 stale, duplicate or over budget |
| GET /health/live | Public, 30/min/IP | Minimal process status |
| GET /health/ready | Internal deployment probe | 200 ready or 503. Technical details available only to operator |

Sensitive payloads never enter access logs, shared caches or URLs. Clients follow returned identifiers rather than guessing routes. OpenAPI generated from Pydantic becomes the executable contract in Phase 3. Contract tests check explicit per-role response fields, serialization of unknown evidence, idempotent receipts and all protected media paths.
