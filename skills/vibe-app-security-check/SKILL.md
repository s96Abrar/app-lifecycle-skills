---
name: vibe-app-security-check
description: Pre-launch security audit for vibe-coded and AI-generated apps (Lovable, Bolt, v0, Cursor, Replit, Base44, Claude Code and similar, usually on Supabase, Firebase, Next.js or Vite). Ten checks, namely open database (RLS off), public file storage, login enforced only in the browser, secret keys in front-end code, no rate limit, missing input validation, unsafe or missing logging, no backups, no monitoring or spend alerts, and unscanned or hallucinated dependencies. Use whenever the user wants to check, audit, review, harden, or sign off an app before shipping, launching, or deploying, or asks "is my app secure", "is this safe to ship", "can anyone read my users' data", "did I leak my API key", or mentions RLS, buckets, exposed keys, rate limiting, validation, injection, logs, backups, alerts, npm audit, or vulnerable packages, or shares a repo or zip from an AI app builder, even if they never say security. Also use when they ask for the ship checklist or the audit prompt.
---

# Vibe App Security Check

AI app builders produce apps that work on the first click-through and ship the same holes almost every time. None of them show up when you use the app as yourself, because you are always logged in, always the owner, and never abusive. Audit the way a stranger would approach it: no login, someone else's login, or a script.

There are ten checks in two groups:
- **Checks 1–6, the holes a stranger walks through:** open database, public storage, skippable login, front-end secrets, no rate limit, no input validation.
- **Checks 7–10, the safety net for when something goes wrong anyway:** logging, backups, monitoring, dependency scanning. Without them a breach goes unnoticed, cannot be traced, and cannot be undone.

Scope is these ten. If you spot something else serious, mention it in one line at the end and stay on task. If the user asks for only some checks, run only those.

## Ground rules

- **Static review and passive reading only.** Read code, config, SQL, and publicly served front-end files. Never send requests that read, change, or hammer a live system, and never exploit a finding. For live tests, give the user the exact command to run against their own project (the references have them).
- **Say what you could not verify.** Code shows intended state, not live state: a migration can say RLS is on while the dashboard says otherwise. Report these as UNVERIFIED with the query or command that settles it, never as PASS. "The scanner found nothing" is not a PASS either.
- **Don't cry wolf.** Public by design: Supabase URL and anon/publishable key, Firebase web config, Stripe `pk_` keys, Clerk publishable keys, PostHog and Sentry public keys, referrer-restricted Maps keys. Flagging these costs the user's trust.
- **Evidence for every finding**: `file:line` or the exact query result.
- **Watch for "fixes" that cause holes.** When an AI builder hits a permission error, its usual patch is `disable row level security`, `grant all ... to anon`, `using (true)`, or moving the call to the secret key in the browser. Treat those as FAIL on sight.

## Workflow

1. **Identify the stack.** Look at `package.json`, `supabase/`, `firebase.json`, `next.config.*`, `vite.config.*`, `requirements.txt`, `Package.swift`, `*.xcodeproj`. Note the backend (Supabase, Firebase, own API, none), the host, and which endpoints call paid APIs. Unzip uploads to a working folder first. With only a live URL or a description, go to "No code access".
2. **Run the scanner**: `python scripts/scan.py PROJECT_ROOT` (path relative to this skill's folder). It lists leads for all ten checks in seconds; `--checks 1,4,10` limits it. Add `--include-build` to also scan built output (`dist`, `.next`, `build`) for keys baked into bundles, and `--json` for machine-readable output. Output shows the top 25 leads per check; add `--all` for the rest. Open every hit and confirm it. The scanner is pattern matching: it reads per file, not per route (in a file with several routes, read each one), and it cannot see logic or live settings.
3. **Work through the checks** below. Load the reference for the backend: `references/supabase.md`, `references/firebase.md`, `references/server-patterns.md` (own servers, Next.js, Vite, mobile, rate-limit snippets), and `references/safety-net.md` (validation, logging, backups, monitoring, and dependency commands and snippets for checks 6–10).
   For check 10, run the project's audit command if the workspace can reach the package registry (`npm audit --omit=dev --audit-level=high`, `pnpm audit`, `pip-audit -r requirements.txt`, or `osv-scanner scan -r .`). These only read advisory data. Never run `npm install`, `npm audit fix`, or install scripts on an untrusted project; if the registry is unreachable, give the user the command.
4. **Report** in the format at the bottom.
5. **Offer to fix.** Change code only if the user says yes. Show minimal diffs, not whole files, then rerun the scanner.

## The ten checks

### 1. Open database
If row level security (RLS) or the equivalent rules are off, the public key shipped to every browser is enough to read or edit every row: emails, phone numbers, payments.

Look for:
- Supabase: tables in an exposed schema (default `public`) without RLS; policies that are `using (true)` or allow writes for `anon`; views without `security_invoker`; `SECURITY DEFINER` functions callable by `anon`; policies that trust `user_metadata` (users can edit it).
- Firebase: rules with `if true`, test-mode rules with an expiry date, or `request.auth != null` on per-user data (any signed-in user can read everyone's).
- Own backend: a database port or admin UI open to the internet, default credentials.

Pass: RLS on, with owner-scoped policies on every table that holds user data. A deliberately public table (a product catalog) is fine with a read-only policy and no write access. RLS on with zero policies means locked, which is the safe default.
Fix: enable RLS on every table and add `auth.uid() = user_id` policies per operation; no catch-all policies. SQL in `references/supabase.md`.

### 2. Public file storage
A public bucket means anyone with the URL can download what is in it: profile photos, ID scans, invoices, uploads.

Look for: Supabase buckets with `public = true` or storage policies open to `anon`; Firebase Storage rules with `allow read: if true`, or `getDownloadURL()` links for sensitive files (the token does not expire unless revoked); S3, R2, or GCS buckets with public ACLs or `Principal: "*"`; uploads written into the app's `public/` or static folder; guessable file names (`/uploads/1.jpg`).

Pass: sensitive files sit in private buckets and are served through short-lived signed URLs minted on the server after checking the caller may see that file; the database stores the file path, not a URL. Public buckets are fine for real public assets (logos, marketing images); keep sensitive files in a separate private bucket.
Fix: make the bucket private, add owner-folder policies, issue signed URLs that expire in minutes.

### 3. Login you can skip
If private pages are guarded only in the browser (a redirect inside a React effect, a hidden button, an `isAdmin` flag in localStorage), the data behind them is one direct request away.

For every API route, route handler, server action, edge function, and serverless function, check:
- Does it verify the caller on the server before touching data? Does the user ID come from the verified session or from the request body, query, or path? (The latter lets user A read user B's records by changing an ID.)
- Is admin, role, or plan decided by a client-supplied value or by user-editable metadata?
- Is middleware or a proxy the only gate? Server actions and API routes can be called directly, and Next.js middleware auth was bypassable once (CVE-2025-29927). Check again next to the data.
- Supabase: is `getSession()` trusted on the server (use `getClaims()`, or `getUser()` for sensitive actions)? Is `verify_jwt = false` set on a function that doesn't verify the caller itself?
- Do webhooks (Stripe etc.) verify the signature? Are premium features gated in the UI only?
- SPA with no server of its own: the database rules are the server. Check 1 is then the real gate and route guards are cosmetic.

Pass: every handler authenticates and authorizes on the server, denies by default, and takes the user ID from the session.
Fix: a shared `requireUser()` helper called at the top of each handler, queries filtered by that user, an ownership check on every record fetched by ID. Patterns in `references/server-patterns.md`.

### 4. Secret keys in the front end
Anything shipped to a browser or inside an app binary is public: visitors open DevTools or unzip the app and copy it. Env var prefixes such as `NEXT_PUBLIC_`, `VITE_`, `REACT_APP_`, `EXPO_PUBLIC_`, `PUBLIC_`, and `NUXT_PUBLIC_` tell the bundler to publish the value.

Look for, in client code, prefixed env vars, `public/` files, mobile sources (Swift, Kotlin, Dart, plist), committed `.env` files, and git history: Supabase `service_role` and `sb_secret_` keys, OpenAI, Anthropic, and Gemini keys, Stripe `sk_` and `rk_` keys, database URLs, Firebase service-account JSON, AWS keys, private keys. Also any call from the browser straight to `api.openai.com`, `api.anthropic.com`, or similar: it means the browser holds the key.
To check a deployed site, search its JS bundles and Network tab for the same patterns.

Pass: secrets exist only in server-side env vars, and the front end calls your own endpoint, which calls the provider.
Fix: move the call behind a server route or edge function that authenticates and rate limits the caller. **If a secret was exposed, rotate it now.** Deleting it from the code does not help, because git history, old deploys, and bundles keep it. Check the provider's usage logs for abuse.

### 5. No rate limit
If anyone can hit an expensive endpoint as often as they like, one bot can run up the bill overnight.

Find endpoints that call an AI provider, generate images, send email or SMS, handle login, signup, OTP, or password reset, run heavy exports or searches, or call any paid API. For each, check:
- Does it require login? An anonymous AI endpoint is an open faucet.
- Is there a per-user cap (per IP as the fallback for anonymous routes)? Counters in server memory fail on serverless hosts, where each request may land on a fresh instance; use a shared store such as Redis or the database.
- Are input size, `max_tokens`, and conversation history capped?
- Is there a hard spend limit and an alert at the provider?

Client-side throttling (disabling a button, debouncing) is not a rate limit.
Pass: every expensive endpoint is authenticated, capped per user, size-limited, and the provider has a spend cap.
Fix: patterns in `references/server-patterns.md`. Return 429 with `Retry-After` when the cap is hit.

### 6. No input validation
If the server trusts whatever arrives, a stranger sends what your forms never would: a negative price, another user's ID, `"role": "admin"`, a 50 MB string, or script that runs in other users' browsers. Form validation in the browser is for convenience; the server is where it counts.

Look for:
- Request data used without a schema (zod, valibot, yup, joi, pydantic). Especially the whole body passed to the database (`insert(req.body)`, `update({ ...body })`, `**payload`), which lets users set `role`, `is_admin`, `credits`, `user_id`, or `price` (mass assignment).
- Prices, totals, discounts, credits, or plan taken from the client instead of computed or looked up on the server.
- SQL built from strings: `${}` inside SQL, Python f-strings in `execute`, `$queryRawUnsafe`, `sql.raw`, and Supabase `.or()` / `.filter()` strings built from user input.
- User content rendered as HTML: `dangerouslySetInnerHTML`, `v-html`, `{@html}`, `innerHTML`, or markdown rendered without a sanitizer such as DOMPurify (cross-site scripting).
- The server fetching a URL the user supplied (link previews, "import from URL", custom webhooks) without blocking private and cloud-metadata addresses (SSRF).
- Uploads without size and type limits, trusting the file name or the client's MIME type, or serving uploaded HTML or SVG from your own domain.
- Redirects to a `next`, `redirect`, or `returnTo` value without checking it is a relative path (open redirect, the classic phishing helper).
- AI output trusted as if you wrote it: rendered as raw HTML, run as code or SQL, or allowed to trigger actions (send, delete, pay) without a check. Treat model output and anything the model read (web pages, emails, uploads) as user input; a system prompt is not a secret or a security boundary.

Pass: every server entry point parses input with a schema that lists allowed fields with types, lengths, and ranges, and rejects the rest; ownership, roles, and prices come from the server; queries are parameterized; user HTML is sanitized; the database adds `not null`, `check`, and length constraints as a last line.
Fix: a schema at the top of each handler, an explicit field list on every write, server-side price lookup. Snippets in `references/safety-net.md`.

### 7. Logging
Logs fail in two directions. Too little, and after an incident you cannot tell who did what or when. Too much, and the logs become the leak: passwords, tokens, and personal data copied into a dashboard that more people and tools can read than your database.

Look for:
- Too little: no server-side record of logins, failed logins, password resets, permission denials, admin actions, payments, exports, and deletions; errors swallowed by empty `catch` or `except: pass`.
- Too much: whole request bodies or headers logged (`Authorization`, cookies), passwords, tokens, API keys, card data, or full AI prompts containing personal data; `console.log` of user objects or tokens in client code, which prints in every visitor's browser console.
- Errors sent back to the user with stack traces, SQL, or internal messages (`err.message`, `str(e)`): they tell an attacker how your app is built.
- Logs that exist only in a host's short default retention, or that the app itself could edit or delete.

Pass: security events are logged on the server with user ID, time, IP, and outcome; secrets and personal data are redacted; users get a generic error with a request ID while the details go to the log; logs are kept somewhere the app cannot rewrite, for a period you chose.
Fix: a structured logger with redaction, a global error handler, an `audit_log` table or log drain. Snippets in `references/safety-net.md`.

### 8. Backups
One bad migration, a `delete` without a `where`, an AI agent "cleaning up" tables, or a compromised key, and the data is gone. A backup nobody has restored is a hope, not a backup.

Look for:
- Supabase: the plan decides. The Free plan has no backups you can restore from the dashboard, so Supabase tells free projects to export regularly with the CLI. Pro keeps 7 days of daily backups, Team 14, Enterprise up to 30; point-in-time recovery is a paid add-on. **Database backups never include Storage files**, only their metadata rows.
- Firebase: Firestore scheduled backups and point-in-time recovery are off until you turn them on, backups do not contain Security Rules, and Cloud Storage files need their own copy.
- Own server, VPS, or self-hosted platform: a scheduled dump stored with a different provider or account than the database, encrypted, with old copies kept.
- Destructive migrations (`drop table`, `drop column`, `truncate`, `delete` without `where`) and AI agents or MCP tools with write access to production.
- Whether a restore has ever been tested, and how much data loss (hours) the app can survive.

Pass: automatic backups on, an off-site copy for anything you cannot lose, uploaded files covered, schema and rules in git, and a restore tested in the last three months.
This check is UNVERIFIED by default: code rarely proves a backup exists. Ask the user, or give them the dashboard path and commands from `references/safety-net.md`.

### 9. Monitoring
If nobody is watching, you learn about the breach from your users and about the runaway bill from your card statement.

Look for:
- Error tracking on the server and the client (Sentry or similar), reaching a person by email or phone, not a dashboard nobody opens.
- An uptime check on the app and its API.
- A budget alert at every paid provider (AI, cloud host, database, email or SMS), and a hard cap where the provider offers one. Many budgets only alert and do not stop spending.
- Alerts on unusual activity: spikes in signups, 401, 403, or 429 responses, token usage, or data exports.
- The platform's own security emails switched on and read: Supabase Security Advisor, GitHub secret scanning and Dependabot alerts, provider key-leak notices.
- Error tracking that captures personal data or request bodies by default (scrub it, as in check 7).

Pass: errors and downtime reach a named person within minutes, every paid API has a spend alert, and the cap and alert numbers are ones the user chose.
Mostly UNVERIFIED from code: confirm the error-tracking setup in the code, then ask about alerts and spend caps.

### 10. Dependency scanning
Most of your app is packages you did not write, and AI tools add them freely. Some have known holes, and some do not exist until an attacker registers the made-up name the AI keeps suggesting ("slopsquatting"); installing it runs their code on your machine and your server.

Look for:
- No lockfile committed (`package-lock.json`, `pnpm-lock.yaml`, `yarn.lock`, `bun.lock`, `uv.lock`, `poetry.lock`, `Package.resolved`), or unpinned versions (`*`, `latest`, bare names in `requirements.txt`). Every install can then pull something new.
- Known vulnerabilities from the audit command above. Report high and critical ones in packages that run on the server or in the browser; dev-only tools rank lower.
- Packages that might not be what you think: unfamiliar names added by AI, near-misses of popular names, very new packages with few downloads or no linked repository. Check with `npm view NAME` or the PyPI page.
- Frameworks behind on critical patches. Two to check by version: Next.js middleware auth bypass (CVE-2025-29927) and React2Shell remote code execution in React Server Components (CVE-2025-55182), which affects Next.js 15 and 16 App Router apps.
- No automated alerts: no Dependabot or Renovate config, and no audit step in CI.
- Unused dependencies, which add risk for nothing.

Pass: lockfile committed, no unexplained high or critical advisories, every dependency is a real, intended package, and alerts or a CI audit catch new advisories.
Fix: upgrade or replace the flagged packages, remove unused ones, add `.github/dependabot.yml` and an audit step in CI. Config in `references/safety-net.md`.

## No code access
If the user only has a live app or a description, ask for the project export, zip, or repo first, because most checks need the code. If they can't share it: with a URL, passively fetch the page and its linked JS files and look for key patterns and framework versions; for the other checks, give them the verification queries and commands from the references to run themselves, or `assets/audit-prompt.md` to paste into the builder or editor where the code lives. Checks 8 and 9 are mostly questions about their accounts, so ask them directly.

## Checklist and prompt requests
If the user asks for the checklist or the audit prompt, paste `assets/checklist.md` or `assets/audit-prompt.md` into the reply (both are short). Make a file only if they ask for one.

## Report format
Write for someone who built the app by prompting: one plain sentence on what a stranger could do (or what the user would lose), then the fix. Lead with the verdicts, one line each so they read well on a phone, and order fixes by blast radius: exposed secrets, open database, skippable login, critical dependency advisories, public storage, input validation, rate limits, backups, logging, monitoring.

```
Ship check: APP NAME (stack: ...)

1. Open database: FAIL. `orders` has no RLS (supabase/migrations/003.sql:12)
2. Public storage: UNVERIFIED. Bucket flags live in the dashboard; run the bucket query
3. Skippable login: FAIL. app/api/export/route.ts has no auth check
4. Front-end secrets: PASS. None found in client code or the bundles scanned
5. Rate limit: FAIL. /api/chat calls OpenAI with no limiter
6. Input validation: FAIL. app/api/orders/route.ts takes price from the request body
7. Logging: FAIL. lib/auth.ts:40 logs the password reset token
8. Backups: UNVERIFIED. Free plan has no restorable backups; confirm plan or export
9. Monitoring: UNVERIFIED. No error tracking in code; ask about spend alerts
10. Dependencies: FAIL. next 15.2.1 is exposed to CVE-2025-55182; no lockfile

Fix first: ...
```

Then, for each FAIL or UNVERIFIED: what a stranger could do, the fix as a minimal diff or SQL, and the command or query that confirms it's closed. End with "Not checked" (what you couldn't see) and any one-line extra concerns.
