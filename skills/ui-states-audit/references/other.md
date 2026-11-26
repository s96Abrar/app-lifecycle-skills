# Windows, other desktop, and unlisted platforms

## Windows (Fluent / WinUI)
- Empty and no-results: centered message with icon and action.
- Loading and slow: `ProgressRing` (indeterminate) or `ProgressBar` (determinate); skeleton placeholders for lists.
- Errors and success: `InfoBar` for inline status with severity and action; `ContentDialog` only for blocking decisions; `TeachingTip` for contextual guidance.
- Offline: `NetworkInformation` status plus handling real request failures; cache locally.
- Permissions: capability declarations and consent prompts; link to `ms-settings:` pages after denial.
- Validation: `TextBox` / `InfoBadge` with adjacent messages; use UI Automation properties for announcements.

## macOS specifics (beyond apple.md)
- Prefer sheets attached to the window for errors that need a decision; avoid app-modal alerts.
- Support keyboard flow for every recovery action.

## Any platform not covered
1. Find the official design guideline and component docs for that platform with web search.
2. Map each of the ten states to the platform's named components (empty-state view, progress indicator, banner/snackbar, permission API, form field error, status announcement).
3. Check accessibility announcement APIs for the platform.
4. Report which mappings were confirmed from official sources and which are inferred.
