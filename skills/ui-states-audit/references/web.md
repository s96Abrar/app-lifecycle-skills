# Web / PWA

Sources: WCAG 2.2 (w3.org/WAI/WCAG22), WAI-ARIA Authoring Practices, MDN, and the product's design system.

| State | Guideline and API pointers |
|---|---|
| 1 Empty | Meaningful heading, explanation, one primary link or button. Use real text, not an image of text. |
| 2 Loading | Skeleton blocks sized to final content to avoid layout shift (CLS); `aria-busy="true"` on the updating region; `<progress>` or `role="progressbar"` when determinate. Server-render or stream where possible. |
| 3 Error | `role="alert"` for urgent errors, text plus icon (not color alone), a retry control, focus moved to the message when it blocks. WCAG 3.3.1 Error Identification. |
| 4 Offline | `online`/`offline` events as hints only (`navigator.onLine` is unreliable); treat failed `fetch` as truth; service worker caching, background sync for queued writes, an offline fallback page. |
| 5 Slow | `AbortController` with timeouts and a Cancel control, determinate progress for uploads (`XMLHttpRequest` progress or streams), "still working" message after a threshold, idempotency keys on retries. |
| 6 No results | Echo the query, suggest corrections and filter removal, announce result count in a polite live region. |
| 7 Permission | Permissions API (`navigator.permissions.query`) to read state; request only from a user gesture and in context; browsers will not re-prompt after a denial, so explain how to change the site setting. Offer a non-permission fallback (manual address, file input). |
| 8 Session expired | Autosave drafts to `localStorage` / IndexedDB; intercept 401, refresh once, and retry; on hard expiry, re-auth in a dialog or return to the same URL with state restored. |
| 9 Validation | `aria-invalid`, `aria-describedby` pointing at the message, `autocomplete` and correct `type` attributes, validate on blur or submit, error summary with links plus inline messages, preserve input. WCAG 3.3.1, 3.3.3 (Error Suggestion), 3.3.4. |
| 10 Success | Status message in a polite live region (WCAG 4.1.3), clear next action, no auto-dismissing toast that is the only confirmation, honor `prefers-reduced-motion`. |

Web-specific traps: toast notifications that disappear before screen reader users hear them, focus lost after dynamic updates, color-only error styling, and full page reloads that discard form input.
