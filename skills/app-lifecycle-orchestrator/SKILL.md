---
name: app-lifecycle-orchestrator
description: Runs nine app skills in order: SDLC docs (PRD, TRD, flows, design, plan), build, security gate, WAF and DDoS-ready deploy, upkeep. Use to start, audit, deploy or release an app.
---

# App Lifecycle Orchestrator

This skill takes an app from idea to a defended production deployment and keeps it there. It owns three things directly:

- the **SDLC documents**: PRD, TRD, App Flow, UI/UX Design Brief and Implementation Plan (`references/sdlc-documents.md`)
- **deployment and edge defense**: WAF in front of the origin, adaptive rate limiting with escalation, and a DDoS plan (`references/edge-defense.md`)
- **sequencing the eight other skills**: which runs, in what order, which one owns each overlapping check, and how their findings merge into one gate and one status file

Read a reference file only when its phase starts.

## Skill catalogue

| Group | Skill | Scope | Method | Platforms | Native output |
|-------|-------|-------|--------|-----------|---------------|
| **Discover** | `pre-launch-icp-research` | Customer, segment, positioning | Interview + web research | Any | `docs/product/*.md` |
| **Define** | *this skill*, `references/sdlc-documents.md` | PRD, TRD, App Flow, Design Brief, Implementation Plan | Templates + gates | Any | `docs/sdlc/*.md` |
| **Protect: code review** | `vibe-app-security-check` | Backend/web: open DB, storage, server auth, client secrets, rate limits, validation, logging, backups, monitoring, dependencies | Static + scanner, no live requests | Web, BaaS (Supabase/Firebase), own API; secrets in mobile bundles | Ship-check report |
| | `secure-app-server-comm` | Client↔server: TLS, server identity/pinning, payloads, token storage, leakage | Static + device interception test | iOS, Android, RN, Flutter, web clients | Secure Communication Report |
| **Protect: proof** | `security-self-test` | DAST (ZAP), authorization/IDOR/JWT harness, CI security | Live attacks on **staging** | Web apps, APIs | `security-reports/` (git-ignored) |
| **Protect: governance** | `launch-data-protection-audit` | Data inventory, vendors, policy vs code, deletion/export, evidence pack | Static + vendor terms | Any | Launch Data Protection Report |
| **Protect: edge** | *this skill*, `references/edge-defense.md` | WAF via hosting provider, origin lockdown, adaptive rate limiting, DDoS runbook | Config + staging tests | Any internet-facing host | `docs/ops/*.md` |
| **Experience** | `ui-states-audit` | 10 non-happy-path UI states vs HIG / Material / WCAG / Fluent | Static or design spec | Any | Scorecard + findings |
| **Perform** | `optimistic-app-launch` | Native cold start blocked on network | Measure → change → verify | iOS (Android/web notes) | Launch audit table |
| | `web-perf-pass` | Web frontend, bundle, network, backend, DB | Measure → change → verify | Web + any HTTP backend | `perf/BASELINE.md`, `perf/AFTER.md` |

### Route by app shape

| App shape | Security | Experience | Performance |
|-----------|----------|------------|-------------|
| Native app + own API / BaaS | vibe (backend + bundle secrets) → secure-comm → self-test (on the API) → data-protection → edge (`api` + `hooks` hosts, no challenges) | ui-states (apple/android refs) | optimistic-app-launch; web-perf **backend/DB section only** for the API |
| Web app | vibe → secure-comm (web client rows: HSTS, cookies, no localStorage tokens) → self-test → data-protection → edge (`www` + `api` + `hooks`) | ui-states (web ref) | web-perf-pass |
| Native + web | Both columns; one inventory, one status file | Both refs | Both perf skills |
| API / backend only | vibe → self-test → data-protection → edge | n/a | web-perf backend/DB section |

## Ownership of overlapping checks

Run each check once, in the skill that owns it. The others cite its result instead of repeating it.

| Concern | Owner (does it) | Proves it | Cites it |
|---------|-----------------|-----------|----------|
| Requirements, data model, API contract | PRD / TRD | traceability matrix | every skill's inventory |
| RLS / database rules | vibe #1 | self-test phase 2 (cross-user cases) | data-protection §4–5 |
| Server-side auth, IDOR, mass assignment | vibe #3, #6 | self-test phase 2 cases 1–9 | data-protection §5 |
| Secrets in client code and bundles (web **and** mobile) | vibe #4 | self-test phase 3 secret scan | secure-comm §1, data-protection §5 |
| Per-user rate limits (app layer) | vibe #5 | edge-defense staging escalation test | secure-comm build-mode item 8 |
| Edge rate limits, WAF, IP escalation, DDoS | edge-defense (Phase 5) | ZAP-through-edge log check, escalation test, origin `--resolve` test | data-protection §5 |
| Server logging and redaction | vibe #7 | — | data-protection §5 |
| Client-side leakage (SDK breadcrumbs, network interceptors, caches, screenshots) | secure-comm §6 | secure-comm §7 | data-protection §5 |
| TLS, HSTS, cleartext, pinning | secure-comm §2–3 | secure-comm §7 + ZAP baseline headers | data-protection §5 |
| Token storage on device | secure-comm §5 | secure-comm §7.5 | optimistic §3 |
| Backups | vibe #8 (how) | restore drill | data-protection §2, §5 (evidence) |
| Monitoring and spend caps | vibe #9 | — | data-protection §5, DDoS runbook |
| Dependencies | vibe #10 (point in time) | self-test phase 3 CI (ongoing) | data-protection §5 |
| Loading / offline / session-expired / throttled UX | ui-states #2, #3, #4, #8 | optimistic checklist, web-perf CLS | Design Brief |
| Deletion / export | data-protection §4 | data-protection checklist | ui-states #10 (confirmation UX) |

## Shared conventions

- **One plan.** All skills plan first. When several run together, show one combined plan (scope, inventories, Owner decisions, target environment) and get one approval.
- **One inventory, seeded by the TRD.** The TRD data model (§3) and API contract (§4) are the starting inventory. vibe step 1, secure-comm §1, self-test phase 0 and data-protection §1–2 each *extend* it, in that order, and write differences back to the TRD. Nobody starts from scratch, and a mismatch between the TRD and the code is itself a finding.
- **Decisions live in the TRD decision log** (`docs/sdlc/TRD.md` §11): sensitivity class, vendors, pinning per host, optimistic restore, bootstrap endpoint, spend cap vs availability, WAF provider and geo rules, scanner allowlists.
- **One severity scale: Blocker / Should-fix / Owner decision.**

| Skill verdict | Maps to |
|---------------|---------|
| vibe FAIL on #1–4, critical advisory on #10 | Blocker |
| vibe FAIL on #5–10 | Should-fix (Blocker if it exposes personal data or uncapped spend) |
| vibe UNVERIFIED | Open item; **#1–4 must be settled before launch** |
| self-test ZAP High / any authz matrix failure | Blocker |
| self-test ZAP Medium | Should-fix |
| secure-comm Blockers / Should-fix / Owner decisions | Unchanged |
| data-protection Blockers / Should-fix / Owner decisions (needs counsel) | Unchanged |
| ui-states Blocker / Major / Minor | Blocker / Should-fix / Should-fix (low) |
| optimistic checklist: security-related failure | Blocker; perf regression: Should-fix |
| web-perf measured regression | Should-fix; APPLY/SKIP items are plan, not findings |
| Edge: origin reachable directly, no WAF on a public host, browser challenge on `api`/`hooks`, pins not updated for edge certificate | Blocker |
| Edge: no DDoS runbook / untested mitigations / scorer never dry-run | Should-fix (launch criterion for public launch) |
| SDLC document missing or unapproved at its gate (Workflow A) | Blocks the next phase |

- **Every finding** has evidence (file:line, query result, captured request or report entry), an owner, a status and a date.
- **Layout.** Each skill keeps its own output path. The orchestrator links them together:

```
docs/product/                   pre-launch-icp-research
docs/sdlc/                      PRD.md, TRD.md, app-flow.md, design-brief.md, implementation-plan.md, traceability.md
docs/security/ship-check.md     vibe-app-security-check
docs/security/secure-comm-report.md, pinning-runbook.md
docs/privacy/                   launch-data-protection-audit (+ evidence/, redacted)
docs/ux/ui-states.md            ui-states-audit
docs/performance/launch-audit.md  optimistic-app-launch
docs/ops/edge-defense.md, ddos-runbook.md
perf/                           web-perf-pass
security-reports/               security-self-test — git-ignored, may contain tokens
docs/lifecycle/status.md
```

`status.md` summarises `security-reports/` without copying tokens, cookies or raw requests. Anything moved into the evidence pack is redacted first.

## Workflow A: New project

### Phase 0: Discover
Run `pre-launch-icp-research`. Skip it only for internal tooling or client work where the customer is fixed, and record the skip in the PRD.
**Gate:** `positioning.md` with v1 must-haves.

### Phase 1: Requirements (PRD → TRD)
Follow `references/sdlc-documents.md` §1–2.
- **PRD:** problem, goals, users, stories, FRs with acceptance criteria, and NFRs that name the skill or test verifying each one (security, privacy, UX states, accessibility, performance budgets, availability, cost).
- **TRD:** architecture and app shape, stack and OS floors, data model with owner columns and access policies, API contract (auth, client-supplied IDs, validation, rate-limit class, cache policy, WAF hostname), auth and session design, security architecture, vendors, environments, observability, budgets, and the **decision log**. Make these decisions here:
  - **Data sensitivity class.** Health, financial, children's or biometric data means counsel early, and rules out optimistic session restore.
  - **Vendors:** run data-protection §2 before committing (DPA, backups on the planned tier, deletion API, liability cap, LLM retention). Cross-check with vibe #8 for real backup coverage per plan.
  - **Pinning per first-party host** (secure-comm 3b), *taking the edge certificate into account* (interaction 17). If yes, a forced-update mechanism goes in the plan.
  - **Optimistic launch:** allowed? If yes, decide Must-block vs Revalidate per call.
  - **Edge provider and hostnames** (`www` / `api` / `hooks`), origin lockdown method.
  - **Staging environment and test tenants** (A, B, admin). self-test needs them.
  - **Spend caps** per paid provider, and the cap-vs-availability trade-off under attack.

**Gate:** each document passes its gate in the reference file and the user approves it.

### Phase 2: Design and plan (App Flow → Design Brief → Implementation Plan)
Follow `references/sdlc-documents.md` §3–5.
- **App Flow:** entry points, screen inventory with applicable states, flows with failure branches (offline, 401, 403, 429, validation, empty), edge cases, analytics events.
- **UI/UX Design Brief:** platform guidelines, principles, tokens, tone, per-screen specs. Run `ui-states-audit` in **design-spec mode** for every screen's ten states.
- **Implementation Plan:** milestones M0…M(n+5), vertical-slice steps with traces, dependencies, acceptance criteria tied to skill checklists, and rollback. Start the traceability matrix.

**Gate:** every Must FR appears in a flow, a screen spec and a plan step; the user approves.

### Phase 3: Build, following the Implementation Plan
The default milestone order encodes the build order. Each step's definition of done includes the checklist items of the skills it touches:
1. **M0 Foundation:** environments, CI security (self-test phase 3), error tracking, uptime, spend caps.
2. **M1 Backend baseline from vibe's fix patterns:** RLS plus grants on every table, `requireUser()` in every handler, schema validation with unknown fields rejected, per-user rate limits in a shared store, redacting logger, backups on, lockfile and Dependabot.
3. **M2 Client networking:** secure-comm Build mode: one API client, HTTPS only, token store, single-flight refresh (interaction 2), backoff with jitter (interaction 23), redaction.
4. **M3 User rights:** data-protection §4 (cascades, deletion orchestrator, export, sign-out routine).
5. **M4…Mn Feature slices** in PRD priority order; each new ID-taking endpoint adds an authz-harness case.
6. **States and polish** per the Design Brief.
7. **Performance:** optimistic-app-launch (native) and/or web-perf-pass against the TRD budgets. **Measure only once features exist.**

Keep `traceability.md` current as steps finish.

### Phase 4: Pre-launch gate
Run in this order. Each step either invalidates or feeds the next.

1. `vibe-app-security-check`: fastest, highest blast radius. Rotate any exposed secret immediately, before continuing.
2. `secure-app-server-comm` audit, including the interception test on a **release** build.
3. `security-self-test` phases 0–2 on **staging**: ZAP baseline and the full authz matrix. Active scan only with explicit approval.
4. `launch-data-protection-audit`, using 1–3 as evidence for the Access control, Secrets, Encryption, Vulnerabilities and Logging controls.
5. `ui-states-audit` on every launch-critical flow (signup, login, core task, payment, deletion), against the Design Brief.
6. **Performance:** optimistic-app-launch verification checklist (native) and/or web-perf-pass phases 1–4. **Then re-run the self-test phase 2 harness and secure-comm §6**, because performance changes add caching (interaction 8).
7. **Traceability:** every Must FR and every NFR has evidence.

### Phase 5: Deploy and edge defense
Follow `references/edge-defense.md`. Stage first, then production.

1. **Hostnames and edge:** put every first-party hostname behind the hosting provider's WAF/CDN, split into `www` (browsers, challenges allowed), `api` (no challenges) and `hooks` (no challenges; signature checks).
2. **Pinning before cutover:** if any pinned host moves behind the edge, ship the edge certificate's pins as backups first (interaction 17).
3. **Origin lockdown:** the origin accepts traffic only from the edge (IP ranges, tunnel or authenticated origin pulls). Rotate the origin IP if it was ever public. Prove it with the `--resolve` test.
4. **WAF rules:** managed ruleset in log mode → run the ZAP baseline through the edge on staging and confirm the WAF logged its payloads → tune false positives per path → block. Add custom rules (scanner paths, methods, body size).
5. **Adaptive rate limiting:** edge rate rules per TRD rate-limit class, plus the app-side anomaly scorer with the escalation ladder (throttle → challenge on `www` → temporary block with growing duration → ban with review). Dry-run first, then enforce; verify the escalation on staging.
6. **DDoS plan:** write `docs/ops/ddos-runbook.md`; build the pre-made mitigations (attack mode switch, emergency rules, kill switches, maintenance page, read-only mode) disabled; test each on staging; set autoscaling maximums alongside spend caps.
7. **Edge configuration as code** in the repo; WAF logs and vendor added to the data inventory (interaction 25).
8. Deploy production through the same pipeline; repeat the origin and challenge checks against production hostnames.

### Phase 6: Launch
**Launch criteria:** zero Blockers; vibe #1–4 not UNVERIFIED; authz matrix fully green; interception test passed (including the edge certificate); origin lockdown verified in production; WAF in block mode; escalation verified; DDoS runbook owned and mitigations tested; a backup restore performed; every Owner decision answered; Must FRs traced; all recorded in `status.md`.

- Store privacy labels / Data Safety generated from the data inventory.
- Alerts live and reaching a named person (vibe #9, runbook detection table); incident plan with an owner (data-protection §5).
- Baselines recorded: MetricKit / Android vitals launch, Lighthouse, p95 API latency, edge requests/s.
- Workflow C triggers added to the release checklist; self-test CI is required on `main`.

## Workflow B: Existing project health check

1. **Recon, read-only:** app shape, backend, SDKs, vendors, existing `docs/`, CI, whether staging exists, what sits in front of the origin.
2. **As-built documents:** if the TRD and App Flow are missing, write as-built versions (data model, API contract, screens, flows) marked `As-built, not intent` (`references/sdlc-documents.md`, last section). Write a PRD only if the user supplies the intent.
3. **Audit** in the Phase 4 order, then the Phase 5 checklist (`references/edge-defense.md` §5) against production: origin reachable directly? WAF mode? challenges on API hosts? runbook? If there's no staging, self-test is limited to phase 0 plus phase 3 setup. Record "no live proof" as an open item rather than testing production.
4. **ICP retroactively** only if there's no positioning and no validated paying customers. Otherwise run just its backlog-traceability step.
5. **Fix order:** rotate exposed secrets → open DB / public storage → skippable login and authz-matrix failures → origin exposed / no WAF → transport and identity → critical dependencies → input validation → device storage and leakage → privacy blockers (deletion, policy contradictions) → rate limits (app, then edge), backups, logging, monitoring → DDoS runbook → UI-state Blockers → performance.
6. **Re-run** each skill's verification checklist and update `status.md`.

## Workflow C: Maintenance triggers

| Event | Re-run |
|-------|--------|
| New or changed requirement | PRD (new ID, version bump) → TRD / App Flow / Design Brief / Plan as affected → traceability |
| New endpoint, route, server action or edge function | TRD API row; vibe #3, #5, #6; a self-test harness case; WAF hostname, rate-limit class and rules for it |
| New table, column, bucket or derived store (embeddings, cache) | TRD data model; vibe #1–2; data-protection §1, §4 |
| New SDK or third-party API | TRD vendors; vibe #4, #10; secure-comm §1, §6; data-protection §1–3 + store labels |
| New paid / AI endpoint | vibe #5, #6 (AI output), #9 spend alert; edge rate rule + kill switch; data-protection (LLM retention) |
| New first-party host / domain | secure-comm §1–3, §7; edge: behind WAF, hostname class, origin lockdown |
| Server key / certificate rotation, or edge certificate change | secure-comm pinning runbook, backup pin adopted *first* |
| Hosting, CDN or WAF provider change | Phase 5 in full; interaction 17; TRD decision log |
| Auth or token handling change | secure-comm §4–7; self-test cases 5–7; optimistic §3, §7; ui-states #8; edge auth rate rules |
| New screen or flow | App Flow; Design Brief (ui-states spec mode before, audit mode after) |
| New request on the native launch path | optimistic §1–2 (and check against per-user rate limits, interaction 13) |
| Caching added or changed (CDN, Redis, SWR) | self-test cross-user cases; secure-comm §6 URL caches |
| DB migration | vibe #8 destructive-migration review; web-perf `EXPLAIN` for new indexes |
| Framework / major dependency upgrade | vibe #10; full self-test CI; web-perf phase 1 re-measure |
| Major iOS / Android release | secure-comm §2, §3, §7; optimistic checklist; ui-states (refs may change) |
| Vendor plan tier or terms change | data-protection §2; vibe #8; edge features available on the plan |
| Privacy policy edit | data-protection §3 |
| Pivot or new segment | pre-launch-icp-research → PRD |
| Security incident or DDoS | data-protection incident plan / DDoS runbook → rotate → postmortem → full Phase 4 gate |
| **Every push** | self-test CI (secrets, dependencies, CodeQL) |
| **After each staging deploy** | self-test authz harness + ZAP baseline (through the edge) |
| **Monthly** | WAF false-positive and block review; scorer thresholds vs logs; active ban list review |
| **Quarterly** | DDoS tabletop drill; backup restore drill; MFA, spend-cap and autoscaling-cap review; pin expiry; origin IP exposure check; ui-states refs vs current HIG/Material |
| **Before each major release** | Phase 4 gate + Phase 5 checklist |

## Cross-skill interactions

These skills and phases were written independently. These are the places where following each one literally causes a bug when they're combined.

### 1. A pinning failure looks like "offline" to optimistic restore
optimistic-app-launch stays signed in on network errors, and ui-states #4 treats the real request failure as truth. A rejected server key also surfaces as a network error, so the app sits in `.assumed` indefinitely, masking a MITM or a botched rotation. Classify trust failures separately:

```diff
     enum State: Equatable {
         case signedOut
         case assumed(userID: String)
         case confirmed(userID: String)
+        case untrusted(userID: String)
     }
+
+    let securityEvents = PassthroughSubject<SecurityEvent, Never>()
 ...
         } catch AuthError.invalidSession {
             signOut()
+        } catch let error as URLError where error.isTrustFailure && !Task.isCancelled {
+            state = .untrusted(userID: id)
+            securityEvents.send(.trustFailure(host: error.failingURL?.host))
         } catch {
         }
```

Which `URLError` code appears depends on the mechanism: a delegate cancelling the challenge gives `.cancelled`, which overlaps with task cancellation, while ATS `NSPinnedDomains` gives a different code. **Capture the real code during secure-comm §7. Don't assume it.** ui-states needs a matching "connection not secure" error state, distinct from offline.

### 2. Short-lived tokens plus parallel requests cause forced logouts
secure-comm wants access tokens that last minutes and rotating refresh tokens with reuse detection. On cold launch the access token is usually expired, so N parallel requests all get a 401 and trigger N refreshes. Reuse detection then revokes the token family and signs the user out. ui-states #8 already requires "a single refresh across concurrent failed requests". Implement it once:

```swift
actor TokenRefresher {
    private var inFlight: Task<AccessToken, Error>?
    private let store: TokenStore
    private let api: AuthAPI

    init(store: TokenStore, api: AuthAPI) { self.store = store; self.api = api }

    func validToken() async throws -> AccessToken {
        if let current = store.accessToken, !current.isExpiring { return current }
        if let inFlight { return try await inFlight.value }
        let task = Task { try await api.refresh(using: store.refreshToken) }
        inFlight = task
        defer { inFlight = nil }
        let token = try await task.value
        try store.save(token)
        return token
    }
}
```

Refresh counts as a *true dependency* in optimistic §2. The snapshot still renders instantly.

### 3. Keychain unavailable is not the same as credential absent (iOS)
Prewarming can launch the app before the first unlock. `WhenUnlocked*` Keychain items return `errSecInteractionNotAllowed`, and the snapshot in UserDefaults is unreadable too. Treated as "no credential", this routes a signed-in user to the auth screen. Handle *unavailable* separately (defer routing until protected data is available), and use `AfterFirstUnlockThisDeviceOnly` for the refresh token and userID only.

### 4. Snapshots and drafts are personal data at rest
optimistic's home snapshot and ui-states #8's autosaved drafts (`localStorage` / IndexedDB on web, `@SceneStorage` / SwiftData on iOS) are both rows in the data-protection inventory. Both are cleared by sign-out, account switch and deletion, and hold no tokens. On web, both are readable by any XSS, so vibe #6 (sanitising rendered HTML) protects them too. UserDefaults is included in backups: keep the snapshot to display fields, or move it to Application Support with `isExcludedFromBackup`.

### 5. One sign-out path, one deletion path
`revoke server-side` → `clear token store` → `clear snapshot and drafts` → `clear URLCache / SWR / React Query caches` → `reset analytics and crash SDK identity` → `route to auth, keeping unsent input if the trigger was a 401 on a write` (optimistic §7, ui-states #8).
Account deletion = this sign-out + the data-protection §4 orchestrator + the ui-states #10 confirmation.

### 6. Bootstrap endpoints concentrate data
If optimistic adds a bootstrap endpoint, it's a new ID-taking route: a TRD API row, vibe #3/#6, a self-test harness case, payload minimisation (secure-comm §4), `Cache-Control: no-store`, and an inventory entry.

### 7. One logging review, two halves
vibe #7 owns server logs, secure-comm §6 owns client and SDK leakage. data-protection cites both and doesn't re-check.

### 8. web-perf caching can leak one user's data to another
web-perf adds CDN, server (Redis) and client (SWR/React Query) caching. Applied to authenticated responses, this is a classic cross-user leak: a CDN or server cache keyed only by URL serves user A's response to user B.
- Authenticated or personal responses: `Cache-Control: private, no-store` (secure-comm §6). CDN-cache only public, hashed assets and genuinely public endpoints.
- Server-side cache keys include the user or tenant ID taken from the verified session, never from the request.
- Client caches are cleared in the sign-out routine (interaction 5).
- **After every web-perf caching batch, re-run the self-test cross-user cases.** A green Lighthouse score isn't evidence that the change was safe.

### 9. Connection pooling and session-scoped RLS
web-perf recommends PgBouncer / transaction pooling. If your own backend enforces RLS through session-level settings (`SET app.user_id = …`), transaction pooling can apply one user's setting to another user's query. Use `SET LOCAL` / `set_config(…, true)` inside the transaction. Supabase's PostgREST already scopes claims per transaction. Verify with the self-test cross-user cases under concurrent load.

### 10. Performance fixes vs consent and inventory
web-perf "load third-party scripts after interaction or idle" must still respect consent (data-protection §3): after consent *and* idle, never idle alone. Removing an unused SDK (web-perf depcheck) updates the vendor map and privacy policy. Adding one triggers Workflow C.

### 11. DB changes from web-perf go through vibe's migration review
New indexes and schema changes go in migrations (web-perf phase 3). vibe #8 flags destructive statements. Check index-only changes with `EXPLAIN`, and never let a perf agent hold production write credentials (vibe #8 guardrail).

### 12. Scans vs WAF, rate limits, test data and evidence
- First run the ZAP baseline **through the edge in log mode** on staging: it validates the WAF (its payloads should appear in WAF logs). Then allowlist the scanner's IP **on staging only** at the edge and in the anomaly scorer, so the app-level tests reach the app. Record both in the TRD decision log. Never weaken production limits.
- Scans create junk records in test tenants. Delete them with the data-protection §4 orchestrator, which doubles as an end-to-end deletion test.
- ZAP reports can contain tokens. They stay in git-ignored `security-reports/`, and only redacted extracts go into the evidence pack.

### 13. Launch fan-out vs per-user rate limits
optimistic fires every launch request at once. vibe #5 caps requests per user (e.g. 10/minute), and edge rules cap per IP. An app with more launch calls than the cap, or a user relaunching a few times, gets 429s from its own launch, which also feeds the anomaly scorer. Either use a bootstrap endpoint, give launch reads a separate, larger bucket than expensive or paid endpoints, or exempt cheap cached reads. Handle 429 with `Retry-After` as a ui-states #3/#5 state (keep cached content, retry quietly), never as a sign-out.

### 14. Error detail vs information leakage
ui-states #3 wants "technical detail available but hidden"; vibe #7 forbids stack traces, SQL or `err.message` in responses. Resolve it like this: the server returns a generic message plus a request ID, and the UI's "details" shows that request ID (copyable for support). The real detail lives only in server logs.

### 15. self-test doesn't cover native clients
self-test is web/API-focused and lists mobile binary analysis as not covered. For native apps, run the self-test harness against the API (in XCTest if you like). The client side is proven by the secure-comm §7 interception test plus vibe #4 for secrets in the bundle. Nothing covers runtime tampering (jailbreak hooks, repackaging); see Gaps.

### 16. Dependency checks in one place
vibe #10 runs the audit once and adds Dependabot. self-test phase 3 adds `dependency-review-action` and secret scanning in CI. Keep **one** `.github/dependabot.yml` and **one** `security.yml`; don't let each skill add its own workflow.

### 17. Putting an edge in front changes the certificate your app pins
Once a host is proxied through a CDN/WAF, the TLS certificate the app sees is the **edge's**, not the origin's. Apps that pin the origin's key will refuse every connection at cutover, and every installed copy breaks until users update. Before moving a pinned host behind the edge:
- Decide what to pin (TRD decision log): the edge certificate's key only if you control it (a custom certificate you upload), otherwise the issuing intermediate CA plus a backup CA. Edge-managed certificates may change keys at renewal without notice. Or record a decision not to pin that host.
- Ship the new pins as **backup pins** in an app release, wait for adoption, then cut over (secure-comm §3b rotation runbook).
- Run the secure-comm §7 interception test against the edge hostname before and after cutover.

### 18. Browser challenges break native apps, API clients and webhooks
Managed / JS challenges and CAPTCHAs only work in a browser that renders the challenge page. A native app, a `fetch` from an SPA, a partner integration or a Stripe webhook receives an HTML challenge instead of JSON and fails. Challenges are allowed only on `www` HTML routes. `api` and `hooks` use block or 429 only, and Attack Mode / Under Attack mode is scoped so it doesn't cover them.

### 19. Edge responses aren't your JSON
A 403, 429 or 503 from the WAF arrives as the provider's HTML or plain text, without your error schema or request ID. Clients must treat any non-JSON error as "blocked / rate limited / unavailable" and map it to a ui-states state, not crash while decoding. Where the provider lets you customise block and rate-limit responses, return a small JSON body with an edge request ID and `Retry-After`.

### 20. Client IP behind the edge
Behind a CDN, every request reaches the origin from the CDN's IPs. The app-side limiter (vibe #5) and the anomaly scorer must read the client IP from the header the edge sets and overwrites, and trust it only because origin lockdown guarantees all traffic came through the edge. Otherwise they either throttle the whole CDN or trust a forged `X-Forwarded-For`.

### 21. IP bans vs shared IPs
Carrier-grade NAT, corporate proxies, mobile carriers and privacy relays put many real users behind one IP. The escalation ladder keys authenticated traffic primarily by user/device and uses IP-only escalation for unauthenticated traffic. IPv6 is grouped by /64. Bans expire automatically and are reviewed (edge-defense §3).

### 22. Traffic to Supabase / Firebase bypasses your WAF
Browser or app calls straight to the BaaS hostname never touch your edge. For those, the defenses are RLS/rules (vibe #1–2), the provider's own auth limits, Firebase App Check, and moving abuse-prone operations (AI, email, payments, exports) behind your own `api` hostname. Don't claim WAF coverage for traffic that doesn't pass through it.

### 23. Retry storms make outages and attacks worse
optimistic-app-launch fires requests in parallel, and ui-states #4/#5 recover automatically. Without discipline, every client retrying at once during an incident becomes a self-inflicted flood. Clients use exponential backoff with jitter, honour `Retry-After`, open a circuit after repeated 5xx/429, and never retry non-idempotent writes without an idempotency key.

### 24. Denial of wallet: autoscaling vs spend caps
Under an L7 flood, autoscaling keeps the site up and runs up the bill; a hard spend cap (vibe #9) stops the bill and takes the site down. Record the chosen behaviour in the TRD decision log, set autoscaling maximums to match, and make the DDoS runbook's first moves the cheap ones (edge rules, kill switches on expensive endpoints) before scaling.

### 25. WAF logs are personal data, and the WAF is a vendor
Edge and WAF logs hold IP addresses, URLs and sometimes headers. They go in the data-protection inventory with a retention period, the WAF provider goes in the vendor map (DPA, region), and log fields that capture bodies or auth headers are disabled or redacted.

### 26. Throttled or blocked users need a state, not a sign-out
L2–L5 responses (429/403) map to ui-states #3/#5: keep cached content, show what happened with the request ID from interaction 14, say when to retry, and give a support path for false positives. They never trigger the sign-out routine, and never discard unsent input.

## `docs/lifecycle/status.md` template

```markdown
# Lifecycle Status: <app> <version> (<app shape>)
Updated: <date>   Environment tested: <staging URL / build>   Edge: <provider, plan>

| Area | Skill / phase | Last run | Blockers | Should-fix | Open / UNVERIFIED | Report |
|------|---------------|----------|----------|------------|-------------------|--------|
| Positioning | pre-launch-icp-research | | n/a | | | docs/product/positioning.md |
| SDLC documents | orchestrator Phases 1–2 | | | | | docs/sdlc/ (versions: PRD x, TRD x, flow x, brief x, plan x) |
| Traceability | orchestrator | | | | | docs/sdlc/traceability.md |
| Ship check (10) | vibe-app-security-check | | | | | docs/security/ship-check.md |
| Transport, identity, device storage | secure-app-server-comm | | | | | docs/security/secure-comm-report.md |
| DAST + authz matrix + CI | security-self-test | | | | | security-reports/SUMMARY.md (local, redacted here) |
| Data, vendors, rights, evidence | launch-data-protection-audit | | | | | docs/privacy/ |
| UI states | ui-states-audit | | | | | docs/ux/ui-states.md |
| Native launch | optimistic-app-launch | | | | | docs/performance/launch-audit.md |
| Web / API performance | web-perf-pass | | | | | perf/AFTER.md |
| Edge: WAF, origin lockdown, adaptive limits | orchestrator Phase 5 | | | | | docs/ops/edge-defense.md |
| DDoS readiness | orchestrator Phase 5 | | | | | docs/ops/ddos-runbook.md (last drill: ) |

## Launch decision
Ready / Not ready. Reason:

## Next scheduled checks
- <date>: monthly WAF/ban review; quarterly DDoS drill, restore drill, MFA and spend-cap review, pin expiry
```

## Gaps still not covered

| Gap | Why it matters | Candidate skill |
|-----|----------------|-----------------|
| Native release engineering: signing, CI secrets for builds, phased rollout, **forced update** | Pinning (and edge cutover, interaction 17) relies on a forced-update path that nothing builds | `release-pipeline-hardening` |
| Mobile binary and runtime protection: jailbreak/root hooks, repackaging, App Attest / Play Integrity enforcement | self-test excludes it; vibe only greps for secrets | `mobile-binary-hardening` |
| Load testing and attack simulation | The DDoS plan defines the response, but nothing measures capacity or tests mitigations under real load | `load-and-abuse-test` |
| Native runtime health beyond launch: hangs, memory, thermal, battery, MetricKit triage | optimistic covers cold start only | `native-runtime-health` |
| Store submission readiness (review guidelines, not just privacy labels) | Rejections delay launch | `store-submission-check` |

## Invocation recipes

- *New app:* "Run app-lifecycle-orchestrator Workflow A for <idea>. App shape: <native+API / web / both>. Stop at every phase gate."
- *Documents only:* "Write the PRD and TRD for <idea> from positioning.md; stop for approval after each."
- *Existing repo:* "Workflow B, audit only, no code changes, staging at <url>. Produce as-built TRD/App Flow and `docs/lifecycle/status.md`."
- *Deploy:* "Run Phase 5 for <app> on <Vercel / Cloudflare in front of Coolify / AWS>. Staging first."
- *Change:* "I added <SDK / endpoint / screen / cache / host>. Apply the Workflow C triggers."
- *Incident prep:* "Write the DDoS runbook and pre-build the mitigations for <app>."
- *Release:* "Run the Phase 4 gate and Phase 5 checklist for v<x.y> against staging <url>."

## Verification checklist

- [ ] App shape decided and the routing table followed; skills that don't apply are recorded as n/a with a reason
- [ ] PRD, TRD, App Flow, Design Brief and Implementation Plan approved in order; every Must FR traced to a flow, a screen spec, a plan step and evidence
- [ ] TRD tables used as the seed inventory; code-vs-TRD mismatches recorded as findings
- [ ] One combined plan approved before any skill changed code
- [ ] Each overlapping concern checked once, by its owner, and cited elsewhere
- [ ] All verdicts mapped onto Blocker / Should-fix / Owner decision
- [ ] vibe #1–4 settled (no UNVERIFIED) and the self-test authz matrix fully green on staging
- [ ] Interception test passed on a release build, including against the edge certificate
- [ ] Trust failures distinguished from offline, using the real error code captured in the test
- [ ] Token refresh single-flight; a cold launch with an expired token doesn't sign the user out or hit 429
- [ ] Snapshots and drafts appear in the data inventory and are cleared by sign-out, switch and deletion
- [ ] After every caching or pooling change, the cross-user self-test cases re-ran green
- [ ] Every first-party host behind the WAF; origin unreachable directly (`--resolve` test in staging and production)
- [ ] No browser challenges on `api` / `hooks`; clients handle non-JSON edge errors
- [ ] Anomaly scorer dry-run completed, then enforced; escalation, decay and allowlists verified on staging; client IP read only from the edge header
- [ ] DDoS runbook owned; pre-built mitigations tested on staging; autoscaling maximums match the spend-cap decision
- [ ] Scanner allowlists exist on staging only; test-tenant junk deleted with the deletion orchestrator
- [ ] One Dependabot config and one security workflow
- [ ] `status.md` shows zero Blockers before launch, and the Workflow C triggers are in the release checklist
