---
name: "pre-launch-icp-research"
description: "Before building a new product or app, derive the ideal customer profile from the builder's own skills, plan community research and write a positioning doc. Use when starting a product idea, before scaffolding code."
---

# Pre-Launch ICP Research

This skill runs three phases before any product code is written. Each phase writes a file that the next phase reads:

1. `icp.md`: the ideal customer profile (ICP), derived from the builder's real advantages.
2. `community-research-plan.md` and `community-notes.md`: where those customers gather, and what to study there.
3. `positioning.md`: who you serve, what you deliver and how you're different. Landing pages, content and sales material all build on it.

The core rule: the market is chosen to fit the builder's advantages. The skill never picks a market because it sounds profitable and then looks for reasons the builder fits it.

## When to use

- The user is starting a new product, app, SaaS, community or course, and no target customer is written down yet.
- The user asks "who should I build this for", "who is my audience" or "how do I position this".
- A coding task is about to scaffold a new product with no `positioning.md` or equivalent in the repo.

Skip it when the product already has validated paying customers. Also skip it when the work is internal tooling or a client project where the customer is fixed.

## Ground rules

- **Plan before acting.** Show the interview questions and the planned outputs first, and get the user's agreement.
- **No invented evidence.** Every community, program, competitor, price or member count must come from a source retrieved in this session, cited with its URL and the date it was checked. If it can't be verified, write `UNVERIFIED` rather than guessing.
- **The agent can't do the inside research.** It can't join paid communities or read gated content. Phase 2 prepares the user to do that research and organizes what they bring back. Never fill `community-notes.md` with imagined observations.
- **Surface trade-offs and weak fits plainly.** If the builder's advantages don't match any viable segment well, say so. Don't hand back a flattering ICP.
- Write all files to `docs/product/` in the repo, or to the working directory if there's no repo. Ask before overwriting existing files.

## Phase 1: Build the ICP from the builder's skill set

### 1.1 Interview

Ask these questions, a few at a time. Don't proceed until every question marked (required) has a concrete answer. Push back on vague answers such as "I'm good with people".

1. (required) What have you done professionally for the last 5–10 years? Include roles, industries and the scale you worked at.
2. (required) What can you do faster or better than most people in your field? Give a specific example.
3. (required) Which problems have people repeatedly asked you to solve, or paid you to solve?
4. What do you have access to that others don't, such as networks, data, licences, tools, languages or regions?
5. What do you already have an audience or credibility with, if anything? Include size and platform.
6. (required) Which customers or work would you refuse, and why?
7. (required) What constraints apply: time per week, budget, solo or team, and target time to first revenue?
8. What product idea do you have now, if any? Record it, but don't let it steer the analysis.

### 1.2 Extract advantages

Turn the answers into a list of **unfair advantages**. Each one must be specific, evidenced by something the user said, and hard for a generic competitor to copy. Drop anything that fails all three tests.

### 1.3 Map advantages to segments

- Propose 3–5 candidate segments where those advantages matter most. A segment is a specific group with a specific problem, for example "independent physio clinics with 2–10 staff that struggle with appointment no-shows". "Small businesses" is not a segment.
- Use web search to check each segment: does it exist, can it be reached, does it already spend money on the problem, and how crowded is it? Cite the sources.
- Score each segment from 1 to 5 on the criteria below and show the table.

| Segment | Advantage fit | Pain severity | Willingness to pay | Reachability | Competition (5 = sparse) | Constraint fit | Total |
|---------|---------------|---------------|--------------------|--------------|--------------------------|----------------|-------|

- If the user's current idea (question 8) scores poorly, say so directly and explain why.
- Ask the user to choose one primary segment. Their choice is final, even if it isn't the top score, but record the reason.

### 1.4 Write `icp.md`

```markdown
# Ideal Customer Profile

## Builder advantages
- <advantage> (evidence: <what the user said>)

## Primary segment
<one sentence>

## Who they are
Role, company or life stage, size, location, tools they already use.

## Core problem
What hurts, how often, what it costs them, and what they do about it today.

## Why us
Which advantages map to this problem, and why a generic competitor can't easily match them.

## Where they gather
Filled in during Phase 2.

## Disqualifiers
Who looks like a fit but isn't.

## Segments considered and rejected
<segment>: <reason>

## Open assumptions to validate
- <assumption>
```

## Phase 2: Research the communities where customers already gather

### 2.1 Find communities and programs

Use web search to find 5–10 communities, programs, courses, newsletters or forums that either:

- already serve the primary segment, or
- model what the user wants to build, such as a similar community, product or program.

Record each one in `community-research-plan.md` with:

| Name | URL | Type | Free or paid (price) | Size signal | Why it's relevant | Verified on |
|------|-----|------|----------------------|-------------|-------------------|-------------|

- Mark any community you couldn't confirm is active, for example no posts or updates in the last 90 days.
- Recommend 2–3 to join first, and justify the cost against the user's budget.

### 2.2 Write the pre-join brief

For each recommended community, add a brief to `community-research-plan.md`. It tells the user what to look for and how to behave inside:

- **Behaviour:** learn, don't pitch. No selling, no DMs to members about the user's product, and follow the community's rules.
- **What to document:**
  - Offer structure: tiers, pricing, onboarding flow, course or module structure.
  - Content: formats, cadence, and which posts get the most engagement.
  - Member language: the exact words members use to describe their problems. Quote them; these phrases feed `positioning.md`.
  - Recurring complaints, unanswered questions and churn signals.
  - What the organisers do well that's worth adopting.
  - Where you would do it differently, and why.
- **Privacy:** don't copy members' names, identities or private posts into notes. Paraphrase or anonymise.

### 2.3 Create `community-notes.md`

Create an empty template with one section per community, using the headings from the brief, plus a final section called **Cross-community patterns**. Then stop and tell the user that Phase 3 runs once they've filled it in.

## Phase 3: Turn the research into the product blueprint

### 3.1 Readiness gate

Before writing `positioning.md`, check that:

- `icp.md` exists and has a chosen primary segment.
- `community-notes.md` has real observations for at least 2 communities, including member-language quotes and at least one "would do differently" point.

If either check fails, stop and say exactly what's missing. Don't write positioning from assumptions; that defeats the whole skill. Continue only if the user explicitly accepts a draft marked `DRAFT – NOT RESEARCH-BACKED` at the top.

### 3.2 Write `positioning.md`

```markdown
# Positioning

## Who we serve
<primary segment, one sentence>

## The problem, in their words
- "<member-language quote>" (source: <community>)

## What we deliver
The outcome, not the feature list.

## How we're different
| Them | Us | Why it matters to the customer |
|------|----|--------------------------------|

## Where we compete, and where we don't
Channels and price band we'll play in, and what we deliberately won't do.

## Why our experience matters
Advantages from icp.md, written as proof points.

## One-line positioning statement
For <segment> who <problem>, <product> is a <category> that <key outcome>. Unlike <alternative>, we <differentiator>.

## Messaging pillars
3 pillars, each with one supporting proof point.

## Implications for the product
- Must-have for v1: <tied to a problem above>
- Explicitly out of scope for v1: <feature> (reason)

## Assumptions still unvalidated
- <assumption>: how to test it
```

### 3.3 Hand off

- Summarise the positioning statement and the v1 must-haves in the reply.
- Tell the user that later work should read `positioning.md`: landing-page copy, onboarding text, content plans, sales scripts and feature prioritisation.
- If a product backlog exists, flag any backlog items that don't trace back to a problem in `positioning.md`.

## Trade-offs to surface

| Trade-off | Effect | Mitigation |
|-----------|--------|------------|
| Self-reported advantages | The user may overrate or underrate themselves | Require evidence per advantage, and test against past paid work |
| Web data goes stale | Community size and pricing change | Date every entry and re-verify before decisions |
| Paid community cost | Real money spent on research | Cap it at the user's stated budget and start with the most relevant 2 |
| Small sample | 2–3 communities may not represent the whole segment | List as an assumption and validate with customer interviews |
| Copying incumbents | Positioning drifts towards "same but cheaper" | Require the "would do differently" section, backed by evidence |
| Analysis paralysis | Research replaces shipping | Time-box: Phase 1 in one session, Phase 2 in 1–2 weeks of membership |

## Verification checklist

- [ ] Every advantage in `icp.md` cites something the user actually said
- [ ] The segment is specific enough to name 10 real people or companies in it
- [ ] Every community or competitor has a URL and a verified-on date, or is marked `UNVERIFIED`
- [ ] `community-notes.md` contains only the user's observations, none invented by the agent
- [ ] No member names or private posts copied into the notes
- [ ] `positioning.md` quotes real member language, with its source
- [ ] Each v1 must-have traces back to a stated customer problem
- [ ] Weak fits and rejected segments are recorded with reasons, not silently dropped