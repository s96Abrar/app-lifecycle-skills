# Firebase checks

Contents: rules (Firestore, Realtime Database, Storage), functions, keys and App Check, tests.

## Firestore rules
Flag:
- `allow read, write: if true;`
- Test-mode rules: `allow read, write: if request.time < timestamp.date(...)` is open to everyone until that date.
- `if request.auth != null` on per-user data. It means "any signed-in user", not "the owner".

Owner-only pattern:
```
match /users/{userId}/{document=**} {
  allow read, write: if request.auth != null && request.auth.uid == userId;
}

match /notes/{noteId} {
  allow read, update, delete: if request.auth != null && resource.data.userId == request.auth.uid;
  allow create: if request.auth != null && request.resource.data.userId == request.auth.uid;
}
```
Stop users from granting themselves privileges by limiting writable fields:
```
allow update: if request.auth.uid == userId
  && request.resource.data.diff(resource.data).affectedKeys().hasOnly(["displayName", "photoURL"]);
```
Roles come from custom claims set with the Admin SDK (`request.auth.token.admin == true`), never from a field the user can write.

## Realtime Database rules
Flag `".read": true` or `".write": true` at any level, and `auth != null` on per-user data. Owner-only:
```json
{ "rules": { "users": { "$uid": { ".read": "$uid === auth.uid", ".write": "$uid === auth.uid" } } } }
```

## Storage rules
`allow read: if true` makes every file public. Owner-folder pattern:
```
match /users/{userId}/{allPaths=**} {
  allow read, write: if request.auth != null && request.auth.uid == userId;
}
```
`getDownloadURL()` links carry a token that works for anyone holding the link and does not expire unless it is revoked in the console. For sensitive files, do not hand these out: read through the SDK under the rules above, or mint short-lived signed URLs on the server with the Admin SDK (`file.getSignedUrl({ action: "read", expires })`).

## Cloud Functions
- `onRequest` functions are public by default. Verify the caller yourself with `admin.auth().verifyIdToken(token)`.
- `onCall` functions receive the caller in `request.auth`; the function still has to reject the request when it is missing.
- Verify webhook signatures.
- Set `maxInstances` and a budget alert so a flood cannot scale the bill without limit. Firebase has no built-in per-user rate limit; count calls per user in Firestore or Redis.

## Keys and App Check
- The web config (`apiKey`, `projectId`, `appId`) is public by design. The protection is the rules above, plus restricting the browser API key by HTTP referrer in Google Cloud console, plus App Check to turn away traffic that does not come from your real app.
- A service-account JSON (`"type": "service_account"`) or Admin SDK credentials must never be in client code or the repo. If one leaked, delete the key in Google Cloud console and create a new one.

## Tests (the user runs these against their own project)
Each should be refused when signed out:
```bash
curl -s "https://firestore.googleapis.com/v1/projects/PROJECT_ID/databases/(default)/documents/COLLECTION"
curl -s "https://DATABASE.firebaseio.com/.json?shallow=true"
curl -s "https://firebasestorage.googleapis.com/v0/b/BUCKET/o"
```
Expect `403` or "Permission denied". Also try the Rules Playground in the Firebase console, or the emulator, as a signed-in user B reading user A's documents.
