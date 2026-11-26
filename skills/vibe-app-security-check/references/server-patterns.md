# Server patterns: auth, secrets, rate limits

Contents: auth on every handler, keeping secrets on the server, rate limiting, mobile and Swift.

## Auth on every handler
Deny by default, take the user ID from the verified session, and put the owner in the query so someone else's ID returns nothing.

Next.js route handler:
```ts
export async function GET(_req: Request, { params }: { params: Promise<{ id: string }> }) {
  const user = await getVerifiedUser();
  if (!user) return new Response("Unauthorized", { status: 401 });

  const { id } = await params;
  const invoice = await db.invoice.findFirst({ where: { id, userId: user.id } });
  if (!invoice) return new Response("Not found", { status: 404 });
  return Response.json(invoice);
}
```
Server actions are public HTTP endpoints too. Check at the top of each one:
```ts
"use server";
export async function deleteNote(id: string) {
  const user = await getVerifiedUser();
  if (!user) throw new Error("Unauthorized");
  await db.note.deleteMany({ where: { id, userId: user.id } });
}
```
`middleware.ts` (renamed `proxy.ts` in Next.js 16) is fine for redirects and session refresh, but never the only gate.

Express: mount auth on the whole prefix, then open specific public routes deliberately:
```js
app.set("trust proxy", 1);
app.use("/api", requireAuth);
```

FastAPI: put the dependency on the router so a new route cannot forget it:
```python
router = APIRouter(prefix="/api", dependencies=[Depends(get_current_user)])
```

SPA with no server of its own (Vite or Create React App plus a hosted database): the database rules are the gate. Route guards in React are cosmetic.

Webhooks: verify the provider's signature before acting (for Stripe, `stripe.webhooks.constructEvent(rawBody, signature, secret)`). Unverified webhooks let anyone mark an order paid.

## Keeping secrets on the server
Which prefixes publish a value to the browser:

- Next.js: `NEXT_PUBLIC_*`, and anything in the `env` block of `next.config.js`. `import "server-only"` at the top of a server module makes the build fail if client code imports it.
- Vite: every `VITE_*` variable.
- Create React App: `REACT_APP_*`. Expo: `EXPO_PUBLIC_*`. SvelteKit and Astro: `PUBLIC_*`. Nuxt: `runtimeConfig.public`.

Pattern for calling a paid API: the browser calls your endpoint, the endpoint authenticates and rate limits, then calls the provider with a key from a server env var. Where the endpoint lives for a SPA: a Vercel or Netlify function, a Supabase edge function, a Cloudflare Worker, or a small backend.

Housekeeping: `.env*` in `.gitignore`, `.env.example` with names only, a secret scanner such as gitleaks in pre-commit or CI, and GitHub's secret scanning and push protection switched on. A leaked key gets rotated, not just deleted.

## Rate limiting
What to limit: AI calls, image generation, email and SMS, login, signup, OTP, password reset, heavy exports and searches, anything that costs money or sends a message.

Serverless-friendly limiter (Upstash Redis), keyed by user ID, after the auth check:
```ts
import { Ratelimit } from "@upstash/ratelimit";
import { Redis } from "@upstash/redis";

const limiter = new Ratelimit({
  redis: Redis.fromEnv(),
  limiter: Ratelimit.slidingWindow(10, "1 m"),
  prefix: "chat",
});

export async function POST(req: Request) {
  const user = await getVerifiedUser();
  if (!user) return new Response("Unauthorized", { status: 401 });

  const { success, reset } = await limiter.limit(user.id);
  if (!success) {
    return new Response("Too many requests", {
      status: 429,
      headers: { "Retry-After": String(Math.max(1, Math.ceil((reset - Date.now()) / 1000))) },
    });
  }

  const { prompt } = await req.json();
  if (typeof prompt !== "string" || prompt.length > 4000) {
    return new Response("Bad request", { status: 400 });
  }
  // call the provider with max_tokens capped, using the key from process.env
}
```

Express:
```js
import rateLimit from "express-rate-limit";
app.use("/api/chat", rateLimit({ windowMs: 60_000, limit: 10, standardHeaders: true }));
```
The default store is per process. With more than one instance, use a shared store such as `rate-limit-redis`.

FastAPI with slowapi:
```python
limiter = Limiter(key_func=get_remote_address)
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

@router.post("/chat")
@limiter.limit("10/minute")
async def chat(request: Request, user=Depends(get_current_user)): ...
```
Swap `get_remote_address` for a function that returns the user ID once auth runs.

Rules of thumb:
- A `Map` or a plain variable in server memory is not a rate limiter on serverless hosts: counters vanish on cold starts and are not shared across instances.
- Behind a proxy or CDN, read the client IP from the header your host overwrites (for example `CF-Connecting-IP` on Cloudflare), and set Express `trust proxy` to the number of proxies in front of you. A raw `X-Forwarded-For` from the request can be forged.
- Count cost, not just requests: cap input length, `max_tokens`, and history length, and keep a per-user daily token or credit quota in the database for paid features.
- Set a monthly budget and alert in the provider's console, so the worst case is a number you chose.
- Auth endpoints need their own limits (login, OTP, password reset). Supabase Auth has configurable limits for its own endpoints; they do not cover yours.
- Platform firewalls (Vercel, Cloudflare) can add a rule-based limit in front of the app. That is a good extra layer, not a replacement for per-user limits.

## Mobile and Swift
Anything in an app bundle (Swift source, `Info.plist`, `.xcconfig`, JSON, Kotlin, Dart) can be pulled out with `strings` or a decompiler. Treat it as public: no secret keys, no service-role keys. The app calls your server; your server holds the keys. Firebase's `GoogleService-Info.plist` is public config, so the rules and App Check do the protecting.

Apple's App Attest (`DCAppAttestService`) and Android's Play Integrity let your server check that a request comes from a genuine install of your app. They cut scripted abuse but do not replace per-user limits.

Server-side Swift (Vapor, Hummingbird): group routes under an authenticating middleware, and add a rate-limit middleware backed by Redis or the database.
