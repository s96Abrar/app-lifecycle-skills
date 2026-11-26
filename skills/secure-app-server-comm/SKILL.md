---
name: secure-app-server-comm
description: "Audit or build secure app-to-server communication: TLS-only transport, server identity verification and pinning, payload protection, secure token storage and leak checks. Use when creating an app's networking layer or reviewing an existing one."
---

# Secure App ↔ Server Communication

An app can work perfectly and still hand every login to anyone on the same coffee-shop Wi-Fi. This skill makes sure the path between the app and its server is locked down at every layer:

1. **Transport:** every request is encrypted (TLS), with no plain-HTTP fallbacks or debug bypasses left in.
2. **Server identity:** the app verifies it is talking to *your* server, and rejects anything else, including a man-in-the-middle with a forged or user-installed certificate.
3. **Payload:** credentials and tokens are sent in a way that limits the damage if one layer fails.
4. **At rest on the device:** tokens and credentials live in the platform's secure storage, never in plain preferences or local storage.
5. **Leakage:** secrets don't escape through logs, URLs, caches, crash reports or analytics.

It runs in two modes:

- **Audit mode:** review an existing codebase and produce a findings report with evidence.
- **Build mode:** set up the networking layer of a new app so it passes the audit from day one.

Reference standard: OWASP MASVS v2 (MASVS-NETWORK-1, MASVS-NETWORK-2, MASVS-STORAGE-1, MASVS-CRYPTO-1/2). Cite the control ID on each finding.

## When to use

- Creating a new mobile, desktop or web client that talks to an API.
- An AI agent or a developer has just wired up auth, an API client or token handling.
- Before launch, a security review, a pen test or an enterprise customer's questionnaire.
- Adding a new backend domain, SDK or third-party API to the app.
- Any finding like "tokens in UserDefaults / SharedPreferences / AsyncStorage / localStorage", "HTTP allowed", or "trust-all certificate handler".

## Ground rules

- **Plan first.** Produce the endpoint and secrets inventory (step 1) and agree on scope with the user before changing code.
- **Evidence over assumption.** Every finding cites a file and line, a config key or a captured request. "Not found" is different from "not present".
- **Fix the basics before adding layers.** A trust-all certificate handler or cleartext exception makes pinning and payload encryption meaningless. Order matters: transport → identity → storage → leakage → extra payload protection.
- **Surface trade-offs, don't silently pick.** Pinning and app-layer encryption carry real operational cost. Each one is an *Owner decision* with the trade-off stated, not an automatic fix.
- **Never ship bypasses.** Debug-only trust overrides must be compiled out of release builds, not hidden behind a runtime flag.
- **No home-made crypto.** Use the platform's TLS stack, the platform's secure storage and vetted libraries. Never hardcode a symmetric key in the app and call the payload "encrypted".

## Workflow

### 1. Inventory endpoints and secrets

List every network destination and every secret the app touches.

| Endpoint / host | Owner (first-party / third-party) | Protocol | What is sent | Auth mechanism | Pinned? |
|-----------------|-----------------------------------|----------|--------------|----------------|---------|

| Secret | Where it's created | Where it's stored | Where it's sent | Lifetime | Revocable? |
|--------|--------------------|-------------------|-----------------|----------|------------|

Include API base URLs, auth/OAuth hosts, websockets, CDN/image hosts, analytics and crash SDKs, webviews and any hardcoded URL.

```bash
rg -n 'http://' --glob '!*.md' --glob '!**/node_modules/**' --glob '!**/Pods/**' .
rg -n -i 'baseurl|base_url|api_url|endpoint|wss?://' --glob '!**/node_modules/**' .
rg -n -i 'token|bearer|authorization|password|secret|api_?key|refresh' --glob '!**/node_modules/**' --glob '!**/Pods/**' .
```

Every API key compiled into a client is public. Flag any that grants more than a public, rate-limited capability. Those must move server-side.

### 2. Enforce TLS-only transport (MASVS-NETWORK-1)

**Goal:** no request can go out in plain text, in any build.

**iOS / macOS (App Transport Security)**
- `NSAllowsArbitraryLoads` must be absent or `false`. Same for `NSAllowsArbitraryLoadsInWebContent` and `NSAllowsArbitraryLoadsForMedia` unless justified.
- Any `NSExceptionDomains` entry with `NSExceptionAllowsInsecureHTTPLoads` or a lowered `NSExceptionMinimumTLSVersion` is a finding unless it's a documented third-party host outside your control.
- `NSAllowsLocalNetworking` is acceptable only if the app genuinely talks to LAN devices.

**Android**
- Cleartext is blocked by default from API 28. Check `android:usesCleartextTraffic="true"` in the manifest and `cleartextTrafficPermitted="true"` in `network_security_config.xml`.
- Debug-only overrides go in `<debug-overrides>`, which is ignored in release builds.

**React Native / Flutter / Web**
- No `http://` base URLs in any environment config that ships.
- Node/JS: `rejectUnauthorized: false`, `NODE_TLS_REJECT_UNAUTHORIZED=0` and custom `https.Agent` options that disable checks are blockers.
- Web clients: serve only over HTTPS with HSTS; no mixed content.

**Server side** (check with the user or the infra config)
- TLS 1.2 minimum, TLS 1.3 preferred; modern cipher suites only.
- HSTS on API and web domains (`Strict-Transport-Security: max-age=31536000; includeSubDomains`).
- API listens on HTTPS only. Don't redirect HTTP→HTTPS for API endpoints: the first request (with its token) has already leaked. Refuse it instead.
- Certificates auto-renew, and renewal is monitored.

```bash
rg -n 'NSAllowsArbitraryLoads|NSExceptionAllowsInsecureHTTPLoads|NSExceptionMinimumTLSVersion|NSAllowsLocalNetworking' .
rg -n 'usesCleartextTraffic|cleartextTrafficPermitted' .
rg -n 'rejectUnauthorized\s*:\s*false|NODE_TLS_REJECT_UNAUTHORIZED' --glob '!**/node_modules/**' .
```

### 3. Verify the server's identity (MASVS-NETWORK-1, MASVS-NETWORK-2)

#### 3a. Remove trust bypasses first (blocker)

Standard certificate validation must never be disabled. These patterns accept any certificate, including an attacker's:

| Platform | Bypass pattern |
|----------|----------------|
| iOS | `urlSession(_:didReceive:completionHandler:)` returning `.useCredential` with `URLCredential(trust:)` without calling `SecTrustEvaluateWithError`; `.performDefaultHandling` skipped for server trust; Alamofire `DisabledTrustEvaluator` |
| Android | Custom `X509TrustManager` with empty `checkServerTrusted`; `HostnameVerifier` returning `true`; `ALLOW_ALL_HOSTNAME_VERIFIER`; `WebViewClient.onReceivedSslError` calling `handler.proceed()` |
| Flutter | `badCertificateCallback = (cert, host, port) => true` |
| React Native / Node | `rejectUnauthorized: false`, trust-all native modules |

```bash
rg -n 'didReceive challenge|URLCredential\(trust|DisabledTrustEvaluator|SecTrustEvaluate' .
rg -n 'X509TrustManager|checkServerTrusted|HostnameVerifier|ALLOW_ALL_HOSTNAME|onReceivedSslError|handler\.proceed' .
rg -n 'badCertificateCallback' .
```

A bypass "only for staging" that's controlled at runtime is still a blocker: it ships in the binary.

#### 3b. Certificate / public key pinning (Owner decision, recommended for first-party APIs)

Pinning makes the app reject a connection unless the server presents a key you've pre-approved. It protects against a compromised or mis-issuing CA, corporate or malicious proxies, and user-installed root certificates on the device.

Rules for pinning safely:

- **Pin the public key (SPKI SHA-256), not the whole certificate.** Keys can survive certificate renewal; certificates can't.
- **Always ship at least two pins:** the current key and a backup key kept offline (or the intermediate CA's key plus a backup CA). One pin means one rotation away from bricking every installed copy of the app.
- **Pin only first-party hosts you control.** Never pin third-party SDK or CDN hosts. Their keys change without notice.
- **Have a rotation runbook** before shipping: generate the next key, ship it as a backup pin in an app release, wait for adoption, then rotate the server.
- **Decide the failure behaviour:** Android's `pin-set expiration` fails open after the date; iOS `NSPinnedDomains` does not expire. A forced-update mechanism is your safety net.
- Pinning doesn't stop someone reverse-engineering their own device (rooted/jailbroken devices can hook it out). It protects *users*, not your API from abuse; server-side auth and rate limits do that.

Get the SPKI hash of the live server key:

```bash
openssl s_client -connect api.example.com:443 -servername api.example.com </dev/null 2>/dev/null \
  | openssl x509 -pubkey -noout \
  | openssl pkey -pubin -outform der \
  | openssl dgst -sha256 -binary | openssl enc -base64
```

Backup pin from a key you generate and hold offline:

```bash
openssl ecparam -genkey -name prime256v1 -out backup.key
openssl pkey -in backup.key -pubout -outform der | openssl dgst -sha256 -binary | openssl enc -base64
```

**iOS 14+ / macOS 11+: declarative pinning in Info.plist** (preferred; enforced by ATS for URLSession and WKWebView)

```xml
<key>NSAppTransportSecurity</key>
<dict>
    <key>NSPinnedDomains</key>
    <dict>
        <key>api.example.com</key>
        <dict>
            <key>NSIncludesSubdomains</key>
            <false/>
            <key>NSPinnedLeafIdentities</key>
            <array>
                <dict>
                    <key>SPKI-SHA256-BASE64</key>
                    <string>CURRENT_KEY_HASH=</string>
                </dict>
                <dict>
                    <key>SPKI-SHA256-BASE64</key>
                    <string>BACKUP_KEY_HASH=</string>
                </dict>
            </array>
        </dict>
    </dict>
</dict>
```

Use `NSPinnedCAIdentities` instead to pin the intermediate CA if leaf keys rotate often (e.g. short-lived ACME certs that generate a new key on renewal).

**iOS: custom URLSession delegate** (only if you need runtime pin updates or older OS support; consider TrustKit rather than hand-rolling). Always run default evaluation first, then compare pins:

```swift
final class PinningDelegate: NSObject, URLSessionDelegate {
    private let pins: Set<String>

    init(pins: Set<String>) { self.pins = pins }

    func urlSession(_ session: URLSession,
                    didReceive challenge: URLAuthenticationChallenge) async
        -> (URLSession.AuthChallengeDisposition, URLCredential?) {
        guard challenge.protectionSpace.authenticationMethod == NSURLAuthenticationMethodServerTrust,
              let trust = challenge.protectionSpace.serverTrust,
              SecTrustEvaluateWithError(trust, nil),
              let chain = SecTrustCopyCertificateChain(trust) as? [SecCertificate]
        else { return (.cancelAuthenticationChallenge, nil) }

        let matched = chain.contains { cert in
            guard let key = SecCertificateCopyKey(cert),
                  let hash = SPKI.sha256Base64(of: key) else { return false }
            return pins.contains(hash)
        }
        return matched ? (.useCredential, URLCredential(trust: trust)) : (.cancelAuthenticationChallenge, nil)
    }
}
```

`SecKeyCopyExternalRepresentation` returns raw key bits without the ASN.1 SubjectPublicKeyInfo header. `SPKI.sha256Base64` must prepend the correct header for the key type and size (RSA-2048, RSA-4096, EC P-256, EC P-384) before hashing, or the hashes won't match `openssl` output. This is the most common hand-rolled pinning bug.

**Android: Network Security Config** (preferred; applies to HttpsURLConnection, OkHttp and WebView that use the platform trust stack)

```xml
<network-security-config>
    <base-config cleartextTrafficPermitted="false">
        <trust-anchors>
            <certificates src="system" />
        </trust-anchors>
    </base-config>
    <domain-config>
        <domain includeSubdomains="false">api.example.com</domain>
        <pin-set expiration="2027-12-31">
            <pin digest="SHA-256">CURRENT_KEY_HASH=</pin>
            <pin digest="SHA-256">BACKUP_KEY_HASH=</pin>
        </pin-set>
    </domain-config>
    <debug-overrides>
        <trust-anchors>
            <certificates src="user" />
        </trust-anchors>
    </debug-overrides>
</network-security-config>
```

**Android: OkHttp** (if not relying on NSC)

```kotlin
val pinner = CertificatePinner.Builder()
    .add("api.example.com", "sha256/CURRENT_KEY_HASH=")
    .add("api.example.com", "sha256/BACKUP_KEY_HASH=")
    .build()
val client = OkHttpClient.Builder().certificatePinner(pinner).build()
```

**Cross-platform:** confirm the HTTP stack actually honours platform pinning config. Flutter's Dart `HttpClient` and some React Native networking libraries use their own TLS path; they need library-level pinning (e.g. a `SecurityContext` with pinned roots in Dart, or a native pinning module in RN) and a test to prove it.

### 4. Protect sensitive payloads (MASVS-NETWORK-1, MASVS-CRYPTO-1)

With correct TLS and pinning, request bodies are already encrypted on the wire. Extra protection here is about **limiting blast radius** if something else fails (a TLS-terminating proxy that logs bodies, a misconfigured load balancer, a compromised intermediate service). Work through these in order:

**Always:**
- Send tokens in the `Authorization` header, never in the URL or query string (URLs end up in server logs, proxies, analytics and browser history).
- Send passwords only to the login endpoint, once. Never persist or resend them. Use OAuth 2.1 / OIDC with PKCE for third-party or hosted login.
- Short-lived access tokens (minutes), rotating refresh tokens with reuse detection, server-side revocation on logout and password change.
- Minimise payloads: don't send fields the server doesn't need.
- Ensure TLS-terminating infrastructure (load balancers, API gateways, APM, WAF) doesn't log request bodies or auth headers.

**Sender-constrained tokens (recommended for high-value apps):**
- Bind tokens to a device key so a stolen token is useless elsewhere: DPoP (RFC 9449) or request signing with a non-exportable key in the Secure Enclave (iOS) / StrongBox or TEE-backed Android Keystore. Optionally gate with App Attest (iOS) / Play Integrity (Android).

**Application-layer field encryption (Owner decision, only with a clear threat):**
Justified when: the server or intermediaries must not read the data (end-to-end encryption between users), a regulated field must stay encrypted through internal hops, or compliance demands it.

If used:
- Encrypt to the **server's public key** (or recipient's key) using a vetted construction: HPKE (RFC 9180), libsodium sealed boxes, or CryptoKit `HPKE` on Apple platforms. Never a symmetric key embedded in the app: anyone can extract it from the binary, so it adds no protection.
- Authenticated encryption only (AES-GCM, ChaCha20-Poly1305). Include a nonce/timestamp in the authenticated data to stop replay.
- Plan key rotation and versioning (`kid` in the envelope) from the start.
- State clearly that this is defence in depth, not a substitute for steps 2 and 3.

### 5. Store credentials in secure storage (MASVS-STORAGE-1)

**Never** store tokens, passwords, keys or session cookies in: `UserDefaults`, plist files, `SharedPreferences`, DataStore (unencrypted), SQLite/Realm/Core Data without encryption, `AsyncStorage`, `localStorage`/`sessionStorage`, plain files, or `NSCache`/memory caches written to disk.

| Platform | Use |
|----------|-----|
| iOS / macOS | Keychain. `kSecAttrAccessibleWhenUnlockedThisDeviceOnly` (or `AfterFirstUnlockThisDeviceOnly` if background refresh needs it). `ThisDeviceOnly` keeps it out of backups and device migration. Add `SecAccessControl` with `.biometryCurrentSet` / `.userPresence` for high-value secrets. |
| Android | Android Keystore (`KeyGenParameterSpec`, StrongBox where available, `setUserAuthenticationRequired` for high-value secrets) to create a non-exportable AES-GCM key, then encrypt values yourself before storing in DataStore. **Note:** Jetpack `security-crypto` (`EncryptedSharedPreferences`, `MasterKey`) is deprecated as of 1.1.0. Flag existing use as *Should-fix*, plan a migration, don't add new usage. |
| React Native | `react-native-keychain` or `expo-secure-store` (backed by Keychain / Keystore). Never `AsyncStorage`. |
| Flutter | `flutter_secure_storage` with iOS accessibility set explicitly. Check the Android backend it uses in your version. |
| Web | Auth in `HttpOnly; Secure; SameSite=Lax/Strict` cookies, not `localStorage`. Any JavaScript-readable token is one XSS away from theft. |

Swift Keychain baseline:

```swift
enum TokenStore {
    static func save(_ token: Data, account: String) throws {
        let base: [String: Any] = [
            kSecClass as String: kSecClassGenericPassword,
            kSecAttrService as String: Bundle.main.bundleIdentifier!,
            kSecAttrAccount as String: account
        ]
        SecItemDelete(base as CFDictionary)
        var item = base
        item[kSecValueData as String] = token
        item[kSecAttrAccessible as String] = kSecAttrAccessibleAfterFirstUnlockThisDeviceOnly
        let status = SecItemAdd(item as CFDictionary, nil)
        guard status == errSecSuccess else { throw KeychainError(status) }
    }
}
```

Also check:
- **Logout** deletes tokens from secure storage and revokes them server-side.
- **iOS Keychain survives app deletion.** On first launch after install (flag in `UserDefaults`), clear stale Keychain items.
- **Backups:** Android `allowBackup` / `dataExtractionRules` exclude credential files; iOS uses `ThisDeviceOnly` classes.
- Tokens are held in memory only as long as needed. Don't mirror them into app state that gets persisted (Redux persist, `@AppStorage`, state restoration).

```bash
rg -n 'UserDefaults.*(token|password|secret|session)|@AppStorage.*(token|auth)' .
rg -n 'SharedPreferences|EncryptedSharedPreferences|MasterKey' .
rg -n 'AsyncStorage|localStorage|sessionStorage' --glob '!**/node_modules/**' .
rg -n 'allowBackup|dataExtractionRules|fullBackupContent' .
```

### 6. Stop secrets leaking around the edges (MASVS-STORAGE-2, MASVS-PRIVACY)

| Leak path | Check |
|-----------|-------|
| Logs | No `print`/`NSLog`/`os_log`/`Log.d`/`console.log` of tokens, headers or bodies in release builds. `os_log` with `%{private}`. Network logging interceptors (OkHttp `HttpLoggingInterceptor`, Alamofire event monitors, Flipper, Pulse) disabled or redacting `Authorization` in release. |
| Crash and analytics SDKs | Breadcrumbs and request capture scrub auth headers and bodies (Sentry `beforeSend`, Crashlytics custom keys). |
| URL caches | Auth and personal-data responses send `Cache-Control: no-store`; `URLCache` / OkHttp cache don't persist them. |
| Webviews | No tokens injected into URLs; cookies scoped to your domain; JS bridges don't expose tokens. |
| Screenshots / app switcher | Sensitive screens obscured (`FLAG_SECURE` on Android, privacy overlay on iOS background). |
| Pasteboard | One-time codes and passwords use secure text entry; no programmatic copy of secrets. |
| Deep links / push payloads | No tokens in deep-link URLs or push notification payloads. |

```bash
rg -n 'HttpLoggingInterceptor|Level\.BODY|NSLog|print\(.*(token|header|auth)|console\.log\(.*(token|auth)' --glob '!**/node_modules/**' .
```

### 7. Verify with a real interception test

Code review isn't enough. Prove it on a device.

1. Run mitmproxy, Charles or Proxyman on the same network; point the test device at it.
2. **Without** installing the proxy's CA: every request must fail. If anything succeeds, there's a trust bypass.
3. **With** the proxy CA installed and trusted (iOS: Settings → General → About → Certificate Trust Settings; Android: user CA, which release builds ignore from API 24 unless the NSC trusts `user`):
   - Pinned hosts must **fail**. If they succeed, pinning isn't active for that HTTP stack.
   - Unpinned hosts will succeed; confirm no tokens, passwords or personal data appear in their traffic.
4. Try `http://` versions of every endpoint: the app must not send them; the server must refuse them.
5. After login, inspect the app container (Xcode device container download / `adb backup` or `run-as` on a debug build): no tokens in plain files, preferences or databases.
6. Log out and confirm tokens are gone locally and rejected by the server.
7. Run against a **release** build. Debug builds legitimately behave differently.

## Build mode: baseline for a new app

When creating the networking layer, set these up before the first feature ships:

1. One API client module; all requests go through it. No ad-hoc `URLSession.shared` / raw `fetch` calls elsewhere.
2. HTTPS-only base URLs per environment; ATS / NSC defaults left strict; debug-only exceptions compiled out of release.
3. Pinning for first-party API hosts with current + backup SPKI pins and a written rotation runbook (or a recorded owner decision not to pin, with the reason).
4. Auth: OAuth/OIDC with PKCE or your own login endpoint; short-lived access token + rotating refresh token; token in `Authorization` header only.
5. Token store abstraction backed by Keychain / Keystore / secure-store, with clear-on-logout and clear-on-reinstall.
6. Response caching disabled for authenticated endpoints unless explicitly needed.
7. Logging and crash-reporter redaction configured from the start.
8. Server: TLS 1.2+, HSTS, HTTPS-only listener, token revocation endpoint, rate limiting on auth endpoints.
9. An interception test (step 7) in the release checklist.

## Output

**Audit mode:** a **Secure Communication Report** with:

1. Endpoint and secrets inventory
2. Transport findings (ATS / NSC / server TLS)
3. Identity verification findings (bypasses, pinning status per host)
4. Payload handling findings
5. Device storage findings
6. Leakage findings
7. Interception test results (or the test plan, if no device access)
8. Findings grouped as **Blockers**, **Should-fix** and **Owner decisions**, each with file:line evidence, MASVS control and the concrete fix

**Blockers by default:** any cleartext HTTP to first-party hosts, `NSAllowsArbitraryLoads` / cleartext permitted in release, trust-all certificate or hostname handlers, `onReceivedSslError` → `proceed()`, tokens or passwords in plain storage (UserDefaults, SharedPreferences, AsyncStorage, localStorage), tokens in URLs, secret keys with privileged access compiled into the client, auth headers or bodies logged in release builds.

**Build mode:** the implemented baseline plus the same report showing it passes.

## Trade-offs to surface

| Trade-off | Effect | Mitigation |
|-----------|--------|------------|
| Pinning vs operability | A bad rotation bricks every installed app until users update | SPKI pins, ≥2 pins incl. offline backup, rotation runbook, forced-update path, Android pin expiration |
| Leaf vs CA pinning | Leaf is strictest but breaks on key change; CA pinning survives renewals but trusts all that CA's certs | Pin leaf with backup if you control key reuse; pin intermediate if certs auto-rotate keys |
| Pinning vs corporate networks | Users behind TLS-inspecting proxies can't connect | Accept it for high-value apps, or don't pin and rely on CT + system trust; record the decision |
| Pinning vs debugging | Engineers can't inspect traffic | Debug-only overrides compiled out of release builds |
| App-layer encryption vs complexity | Key management, rotation, larger payloads, harder debugging; zero benefit if the key is in the binary | Use only for a defined threat; public-key (HPKE) envelopes; version keys |
| Keychain accessibility vs background work | `WhenUnlocked` blocks background refresh while locked | `AfterFirstUnlockThisDeviceOnly` for refresh tokens only |
| Biometric-gated keys vs UX | Invalidation on biometric change forces re-login | Gate only high-value actions, not every request |
| Short token lifetime vs battery/network | More refresh calls | Refresh lazily on 401 or near expiry, single-flight the refresh |
| EncryptedSharedPreferences migration | Deprecated library still works today but gets no fixes | Migrate to Keystore-backed key + DataStore; migrate on next launch, then delete old file |

## Verification checklist

- [ ] Every endpoint in the inventory uses `https://` / `wss://`; no `http://` in shipped config
- [ ] No `NSAllowsArbitraryLoads`, insecure exception domains, `usesCleartextTraffic` or `cleartextTrafficPermitted` in release
- [ ] No trust-all `TrustManager`, `HostnameVerifier`, `badCertificateCallback`, `rejectUnauthorized: false` or unevaluated `URLCredential(trust:)`
- [ ] Pinning decision recorded per first-party host; if pinned, ≥2 SPKI pins and a rotation runbook exist
- [ ] Interception test on a release build: requests fail without the proxy CA; pinned hosts fail with it
- [ ] Server: TLS 1.2+ only, HSTS set, HTTP refused (not redirected) for API
- [ ] Tokens only in `Authorization` headers; none in URLs, deep links or push payloads
- [ ] Access tokens short-lived; refresh tokens rotate; logout revokes server-side
- [ ] Any app-layer encryption uses a vetted public-key scheme; no symmetric key in the binary
- [ ] All tokens and credentials in Keychain / Keystore-backed storage / secure-store / HttpOnly cookies; none in plain prefs or local storage
- [ ] Credentials cleared on logout and on fresh install (iOS); excluded from backups
- [ ] Release logs, network interceptors, crash and analytics SDKs redact auth headers and bodies
- [ ] Authenticated responses not cached to disk
- [ ] Each finding has evidence, MASVS control, severity and owner
