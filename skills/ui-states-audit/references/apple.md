# Apple platforms (HIG) - iOS, iPadOS, macOS, visionOS

Source of truth: Human Interface Guidelines (developer.apple.com/design/human-interface-guidelines). Verify API availability against the project's deployment target.

| State | Guideline and API pointers |
|---|---|
| 1 Empty | `ContentUnavailableView` (SwiftUI, iOS 17 / macOS 14+); UIKit `UIContentUnavailableConfiguration` (iOS 17+). Include an image, title, description, and an action. Before iOS 17, build the same layout manually. |
| 2 Loading | `ProgressView`; skeletons via `.redacted(reason: .placeholder)`; pull-to-refresh via `.refreshable` / `UIRefreshControl`. Show cached content immediately and refresh behind it. Avoid spinners for work under about a second. |
| 3 Error | Alerts for blocking decisions, inline messages or an in-place retry view for recoverable failures. Alert titles state the problem, buttons use specific verbs. Surface `LocalizedError` `errorDescription` and `recoverySuggestion`. |
| 4 Offline | `NWPathMonitor` for status, `URLSessionConfiguration.waitsForConnectivity` so requests wait instead of failing fast. Treat the real request failure as truth, not a pre-flight check. Cache with SwiftData, Core Data, or file storage; queue writes. |
| 5 Slow | Determinate `ProgressView(value:total:)` backed by `Progress` or `URLSessionTaskDelegate`; background `URLSession` for large transfers; provide Cancel. Respect Low Data Mode (`allowsConstrainedNetworkAccess`) and Low Power Mode. |
| 6 No results | `ContentUnavailableView.search(text:)` (iOS 17+); `.searchable` with `.searchSuggestions`; UIKit `UISearchController`. Offer recent searches and filter-clearing. |
| 7 Permission | Specific `NS...UsageDescription` strings in Info.plist; request just in time. The system prompt appears once, so after denial route to Settings with `UIApplication.openSettingsURLString` (or `NSWorkspace` on macOS). Handle limited Photos access and approximate Location. Consider privacy-preserving pickers (`PhotosPicker`) that need no permission. |
| 8 Session expired | Keep tokens in Keychain, refresh silently, share one in-flight refresh. Persist drafts (`@SceneStorage`, SwiftData, `NSUserActivity` for state restoration). Re-authenticate in a sheet that preserves navigation. |
| 9 Validation | Inline text under the field, validate on end-editing or submit, keep `textContentType` and keyboard types correct for autofill. Move focus with `@FocusState`; announce with `AccessibilityNotification.Announcement` / `UIAccessibility.post`. |
| 10 Success | Subtle confirmation for routine actions; `.sensoryFeedback` (iOS 17+) or `UINotificationFeedbackGenerator`; avoid modal alerts for success. Respect Reduce Motion (`accessibilityReduceMotion`). Offer Undo where possible. |

Apple-specific traps to flag when seen:
- Alerts used for everything, including routine success.
- Spinner covering a screen that could show cached data.
- Permission requested at launch.
- `NotificationCenter` plumbing for state that a typed publisher or observable model expresses better.
- State mutated off the main actor.
- On iOS 26, custom bars or backgrounds that fight the system material; verify the Liquid Glass guidance before recommending a custom treatment.
