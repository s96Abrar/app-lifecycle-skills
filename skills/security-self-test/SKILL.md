---
name: "security-self-test"
description: "Use when asked to security-test, pentest, or harden a web app or API you own: DAST scan with ZAP, authorization/IDOR/JWT tampering tests, and CI security scanning."
---

# Security Self-Test: Scan, Intercept, Automate

Having the security features turned on (RLS, auth, HTTPS) doesn't prove they work. This skill attacks the app the way an outsider would, in three phases. Run phases 1 and 2 against **staging**, then set up phase 3 so the checks run on every push.

## Guardrails (check before doing anything)

- Only test targets the user owns or is authorized to test. Confirm the target URL with the user. Never point active scans at production, third-party domains, or shared hosts unless the user explicitly says so.
- Active scans (ZAP full scan, fuzzing) send real attack payloads and can write junk data, lock accounts, or trigger rate limits and WAF bans. Default to passive/baseline mode. Ask before switching to active mode.
- Use dedicated test accounts and tenants, never real user credentials.
- Never commit tokens, cookies, or scan reports that contain secrets. Add `security-reports/` to `.gitignore`.

## Phase 0: Recon (do this first)

Before scanning, read the codebase and write a short attack-surface inventory to `security-reports/surface.md`:

1. Auth mechanism: JWT (which claims: `sub`, `role`, `org_id`, `tenant_id`?), session cookies, API keys. Where is the token verified, and is the signature checked or only decoded?
2. Every route or endpoint, its HTTP method, and the auth/role it needs. Flag handlers that take an ID (`user_id`, `org_id`, `id`) from the path, query, or body.
3. Data-access layer: does the handler scope queries by the authenticated identity, or does it pass a client-supplied ID through to the DB? With Supabase/Postgres RLS, check whether any path uses the service-role key, which **bypasses RLS**.
4. An OpenAPI/Swagger spec, if one exists (ZAP's API scan uses it).

This inventory drives phase 2. Endpoints that take client-supplied IDs are the main targets.

## Phase 1: Scan (OWASP ZAP, DAST)

ZAP is free and open source and runs in Docker. It crawls the app and tests for common vulnerability classes (XSS, injection, misconfigured headers, cookie flags, and similar). It does **not** reliably find authorization logic flaws. That's what phase 2 is for.

```bash
mkdir -p security-reports

# Passive baseline (safe default): spider + passive checks, no attack payloads
docker run --rm -v "$(pwd)/security-reports:/zap/wrk:rw" -t zaproxy/zap-stable \
  zap-baseline.py -t https://staging.example.com -r zap-baseline.html -J zap-baseline.json

# API scan driven by an OpenAPI spec (preferred for APIs)
docker run --rm -v "$(pwd)/security-reports:/zap/wrk:rw" -t zaproxy/zap-stable \
  zap-api-scan.py -t https://staging.example.com/openapi.json -f openapi -r zap-api.html -J zap-api.json

# Active full scan: ONLY with explicit user approval, against staging
docker run --rm -v "$(pwd)/security-reports:/zap/wrk:rw" -t zaproxy/zap-stable \
  zap-full-scan.py -t https://staging.example.com -r zap-full.html -J zap-full.json
```

Authenticated scanning: by default ZAP only sees what an anonymous visitor sees. To scan behind login, inject a test user's token:

```bash
-e ZAP_AUTH_HEADER=Authorization \
-e ZAP_AUTH_HEADER_VALUE="Bearer $TEST_USER_TOKEN" \
-e ZAP_AUTH_HEADER_SITE=staging.example.com
```

If the target is on `localhost`, add `--network host` (Linux) or use `host.docker.internal` (macOS).

Triage: parse the JSON report and group by risk (High → Informational). For each finding, find the responsible code and propose a fix. Mark likely false positives explicitly instead of silently dropping them. Exit code 1 or 2 from the scan scripts means warnings or failures were found, not that the tool crashed.

## Phase 2: Intercept (authorization testing)

This phase finds the flaws scanners miss: broken object-level authorization (IDOR/BOLA), cross-tenant access, privilege escalation, and weak JWT validation. A human would do this in Burp Suite. An agent should do it with a scripted test harness, which is repeatable and can go into CI. Mention Burp (or ZAP's proxy UI) to the user for manual exploration.

Setup: two test users in **different tenants** (A and B), plus one admin. Get a valid token for each. Record a resource ID owned by each.

For every endpoint from Phase 0 that takes an ID or is role-gated, run these cases:

| # | Attack | How | Expected |
|---|--------|-----|----------|
| 1 | Cross-user read (BOLA) | User A's valid token, User B's resource ID in path/query | 403 or 404 |
| 2 | Cross-user write | Same as 1 with PUT/PATCH/DELETE | 403/404, and B's data unchanged (verify) |
| 3 | Cross-tenant via body | A's token, `org_id`/`tenant_id` set to B's in the request body | Rejected, or server ignores the body value and uses the token's tenant |
| 4 | Mass assignment | A's token, add `role: "admin"`, `is_admin: true`, `owner_id: <B>` to create/update bodies | Fields ignored or rejected |
| 5 | Forged claims | Decode A's JWT, change `sub`/`role`/`org_id`, re-encode, keep the original signature | 401 (if it passes, the server isn't verifying signatures) |
| 6 | `alg: none` | Header `{"alg":"none"}`, modified payload, empty signature | 401 |
| 7 | Expired / no token | Expired token; no `Authorization` header | 401 |
| 8 | Vertical escalation | Regular user's token against admin endpoints | 403 |
| 9 | Enumeration | Sequential or guessable IDs; compare 403 vs 404 responses | Responses don't reveal whether a resource exists |

Note: a properly signed JWT can't be edited without the secret, so cases 5 and 6 test the verifier. Cases 1 to 4 are where real apps usually fail: the token is valid, but the handler trusts an ID the client supplied.

Write the harness as a test file in the project's own stack (pytest + httpx, Vitest/Jest + fetch, XCTest, and so on), so it can run in CI. Read tokens and IDs from env vars. Each case asserts the expected status **and**, for writes, re-reads the target resource to confirm it didn't change.

If any case fails, the authorization logic has a hole. Fix it at the handler or data layer: derive identity and tenant from the verified token, never from client input. RLS is a backstop, not the whole defense, and any service-role/admin DB client skips it entirely.

## Phase 3: Automate (CI)

Security checks should run on every push, not once. Add a workflow such as `.github/workflows/security.yml`. Pin each action to its current release tag or commit SHA. Check each action's README for the latest version instead of copying versions from memory.

Recommended layers (pick what fits the repo, and ask the user about paid tools):

- **SAST:** GitHub CodeQL (`github/codeql-action` init + analyze). Free for public repos; private repos need GitHub Advanced Security.
- **Dependency vulnerabilities:** `actions/dependency-review-action` on PRs, plus Dependabot alerts. Or Snyk (`snyk/actions/<language>`, needs a `SNYK_TOKEN` secret).
- **Secret scanning:** TruffleHog (`trufflesecurity/trufflehog`, scans the PR diff) or Gitleaks (`gitleaks/gitleaks-action`; organization repos need a license key). GitGuardian (`ggshield`) is the commercial option.
- **DAST:** `zaproxy/action-baseline` against the staging deploy, on a schedule or after deploy.
- **Authz regression:** run the Phase 2 harness against staging after each deploy.

Skeleton:

```yaml
name: security
on:
  push:
    branches: [main]
  pull_request:
  schedule:
    - cron: "0 3 * * 1"
permissions:
  contents: read
  security-events: write
jobs:
  secrets:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@<pin>
        with: { fetch-depth: 0 }
      - uses: trufflesecurity/trufflehog@<pin>
        with:
          extra_args: --results=verified,unknown
  dependencies:
    if: github.event_name == 'pull_request'
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@<pin>
      - uses: actions/dependency-review-action@<pin>
        with: { fail-on-severity: high }
  codeql:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@<pin>
      - uses: github/codeql-action/init@<pin>
        with: { languages: <detected-languages> }
      - uses: github/codeql-action/analyze@<pin>
```

If a secret scanner finds a committed secret, removing it from the code isn't enough: it's still in git history. Tell the user to **rotate the credential** first.

## Deliverable

Finish with `security-reports/SUMMARY.md` containing:

1. Scope tested (target URL, environment, scan modes, date).
2. Findings table: severity, category, endpoint/file, evidence, fix status.
3. Authorization matrix results (pass/fail per case per endpoint).
4. CI checks added, and what each one blocks.
5. What was **not** covered (for example, no active scan, no business-logic abuse, no rate-limit or DoS testing, no client-side or mobile binary analysis), so nobody mistakes this for a full pentest.

State trade-offs plainly. Don't add suppressions or ignore rules silently: every suppressed finding gets a one-line reason in the summary.