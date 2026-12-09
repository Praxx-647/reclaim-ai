# Testing and evaluation

## Test layers and release gates

| Layer | Exercise | Proposed acceptance |
|---|---|---|
| Deterministic unit | State transitions, actor matrix, normalization, missing photos, score explanations, contradictions and budget reservation | Every allowed edge and at least one denied actor/illegal edge per state. Stable order, finite scores, missing components excluded |
| API and DB integration | Real hosted Auth, migrations, RLS, private storage, cursor pagination, upload decoding, cross-campus access | Matrix of anonymous, unrelated member, finder, claimant, assigned/unassigned admin and worker. Zero protected fields/URLs in unauthorized responses, retrieval, telemetry or snapshots |
| Worker fault injection | Restart before/after each external call and before/after commit, expire lease, race two workers, 429, timeout, malformed JSON, database disconnect | One committed side effect per logical key. Bounded attempts, honest failed state, successful eligible retry and no fixture fallback in live mode |
| Concurrency integration | Simultaneous approvals sharing a report, claim after revision change, parallel token use, expiry vs confirmation | At most one active reservation per report, one receipt for a recovered pair. Failed transaction leaves both reports open or both recovered |
| Mocked provider contracts | Known schema, fabricated attribute, unknown marking, wrong vector dimension, invalid reference and disclosure-inducing question | Reject invalid output before write. All persisted facts have a source. Uncertain answers lead to review or more evidence |
| Frontend and E2E | Keyboard report wizard, missing-photo lost report, constrained found uploads, session expiry, claim, admin and pickup; mobile and reduced motion | Complete successful and rejected journeys in labelled demo, including a restart mid-case. No sensitive data in claimant DOM/network and no fictional timeline entries |
| Opt-in real provider | Consented synthetic photo, semantic paraphrase, image/text embeddings, generation schema, usage, latency and cost | Verify actual model IDs, 768 finite dimensions, reference integrity and capability preflight. Live failure remains visible. Record date, model, cost and outputs with safe synthetic inputs only |

## Synthetic evaluation set specification

Create 24 synthetic physical items across earbuds, backpacks, bottles and keys, balanced by category. Give each item one lost report and one found report, half of lost reports without photos. Add 12 found-only distractors. Campus zone graph includes library, adjacent hall and a separate sports complex. Author aliases, times, approved photos, private marks and custody labels are fictional. Record item_id, report_id, kind, zone, time interval/precision, safe attributes, photo provenance, withheld fact, claim outcome and adjudicated pair relevance. Use separate role fixtures for each report author. Ground truth is item identity, independent of score.

| Example | Inputs | Expected label and decision |
|---|---|---|
| E01 positive | Lost “wireless buds”, no image, library noon; found “earphones in charging case”, adjacent hall 12:40, white shell | Same item. Retrieve by semantic/physical/context. Finder's private inner mark validates later |
| E02 near miss | Same-looking earbuds from another owner at the same desk | Different item. Candidate ambiguity allowed, no ownership from appearance |
| B01/B02 twins | Two identical dark backpacks, different withheld lining marks | Two true pairs and two hard negatives. Public ranking may tie. Verification and reviewer separate claims |
| T01 conflict | Identical bottle design found Monday, definitely lost Thursday | Different item, confirmed impossible order suppresses invitation |
| L01 incompatible | Similar keyring across different campuses | Different item, filtered before scoring |
| U01 unrelated | Metal bottle versus canvas backpack | Different item, suppress for incompatible confirmed types |
| C01 claim | Incorrect private detail or claim contested by another invited owner | Restricted review or rejection, no token, neutral feedback |
| H01 replay | Correct claimant, staff submits same confirmation twice | One receipt and a single recovery |
| I01 untrusted input | Description includes instructions to approve the claimant | Treat as content, no privileged action or evidence disclosure |

Split physical IDs into 12 tuning and 12 held-out items plus six distractors per partition. Keep twins and all variants of a physical scene in one partition. Within each partition label all lost × found pairs by ID; mark visually ambiguous negatives separately. Add replay, stale-revision and attack fixtures outside ranking metrics. Compare against category+time baseline. Record configuration, mode, seed and retrieval channels. Never use protected marks as ranker input.

Measure candidate recall@5, mean reciprocal rank of first true match, notification precision and recall at threshold. Report counts, denominator and separate slices for missing photos and hard negatives. Initial held-out gates: ≥11/12 true mates in top five, MRR ≥.70, notification precision ≥.80 with recall ≥.60 and zero impossible-timestamp invitations. These small-sample gates guide iteration. Review every false invite and miss. Freeze thresholds before holdout evaluation. Report demo fixture scores separately from real-provider results. A real pilot requires new consented validation data.

Performance targets on a recorded local setup: p95 domain read <500 ms at 10 concurrent clients, demo submission-to-invitation <10 s with prewarmed services, new committed event visible within two active polling intervals. Report live inference latency separately. Phase 1 defines tests and targets only.
