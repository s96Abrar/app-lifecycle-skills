# SDLC documents: PRD, TRD, App Flow, UI/UX Design Brief, Implementation Plan

Five documents, written in this order. Each one reads the previous ones and adds IDs that the next ones reference, so every line of code traces back to a customer problem.

```
positioning.md ──► PRD (FR-/NFR-) ──► TRD (API-/DATA-/ADR-) ──► App Flow (S-/F-) ──► Design Brief (per S-) ──► Implementation Plan (IP-)
                                                                                                         │
                                                         status.md ◄── tests / skill checklists ◄────────┘
```

All five live in `docs/sdlc/`. Each starts with a header block:

```markdown
Version: 0.1   Status: Draft | In review | Approved   Owner: <name>   Last updated: <date>
Depends on: <docs and versions>   Changelog: <one line per version>
```

## Ground rules

- **Don't invent requirements.** Every requirement comes from `positioning.md`, the user, or a stated constraint. Anything else is tagged `ASSUMPTION` and goes into the Open questions section of that document.
- **Each document gets the user's approval before the next one starts.** Later documents may raise questions about earlier ones; record them and bump the earlier document's version instead of silently diverging.
- **IDs never get reused.** A dropped requirement is marked `Withdrawn`, not deleted.
- **Security, privacy, UX states and performance are requirements, not afterthoughts.** The NFR section of the PRD and the matching TRD sections are where the other skills plug in.
- **Keep them short.** A v1 PRD for a small app fits on two to four pages. Length isn't quality.

## 1. Product Requirements Document (`docs/sdlc/PRD.md`)

Answers *what* and *why*. Input: `docs/product/icp.md`, `positioning.md`.

```markdown
# PRD: <product> v1

## 1. Problem
<From positioning.md, in the customer's words, with source>

## 2. Goals and non-goals
Goals (measurable): G-1 <goal> → metric, target, measured by
Non-goals: <what v1 deliberately won't do, and why>

## 3. Users
Primary segment (from icp.md). Secondary users or roles (admin, support).
Disqualified users.

## 4. Jobs and user stories
J-1 When <situation>, I want <motivation>, so I can <outcome>.
  US-1.1 As a <role>, I want <capability> so that <benefit>.

## 5. Functional requirements
| ID | Requirement | Story | Priority (Must/Should/Could) | Acceptance criteria (Given/When/Then) |
|----|-------------|-------|-------------------------------|----------------------------------------|

## 6. Non-functional requirements
| ID | Category | Requirement | Verified by |
|----|----------|-------------|-------------|
| NFR-SEC-1 | Security | Ship check passes with zero Blockers | vibe-app-security-check, security-self-test |
| NFR-SEC-2 | Security | All traffic TLS; pinning decision per host | secure-app-server-comm |
| NFR-SEC-3 | Security | WAF in front of every first-party host; origin unreachable directly | orchestrator Phase 5 |
| NFR-PRIV-1 | Privacy | Users can delete and export their data in-app | launch-data-protection-audit |
| NFR-UX-1 | UX | Every screen handles the 10 non-happy-path states | ui-states-audit |
| NFR-A11Y-1 | Accessibility | WCAG 2.2 AA / platform equivalents (Dynamic Type, VoiceOver, TalkBack) | ui-states-audit |
| NFR-PERF-1 | Performance | Cold launch to first meaningful frame ≤ <x> s on <network profile> | optimistic-app-launch |
| NFR-PERF-2 | Performance | LCP ≤ <x> s, INP ≤ <x> ms on mobile | web-perf-pass |
| NFR-AVAIL-1 | Availability | <target>, DDoS runbook in place | orchestrator Phase 5 |
| NFR-COST-1 | Cost | Spend caps per paid provider: <numbers> | vibe-app-security-check #9 |

## 7. Release scope
v1 (Must items), later (Should/Could), explicitly out of scope.

## 8. Dependencies, risks, open questions
```

**Gate:** every Must FR traces to a problem in `positioning.md` (pre-launch-icp-research §3.3); every NFR names the skill or test that verifies it; the user approves.

## 2. Technical Requirements Document (`docs/sdlc/TRD.md`)

Answers *how*. Input: PRD. The TRD's tables are the inventories the security skills audit later, so fill them in carefully once instead of re-deriving them four times.

```markdown
# TRD: <product> v1

## 1. Architecture
App shape (native+API / web / both / API only). Diagram (Mermaid):
client → edge (CDN/WAF) → origin (app servers) → database / storage / third parties

## 2. Stack
| Layer | Choice | Version / floor | Why |
Platforms and OS floor (iOS, Android, browsers), framework, backend, DB, hosting, CDN/WAF.

## 3. Data model
| ID | Table / collection | Owner column | Access policy (RLS / rules) | Personal data? | Retention | Deleted by |
|----|--------------------|--------------|------------------------------|----------------|-----------|------------|
DATA-1 …

## 4. API contract
| ID | Method + path | Auth | Takes client ID? | Validation schema | Rate-limit class | Cache policy | WAF hostname |
|----|---------------|------|------------------|-------------------|------------------|--------------|--------------|
API-1 …
Rate-limit classes: auth (login/OTP/reset), expensive (AI, email, SMS, export), write, read, public.
Cache policy: public-cacheable / private no-store.
WAF hostname: www (browser; challenges allowed) / api (no challenges) / webhooks (no challenges, signature check).

## 5. Auth and session
Identity provider, token type and lifetimes, refresh rotation and single-flight refresh, device storage (Keychain / Keystore / HttpOnly cookie), sign-out sequence, account deletion sequence.

## 6. Security architecture
TLS and pinning per host (secure-comm), edge defense (WAF provider, origin lockdown, adaptive limits; see references/edge-defense.md), secrets management, CI security checks (security-self-test phase 3), staging and test tenants.

## 7. Third-party services
| Vendor | Purpose | Data sent | Region | DPA | Backups | Deletion API | Liability cap |

## 8. Environments and deployment
dev / staging / prod, how each is deployed, infrastructure-as-code location, migrations process, feature flags and kill switches.

## 9. Observability and operations
Error tracking, uptime, logs (where, retention, redaction), alerts and who receives them, spend caps, RPO / RTO and backup design.

## 10. Performance budgets
Native cold launch, LCP / INP / CLS, p95 API latency, bundle size, queries per request.

## 11. Decision log (ADR-lite)
| ID | Date | Decision | Options considered | Trade-off accepted | Owner |
ADR-1 Pinning per host … ADR-2 Optimistic launch yes/no … ADR-3 Spend cap vs availability …

## 12. Risks and open questions
```

**Gate:** every FR/NFR is covered by at least one TRD section; every API row has auth, rate-limit class and cache policy; every Owner decision from the skills is in the decision log; the user approves.

## 3. App Flow Document (`docs/sdlc/app-flow.md`)

Answers *where the user goes*. Input: PRD, TRD (API, auth). The failure branches here are where ui-states-audit gets its spec.

```markdown
# App Flow: <product> v1

## 1. Entry points
Cold launch, warm launch, deep / universal links, push notifications, widgets, web URLs.
For each: auth required? which screen? what if signed out or the session expired?

## 2. Screen inventory
| ID | Screen | Purpose | FRs | APIs called | Auth | States that apply (of the 10) |
|----|--------|---------|-----|-------------|------|--------------------------------|
S-01 …

## 3. Flows
F-01 Onboarding and sign-up
F-02 Sign-in, session expired, re-auth in place
F-03 <core job from PRD J-1>
F-0n Account deletion and data export
For each: a Mermaid flowchart with the happy path AND failure branches:
offline, slow network, server error, 401/session expired, 403/permission denied, 429/rate limited, validation error, empty result.

## 4. Navigation map
Tab / stack / sidebar structure; back behavior; state restoration.

## 5. Edge cases
Account switch, reinstall, app update with schema change, day rollover, multiple devices, interrupted payment.

## 6. Analytics and data events
Event name, when fired, properties (feeds the data-protection inventory; no personal data unless justified).
```

**Gate:** every FR appears in at least one flow; every screen lists its applicable states; every flow has its failure branches; the user approves.

## 4. UI/UX Design Brief (`docs/sdlc/design-brief.md`)

Answers *how it looks and behaves*. Input: PRD, App Flow. Uses ui-states-audit in design-spec mode for the per-screen state specs.

```markdown
# UI/UX Design Brief: <product> v1

## 1. Objective and audience
Who (from icp.md), context of use (one hand on the go, desk, shared device), what success feels like.

## 2. Platforms and guidelines
Platforms + OS floor; guidelines followed (Apple HIG incl. current system materials, Material 3, WCAG 2.2 AA, Fluent).
Deviations from platform conventions and why.

## 3. Design principles
3–5 principles in priority order, each with a "this, not that" example.

## 4. Visual direction
Tokens: color (light/dark, contrast ratios), type scale (Dynamic Type / rem), spacing, radius, elevation/materials, iconography, imagery, motion.
Brand references and mood board links.

## 5. Content and tone
Voice, error message pattern (what happened, why, what to do), terminology list, localization constraints.

## 6. Screen specs
For each S-ID: layout intent, primary action, content priority, and the state specs from ui-states-audit (empty, loading, error, offline, slow, no results, permission, session expired, validation, success): copy, layout, action, behavior.

## 7. Accessibility
Targets, focus order, announcements, minimum touch targets, reduced motion, color-independent signals.

## 8. Interaction details
Gestures, haptics, transitions, keyboard / pointer support, iPad / large-screen layouts.

## 9. Deliverables and review
What design produces (flows, components, prototypes), review checkpoints, sign-off.
```

**Gate:** every S-ID has a spec including its states; accessibility targets are measurable; the user approves.

## 5. Implementation Plan (`docs/sdlc/implementation-plan.md`)

Answers *in what order, and how we know each step is done*. Input: all four documents above.

### Principles
- Vertical slices: each step ends in something that runs, is tested, and could ship behind a flag.
- Security, privacy, states and performance are inside each step's acceptance criteria, not a phase at the end.
- Small steps: one to three days of work each. A larger step gets split.
- Every step names its rollback.

### Step template

```markdown
### IP-07: <title>
Traces: FR-3, FR-4, NFR-SEC-1, S-04, F-03, API-5, API-6
Depends on: IP-03, IP-05
Tasks:
1. …
Acceptance:
- [ ] FR-3 acceptance criteria pass (automated test: <path>)
- [ ] API-5/6: requireUser, schema, rate-limit class, cache policy as in TRD (vibe #3, #5, #6)
- [ ] Authz harness cases added for API-5/6 and green on staging (security-self-test)
- [ ] S-04 states implemented per design brief (ui-states)
- [ ] Data inventory and deletion orchestrator updated if new data (data-protection §1, §4)
Rollback: <flag off / revert migration N / …>
Size: S | M | L
```

### Default milestone sequence

| Milestone | Steps | Skills whose checklists gate it |
|-----------|-------|---------------------------------|
| M0 Foundation | Repo, environments (dev/staging/prod), CI with secret scan + dependency review + CodeQL, staging test tenants, error tracking, uptime, spend caps | security-self-test ph.3, vibe #9–10 |
| M1 Backend baseline | Schema with owner columns, RLS + grants, `requireUser()`, validation, rate-limit classes, redacting logger, backups on | vibe #1–8 |
| M2 Auth and networking | Sign-up / sign-in, token storage, single-flight refresh, one API client, HTTPS only, pinning decision implemented | secure-app-server-comm |
| M3 User rights | Deletion orchestrator, export, sign-out routine | launch-data-protection-audit §4 |
| M4…Mn Feature slices | One step per FR group, in PRD priority order | per step template |
| M(n+1) States and polish | Remaining state specs, accessibility pass | ui-states-audit |
| M(n+2) Performance | Optimistic launch / web-perf pass against TRD budgets, then re-run authz harness | optimistic-app-launch, web-perf-pass |
| M(n+3) Pre-launch gate | Orchestrator Phase 4 | all |
| M(n+4) Deploy and edge defense | Orchestrator Phase 5 | edge-defense.md |
| M(n+5) Launch | Orchestrator Phase 6 | — |

### Definition of done (every step)
Build passes; tests pass; acceptance boxes ticked with evidence; docs updated (TRD tables, app flow, inventory); no new Blockers in the skill checklists it touches; deployed to staging.

**Gate:** every Must FR is in a step; every step has acceptance criteria, dependencies and a rollback; the user approves. Then Phase 3 (Build) follows this plan.

## Traceability matrix (`docs/sdlc/traceability.md`)

Kept up to date as steps complete; it's the quickest way to answer "is v1 done?".

| FR / NFR | Screens / flows | API / data | Steps | Tests / evidence | Status |
|----------|-----------------|------------|-------|------------------|--------|

## Existing projects (Workflow B)

If these documents don't exist, write **as-built** versions from the code: TRD tables (data model, API contract) and the app flow first, because the audits need them. Mark them `As-built, not intent`. Write a PRD only if the user can supply the intent; never reverse-engineer requirements from code and present them as decisions.
