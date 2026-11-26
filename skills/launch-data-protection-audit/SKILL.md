---
name: "launch-data-protection-audit"
description: "Pre-launch audit of how an app handles user data: data inventory, privacy policy vs code, deletion/export, vendor terms and an insurance-ready security baseline."
---

# Launch Data Protection Audit

An AI-built app can work and still not be ready to launch. This skill checks the business under the product before real users arrive. It is built around three questions builders usually can't answer:

1. **Can you show the security practices an insurer, customer or regulator will ask for?** (cyber liability readiness)
2. **Do you know what your platforms owe you when they fail?** (vendor terms, liability caps, backups)
3. **Does your privacy policy match what the code actually does, and can the code honor user rights?** (policy vs reality, deletion and export)

The agent's job is to establish facts from the code and config, build what can be built, and flag everything else. The agent is not a lawyer or an insurance broker. It never declares an app "compliant". It produces evidence and a gap list for the owner and their counsel.

## When to use

- An app that stores personal data (emails, names, payments, usage, uploads, prompts) is about to launch or go public.
- The user asks for a privacy policy, a GDPR/CCPA check, account deletion, or "is this ready to launch?"
- New collection gets added: analytics, session replay, an LLM feature, a new vendor or SDK.
- An insurer, enterprise customer or app store review asks for security or privacy details.

Not a substitute for counsel when the app handles health, children's, financial or biometric data, or operates in regulated sectors. Flag those for professional review early.

## Ground rules

- **Plan first.** Produce the inventory (step 1) and vendor map (step 2) and get the user's agreement before changing code or drafting policy text.
- **Evidence over assumption.** Every inventory row cites a file, table, SDK or endpoint. If you can't find where something lives, say "unknown", not "none".
- **Never write promises the code doesn't keep.** A policy line like "we never share your data" is a defect if any SDK sends it anywhere.
- **Surface, don't silently fix.** Each finding gets a severity and an owner: *Blocker*, *Should-fix* or *Owner decision*. Legal judgments are always *Owner decision — needs counsel*.
- **Quote vendor terms by section, don't interpret them as legal advice.** Point to the clause and the current URL; terms change.

## Workflow

### 1. Build the data inventory from the code

Trace every path where personal data enters, rests or leaves.

Look in:

- Database schemas and migrations, ORM models, Supabase/Firebase tables, `auth.users` and any profile tables
- Forms, onboarding, auth providers (OAuth scopes requested), file and image uploads, storage buckets
- Client SDKs: analytics, session replay, error tracking, crash reporting, attribution, ads, push
- Server logs, request logging middleware, error payloads, queue messages
- LLM features: what user content goes into prompts, which provider, whether it's stored, embedded or cached (vector stores are personal data stores too)
- Cookies, localStorage, IndexedDB, device identifiers, IP addresses, location
- Emails and webhooks sent to third parties

```bash
rg -n -i 'email|phone|address|birth|dob|ssn|passport|lat(itude)?|lon(gitude)?|ip_?addr|device_?id|idfa|gaid' --glob '!node_modules' .
rg -n -i 'posthog|mixpanel|amplitude|segment|sentry|logrocket|hotjar|fullstory|clarity|gtag|firebase|onesignal|resend|sendgrid|mailchimp|openai|anthropic|pinecone|stripe' --glob '!node_modules' .
rg -n 'document\.cookie|localStorage|sessionStorage|indexedDB' --glob '!node_modules' .
```

Output:

| Data | Collected at | Stored in | Purpose | Shared with | Retention | Deletable? | Legal basis |
|------|--------------|-----------|---------|-------------|-----------|------------|-------------|

Leave *Legal basis* for the owner to fill in, with counsel if needed. Mark any data collected but never used. The cheapest data to protect is data you don't collect.

### 2. Map vendors and read their terms

For each platform in the inventory (hosting, database, auth, payments, email, analytics, LLM, storage):

| Vendor | Role | Data sent | Region | DPA available / accepted | Subprocessor list | Liability cap clause | Backups on your plan | Breach notice commitment | Deletion API |
|--------|------|-----------|--------|--------------------------|-------------------|----------------------|----------------------|--------------------------|--------------|

- **Liability cap:** find the "Limitation of Liability" section and record what it's tied to (commonly fees paid over a recent period). Compare that number to what a data loss would cost the business. The gap is the owner's risk, not the vendor's.
- **Backups:** check what the *current plan tier* actually provides (frequency, retention, point-in-time recovery). Free and entry tiers often provide less than builders assume. If the vendor's backup is the only backup, flag it.
- **DPA:** if EU/UK users are expected, record whether a data processing agreement exists and whether it's accepted (often a click-through or account setting).
- **LLM providers:** record whether inputs are retained or used for training under the plan in use, and the retention window.

Mitigations to propose where the gap is real: independent backups to storage you control, tested restores, data export scripts, minimizing what's sent to each vendor.

### 3. Diff the privacy policy against reality

Read the existing privacy policy (if any) and compare it line by line with the inventory and vendor map.

Flag:

- **Undisclosed collection or sharing:** in the code, not in the policy
- **False claims:** in the policy, contradicted by the code ("we don't use cookies", "we never share")
- **Missing sections:** what's collected, why, who receives it, retention, international transfers, user rights and how to exercise them, contact point, children, changes to the policy
- **Consent gaps:** non-essential cookies or trackers loading before consent for EU/UK users
- **Store disclosures:** App Store privacy labels and Google Play Data Safety must match the same inventory

If asked to draft a policy, generate it from the inventory, never from a generic template. Use `[OWNER: …]` placeholders for legal entity, jurisdiction, contact and legal basis, and mark the draft "for legal review".

### 4. Make user rights work in code

A policy that promises deletion is only true if deletion works end to end.

**Deletion** must reach every row of the inventory:

- Primary database: check that every table referencing the user is cascaded or explicitly deleted
- Auth records, storage objects, derived data (embeddings, caches, search indexes, denormalized copies)
- Each vendor with a deletion API (analytics, email lists, error tracking, CRM)
- Documented exceptions: records kept for legal obligations (such as invoices and tax records) are retained with a stated reason and minimized
- Backups: usually can't be edited selectively; document that deleted data ages out with the backup retention window, and re-apply deletions after any restore

Supabase/Postgres checks:

```sql
select c.conrelid::regclass as table_name, c.conname, c.confdeltype
from pg_constraint c
where c.contype = 'f' and c.confrelid = 'auth.users'::regclass;

select schemaname, tablename
from pg_tables
where schemaname = 'public' and not rowsecurity;
```

`confdeltype` other than `c` (cascade) or `n` (set null) means deletion will fail or leave rows behind. Any table listed by the second query has row-level security off.

Shape of a deletion orchestrator:

```ts
type DeletionStep = {
  name: string
  run: (userId: string) => Promise<void>
  retained?: string
}

export async function deleteUser(userId: string, requestId: string, steps: DeletionStep[]) {
  await audit.open(requestId, hash(userId))
  for (const step of steps) {
    if (await audit.isDone(requestId, step.name)) continue
    try {
      await step.run(userId)
      await audit.mark(requestId, step.name, 'done', step.retained)
    } catch (error) {
      await audit.mark(requestId, step.name, 'failed')
      throw error
    }
  }
  await audit.close(requestId)
}
```

- Idempotent and resumable: vendor calls fail, and the request must be retried to completion.
- The audit trail proves the request was handled without keeping the personal data it deleted (store a hash, not the email).
- Prefer a job queue over a single request handler.

**Export (access/portability):** one machine-readable file (JSON) with everything the inventory lists for that user.

**Platform requirements to flag:** iOS apps that support account creation must offer in-app account deletion; Google Play requires a deletion path, including a web link. GDPR expects responses to rights requests within one month in most cases.

### 5. Establish an insurance-ready security baseline

Insurers, enterprise customers and app reviewers ask similar questions. Collect evidence for each control, not just a yes.

| Control | Check | Evidence |
|---------|-------|----------|
| MFA | Enabled on every admin and vendor console (cloud, DB, DNS, registrar, email, GitHub, Stripe) | Screenshot or settings export |
| Access control | Least privilege; RLS on every table; service-role / admin keys server-side only, never shipped to clients | Query output, grep for keys in client bundles |
| Secrets | No secrets in git history; secret scanning on | `gitleaks` / `trufflehog` report |
| Encryption | TLS everywhere; provider encryption at rest documented; field-level encryption for especially sensitive fields | Vendor doc link, config |
| Backups | Independent backup exists and a restore has been tested | Restore log with date and duration |
| Vulnerabilities | Dependency scanning and a basic external scan | `npm audit` / Dependabot / OWASP ZAP baseline output |
| Logging | Auth and admin actions logged; PII scrubbed from app and error logs | Log samples, Sentry scrubbing config |
| Incident response | Written plan: who decides, how to contain, who to notify and by when (GDPR: supervisory authority within 72 hours of awareness where required) | The document itself |

Deliver these as an evidence pack the owner can hand to a broker or customer.

### 6. Prepare the liability and insurance conversation

The agent doesn't recommend policies, quote prices or say whether the owner is personally liable. Those depend on jurisdiction, entity structure and facts. It prepares the inputs:

- Data types and approximate record counts from the inventory
- Where users are located
- The security evidence pack from step 5
- Vendor liability caps vs estimated loss from step 2
- Questions for counsel: entity protection and its limits, which privacy laws apply, whether a DPA or terms of service for the owner's own users are needed

## Output

A **Launch Data Protection Report** with:

1. Data inventory table
2. Vendor map with liability and backup gaps
3. Policy vs reality diff
4. Rights-request status (deletion and export coverage per inventory row)
5. Security baseline with evidence links
6. Findings grouped as **Blockers**, **Should-fix** and **Owner decisions (needs counsel)**

Launch blockers by default: undisclosed sharing of personal data, a policy claim the code contradicts, no working deletion path, admin/service keys exposed to clients, tables without access control, no backup you control, no MFA on production consoles.

## Trade-offs to surface

| Trade-off | Effect | Mitigation |
|-----------|--------|------------|
| Hard vs soft delete | Soft delete keeps data the user asked to remove | Hard delete personal fields; keep only anonymized aggregates |
| Legal retention vs erasure | Invoices and tax records can't always be erased | Retain the minimum, document the basis, restrict access |
| Backups vs deletion | Deleted users persist in backups | Short backup retention; re-run deletions after restore; disclose it |
| Analytics depth vs exposure | Session replay and rich events capture personal data | Mask inputs, drop IP, sample, or remove the SDK |
| LLM features | User content leaves your boundary | Minimize prompt data, choose no-training/zero-retention options where available, disclose |
| Vendor convenience vs lock-in | A single vendor holds your only copy | Independent export and backup |
| Consent banner vs conversion | Fewer tracked users | Load non-essential trackers only after consent; measure server-side in aggregate |

## Verification checklist

- [ ] Every inventory row cites where it was found in code or config
- [ ] Every third-party SDK and API in the codebase appears in the vendor map
- [ ] Privacy policy (and store disclosures) mention every data type and recipient in the inventory, and nothing the code contradicts
- [ ] Deleting a test user removes their rows from every table, storage, auth and each vendor with a deletion API; retained items are listed with reasons
- [ ] Deletion is retried successfully after a simulated vendor failure
- [ ] Export for a test user contains everything in the inventory for that user
- [ ] No service-role or admin keys in client bundles or git history
- [ ] RLS (or equivalent) enabled on every user-data table, tested with a second account
- [ ] Logs and error reports contain no raw emails, tokens or payment data
- [ ] A backup restore has been performed and timed
- [ ] MFA confirmed on every production console
- [ ] Incident response plan exists with named owner and notification steps
- [ ] All *Owner decision* items handed to the user with clear questions for counsel