Audit this project for ten security problems before it ships. Read the code and config; do not change anything yet, and do not install packages or run install scripts.

For each check, report PASS, FAIL, or UNVERIFIED (cannot be told from the code), with file and line as evidence.

1. Open database. List every database table. For each: is row level security (or the equivalent rules) enabled, and does each policy limit rows to their owner? Flag `using (true)`, write access for anonymous users, and policies based on user-editable metadata.

2. Public file storage. List every storage bucket and upload path. Flag any that hold user uploads and are public, use permanent public URLs, or save into a public or static folder. Private files should be served with signed URLs that expire.

3. Login you can skip. List every API route, server action, and function. For each: does it verify the user on the server before touching data, take the user ID from the verified session (not the request), and check that the user owns the record? Flag pages protected only by browser-side redirects or hidden buttons.

4. Secret keys in the front end. Search client code, public env vars (NEXT_PUBLIC_, VITE_, REACT_APP_, EXPO_PUBLIC_), the public folder, and committed .env files for secret keys: service role or secret keys, AI provider keys, Stripe secret keys, database URLs. Flag any call from the browser straight to an AI or payment provider. Do not flag keys that are public by design (Supabase anon or publishable key, Firebase web config, Stripe publishable key).

5. No rate limit. List every endpoint that calls an AI provider, sends email or SMS, or handles login or signup. For each: is login required, is there a per-user request cap, and are input size and max tokens capped?

6. Input validation. For every API route and server action: is the input checked with a schema that rejects unknown fields? Flag request bodies written straight to the database, prices or owner IDs taken from the request, SQL built from strings, user content rendered as raw HTML (dangerouslySetInnerHTML, v-html, innerHTML), the server fetching user-supplied URLs, uploads without size and type limits, redirects to unchecked "next" values, and AI output used as HTML, code, SQL, or to trigger actions without a check.

7. Logging. Are logins, failed logins, password resets, admin actions, payments, and deletions logged on the server? Flag logs that include passwords, tokens, API keys, cookies, authorization headers, or whole request bodies; console.log of user data in client code; empty catch blocks; and errors returned to users with stack traces or internal messages.

8. Backups. What backs up the database and the uploaded files, and where is the copy stored? Flag destructive migrations (drop table, drop column, truncate, delete without where) and any AI agent or tool with write access to the production database. Mark UNVERIFIED anything that lives in a dashboard, and tell me what to check there.

9. Monitoring. Is error tracking set up on the server and the client? Is there a health endpoint for uptime checks? Mark UNVERIFIED and list what I should confirm: alerts reach a person, uptime monitoring, and a budget alert or cap at every paid provider.

10. Dependency scanning. Is a lockfile committed, and are versions pinned? Run the read-only audit command for this stack (npm audit, pnpm audit, pip-audit, or osv-scanner) if you can, without installing anything. List any package you don't recognize as well-known so I can confirm it is real. Check the framework versions against the Next.js middleware bypass (CVE-2025-29927) and React2Shell (CVE-2025-55182). Is Dependabot, Renovate, or a CI audit set up?

Then give me: a one-line verdict per check, the fixes in order of risk, each as the smallest possible change, and for each UNVERIFIED the exact query or command I should run to settle it. Do not mark anything PASS unless you saw the evidence.
