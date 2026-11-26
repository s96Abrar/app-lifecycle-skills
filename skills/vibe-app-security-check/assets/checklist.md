# Ship check: ten things to close before launch

## 1. Open database
- [ ] Row level security is ON for every table (Supabase: Security Advisor shows no RLS warnings)
- [ ] Each table has owner-only policies: a user sees and edits only their own rows
- [ ] No `using (true)` or `grant all ... to anon` on tables with user data
- [ ] Tested as a stranger: a request with only the public key returns no private rows

## 2. Public file storage
- [ ] Buckets holding user uploads (photos, IDs, invoices) are private
- [ ] Files are served with signed links that expire in minutes
- [ ] The database stores file paths, not permanent URLs
- [ ] Uploads are not saved in a public or static folder of the app

## 3. Login you can skip
- [ ] Every API route, server action, and function checks the user on the server
- [ ] The user ID comes from the verified session, never from the request
- [ ] Records fetched by ID are checked for ownership
- [ ] Admin and plan checks don't depend on browser values or editable user metadata
- [ ] Webhooks verify their signature

## 4. Secret keys in the front end
- [ ] No secret keys in front-end code, public env vars (`NEXT_PUBLIC_`, `VITE_`, ...), or app bundles
- [ ] The front end calls your own server route, which calls the AI, payment, or email provider
- [ ] `.env` is git-ignored and was never committed
- [ ] Any key that was ever exposed has been rotated

## 5. No rate limit
- [ ] AI, email/SMS, login, and signup endpoints require login, or have strict per-IP limits
- [ ] Per-user cap on requests, with a 429 response when exceeded
- [ ] Input length and `max_tokens` are capped
- [ ] Spend limit and alerts are set at the AI provider

## 6. Input validation
- [ ] Every API route and server action checks input with a schema and rejects unknown fields
- [ ] Prices, owners, roles, and credits come from the server, never the request
- [ ] Database queries are parameterized; no SQL built from strings
- [ ] User content is shown as text, or sanitized before it is rendered as HTML
- [ ] Uploads have size and type limits; redirects only go to your own pages
- [ ] AI output is checked before it is shown as HTML, run, or allowed to trigger actions

## 7. Logging
- [ ] Logins, failed logins, password resets, admin actions, payments, and deletions are logged on the server
- [ ] Logs never contain passwords, tokens, API keys, or full request bodies
- [ ] Users see a generic error; details go to the log
- [ ] Logs are kept somewhere the app can't edit, for a period you chose

## 8. Backups
- [ ] Automatic database backups are on (check your plan; free tiers often have none)
- [ ] Uploaded files are backed up too; database backups don't include them
- [ ] A copy lives with a different provider or account
- [ ] You have restored a backup at least once and it worked
- [ ] AI agents and tools can't write to the production database

## 9. Monitoring
- [ ] Error tracking is on for the server and the app, and alerts reach a person
- [ ] An uptime check watches the app and its API
- [ ] Every paid service has a budget alert, and a hard cap where offered
- [ ] Security emails (Supabase advisor, GitHub alerts) go to an inbox someone reads

## 10. Dependency scanning
- [ ] The lockfile is committed and versions are pinned
- [ ] `npm audit` / `pip-audit` / `osv-scanner` shows no unexplained high or critical issues
- [ ] Every package is real and the one you meant (check names the AI added)
- [ ] Framework is on its latest patch release (Next.js, React)
- [ ] Dependabot or Renovate is on, or CI runs an audit
