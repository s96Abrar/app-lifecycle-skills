# Checks 6–10: validation, logging, backups, monitoring, dependencies

Contents: 6 input validation, 7 logging, 8 backups, 9 monitoring, 10 dependency scanning. Each section has what to run or paste. Vendor plans and limits change; confirm current numbers in the provider's docs before quoting them to the user.

## 6. Input validation

### Schema at the top of every handler
Next.js route handler with zod. `.strict()` rejects unknown fields, so a stray `role` or `price` is refused instead of written:
```ts
import { z } from "zod";

const CreateOrder = z.object({
  productId: z.string().uuid(),
  quantity: z.number().int().min(1).max(20),
  note: z.string().max(500).optional(),
}).strict();

export async function POST(req: Request) {
  const user = await getVerifiedUser();
  if (!user) return new Response("Unauthorized", { status: 401 });

  const parsed = CreateOrder.safeParse(await req.json().catch(() => null));
  if (!parsed.success) return Response.json({ error: "Invalid input" }, { status: 400 });

  const product = await db.product.findUnique({ where: { id: parsed.data.productId } });
  if (!product) return new Response("Not found", { status: 404 });

  await db.order.create({
    data: {
      userId: user.id,
      productId: product.id,
      quantity: parsed.data.quantity,
      total: product.price * parsed.data.quantity,
      note: parsed.data.note,
    },
  });
  return new Response(null, { status: 201 });
}
```
The owner comes from the session and the price from the database; neither is read from the request.

FastAPI with pydantic (v2):
```python
from pydantic import BaseModel, ConfigDict, Field

class CreateOrder(BaseModel):
    model_config = ConfigDict(extra="forbid")
    product_id: UUID
    quantity: int = Field(ge=1, le=20)
    note: str | None = Field(default=None, max_length=500)
```

Server actions take form data from anyone who can reach them; parse `FormData` with the same schema.

### Queries
Use the query builder or parameters, never string building:
```ts
await sql`select * from notes where id = ${id} and user_id = ${userId}`;      // tagged template: parameterized
await prisma.$queryRaw`select * from notes where id = ${id}`;                 // safe
await prisma.$queryRawUnsafe(`select * from notes where id = '${id}'`);       // injectable
```
```python
cur.execute("select * from notes where id = %s", (note_id,))   # safe
cur.execute(f"select * from notes where id = '{note_id}'")      # injectable
```
Supabase: `.eq("title", value)` is safe. A filter string such as `.or(\`title.ilike.%${q}%\`)` lets users inject extra filter clauses; validate `q` against a strict pattern, or use separate `.ilike()` calls.

### HTML and markdown
Render user content as text. If it must be HTML, sanitize on render:
```ts
import DOMPurify from "isomorphic-dompurify";
<div dangerouslySetInnerHTML={{ __html: DOMPurify.sanitize(html) }} />
```
For markdown, use a renderer that escapes HTML by default (for example `react-markdown` without `rehype-raw`). The same applies to AI output shown in the page.

### URLs the server fetches (SSRF)
Allowlist hosts when you can. Otherwise accept only `https:`, resolve the hostname, and refuse private, loopback, link-local, and cloud-metadata ranges (`10.0.0.0/8`, `172.16.0.0/12`, `192.168.0.0/16`, `127.0.0.0/8`, `169.254.0.0/16`, `::1`, `fc00::/7`, `fe80::/10`). Turn off redirect following, or re-check after each redirect; set a timeout and a response size limit.

### Redirects
```ts
const next = url.searchParams.get("next");
const safe = next && next.startsWith("/") && !next.startsWith("//") && !next.startsWith("/\\") ? next : "/dashboard";
```

### Uploads
- Size limit on the server and on the bucket. Supabase buckets accept `fileSizeLimit` and `allowedMimeTypes` options; Firebase Storage rules can check `request.resource.size` and `request.resource.contentType`.
- Check the file's actual type from its first bytes (for example the `file-type` package), not the name or the client's MIME type.
- Generate the stored file name yourself; never use the uploaded name in a path.
- Do not serve uploaded HTML or SVG inline from your main domain; force download (`Content-Disposition: attachment`) or serve from a separate domain.

### AI features
- Validate what the model returns against a schema before using it (structured output plus zod or pydantic).
- Actions with consequences (sending email, deleting, paying, calling tools with user data) need a server-side permission check that does not depend on what the model said, and ideally a user confirmation.
- Content the model reads (web pages, uploaded documents, emails) can carry instructions. Keep tools that model can call scoped to the current user's data.
- Do not put secrets or the only copy of business rules in the system prompt; assume users can extract it.

### Database as the last line
```sql
alter table public.orders
  add constraint quantity_range check (quantity between 1 and 20),
  add constraint note_length check (char_length(note) <= 500);
```

## 7. Logging

### What to record (server side)
Login success and failure, signup, password reset requested and completed, MFA changes, permission denied (401/403), rate limit hit (429), admin actions, role or plan changes, payments and refunds, data exports, deletions. Include time, user ID, IP, route, outcome, and a request ID. Do not include the secret involved.

### Redaction
pino:
```ts
import pino from "pino";
export const log = pino({
  redact: {
    paths: [
      "req.headers.authorization", "req.headers.cookie", "*.password", "*.token",
      "*.accessToken", "*.refreshToken", "*.apiKey", "*.secret", "*.card", "*.ssn",
    ],
    censor: "[redacted]",
  },
});
```
Python: a `logging.Filter` that masks known keys, or `structlog` with a processor that drops them. Never log `request.body` or `request.headers` whole.

Client code: remove `console.log` of users, tokens, and API responses before shipping (for Next.js, `compiler.removeConsole` in `next.config.js`).

### Errors to users
```ts
export function serverError(err: unknown, requestId: string) {
  log.error({ err, requestId }, "unhandled");
  return Response.json({ error: "Something went wrong", requestId }, { status: 500 });
}
```
FastAPI: an `exception_handler(Exception)` that logs and returns a generic message. No `str(e)`, stack traces, or database errors in responses.

### Audit table (Supabase or Postgres)
Write from the server or from triggers; users can read their own entries but nobody can edit them through the API:
```sql
create table public.audit_log (
  id bigint generated always as identity primary key,
  at timestamptz not null default now(),
  user_id uuid,
  action text not null,
  target text,
  ip inet,
  details jsonb
);
alter table public.audit_log enable row level security;
create policy "users read own audit entries" on public.audit_log for select to authenticated
  using ((select auth.uid()) = user_id);
revoke insert, update, delete on public.audit_log from anon, authenticated;
```

### Retention
Host log retention is often short (hours to days on lower plans). Ship logs to a store with retention you chose (a log drain to Axiom, Better Stack, Datadog, Grafana Loki, or similar) and set how long personal data is kept.

## 8. Backups

### Supabase
- Dashboard: Database, Backups shows what the plan includes. Free: no restorable backups, export yourself. Pro: 7 days of daily backups. Team: 14. Enterprise: up to 30. Point-in-time recovery: paid add-on, replaces daily backups when enabled.
- Storage files are not in database backups or dumps. Copy them separately through the S3-compatible endpoint shown in the project's Storage settings, with `rclone` or `aws s3 sync`.
- CLI export (needs the database connection string; schema-only is the default, so data needs its own file):
```bash
supabase db dump --db-url "$DB_URL" -f roles.sql --role-only
supabase db dump --db-url "$DB_URL" -f schema.sql
supabase db dump --db-url "$DB_URL" -f data.sql --use-copy --data-only
```
- Dumps contain user data and the `auth` schema; encrypt them (for example `age` or `gpg`), keep them out of git, and store them with a different provider or account.
- Restore drill: load the three files into a fresh project or a local `supabase start` stack with `psql`, then sign in and open a few records.

### Firebase
```bash
gcloud firestore backups schedules create --database='(default)' --recurrence=daily --retention=14w
gcloud firestore databases update --database='(default)' --enable-pitr
```
Backups keep up to 14 weeks; point-in-time recovery covers the last 7 days. Restores go to a new database, so practise one. Keep `firestore.rules` and `storage.rules` in git, since backups do not include rules. For Cloud Storage files, turn on object versioning or copy to a second bucket.

### Own server or self-hosted (VPS, Coolify, Docker)
```bash
pg_dump -Fc "$DATABASE_URL" -f "db-$(date +%F).dump"
rclone copy db-*.dump offsite:app-backups
```
Run it on a schedule, keep about 7 daily and 4 weekly copies, store them in a different account than the server, and alert when the job fails. Back up upload folders and volumes too.

### Guardrails
- Review migrations before they run in production; flag `drop table`, `drop column`, `truncate`, and `delete` or `update` without `where`.
- Give AI agents and MCP servers read-only or development-database credentials, never production write access.
- Write down how much data loss is acceptable (one day? five minutes?) and pick daily backups or point-in-time recovery to match.

## 9. Monitoring

### Error tracking
Sentry setup for common stacks: `npx @sentry/wizard@latest -i nextjs` (also `sveltekit`, `remix`, and others); `sentry-sdk` for Python; `sentry-cocoa` for Swift. Keep `sendDefaultPii` off unless needed, and scrub request bodies in `beforeSend`. Route alerts to email or phone and name who receives them.

### Uptime
Use an external checker (Better Stack, UptimeRobot, Checkly, or similar) on the home page and a `/api/health` route that does one cheap database query, so a dead database shows up too.

### Spend
- AI providers: set a monthly limit and alert in each provider's billing or usage settings, per project where possible. Check whether the limit blocks requests or only notifies.
- Supabase: keep the spend cap on unless you deliberately want overage.
- Vercel: Spend Management can notify and can pause projects at a threshold.
- Google Cloud and Firebase: budgets only send alerts. Capping spend requires an automated action, such as a function that disables billing when the budget is hit.
- Email and SMS providers: daily send limits, and turn on SMS fraud protection or geo-permissions where offered.

### Unusual activity
Alert on spikes rather than single events: signups per hour, 401/403/429 counts, AI tokens per user per day, export or delete counts. Most log tools can alert on a saved query.

### Platform notices
Supabase Security Advisor emails, GitHub secret scanning and push protection, Dependabot alerts, and provider "your key was found public" emails. Make sure these go to an inbox someone reads.

## 10. Dependency scanning

### Audit commands
These query advisory databases and do not run package code:
```bash
npm audit --omit=dev --audit-level=high       # also: pnpm audit --prod, yarn npm audit
pip-audit -r requirements.txt
osv-scanner scan -r .                          # many ecosystems, reads lockfiles
```
`npm audit` needs `package-lock.json`. For Swift, the GitHub dependency graph reads `Package.resolved`.

### Is each package real and the intended one?
```bash
npm view PACKAGE name version time.created repository.url maintainers
```
Red flags: created very recently, tiny download counts, no repository, a name one character off a popular package, or a name only the AI suggested. For PyPI, check `https://pypi.org/project/PACKAGE/`. Remove anything that cannot be explained.

### Install scripts
On npm, dependencies can run code at install time. When installing an untrusted or freshly AI-generated project, use `npm ci --ignore-scripts` first and allow scripts only for packages that need them. pnpm 10 blocks dependency lifecycle scripts unless they are allowed in config.

### Known framework issues worth checking by version
- Next.js middleware auth bypass, CVE-2025-29927: fixed in 12.3.5, 13.5.9, 14.2.25, and 15.2.3.
- React2Shell, CVE-2025-55182 (unauthenticated remote code execution in React Server Components): React 19.0.0, 19.1.0, 19.1.1, and 19.2.0 RSC packages are affected; fixed in 19.0.1, 19.1.2, and 19.2.1. Next.js 15 and 16 App Router apps were affected; first fixes were 15.0.5, 15.1.9, 15.2.6, 15.3.6, 15.4.8, 15.5.7, and 16.0.7. Follow-up advisories (CVE-2025-55183, CVE-2025-55184) needed later patches, so recommend the latest patch release of the user's minor version.

### Keep it automatic
`.github/dependabot.yml`:
```yaml
version: 2
updates:
  - package-ecosystem: "npm"
    directory: "/"
    schedule:
      interval: "weekly"
    groups:
      minor-and-patch:
        update-types: ["minor", "patch"]
```
Use `pip`, `swift`, or `github-actions` as the ecosystem for those stacks. Turn on Dependabot alerts in the repository's security settings.

CI audit step (GitHub Actions):
```yaml
- run: npm ci --ignore-scripts
- run: npm audit --omit=dev --audit-level=high
```
