---
name: ui-states-audit
description: Audit or design the 10 "non-happy-path" UI states (empty, loading, error, offline, slow network, no search results, permission denied, session expired, form validation, success) against the official guidelines of any platform - Apple HIG (iOS, iPadOS, macOS), Android Material 3, web/WCAG, Windows Fluent. Use whenever the user asks to review, check, audit or design screens, flows, components or UI code for edge cases, UX completeness, "what happens when...", empty states, error handling, skeleton/loading UI, offline behavior, permission prompts, session timeouts or form validation, or says "check this against the HIG / Material / guidelines" - even if they never list the states. Also use when reviewing SwiftUI, UIKit, Compose, React or other UI code for missing states.
---

# UI States Audit

Most UI is designed for the moment when everything works. Users judge an app by the other moments: nothing there yet, the network drops, the session dies mid-form. This skill checks a screen, flow, or codebase against ten of those moments and maps each one to the target platform's own guidelines.

Goal: find missing or weak states, rank them by user impact, and propose concrete fixes that follow platform conventions instead of generic advice.

## Workflow

1. **Identify the platform and OS floor.** Ask only if it cannot be inferred from the code or screenshots. Load the matching file from `references/`:
   - Apple (iOS, iPadOS, macOS, visionOS) -> `references/apple.md`
   - Android / Material 3 -> `references/android.md`
   - Web / PWA / WCAG -> `references/web.md`
   - Windows, cross-platform, or anything else -> `references/other.md`
   Platform APIs change by OS version. Note the minimum OS and flag any recommended API that needs a newer one, with the fallback.
2. **Inventory what is in scope.** List the screens, flows, or components. For code, list which states each one actually handles (loading flag, error property, empty branch, and so on).
3. **Run the ten checks below** on each item. Mark each as `Pass`, `Weak`, `Missing`, or `N/A` (with a reason - a static settings screen has no search).
4. **Verify against current guidelines when stakes are high.** Guidelines and APIs evolve. If a claim matters (a deprecation, a new component, a required string), check the official source with web search rather than relying on memory.
5. **Report** using the output format at the bottom.

## The ten checks

Each check has a principle, what good looks like, and red flags. Judge the intent, not just the presence of a state: a spinner that never times out is "Missing" a loading state in practice.

### 1. Empty state - what does the screen say before there is any data?
Good: explains what will live here and why it is empty, offers one clear primary action, distinguishes "first use" from "cleared everything" and from "filtered to nothing".
Red flags: blank list, header with no body, "No data", a table with only column titles.

### 2. Loading state - make the wait feel short
Good: layout-shaped placeholders (skeletons) or progressive content instead of a blank screen; no spinner for sub-second work; stable layout so nothing jumps when data lands; cached content shown first when available.
Red flags: full-screen blocking spinner for partial data, layout shift on arrival, spinner with no way out.

### 3. Error state - say what went wrong and how to fix it
Good: plain language, the cause when known, one recovery action (Retry, Edit, Open Settings), scoped to the failed part of the UI, technical detail available but hidden. Blocking errors interrupt; recoverable ones stay inline.
Red flags: "Something went wrong", raw error codes or exception text, error shown only as a log, an alert whose only button is "OK" when retry is possible, blame-the-user wording.

### 4. No internet - never leave them staring at a blank screen
Good: detects connectivity loss, keeps showing cached or local content, says offline clearly but quietly, queues user actions where safe, recovers automatically when the connection returns.
Red flags: blank screen or endless spinner offline, a connectivity pre-check used as a gate instead of handling the real request failure, lost writes, no recovery without relaunch.

### 5. Slow network - show progress, not a frozen spinner
Good: determinate progress when size is known, a message after a threshold ("Still working..."), a cancel option, sensible timeouts, resumable or background transfers for large work.
Red flags: indefinite spinner with no timeout, no cancel, UI that looks identical at 2 seconds and 2 minutes, retries that duplicate non-idempotent actions.

### 6. No search results - suggest something instead of a dead end
Good: echoes the query, offers fixes (check spelling, broaden, clear filters), suggests recent or popular alternatives, keeps the search field editable and focused.
Red flags: "No results" alone, filters hidden so the user cannot tell why it is empty, results that vanish while typing.

### 7. Permission denied - explain why and give a way back
Good: asks in context at the moment of need (not on launch), uses a specific purpose message, degrades gracefully when denied, and after a denial explains the benefit and deep-links to the system settings. Handles partial grants (limited photos, approximate location).
Red flags: prompt on first launch, vague purpose text, a feature that silently does nothing when denied, telling the user to "enable it in settings" with no route there, re-prompting that the OS will ignore.

### 8. Session expired - save their work before you lock them out
Good: refreshes tokens silently first, never discards in-progress input, re-authenticates in place (sheet or overlay) and resumes the exact context, explains the interruption in one sentence, shares a single refresh across concurrent failed requests.
Red flags: hard redirect to a login screen that loses a half-written form, a 401 surfaced as a generic error, several parallel refresh attempts racing.

### 9. Form validation - flag the mistake right where it happens
Good: message adjacent to the field, specific and actionable ("Use at least 8 characters"), validated on blur or submit rather than on every keystroke, input preserved, focus moved to the first error, errors announced to assistive tech, not conveyed by color alone, correct keyboard and autofill hints.
Red flags: a single alert listing errors, error summary far from the fields, clearing the field on error, disabled submit button with no explanation.

### 10. Success state - confirm it, celebrate it, then show what is next
Good: confirmation proportional to the action (inline or subtle for routine, richer for milestones), a clear next step, undo where reversible, haptics or motion that respect reduced-motion settings, announced to assistive tech.
Red flags: modal "Success!" alert for routine saves, no confirmation at all, dead-end screen, celebration that blocks the next task.

## Cross-cutting checks

Apply these inside every state above:
- **Accessibility**: state changes are announced, focus lands somewhere sensible, nothing relies on color alone, text scales.
- **Localization**: messages are full sentences in string tables, not concatenated fragments.
- **Tone**: calm, specific, never blaming. One idea per message.
- **Consistency**: the same state looks and behaves the same across the product; reuse one component per state.
- **Concurrency and lifecycle** (code reviews): state transitions are driven by one source of truth, stale results cannot overwrite newer ones, cancellation is handled, and state updates occur on the correct thread or actor.

## Reviewing code

Search for the evidence of each state rather than reading line by line. Look for a state model (enum or sealed type with idle/loading/loaded/empty/failed) versus scattered booleans; the absence of an empty branch; error paths that only log; network calls without timeout or cancellation; permission calls with no denied branch; token handling with no refresh path; forms with no field-level error binding.

When proposing fixes, show only the changed lines as a diff, keep comments out of the code, and name any platform bug, API limitation, or trade-off openly instead of working around it silently.

## Output format

Use this structure:

1. **Scope**: platform, OS floor, what was reviewed.
2. **Scorecard**: a table with the ten states as rows and one column per screen or flow, each cell `Pass`, `Weak`, `Missing`, or `N/A`.
3. **Findings**, ordered by user impact. Each finding: state name, severity (Blocker, Major, Minor), what is wrong, why it matters to the user, the platform guideline or API that applies, and a concrete fix.
4. **Quick wins**: the three changes with the best impact for effort.
5. **Open questions**: anything you could not verify, and any guideline claim worth confirming against the current official docs.

Keep findings specific to the thing reviewed. If everything passes, say so briefly rather than inventing issues. If the user only wants design guidance for a new screen, skip the scorecard and give a per-state spec instead (copy, layout, action, behavior).
