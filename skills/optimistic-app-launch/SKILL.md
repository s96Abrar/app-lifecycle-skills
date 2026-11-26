---
name: "optimistic-app-launch"
description: "Audit and cut cold-launch time in apps that block the first screen on network calls, using optimistic session restore, a cached home snapshot and parallel requests. Use for slow launch or splash issues."
---

# Optimistic App Launch

This skill changes a launch path that runs N network requests one after another before showing any UI. Instead, the app shows the last-known UI right away, revalidates in parallel, then reconciles. It comes from a real case: an app made about 20 sequential launch requests, and its load time on a slow connection went from about 35 s to about 3 s.

## When to use

- A launch, splash or loading screen waits on the network before showing anything.
- Users report slow startup on poor connections, but dev testing on fast Wi-Fi looks fine.
- You're asked to improve "time to home screen", cold start or launch performance.

Don't apply the optimistic parts blindly where showing stale or unauthorized state is a security, legal or compliance problem, for example banking, health or access that MDM can revoke. See Trade-offs.

## Workflow

Plan before you code. Produce the audit (step 1) and the classification (step 2), and get the user to agree before changing any code.

### 1. Audit the launch critical path

- Trace from `App.init`, `application(_:didFinishLaunchingWithOptions:)` or scene connection to the first meaningful frame of the home screen.
- List every network call, disk read and `await` on that path, in order, and note which ones wait on the previous one.
- Find the gate: the condition that holds the UI back, such as an `isLoading` flag, a splash view, an `allLoaded` flag or a `DispatchGroup.notify`.
- Measure a baseline on a degraded network, not office Wi-Fi. Use Network Link Conditioner ("3G", "Very Bad Network", "High Latency DNS") or Charles throttling. Record time-to-first-meaningful-frame with `os_signpost` intervals and `XCTApplicationLaunchMetric`. In production, check MetricKit's `MXAppLaunchMetric`.
- Latency usually hurts more than bandwidth. N sequential requests cost at least N × RTT, so 20 requests at a 1 s RTT take 20 s or more before any payload arrives.

Output the audit as a table:

| # | Call | Depends on | Blocks UI? | Freshness need | Class |
|---|------|------------|------------|----------------|-------|

### 2. Classify each call

- **Must-block:** the UI can't render without it and no cached value is acceptable, as on a first-ever launch or sign-in. This is rare after the first launch.
- **Stale-OK:** the last-known value is fine for a few seconds. Examples: streak, XP, daily content, leaderboard rank, profile.
- **Revalidate:** the app assumes the value locally and confirms it with the server in the background. Examples: session validity, subscription entitlement.
- **Deferrable:** the home screen doesn't need it at all. Examples: analytics config, feature-flag refresh, prefetching. Move these off the launch path entirely.
- **True dependency:** the call needs another call's output, such as a user ID. Only these stay sequential.

### 3. Restore the session optimistically

If a credential exists locally, assume the user is signed in, route to home immediately and validate in the background.

- Keep tokens in the Keychain, never in UserDefaults.
- Validate at the same time as the other launch requests.
  - On a 401 or an invalid session: sign out, clear the snapshot and route to auth.
  - On a network error: stay signed in, because being offline doesn't mean the session is invalid.
- Expose session state as a Combine publisher so the UI reacts when the session is invalidated.

```swift
@MainActor
final class SessionStore: ObservableObject {
    enum State: Equatable {
        case signedOut
        case assumed(userID: String)
        case confirmed(userID: String)
    }

    @Published private(set) var state: State

    private let credentials: CredentialStore
    private let api: AuthAPI

    init(credentials: CredentialStore, api: AuthAPI) {
        self.credentials = credentials
        self.api = api
        state = credentials.userID.map { .assumed(userID: $0) } ?? .signedOut
    }

    func revalidate() async {
        guard case .assumed(let id) = state else { return }
        do {
            try await api.validateSession()
            state = .confirmed(userID: id)
        } catch AuthError.invalidSession {
            signOut()
        } catch {
            // Offline or transient failure: stay in .assumed
        }
    }

    func signOut() {
        credentials.clear()
        HomeSnapshotStore.clear()
        state = .signedOut
    }
}
```

### 4. Cache a home-screen snapshot

- Store one small `Codable` struct holding exactly what the home screen shows on its first frame, not the raw API responses.
- Include `schemaVersion`, `userID` and `savedAt`.
- Choose storage by size:
  - UserDefaults is fine for a few KB. The whole defaults plist is loaded into memory, so keep it small.
  - For tens of KB or more, write a file in Application Support (or Caches if the data can be regenerated) and read it off the main thread.
  - For images, store only the URL and let the image cache do its job.
- Never put tokens or sensitive personal data in UserDefaults. It's an unencrypted plist and it's included in backups.
- Discard the snapshot silently and fall back to skeletons if it fails to decode, or if its `schemaVersion` or `userID` doesn't match.
- Write the snapshot after each successful refresh and when the scene moves to the background.
- Clear it on sign-out and on account switch.
- A `nil` section means "render a skeleton for this section", not a full-screen spinner.

```swift
struct HomeSnapshot: Codable, Equatable {
    static let currentSchema = 1
    var schemaVersion = currentSchema
    let userID: String
    var savedAt: Date
    var dailyQuestion: QuestionSummary?
    var stats: Stats?
    var leaderboardRank: Int?
}

enum HomeSnapshotStore {
    private static let key = "home.snapshot"

    static func load(for userID: String, defaults: UserDefaults = .standard) -> HomeSnapshot? {
        guard let data = defaults.data(forKey: key),
              let snapshot = try? JSONDecoder().decode(HomeSnapshot.self, from: data),
              snapshot.schemaVersion == HomeSnapshot.currentSchema,
              snapshot.userID == userID
        else { return nil }
        return snapshot
    }

    static func save(_ snapshot: HomeSnapshot, defaults: UserDefaults = .standard) {
        guard let data = try? JSONEncoder().encode(snapshot) else { return }
        defaults.set(data, forKey: key)
    }

    static func clear(defaults: UserDefaults = .standard) {
        defaults.removeObject(forKey: key)
    }
}
```

### 5. Run the remaining requests in parallel

- Start all independent requests at once with a task group, and serialize only true dependencies.
- Apply each result as it arrives. Don't use an all-or-nothing gate, and never let one failure blank the screen.
- Use per-request timeouts much shorter than the 60 s default for launch calls. On a timeout, keep the cached value.
- Tie launch work to structured concurrency, such as a `.task` modifier or a stored `Task` you cancel, so it's cancelled when the scene goes to the background.
- Start network work after the first frame (`.task` already does this) so it doesn't compete with the first render.
- HTTP/2 multiplexes requests on one connection. If the server only speaks HTTP/1.1, check `httpMaximumConnectionsPerHost`.
- If you own the backend, consider a single bootstrap endpoint. One RTT beats 20 parallel requests on high-latency links. The trade-offs are tighter client–server coupling and coarser caching.

```swift
@MainActor
final class HomeViewModel: ObservableObject {
    @Published private(set) var snapshot: HomeSnapshot?

    private let api: HomeAPI
    private let session: SessionStore

    init(api: HomeAPI, session: SessionStore) {
        self.api = api
        self.session = session
    }

    private enum Update: Sendable {
        case question(QuestionSummary)
        case stats(Stats)
        case rank(Int)
    }

    func refresh(userID: String) async {
        if snapshot == nil { snapshot = HomeSnapshotStore.load(for: userID) }

        let api = api
        let session = session

        await withTaskGroup(of: Update?.self) { group in
            group.addTask { await session.revalidate(); return nil }
            group.addTask { try? await Update.question(api.dailyQuestion()) }
            group.addTask { try? await Update.stats(api.stats()) }
            group.addTask { try? await Update.rank(api.leaderboardRank()) }

            for await update in group {
                if let update { apply(update, userID: userID) }
            }
        }

        if session.state != .signedOut, let snapshot {
            HomeSnapshotStore.save(snapshot)
        }
    }

    private func apply(_ update: Update, userID: String) {
        var next = snapshot ?? HomeSnapshot(userID: userID, savedAt: .now)
        switch update {
        case .question(let question): next.dailyQuestion = question
        case .stats(let stats): next.stats = stats
        case .rank(let rank): next.leaderboardRank = rank
        }
        next.savedAt = .now
        snapshot = next
    }
}
```

### 6. Reconcile without jank

- Update values in place, field by field. Swapping the whole view tree causes flicker and resets scroll position.
- Animate changed values subtly, for example `.contentTransition(.numericText())` for XP, or don't animate them at all.
- Use a subtle "updating" indicator at most. Never show a blocking spinner when cached content exists.
- For date-scoped content such as today's question: if the snapshot is from a different calendar day, show a placeholder for that section rather than presenting yesterday's content as today's.

### 7. Gate actions, not views

Showing data optimistically is fine. Granting access optimistically is not.

- **Paid features:** prefer StoreKit 2 `Transaction.currentEntitlements` for display, because it's cached on device, verified and doesn't need a network round-trip. Verify entitlement before any premium action completes.
- **Writes** (submitting an answer, making a purchase): wait for a confirmed session. If a write gets a 401, sign out but keep what the user entered.
- The server stays the source of truth. Client caches are only hints.

## Trade-offs to surface

State these explicitly in the plan rather than working around them silently.

| Trade-off | Effect | Mitigation |
|-----------|--------|------------|
| Revoked or expired session | Home is visible for a few seconds before sign-out | Clear the snapshot on sign-out, gate writes, skip optimism for high-security apps |
| Expired subscription | Premium UI is briefly visible | Use StoreKit 2 local entitlements and gate premium actions |
| Stale stats | XP, streak or rank is off until the refresh lands | Refresh in parallel right away and date-scope daily content |
| Shared device or account switch | The previous user's data could flash on screen | Key the snapshot by user ID and clear it on sign-out |
| Schema drift after an app update | Old snapshot fails to decode | Bump `schemaVersion` and discard on mismatch |
| UserDefaults growth | Slower launch and more memory | Set a size budget and move larger data to a file |
| Backend load | Same request count, now in bursts | Use a bootstrap endpoint, ETags or `If-None-Match` |

## Verification checklist

- [ ] Before and after measured with the same throttled profile, on cold launch, reporting time-to-first-meaningful-frame
- [ ] Airplane-mode launch with a snapshot: home renders cached data with no endless spinner
- [ ] Airplane-mode first-ever launch: skeleton or offline state, no hang
- [ ] Validation returns 401: user is signed out, snapshot cleared, routed to auth
- [ ] Validation hits a network error: user stays signed in
- [ ] Sign out, then sign in as another user: none of the previous user's data ever appears
- [ ] `schemaVersion` bumped: old snapshot discarded, no crash
- [ ] One endpoint fails or times out: the other sections still update
- [ ] Day rollover: yesterday's question isn't shown as today's
- [ ] Backgrounding mid-launch cancels in-flight work
- [ ] No tokens or personal data in the UserDefaults plist
- [ ] Instruments (Hangs, Time Profiler): no main-thread hangs during launch, and no thermal impact across repeated launches

## Other platforms

The same pattern applies elsewhere:

- **Android:** a DataStore snapshot, Keystore-backed token storage, and coroutines with `async`/`awaitAll`.
- **Web:** a localStorage or IndexedDB snapshot, service-worker stale-while-revalidate, and `Promise.allSettled`.