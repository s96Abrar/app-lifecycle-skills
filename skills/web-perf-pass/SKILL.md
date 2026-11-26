---
name: "web-perf-pass"
description: "Use when a website or web app is slow and the user wants a full performance pass: measure, find bottlenecks, apply frontend/backend/database fixes, and verify gains."
---

# Web Performance Pass

A measured, end-to-end speed-up of a web project. The aim is to make the site faster without changing what it does. Apply a fix only when the evidence shows it's needed and the stack supports it. Skip the rest and say why.

## Phase 0 — Recon (no edits)

1. Detect the stack: framework (Next, Vite/React, Vue, SvelteKit, Astro, plain HTML), bundler, server runtime, ORM/DB, hosting (Vercel, Netlify, Docker, VPS), and package manager.
2. Find out how to build, run, and test the project. Confirm it builds and the tests pass **before** any change. If it already fails, stop and report that.
3. Create a branch, or note the git state, so every change can be reverted.

## Phase 1 — Baseline measurement

Record the numbers before changing anything:
- **Lighthouse** (mobile + desktop) on the key pages: `npx lighthouse <url> --output=json --output-path=./perf/baseline-<page>.json --chrome-flags="--headless"`. Record Performance score, LCP, CLS, INP/TBT, FCP, and Speed Index.
- **Bundle size**: build output and any analyzer the bundler offers (`vite-bundle-visualizer`, `@next/bundle-analyzer`, `source-map-explorer`).
- **Assets**: list the images over 200 KB and fonts with their formats.
- **Backend**: time the slowest API routes. Turn on query logging (ORM debug or DB slow-query log) and capture the query counts per request.
- **Dependencies**: `npx depcheck` (or the equivalent) for unused packages.

Save the results to `perf/BASELINE.md`.

## Phase 2 — Triage plan

Map each finding to a checklist item. Mark every item **APPLY**, **SKIP (n/a)**, or **SKIP (not worth it)**, with a one-line reason. Rank the APPLY items by expected impact ÷ risk. Show the plan to the user before Phase 3 unless they said to proceed without asking.

### Checklist

**Frontend assets**
- Compress and convert images (WebP/AVIF, responsive `srcset`, explicit width and height to prevent CLS)
- Lazy-load below-the-fold images and iframes (`loading="lazy"`), but never the LCP image. Give the LCP image `fetchpriority="high"`.
- Minify JS/CSS (check the production build already does this before adding tooling)
- Defer or async non-critical scripts, and load third-party scripts after interaction or idle
- Font loading: `font-display: swap`, subsetting, preload the primary font

**Bundling**
- Code splitting: route-level splits and dynamic `import()` for heavy, rarely used components
- Remove unused dependencies and swap heavy libraries for lighter ones (moment→date-fns/Temporal, lodash→per-method imports)
- Tree-shaking check: no barrel-file imports that pull in whole libraries

**Rendering / UI**
- Cut unnecessary re-renders: profile first, then memoize, stabilize props and callbacks, and split context
- Debounce or throttle input, scroll, and resize handlers
- Paginate or virtualize large lists
- Loading skeletons for async content, sized to match the final layout (no CLS)

**Network / caching**
- CDN for static assets with long-lived immutable cache headers on hashed files
- Compression (Brotli/gzip) for HTML, JS, CSS, and JSON responses
- Client-side API caching (SWR/React Query/`Cache-Control`) and HTTP caching with ETags
- Server-side caching of expensive responses (in-memory/Redis), with explicit invalidation rules
- Memoize expensive computed results with a bounded size

**Backend / database**
- Fix N+1 queries (eager loading, `include`/`select_related`, DataLoader batching)
- Add indexes for the WHERE/JOIN/ORDER BY columns seen in slow queries. Verify each with `EXPLAIN`.
- Connection pooling (and a serverless-safe pooler such as PgBouncer or Prisma Accelerate for serverless deployments)
- Smaller API payloads: select only the needed fields, paginate, and compress

**Infrastructure** (only if the measurements justify it)
- Load balancer or horizontal scaling: only when one instance is CPU- or connection-saturated under real load. For a typical small site this is **SKIP (n/a)**. Say so rather than adding infrastructure the site doesn't need.

## Phase 3 — Apply in small batches

- One category per batch. After each batch: build, run the tests, load the key pages, and check the console for errors.
- If a batch breaks something or makes a metric worse, revert it and record why.
- Don't change behavior, visuals, or API contracts. Flag any fix that would require such a change and ask first.
- DB changes (indexes, schema) go into migrations, never ad-hoc SQL against production.

## Phase 4 — Verify

1. Rerun the exact Phase 1 measurements and save them to `perf/AFTER.md`.
2. Produce a before/after table: Lighthouse scores, LCP/CLS/INP/TBT, bundle KB, total image KB, p50/p95 API latency, and queries per request.
3. Spot-check the visuals on mobile and desktop widths.
4. A result counts as a win only if it was measured. Don't claim improvements you didn't measure.

## Phase 5 — Report

Report in short sections:
- **Results**: the before/after table.
- **Applied**: each fix, with the file(s) it touched.
- **Skipped**: each skipped item and the reason.
- **Trade-offs and risks**: cache staleness windows, invalidation rules, new infrastructure, and anything the user must configure (CDN, env vars, Redis).
- **Next steps**: what remains, ranked by impact.

## Rules

- Measure before and after. No speculative optimization.
- "Make no mistakes" means verification gates, not confidence: the build passes, the tests pass, no console errors, and the visuals don't change.
- Prefer platform and framework features (Next `<Image>`, Vite code splitting, native lazy loading) over new dependencies.
- Keep code comments to a minimum, and surface platform or framework bugs explicitly instead of quietly working around them.