# Supabase checks

Contents: live checks, test as a stranger, fix patterns, grants (2026 change), storage, server-side auth, edge functions, keys.

## Live checks (SQL editor)
The SQL editor runs as a privileged role and bypasses RLS. Use it to read settings, not to test access; test access with the API calls in the next section. Also run Security Advisor (dashboard, Advisors): it flags RLS-off tables, security definer views, and more.

RLS per table. Any `false` on a table with user data is a FAIL:
```sql
select tablename, rowsecurity from pg_tables where schemaname = 'public' order by rowsecurity, tablename;
```

Policies. Look for `qual = 'true'`, writes granted to `anon` or `public`, and `user_metadata`:
```sql
select tablename, policyname, roles, cmd, qual, with_check from pg_policies where schemaname = 'public' order by tablename, cmd;
```

Views that skip the caller's RLS (want `security_invoker=true` in the options):
```sql
select c.relname, c.reloptions from pg_class c join pg_namespace n on n.oid = c.relnamespace where n.nspname = 'public' and c.relkind = 'v';
```

`SECURITY DEFINER` functions that anon can call through the API:
```sql
select p.proname, has_function_privilege('anon', p.oid, 'execute') as anon_can_run
from pg_proc p join pg_namespace n on n.oid = p.pronamespace
where n.nspname = 'public' and p.prosecdef;
```

Buckets and storage policies:
```sql
select id, name, public from storage.buckets;
select policyname, roles, cmd, qual, with_check from pg_policies where schemaname = 'storage' and tablename = 'objects';
```

## Test as a stranger
The user runs these against their own project, with the publishable key (`sb_publishable_...`) or the legacy anon key:
```bash
curl -s "$SUPABASE_URL/rest/v1/TABLE?select=*&limit=1" -H "apikey: $PUBLISHABLE_KEY"
curl -I "$SUPABASE_URL/storage/v1/object/public/BUCKET/PATH"
curl -i -X POST "$SUPABASE_URL/functions/v1/NAME"
```
- Table: rows back means anyone can read it. `[]` or a permission error is good, but an empty table also returns `[]`, so test a table that has rows. Repeat while signed in as user B, asking for user A's row ids.
- Bucket: `200` means the file is public.
- Function: expect `401` unless it is meant to be public (a webhook).

## Fix patterns
Owner-only access, one policy per operation. Wrapping `auth.uid()` in `select` lets Postgres cache it per statement:
```sql
alter table public.notes enable row level security;

create policy "owner reads" on public.notes for select to authenticated
  using ((select auth.uid()) = user_id);
create policy "owner inserts" on public.notes for insert to authenticated
  with check ((select auth.uid()) = user_id);
create policy "owner updates" on public.notes for update to authenticated
  using ((select auth.uid()) = user_id) with check ((select auth.uid()) = user_id);
create policy "owner deletes" on public.notes for delete to authenticated
  using ((select auth.uid()) = user_id);
```

A deliberately public table gets a read-only policy and no write policy:
```sql
create policy "public read" on public.products for select to anon, authenticated using (true);
```

Roles and plans belong in `app_metadata` (users cannot edit it) or a table protected by RLS, never in `user_metadata`.

Views run with their owner's rights unless told otherwise:
```sql
alter view public.my_view set (security_invoker = true);
```

Functions that bypass RLS should not be callable by strangers:
```sql
revoke execute on function public.my_fn() from public, anon;
grant execute on function public.my_fn() to authenticated;
```
Give `SECURITY DEFINER` functions `set search_path = ''`.

New tables should be safe by default. Supabase documents an `rls_auto_enable()` event trigger (docs: Row Level Security, "Auto-enable RLS for new tables"). It only affects tables created after it is installed, and not tables created by extensions.

If the browser never needs the Data API, disable it in Data API settings, or keep tables in a schema that is not exposed.

## Grants are a separate layer (2026 change)
Per Supabase's April 2026 changelog, new tables in `public` are no longer exposed to the Data API automatically: default for new projects since 30 May 2026, enforced on existing projects from 30 Oct 2026. Confirm on the project; self-hosted is not affected. Existing tables keep their grants. A new table needs three steps together:
```sql
grant select, insert, update, delete on public.notes to authenticated;
grant select, insert, update, delete on public.notes to service_role;
alter table public.notes enable row level security;
-- policies as above
```
Grant `anon` only what is meant to be public, usually `select` on a catalog table. A `42501 permission denied for table` error means a grant is missing. The wrong fixes are `disable row level security`, `grant all ... to anon`, or switching the call to the secret key. The right fix is the grant to the right role, plus RLS and a policy. Supabase also publishes an agent skill that keeps table-creation SQL current (supabase.com/blog/supabase-agent-skills).

## Storage
Private bucket, owner-folder policies (files uploaded to `USER_ID/filename`):
```sql
update storage.buckets set public = false where id = 'documents';

create policy "owner reads own files" on storage.objects for select to authenticated
  using (bucket_id = 'documents' and (storage.foldername(name))[1] = (select auth.uid())::text);
create policy "owner uploads to own folder" on storage.objects for insert to authenticated
  with check (bucket_id = 'documents' and (storage.foldername(name))[1] = (select auth.uid())::text);
```
Serve files with signed URLs minted on the server after checking access, and store the path, not the URL:
```ts
const { data } = await supabase.storage.from("documents").createSignedUrl(path, 60);
```
`getPublicUrl` is only for buckets that hold public assets. A broad `select` policy on `storage.objects` also lets anyone list file names.

## Server-side auth
Use the `@supabase/ssr` server client. `getSession()` reads an unverified cookie and must never gate access on the server:
```ts
const supabase = await createClient();
const { data, error } = await supabase.auth.getClaims();
if (error || !data?.claims) return new Response("Unauthorized", { status: 401 });
const userId = data.claims.sub;
```
`getClaims()` verifies the token signature. For sensitive actions (delete account, payments), use `getUser()`, which asks the Auth server and sees revoked sessions. On Next.js 16 the old `middleware.ts` is `proxy.ts`; keep it for session refresh and redirects, and still check inside each handler.

## Edge functions
`verify_jwt = false` (in `supabase/config.toml` or via `--no-verify-jwt`) means the platform stops checking the caller. The function must then verify the caller itself (`getClaims()` or JWT verification against the project's JWKS) or verify a webhook signature.

## Keys
- Publishable key (`sb_publishable_...`) and the legacy `anon` JWT: safe in the browser; RLS applies.
- Secret key (`sb_secret_...`) and the legacy `service_role` JWT: server only; they bypass RLS. A new secret key is rejected when used from a browser, but a legacy `service_role` JWT is not.
- Legacy keys still work until disabled, and Supabase is retiring them by the end of 2026. Decode a long `eyJ...` key's payload to see its `role`: `anon` is fine in the browser, `service_role` is a leak.
- If a secret key was exposed: create a new secret key, move the server to it, delete the exposed one (dashboard, Settings, API Keys). For a legacy `service_role` key, migrate to the new keys and disable the legacy ones. Then check the project's logs and data for misuse.
