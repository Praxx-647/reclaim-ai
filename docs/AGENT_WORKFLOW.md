# Agent workflow and state ownership

Each agent is a bounded Python handler. It consumes versioned IDs, reads only its scoped projection and proposes validated commands. The domain service alone commits transitions. Outputs include schema version, source IDs and mode. Raw model reasoning is never an event.

| Handler and trigger | Inputs and permitted tools | Validated output and transition | Failure and acceptance test |
|---|---|---|---|
| Intelligence, on submit or material edit | Sanitized media, report text, visibility policy. Scoped media reader, generation and embedding adapters. May write evidence for this revision only | Observations with attribute, value or unknown, source reference, uncertainty, visibility and optional grounded region. Validate enums, source ownership, geometry and vector space. Queue Detective | Bad JSON permits one schema retry within job budget. With ambiguous branding, persist unknown. Private marking must stay outside embeddings |
| Detective, after evidence or counterpart revision | Sanitized evidence, zone graph, scoped vector lookup and deterministic scorer. No generative model required | Canonical pairs, component values, coverage, contradictions and safe explanations. Upsert current pair assessment and enqueue invitation on first eligible discovery | Obsolete revision discards output and queues current work. Replay and reversed arrival produce one invitation per pair |
| Verification, on claim or completed answer set | Case-scoped protected facts, permitted question bank, generation adapter for phrasing or ambiguous answer assessment. No contact or recovery tool | Neutral questions with server-only evidence binding. Deterministic exact normalization for explicit marks, otherwise structured recommendation with evidence refs and uncertainty. Insufficient evidence requests more proof or review | Filter answer hints and prohibited topics. Fall back to vetted neutral template if wording fails. Incorrect and conflicting answers never issue a token |
| Recovery, on eligible domain event | Authorized claim, collection point, recipient IDs, notification writer and handover service. Deterministic, no model | Dedupe notifications, stage or expire approved pickup and publish receipt after transactional confirmation. Check actor, revision and authorization at each write | Retry downstream notifications independently. Two confirmations yield one receipt and exactly one closure per report |

```mermaid
flowchart LR
  S[Report revision] --> Q[(Durable jobs)]
  Q --> I[Intelligence]
  I --> D[Detective]
  D -->|New candidate| R[Recovery notification]
  R --> C[Owner claim]
  C --> V[Verification]
  V --> H[Admin review]
  H -->|Approved| P[Recovery coordination]
  P --> E[Confirmed receipt]
  D -->|No candidate| W[Waiting]
  W -->|New relevant report or evidence| Q
```

## State contracts

Arrows below are the permitted transitions. Terminal states reject further writes except idempotent replay. Every transition validates role, current state and revision. An investigation belongs to one submitted report. Each rerun appends executions to that investigation.

| Aggregate | Transitions and authority |
|---|---|
| Report | Author creates draft, submits draft → open after validation, or cancels draft/open → cancelled. Admin may mark open → invalid with reason. Recovery alone closes open → recovered as part of confirmation. Freeze edits or cancellation during approved pickup until admin revokes it |
| Investigation | Submission → queued → extracting → retrieving → evaluating → watching (no eligible pair) or matched. Dispatcher advances stages on committed results. New evidence moves watching/matched/failed → queued. Insufficient evidence moves extracting/evaluating → needs_evidence → queued on author update. Exhausted active work → failed. Report termination moves any state → closed |
| Candidate | Detective creates retained/suppressed/invited by thresholds. Reassessment may move among these while eligible, preserving history and deduping notices. Stale invitation disables new claims pending review. Either report terminal → archived |
| Claim | Owner of invited lost report initiates answering → assessing on final submission. Verification sets assessing → needs_evidence or review. More proof returns needs_evidence → assessing. Suspicion or conflicting active claims force review with restricted flags. Admin alone moves review → approved/rejected/needs_evidence. Claimant may withdraw pending claim. Admin can revoke approved → review before confirmation. Recovery alone sets approved → fulfilled |
| Handover | Admin approval creates authorized. Recovery schedules authorized → scheduled at a designated point. Staff confirmation moves scheduled → confirmed. Deadline moves authorized/scheduled → expired. Admin revocation moves authorized/scheduled → cancelled. Reissue after expiry requires renewed admin decision and new token. Confirmed is terminal |
| Job | Dispatcher creates ready, worker leases ready → running. Success → done. Transient failure or expired lease → retry_wait → ready. Permanent or exhausted failure → dead. Authorized operator may requeue after resolving cause. Stale work → superseded |

```mermaid
stateDiagram-v2
  [*] --> queued
  queued --> extracting
  extracting --> retrieving
  retrieving --> evaluating
  evaluating --> watching
  evaluating --> matched
  matched --> queued
  watching --> queued
  extracting --> needs_evidence
  evaluating --> needs_evidence
  needs_evidence --> queued
  retrieving --> failed
  failed --> queued
  matched --> closed
  watching --> closed
  closed --> [*]
```

Diagram shows representative paths. The table governs terminal and failure transitions across all active stages.

```mermaid
flowchart TD
  A[Invited owner opens claim] --> B[Questions bound to withheld evidence]
  B --> C[Submit answers once]
  C --> D{Evidence assessment}
  D -->|Insufficient| E[Request additional proof]
  E --> D
  D -->|Consistent or contested| F[Administrator review]
  F -->|Reject| G[Neutral decision notice]
  F -->|Approve and reserve both reports| H[Scheduled campus pickup]
  H -->|Staff redeems owner token| J[Atomic closure and receipt]
```

## Execution protocol

Commit domain event and downstream job in one transaction. Unique logical key includes task, source IDs, input revisions and policy version. Lease via FOR UPDATE SKIP LOCKED, issue fencing token, heartbeat every 15 s, expire after 60 s. Renew while working. External I/O runs outside transactions. Before committing, compare lease token, deadline, claim/report revision and eligibility. Persist result, usage, transition, safe event, deduped notifications and next jobs atomically. Worker crash after provider acceptance can incur repeat billing. Cache accepted outputs by content hash, scope, mode and model version. Count uncertain billing against budget.

Set 20 s provider timeout, 3 attempts including schema repair, exponential backoff with jitter and provider retry-after. Persist next_run_at. Permanent validation, privacy or permission errors stop immediately. Reserve budget before I/O, release or settle after response. On budget exhaustion pause with actionable operator status. Periodic reconciliation scans open revisions, expired leases and handovers. A superseded decision cannot authorize delivery. Track oldest ready job, dead jobs, latency and daily spend. User events describe progress and recovery options. Technical errors and restricted assessments go to scoped operations views.
