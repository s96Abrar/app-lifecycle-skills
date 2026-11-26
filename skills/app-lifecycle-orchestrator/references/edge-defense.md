# Edge defense: WAF, adaptive rate limiting, DDoS plan

Used by orchestrator Phase 5. Output: `docs/ops/edge-defense.md` (what's configured and why) and `docs/ops/ddos-runbook.md`.

Vendor features and plan limits change. Everything provider-specific below was checked in November 2026; **re-check the provider's current docs before configuring**, and record the plan tier you're on in the TRD.

## 1. Target architecture

```
browser / native app
        │
   DNS (proxied)
        │
  ┌─────▼──────────────────────────────┐
  │ Edge: CDN + WAF + DDoS mitigation  │  managed rules, custom rules, edge rate limits, blocklists
  └─────┬──────────────────────────────┘
        │  only path in (origin locked)
  ┌─────▼──────────────────────────────┐
  │ Origin: app servers / functions    │  per-user limits (vibe #5), anomaly scoring, auth, validation
  └─────┬──────────────────────────────┘
        │
   database, storage, third parties
```

Split by hostname so each one gets rules that suit its clients:

| Hostname | Clients | Allowed edge actions |
|----------|---------|----------------------|
| `www.` / app web | Browsers | Log, block, rate limit, **challenge** |
| `api.` | Native apps, SPA fetches, partners | Log, block, rate limit (429). **No browser challenges**: a native or `fetch` client can't solve them, and it fails in confusing ways |
| `hooks.` / webhook paths | Stripe and other providers | No challenges, no generic rate limits; signature verification in the app (vibe #3); provider IP allowlist where the provider publishes ranges |

## 2. Put a WAF in front, through the hosting provider

### Provider options

| Host | WAF and edge features | Notes |
|------|-----------------------|-------|
| **Vercel** | Vercel Firewall on all plans: automatic DDoS mitigation, custom rules (log, deny, challenge, bypass, rate limit), WAF rate limiting, managed rulesets (OWASP, bots, AI bots), IP blocking, persistent actions, Attack Mode | The number of custom rules depends on the plan. Configurable in the dashboard, the REST API and the `vercel firewall` CLI. Rate Limiting SDK for limits defined in code |
| **Cloudflare** (in front of anything, incl. self-hosted) | Proxy + unmetered DDoS mitigation, custom rules, rate limiting rules, managed rules (Free plan gets the Free Managed Ruleset only), managed challenge, Under Attack mode, custom lists | Rate-limit counters are kept per data center. The number of rate limiting rules and the available counting keys depend on plan; Advanced Rate Limiting is an Enterprise add-on. Check the documented execution order of custom rules, rate limiting and managed rules |
| **AWS** (CloudFront / ALB / API Gateway) | AWS WAF: managed rule groups, rate-based rules (IP by default, or custom/composite keys such as header, cookie, URI, query), Challenge (JS proof of work) and CAPTCHA actions; Shield Standard; Shield Advanced and the L7 anti-DDoS managed rule group cost extra | Rate-based rule limits can be as low as 10 per window. Rules are per web ACL instance |
| **Self-hosted** (VPS, Coolify, OCI, Docker) | Put Cloudflare (or the cloud's own WAF, e.g. OCI WAF, if you're already on that cloud) in front | Origin lockdown (below) is mandatory here, because the server's IP is otherwise public |
| **Supabase / Firebase called directly from the client** | Your WAF never sees this traffic | Protection is the provider's own limits plus RLS / rules (vibe #1–2), Firebase App Check, auth rate limits. Move abuse-prone operations (AI, email, payments) behind your own `api.` host so the WAF covers them |

### Origin lockdown (a WAF that can be bypassed isn't a WAF)
- Allow inbound 80/443 on the origin **only** from the edge: the provider's published IP ranges in the firewall / security group, or a tunnel (e.g. `cloudflared`) with no public port at all, or authenticated origin pulls (mTLS from edge to origin).
- Keep the origin IP secret: no unproxied DNS records pointing at it (check old subdomains, `mail.`, `ftp.`, `dev.`), no outbound email from the same IP, no origin IP in error pages or headers. If it has ever been public, **change it** after lockdown.
- Platform-hosted functions (Vercel, Netlify) are already behind the platform edge. Still check that any separate backend they call is locked down.
- Test it: `curl -sk --resolve api.example.com:443:<origin-ip> https://api.example.com/health` from outside must fail.

### Rollout: log first, then block
1. Inventory hostnames and paths from the TRD API contract; assign each to `www` / `api` / `hooks`.
2. Turn on the managed ruleset in **log** mode for at least a few days of real or staging traffic.
3. Run the security-self-test ZAP baseline through the edge on staging. The WAF logs should show hits for its attack payloads; any obvious category with no hits is a gap.
4. Review false positives (rich text editors, JSON bodies with SQL-like words, file uploads). Add narrow skips per path, never global skips.
5. Switch to **block**. Add custom rules:
   - Block scanner paths the app doesn't use (`/wp-admin`, `/.env`, `/.git`, `/phpmyadmin`, `/vendor/phpunit`).
   - Allow only the methods each path uses; cap request body size per path.
   - Geo / ASN rules only for a business reason (Owner decision in the TRD decision log).
6. Add edge rate-limit rules (section 3).
7. Keep the configuration in code (Terraform or the provider CLI/API) under version control. Dashboard-only changes get exported back into the repo.

## 3. Adaptive rate limiting and IP anomaly escalation

Two layers, with different jobs:

| Layer | Keyed by | Job | Precision |
|-------|----------|-----|-----------|
| Edge (WAF rate rules, blocklists) | IP, path, sometimes header/cookie | Absorb floods cheaply before they reach the origin | Coarse; counters may be per edge location |
| App (vibe #5 limiter + anomaly scoring) | User ID / device first, IP second | Per-user fairness, behavior scoring, escalation decisions | Exact; shared store (Redis / DB) |

The app layer decides; the edge enforces the decision cheaply by receiving blocks with an expiry.

### Edge baseline rules (start here, tune from logs)

| Rule | Scope | Starting threshold | Action |
|------|-------|--------------------|--------|
| Auth burst | `POST /login`, `/otp`, `/reset` per IP | 5–10 / minute | 429 (api) or managed challenge (www) |
| Expensive endpoints | AI, export, email/SMS paths per IP | per TRD class | 429 |
| Global ceiling | all paths per IP | well above the highest legit client (measure first) | block for 10 min |
| Error-driven | IPs producing many 401/403/404 (where the provider can match origin response codes) | e.g. 30 / minute | block for 10 min |
| Signup abuse | signup per IP | a few per hour | challenge (www) / 429 (api) |

### Anomaly scoring and the escalation ladder

Each client key accumulates points from signals; points decay over time; the level decides the response.

**Keys**
- Unauthenticated: IPv4 /32, IPv6 /64 (a single user often owns a whole /64).
- Authenticated: user ID (+ device attestation ID where available) is primary; IP is secondary with lower weight. Carrier-grade NAT, corporate proxies, mobile carriers and privacy relays put many real users behind one IP, so IP-only bans cause collateral damage.
- Read the client IP **only** from the header your edge sets and overwrites (`CF-Connecting-IP`, the platform's documented forwarded header), and only when the request came through the edge (origin lockdown guarantees this). Otherwise the scorer sees every request as coming from a handful of CDN IPs and bans the CDN.

**Signals (starting weights; tune from logs)**

| Signal | Points |
|--------|--------|
| Failed login / OTP / reset | +3 |
| Same IP failing logins for ≥ 5 distinct accounts in 10 min (credential stuffing) | +25 |
| 401 | +1 |
| 403 | +2 |
| 404 on a scanner path, or a WAF managed-rule hit forwarded to the app | +10 |
| 400 validation failure | +1 |
| 429 received and the client keeps sending | +2 per request |
| Request rate above 3× the key's own baseline, per minute | +5 |
| Many signups from one key | +10 each beyond the first few |

**Decay:** score halves after every 30 minutes without new points.

**Ladder**

| Level | Score | Response | Duration |
|-------|-------|----------|----------|
| L0 Normal | < 10 | Normal per-user limits | — |
| L1 Watch | 10–29 | Log and alert if many keys reach it at once | — |
| L2 Throttle | 30–59 | Reduced bucket (e.g. 25% of normal), 429 + `Retry-After` | 15 min |
| L3 Challenge | 60–79 | `www`: managed challenge via edge rule. `api`: tighter throttle (no challenge) | 30 min |
| L4 Temporary block | 80–99, or repeated L3 | 403 at the edge via blocklist with expiry | 15 min → 1 h → 6 h → 24 h on each repeat within 24 h |
| L5 Ban | ≥ 100, or three L4s in 7 days | Edge blocklist, human review, auto-expire | 7–30 days |

**Guardrails**
- **Dry run first:** run the scorer for one to two weeks recording what it *would* do, before it enforces anything.
- Allowlist: uptime monitors, your own scanners (staging only), payment/webhook provider ranges, office IPs if fixed.
- Never ban by a header the client controls; never ban edge/CDN ranges; cap the number of active bans and alert when the cap is near (it usually means a misconfiguration).
- One kill switch disables enforcement (scoring continues).
- Every level change is written to the audit log (vibe #7) with key, score, signals and expiry; L4+ raises an alert (vibe #9).
- Users who hit L2+ see a clear state with a request ID and a way to contact support (ui-states #3; orchestrator interactions 14 and 26). Authenticated users who are blocked are not signed out.

**Shape of the app-side scorer** (TypeScript + Redis; the same structure works as Vapor or FastAPI middleware):

```ts
import type { Redis } from "ioredis";

type Level = 0 | 1 | 2 | 3 | 4 | 5;
const thresholds: [number, Level][] = [[100, 5], [80, 4], [60, 3], [30, 2], [10, 1]];
const halfLifeSeconds = 1800;
const blockSteps = [900, 3600, 21600, 86400];

export interface EdgeBlocklist {
  block(key: string, ttlSeconds: number, reason: string): Promise<void>;
}

export class AnomalyScorer {
  constructor(private redis: Redis, private edge: EdgeBlocklist, private enforce: boolean) {}

  async add(key: string, points: number, signal: string): Promise<Level> {
    const now = Date.now() / 1000;
    const k = `anom:${key}`;
    const [score = "0", at = String(now)] = await this.redis.hmget(k, "score", "at");
    const decayed = Number(score) * Math.pow(0.5, (now - Number(at)) / halfLifeSeconds);
    const next = decayed + points;
    await this.redis.multi().hset(k, "score", next, "at", now).expire(k, 7 * 86400).exec();
    const level = thresholds.find(([t]) => next >= t)?.[1] ?? 0;
    await audit({ key, signal, points, score: next, level, enforced: this.enforce });
    if (this.enforce && level >= 4) await this.blockAtEdge(key, level, signal);
    return level;
  }

  private async blockAtEdge(key: string, level: Level, signal: string) {
    const strikes = await this.redis.incr(`anom:strikes:${key}`);
    await this.redis.expire(`anom:strikes:${key}`, 86400);
    const ttl = level === 5 ? 7 * 86400 : blockSteps[Math.min(strikes - 1, blockSteps.length - 1)];
    await this.edge.block(key, ttl, signal);
  }
}

declare function audit(entry: Record<string, unknown>): Promise<void>;
```

`EdgeBlocklist` wraps the provider: a Cloudflare custom list or rule, an AWS WAF IP set, or the Vercel Firewall IP-block API. Removals happen by expiry, so a crashed job can't leave permanent bans; if the provider has no expiry, run a sweeper and alert when it fails.

**Verify on staging:** a script that sends failed logins from a test IP should move it through L2 → L3 → L4; waiting should decay it; an allowlisted IP should never escalate; an authenticated test user behind the same IP as an attacker should not be blocked.

## 4. DDoS response plan (`docs/ops/ddos-runbook.md`)

```markdown
# DDoS Runbook: <product>
Owner: <name>   Backup: <name>   Last drill: <date>

## Contacts
Incident lead, comms, provider support / escalation path (plan tier, support URL, phone if any), status page admin.

## Detection
| Signal | Source | Threshold |
| Requests/s vs 7-day baseline | edge analytics | > 5× for 5 min |
| Origin 5xx rate | error tracking / uptime | > 2% for 5 min |
| p95 latency | APM / uptime | > 3× baseline |
| Edge mitigation events | provider alerts | any L7 auto-mitigation |
| Spend rate | billing alerts | > daily budget |

## Severity
SEV1: users can't use the core job. SEV2: degraded or one feature down. SEV3: attack absorbed, no user impact.

## Pre-built mitigations (created in advance, disabled, tested on staging)
- [ ] Attack Mode / Under Attack mode / challenge-everything rule for `www` (one switch)
- [ ] Emergency rate rules per hostname at tighter thresholds
- [ ] Geo / ASN block templates (Owner decision before use)
- [ ] Cache-everything / serve-stale rule for public pages
- [ ] Static maintenance page served by the edge
- [ ] Feature kill switches: AI endpoints, signup, search, exports, email/SMS sends
- [ ] Read-only mode
- [ ] Autoscaling maximums and spend caps (ADR on cap-vs-availability)

## Decision tree
1. Confirm: real attack or traffic spike / bad deploy? Check edge analytics, recent deploys, marketing events.
2. Classify and act:
   - Volumetric L3/L4: the provider absorbs it. Verify the origin isn't being hit directly; if it is, the origin IP leaked → lockdown + new origin IP.
   - L7 HTTP flood on `www`: enable attack/challenge mode, tighten rate rules by path + IP, cache public pages.
   - L7 flood on `api`: tighter rate rules and blocks (no challenges), kill switches on expensive endpoints, bootstrap/cached reads only.
   - One expensive endpoint targeted: kill switch for it, tighten its limit, check spend.
   - Credential stuffing: tighten auth limits, challenge on `www`, step-up / MFA, check accounts for takeover, notify affected users (data-protection incident plan).
   - Denial of wallet (cost spike without outage): cap autoscaling, pause the costly feature, check spend caps.
3. Communicate: status page within 15 min for SEV1/2; in-app banner (ui-states #3/#4 pattern); support macro.
4. Recover: relax one mitigation at a time, watch 30–60 min between steps.
5. Preserve evidence: edge logs, WAF events, app logs for the window (retention per data-protection).
6. Postmortem within 5 working days: timeline, what detected it, what worked, rule changes to make permanent.

## Client behaviour (so our own apps don't make it worse)
Exponential backoff with jitter; honour `Retry-After`; circuit breaker after repeated 5xx/429; no tight retry loops on launch (optimistic-app-launch).

## Drills
Quarterly tabletop walk-through of this runbook. Load or attack simulation only on staging, only within the provider's published testing policy, and never against third-party services.
```

## 5. Phase 5 checklist

- [ ] Every first-party hostname is behind the edge; hostnames split into `www` / `api` / `hooks`
- [ ] Origin accepts traffic only from the edge (tested with `--resolve` from outside); origin IP never exposed or rotated after exposure
- [ ] Managed ruleset in block mode after a logged tuning period; skips are per path with reasons
- [ ] No browser challenges on `api` or `hooks`; webhooks verified by signature
- [ ] Edge rate rules per TRD rate-limit class; app per-user limits (vibe #5) in a shared store
- [ ] Anomaly scorer ran in dry-run, then enforced; escalation verified on staging; allowlists and kill switch exist
- [ ] Client IP read only from the edge's header
- [ ] Edge configuration in version control
- [ ] DDoS runbook with named owner, pre-built mitigations tested on staging, contacts current
- [ ] WAF/edge logs and the WAF vendor listed in the data inventory and vendor map
- [ ] Pinning updated for the edge certificate before cutover (orchestrator interaction 17)
