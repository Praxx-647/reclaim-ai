# Design system and screen contracts

Cinematic Minimalism uses a dark investigation desk with a quiet reading surface, clear next action and generous space around evidence. Use modular panels only where information belongs together. Geist with system-ui/sans-serif for controls and prose, Space Grotesk with Geist/sans-serif for brand and major headings, JetBrains Mono with ui-monospace/monospace for case IDs and time.

| Semantic tokens | Values | Use |
|---|---|---|
| canvas / surface / elevated / border | #090B10 / #121720 / #171D27 / #252C38 | Page, dossier, overlay and internal dividers |
| action / intelligence | #5EEAD4 / #8DA5F5 | Primary action and observed agent activity |
| warning / success / error | #E6BF7D / #34D399 / #F87171 | Icon plus plain-text state or validation |
| text / text-muted | #F1F5F9 / #96A2B2 | Headings, copy and secondary metadata |

Use 4px spacing increments, 12px panels, 1px dividers, 16px body and 1.5 line height. Check ordinary text at 4.5:1, large text and essential focus/control boundaries at 3:1. Do not rely on subtle panel borders as the sole control indicator. Ensure visible focus, labelled controls, 44px interaction targets, keyboard paths, inline errors and an error summary. Offer text equivalents for charts and graphs. State changes use 120–200ms opacity or position transitions. Reduced motion makes changes immediate. Announce completed asynchronous steps once in a polite live region.

## Navigation and responsive behavior

Public visitors see the product and sign-in. Signed-in navigation groups Workspace, Reports, Investigations, Inbox and Settings. Matches, verification and pickup are reachable directly from the inbox or dossier. Admin opens a separate role-gated section. Wide layouts pair the primary task with contextual evidence. Below 720px stack in reading order, collapse the rail to a menu and preserve the next action. Tables become labeled rows. The following defaults apply to every screen: load a labelled skeleton or busy control, distinguish an empty collection from an error, offer a retry for failed reads, preserve unsent inputs on recoverable failures and show a sign-in action after session expiry. Never render previously cached evidence after identity changes.

| Route / primary actor | Purpose, information order, data and actions | Loading, empty or failure detail / narrow screen |
|---|---|---|
| / • public | Headline, four-step recovery explanation, Report lost/found links through login | Static first paint, no data dependency. Stack calls to action |
| /login • guest | Email/password, session result, return to authorized destination | Busy submit, empty fields, generic auth error. Single column |
| /register • guest | Account fields, submit, email confirmation | Blank form, submitting and confirmation states. Inline policy error |
| /app • member | Next required action, active cases, latest invitations, inbox from scoped lists | First report CTA on empty. Independent panel retry. Next action first on mobile |
| /reports/lost/new • owner | Guided steps, optional photo, private proof, draft and submit | Resume own draft, show upload progress, preserve edits. One step at a time |
| /reports/found/new • finder | Photo intake, discovery details, private marks, review and submit | Show validation failure with retake action. Full-width preview |
| /reports • author | Own report list, status filter, edit/cancel via detail drawer | Empty prompts first report. Pending edit warns on stale revision. Drawer becomes page |
| /investigations • author | Cases ordered by action required, then recency; open dossier | Waiting and zero cases distinct. Stacked case cards |
| /investigations/:id • author/reviewer | Dossier summary, next action, scanner, candidate list, persisted timeline; inspect sources | Missing photo uses text evidence. Retry failed section. Linear sections |
| /matches • participant | Invitations, item and time context, open comparison | Quiet watching state when empty. List on mobile |
| /matches/:id • participant/reviewer | Compare safe photos, agreements, conflicts, time, zone and weighted scores. Start eligible claim | Label missing components. Archived invitation disables claim. Stack each attribute with both values |
| /claims/:id • claimant | Current question set, additional proof, submission and decision | Preparing, awaiting review, expired session and restricted rejection feedback. One focused form |
| /handovers/:id • parties/reviewer | Point, window, status, authorized token/confirmation controls by role, receipt | Expired pickup directs to review. On mobile keep token behind explicit reveal |
| /notifications • recipient | Unread and recent events, open target and mark read | Empty inbox, retry and offline timestamp. Single list |
| /settings • self | Profile, locale, session and logout | Prefilled form, safe save feedback, reauthenticate on expiry |
| /admin • campus admin | Actionable review queue, unresolved cases and health summary | Highlight stale data. Stack urgent work first |
| /admin/claims • reviewer | Queue then assigned evidence, conflict history and reasoned decision | Empty queue, unassigned restricted, concurrent change reload. Detail below queue |
| /admin/cases • campus admin | Search/filter scoped cases, assign reviewer, inspect authorized dossier | No results, clear filters. Mobile list and detail |
| /admin/operations • campus admin | Backlog, retries, failures and usage; analytics tab for recovery trends | No observations shows sample size zero. Failed query retry. Chart has table equivalent |

The scanner pairs authorized media with observations and uncertainty. Draw regions only from validated model coordinates. The comparison renders score components as labelled bars with numbers and missing states. The activity timeline joins committed events by case ID. A future evidence network uses the same authorized nodes and edges as the accessible evidence list. Defer a graph dependency until node count and interaction tests justify it. Use Lucide consistently, Motion for real transitions, and Recharts only for measured trends.
