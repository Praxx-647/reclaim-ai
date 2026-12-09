# Product requirements

**RECLAIM — Report. Investigate. Verify. Recover.** A student supplies what they know once. A later report can reopen the search while the student is offline. Success means the correct person collects the item and both reports close with one auditable receipt.

| User and need | Essential behavior | Acceptance signal |
|---|---|---|
| Owner, including someone without a photo | Guided lost report, time window, location, private proof, updates | Later found report triggers a ranked candidate without an owner search |
| Finder | Photograph intake, separate private details, custody and handover instructions | Finder can track disposition without seeing claimant answers |
| Claimant | Comparisons, neutral questions, additional proof, decision and collection point | Incorrect answer yields a neutral outcome and no pickup credential |
| Campus administrator | Scoped evidence review, conflicting claims, decisions, case and job monitoring | Backend records reviewer, reason and decision before any handover |
| Operator | Backlog, failed jobs, cost and latency | Can retry eligible work and trace a persisted event without raw evidence |

## Reporting contract

Start with Lost or Found. Step 1 requires category (including Other), item name, description and campus zone. Step 2 requires a known or approximate time window with timezone, and one accepted photo for found items. Owner photos, brand, colour, material and accessories are optional. Step 3 collects optional private details separately, previews the shareable summary and confirms submission. Allow drafts while media is pending. Use coarse location and approximate time for comparisons. Ask users to crop out identifying data. Route sensitive items without a safe photograph to staffed campus intake. Keep ambiguous evidence unknown. Verification can request more evidence later.

## Release boundary

MVP covers sign-in, guided intake, private media, real multimodal extraction in live mode, semantic retrieval, hybrid ranking, autonomous reruns, protected verification, administrator review, persistent notifications, single-use handover and a case history. Students see invitations tied to their reports. Campus-wide browsing and direct stranger messaging have no role in this workflow. Measure retrieval quality, false notifications, time to first candidate, pending review age and confirmed recoveries per submitted lost report.

The scanner, side-by-side comparison, dossier and activity list use persisted service data. Add the interactive evidence graph, hotspot map, trend charts, email, light theme, additional providers, fraud models and PWA support after the end-to-end gate. See [screen contracts](DESIGN_SYSTEM.md) and [acceptance gates](TESTING_STRATEGY.md).
