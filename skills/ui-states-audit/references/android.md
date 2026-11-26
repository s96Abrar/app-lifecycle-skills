# Android - Material 3

Source of truth: m3.material.io and developer.android.com/design. Verify against the project's minSdk and Compose / Material library versions.

| State | Guideline and API pointers |
|---|---|
| 1 Empty | Illustration or icon, short headline, one line of explanation, a primary action. Distinguish first-use from filtered-empty. |
| 2 Loading | `LinearProgressIndicator` for page or section, `CircularProgressIndicator` for compact areas; shimmer or skeleton placeholders for lists; `PullToRefreshBox` for refresh. Prefer determinate indicators when progress is known. |
| 3 Error | `Snackbar` for transient errors with an action, inline text or an error view for blocking ones. Provide Retry. Keep copy short and human. |
| 4 Offline | `ConnectivityManager.NetworkCallback`; cache with Room or DataStore; defer writes with `WorkManager` (network constraint). Show cached content with a subtle offline banner. |
| 5 Slow | Determinate indicators, timeouts in OkHttp/Ktor, cancellation tied to lifecycle, long work in `WorkManager` with progress notification. |
| 6 No results | Material search bar / view; show suggestions, recent queries, and a way to clear filters. |
| 7 Permission | Runtime permission flow: request in context, show rationale when `shouldShowRequestPermissionRationale` is true, and after permanent denial open app settings with `Settings.ACTION_APPLICATION_DETAILS_SETTINGS`. Prefer the Photo Picker and approximate location where sufficient. |
| 8 Session expired | Refresh tokens via an `Authenticator` / interceptor with a single in-flight refresh; persist drafts with `SavedStateHandle`, Room, or DataStore; re-authenticate with Credential Manager without losing the back stack. |
| 9 Validation | Text field `isError` with `supportingText`, error icon, validate on focus loss or submit, keep input, request focus on the first error, TalkBack announcement via semantics `liveRegion`/`error`. |
| 10 Success | Snackbar or inline confirmation with Undo, haptic feedback (`HapticFeedbackType`), shared-element or subtle motion that honors the animator duration scale. |

Android-specific traps: handling configuration change by losing state, process death wiping drafts, requesting several permissions at once, and showing a Toast where a Snackbar with action is expected.
