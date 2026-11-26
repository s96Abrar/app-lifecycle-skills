#!/usr/bin/env python3
"""Heuristic scan for ten security checks in vibe-coded apps.

Usage: scan.py PROJECT_ROOT [--json] [--include-build] [--all] [--checks 1,4,10]
Prints leads to confirm by reading the code. It cannot see live dashboard settings.
"""
import argparse
import base64
import json
import os
import re
import signal
import subprocess
from math import log2
from pathlib import Path

TITLES = {1: "Open database", 2: "Public file storage", 3: "Login you can skip",
          4: "Secret keys in the front end", 5: "No rate limit", 6: "Input validation",
          7: "Logging", 8: "Backups", 9: "Monitoring", 10: "Dependency scanning"}
ORDER = {"high": 0, "medium": 1, "info": 2}

SKIP_DIRS = {".git", "node_modules", "venv", ".venv", "__pycache__", "Pods", "DerivedData", ".gradle",
             "coverage", ".turbo", ".vercel", ".idea", ".vscode", "vendor", "target"}
BUILD_DIRS = {"dist", "build", ".next", ".nuxt", ".svelte-kit", ".output", "out"}
SKIP_FILES = {"package-lock.json", "yarn.lock", "pnpm-lock.yaml", "bun.lockb", "Cargo.lock", "Podfile.lock",
              "Package.resolved", "poetry.lock", "composer.lock", "uv.lock"}
SKIP_EXT = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico", ".woff", ".woff2", ".ttf", ".eot", ".otf",
            ".mp4", ".mov", ".mp3", ".wav", ".pdf", ".zip", ".gz", ".tar", ".jar", ".class", ".so",
            ".dylib", ".a", ".o", ".car", ".map"}
DEP_FILES = {"package.json", "requirements.txt", "pyproject.toml", "Package.swift", "pubspec.yaml",
             "build.gradle", "build.gradle.kts", "Podfile", "go.mod", "Gemfile", "composer.json"}
CODE_EXT = {".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".vue", ".svelte", ".astro", ".html", ".swift",
            ".kt", ".java", ".dart", ".py", ".go", ".rb", ".php"}
SERVER_EXT = {".py", ".go", ".rb", ".php", ".java"}
CLIENT_EXT = {".tsx", ".jsx", ".vue", ".svelte", ".html", ".swift", ".kt", ".dart"}
MAX_BYTES = 1_500_000

SECRETS = [
    ("Anthropic API key", re.compile(r"\bsk-ant-[A-Za-z0-9_\-]{20,}"), "high", 3.5),
    ("OpenAI API key", re.compile(r"\bsk-(?:proj-|svcacct-|admin-)?[A-Za-z0-9_\-]{32,}"), "high", 4.0),
    ("Stripe live secret key", re.compile(r"\b[sr]k_live_[A-Za-z0-9]{16,}"), "high", 3.5),
    ("Stripe test secret key", re.compile(r"\b[sr]k_test_[A-Za-z0-9]{16,}"), "medium", 3.5),
    ("Supabase secret key", re.compile(r"\bsb_secret_[A-Za-z0-9_\-]{16,}"), "high", 3.0),
    ("AWS access key id", re.compile(r"\bAKIA[0-9A-Z]{16}\b"), "high", 3.0),
    ("GitHub token", re.compile(r"\b(?:ghp|gho|ghs|ghu)_[A-Za-z0-9]{30,}|\bgithub_pat_[A-Za-z0-9_]{40,}"), "high", 3.5),
    ("Slack token", re.compile(r"\bxox[abprs]-[A-Za-z0-9\-]{10,}"), "high", 3.0),
    ("SendGrid key", re.compile(r"\bSG\.[A-Za-z0-9_\-]{16,}\.[A-Za-z0-9_\-]{16,}"), "high", 3.5),
    ("Groq key", re.compile(r"\bgsk_[A-Za-z0-9]{30,}"), "high", 3.5),
    ("Hugging Face token", re.compile(r"\bhf_[A-Za-z0-9]{30,}"), "high", 3.5),
    ("Google API key (public by design for Firebase web config; confirm it is restricted)",
     re.compile(r"\bAIza[0-9A-Za-z_\-]{35}\b"), "info", 3.5),
    ("Private key block", re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH |DSA |PGP )?PRIVATE KEY(?: BLOCK)?-----"), "high", 0),
    ("Database URL with password",
     re.compile(r"\b(?:postgres(?:ql)?|mysql|mongodb(?:\+srv)?|redis|amqp)://[^\s:/@'\"`]+:[^\s@'\"`]{4,}@[^\s'\"`/]+"),
     "high", 0),
    ("Service account credentials", re.compile(r'"type"\s*:\s*"service_account"'), "high", 0),
]
JWT = re.compile(r"\beyJ[A-Za-z0-9_\-]{10,}\.eyJ[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}")
PLACEHOLDER = re.compile(r"x{4,}|your|example|placeholder|changeme|dummy|sample|\*{3,}|\.{3}|<|>|\$\{", re.I)
LOCAL_HOSTS = {"localhost", "127.0.0.1", "0.0.0.0", "host.docker.internal", "db", "postgres", "mysql", "mongo", "redis"}
WEAK_PASSWORDS = {"password", "pass", "secret", "changeme", "postgres", "root", "admin", "user"}

PUBLIC_VAR = re.compile(r"\b(?:NEXT_PUBLIC|VITE|REACT_APP|EXPO_PUBLIC|NUXT_PUBLIC|GATSBY|VUE_APP|PUBLIC)_[A-Z0-9_]+\b")
HIGH_NAME = re.compile(r"SECRET|SERVICE_ROLE|PRIVATE|PASSWORD|DATABASE_URL|DB_URL|OPENAI|ANTHROPIC|GEMINI|CLAUDE|STRIPE_SK|_SK_|WEBHOOK|JWT")
MED_NAME = re.compile(r"TOKEN|API_KEY|APIKEY|ACCESS_KEY|AUTH_KEY")
SAFE_NAME = re.compile(r"PUBLISHABLE|ANON|FIREBASE|MAPS|MAPBOX|POSTHOG|SENTRY|SITE_KEY|SITEKEY|RECAPTCHA|TURNSTILE"
                       r"|STRIPE_PUBLIC|PUBLIC_KEY|APP_ID|PROJECT_ID|MEASUREMENT|ANALYTICS|ALGOLIA_SEARCH|VAPID_PUBLIC"
                       r"|PUSHER_KEY|MIXPANEL|AMPLITUDE|SEGMENT|HOTJAR|GTM|CLARITY")

SERVER_CRED = re.compile(r"service_role|SERVICE_ROLE_KEY|SUPABASE_SECRET_KEY|sb_secret_|SUPABASE_SERVICE")
PROVIDER_HOSTS = re.compile(
    r"api\.openai\.com|api\.anthropic\.com|generativelanguage\.googleapis\.com|api\.groq\.com|api\.mistral\.ai"
    r"|api\.cohere\.(?:ai|com)|api\.replicate\.com|api\.stability\.ai|api\.elevenlabs\.io|api\.resend\.com"
    r"|api\.sendgrid\.com|api\.twilio\.com|api\.stripe\.com|api\.together\.xyz|openrouter\.ai/api")

SERVER_PATH = re.compile(
    r"(?:^|/)(?:server|servers|backend|functions|controllers)/"
    r"|^api/|(?:^|/)(?:app|pages)/(?:[^/]+/)*api/"
    r"|(?:^|/)(?:route|middleware|proxy)\.(?:ts|js|mjs)$"
    r"|\.server\.|\+server\.|\+page\.server\.")
SERVER_TEXT = re.compile(
    r"""["']use server["']|["']server-only["']|from\s+["']express["']|require\(["']express["']\)"""
    r"""|\bfrom\s+fastapi\b|\bfrom\s+flask\b|\bimport\s+(?:Vapor|Hummingbird)\b|\bDeno\.serve\b""")
CLIENT_TEXT = re.compile(r"""["']use client["']""")
HANDLER_PATH = re.compile(
    r"(?:^|/)route\.(?:ts|js|mjs)$|(?:^|/)pages/api/|^api/[^/]+\.(?:ts|js|mjs|py)$"
    r"|(?:^|/)supabase/functions/[^/_][^/]*/index\.(?:ts|js)$|(?:^|/)netlify/functions/|(?:^|/)\+server\.(?:ts|js)$")
HANDLER_TEXT = re.compile(
    r"""\b(?:app|router|api|server)\.(?:get|post|put|patch|delete)\s*\(|@(?:app|router|api)\.(?:get|post|put|patch|delete)\b"""
    r"""|["']use server["']|\bDeno\.serve\b""")
ROUTE_DEF = re.compile(
    r"\b(?:app|router|api|server)\.(?:get|post|put|patch|delete)\s*\("
    r"|export\s+(?:async\s+)?function\s+(?:GET|POST|PUT|PATCH|DELETE)\b")
GLOBAL_AUTH = re.compile(
    r"\b(?:app|router|api)\.use\([^)]*(?:auth|jwt|session|passport|verify)"
    r"|dependencies\s*=\s*\[[^\]]*(?:Depends|Security)", re.I)
SKIP_HANDLER = re.compile(r"health|ping|robots|sitemap|manifest|favicon|_shared|\.test\.|\.spec\.|__tests__", re.I)
AUTH_TOKENS = re.compile(
    r"getUser\b|getClaims|getSession|getServerSession|\bauth\(\)|currentUser|getToken|verifyIdToken|verify_id_token"
    r"|verifyToken|verify_token|jwt\.verify|jwtVerify|requireAuth|require_auth|requireUser|require_user"
    r"|authenticate|authorize|isAuthenticated|is_authenticated|login_required|withAuth|authMiddleware"
    r"|passport\.|\bclerk|auth\.api|supabase\.auth|authorization|bearer|x-api-key", re.I)
FASTAPI_AUTH = re.compile(r"(?:Depends|Security)\(\s*\w*(?:user|auth|token|verify|current|principal|api_key)\w*", re.I)
SIG_TOKENS = re.compile(r"constructEvent|verifyHeader|verify_signature|svix|hmac|timingSafeEqual|compare_digest"
                        r"|x-hub-signature|stripe-signature|verifyWebhook|signature", re.I)
IDOR = re.compile(
    r"(?:req|request)\.(?:body|query|params)\.(?:user_?id|owner_?id|uid)\b"
    r"|\{[^}\n]*\buser_?id\b[^}\n]*\}\s*=\s*(?:await\s+)?(?:req|request)\.(?:json\(\)|body|query)"
    r"|searchParams\.get\(\s*['\"]user_?id['\"]|\bdef\s+\w+\([^)]*\buser_id\s*:", re.I)
GET_SESSION = re.compile(r"\.auth\.getSession\s*\(")
META_ROLE = re.compile(
    r"user_metadata\??\.(?:role|roles|is_?admin|admin|plan|tier|subscription|premium)\b"
    r"|user_metadata\??\[\s*['\"](?:role|roles|is_?admin|admin|plan|tier|premium)['\"]", re.I)
LOCAL_PRIV = re.compile(
    r"(?:localStorage|sessionStorage)\.getItem\(\s*['\"](?:is_?admin|role|user_?role|admin|plan|is_?premium|premium)['\"]", re.I)
CLIENT_GUARD = re.compile(
    r"(?:router\.(?:push|replace)|navigate|redirect)\(\s*['\"`]/(?:login|signin|sign-in|auth)\b"
    r"|<Navigate\s+to=['\"]/(?:login|signin|sign-in|auth)", re.I)

EXPENSIVE = re.compile(
    r"chat[./]completions|v1/messages|v1/responses|\.responses\.create|messages\.create|generateContent|generate_content|streamText|generateText"
    r"|images\.generate|v1/images/generations|embeddings\.create|\bopenai\b|\banthropic\b|replicate|elevenlabs|sendgrid|twilio|nodemailer"
    r"|\bresend\b|sendEmail|send_email", re.I)
AI_CALL = re.compile(r"chat[./]completions|v1/messages|v1/responses|\.responses\.create|messages\.create|streamText|generateText|generateContent|generate_content")
MAX_TOKENS = re.compile(r"max_?tokens|max_output_tokens|maxOutputTokens|max_completion_tokens|maxCompletionTokens", re.I)
RATE_TOKENS = re.compile(r"ratelimit|rate_limit|rate-limit|limiter|slowapi|throttle|too many requests|\b429\b|quota", re.I)
RATE_LIBS = re.compile(r"@upstash/ratelimit|express-rate-limit|rate-limiter-flexible|@arcjet|hono-rate-limiter"
                       r"|@fastify/rate-limit|slowapi|fastapi-limiter|flask-limiter|django-ratelimit|django-axes")

CREATE_TABLE = re.compile(r"create\s+(?:unlogged\s+)?table\s+(?:if\s+not\s+exists\s+)?([\w\".]+)", re.I)
DROP_TABLE = re.compile(r"drop\s+table\s+(?:if\s+exists\s+)?([\w\".]+)", re.I)
ENABLE_RLS = re.compile(r"alter\s+table\s+(?:only\s+)?(?:if\s+exists\s+)?([\w\".]+)\s+enable\s+row\s+level\s+security", re.I)
DISABLE_RLS = re.compile(r"alter\s+table\s+(?:only\s+)?(?:if\s+exists\s+)?([\w\".]+)\s+disable\s+row\s+level\s+security", re.I)
POLICY = re.compile(r"create\s+policy\s+(?:\"[^\"]+\"|\S+)\s+on\s+([\w\".]+)(.*?);", re.I | re.S)
VIEW = re.compile(r"create\s+(?:or\s+replace\s+)?view\s+([\w\".]+)(.*?)\bas\b", re.I | re.S)

findings = []
_seen = set()


def hit(check, sev, rel, text, pos, msg, shown=None, line=None):
    ln = line if line else (text.count("\n", 0, pos) + 1 if text else 0)
    key = (check, rel, ln, msg)
    if key in _seen:
        return
    _seen.add(key)
    if shown is None:
        shown = ""
        if text:
            start = text.rfind("\n", 0, pos) + 1
            end = text.find("\n", pos)
            shown = text[start:end if end != -1 else len(text)]
    findings.append({"check": check, "severity": sev, "file": rel, "line": ln,
                     "message": msg, "text": scrub(shown.strip())[:140]})


def shannon(s):
    n = len(s)
    return -sum((s.count(c) / n) * log2(s.count(c) / n) for c in set(s))


def redact(tok):
    return tok[:6] + "…" + tok[-2:] if len(tok) > 10 else "…"


GENERIC_TOKEN = re.compile(r"[A-Za-z0-9_\-+/=]{20,}")


def scrub(s):
    for label, rx, _, _ in SECRETS:
        if not label.startswith("Service account"):
            s = rx.sub(lambda m: redact(m.group(0)), s)
    s = JWT.sub(lambda m: redact(m.group(0)), s)

    def mask(m):
        tok = m.group(0)
        if re.search(r"\d", tok) and re.search(r"[A-Za-z]", tok) and shannon(tok) >= 4.2:
            return redact(tok)
        return tok

    return GENERIC_TOKEN.sub(mask, s)


def jwt_role(tok):
    try:
        payload = tok.split(".")[1]
        return json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4))).get("role")
    except Exception:
        return None


def real_db_url(url):
    m = re.match(r"\w[\w+]*://([^:/@]+):([^@]+)@([^/:?\s]+)", url)
    if not m:
        return False
    _, pw, host = m.groups()
    return host not in LOCAL_HOSTS and pw.lower() not in WEAK_PASSWORDS and not re.search(r"[<{$]", pw)


def name_risk(name):
    if SAFE_NAME.search(name):
        return None
    if HIGH_NAME.search(name):
        return "high"
    return "medium" if MED_NAME.search(name) else None


def read_text(path):
    try:
        if path.stat().st_size > MAX_BYTES:
            return None
        raw = path.read_bytes()
    except OSError:
        return None
    return None if b"\0" in raw[:2048] else raw.decode("utf-8", errors="ignore")


def walk(root, include_build):
    skip = SKIP_DIRS if include_build else SKIP_DIRS | BUILD_DIRS
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in skip]
        for name in filenames:
            p = Path(dirpath) / name
            if name not in SKIP_FILES and p.suffix.lower() not in SKIP_EXT:
                yield p


def tracked_files(root):
    try:
        out = subprocess.run(["git", "-C", str(root), "ls-files"], capture_output=True, text=True, timeout=20)
        return set(out.stdout.splitlines()) if out.returncode == 0 else None
    except Exception:
        return None


def classify(rel, text):
    ext = Path(rel).suffix.lower()
    if SERVER_PATH.search(rel) or SERVER_TEXT.search(text) or ext in SERVER_EXT:
        return "server"
    if CLIENT_TEXT.search(text):
        return "client"
    if ext in {".tsx", ".jsx"} and re.search(r"(?:^|/)app/", rel):
        return "unknown"
    return "client" if ext in CLIENT_EXT else "unknown"


def scan_secrets(rel, text, kind):
    where = {"client": "client-side code, shipped to every visitor",
             "build": "built output, public once deployed",
             "unknown": "code that may run in the browser",
             "server": "source code, so anyone with repo access has it"}[kind]
    for label, rx, sev, min_entropy in SECRETS:
        if label.startswith("Service account") and rel.endswith((".md", ".mdx")):
            continue
        for m in rx.finditer(text):
            tok = m.group(0)
            if PLACEHOLDER.search(tok) or (min_entropy and shannon(tok) < min_entropy):
                continue
            if label.startswith("Database URL") and not real_db_url(tok):
                continue
            hit(4, sev, rel, text, m.start(), f"{label} hard-coded in {where}", redact(tok))
    for m in JWT.finditer(text):
        if jwt_role(m.group(0)) == "service_role":
            hit(4, "high", rel, text, m.start(), f"Supabase service_role key in {where}; it bypasses RLS", redact(m.group(0)))


def scan_public_names(rel, text):
    done = set()
    for m in PUBLIC_VAR.finditer(text):
        name, sev = m.group(0), name_risk(m.group(0))
        if sev and name not in done:
            done.add(name)
            note = "" if sev == "high" else " (confirm it is a public key)"
            hit(4, sev, rel, text, m.start(), f"{name} is published to the browser by its prefix; it must not hold a secret{note}")


def scan_env_file(rel, text, tracked):
    template = Path(rel).name.lower().endswith((".example", ".sample", ".template", ".dist"))
    committed = None if tracked is None else rel in tracked
    for m in re.finditer(r"^\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*)$", text, re.M):
        name, value = m.group(1), m.group(2).strip().strip("'\"")
        if PUBLIC_VAR.fullmatch(name.upper()):
            sev = name_risk(name.upper())
            if sev:
                hit(4, sev, rel, text, m.start(), f"{name} is published to the browser by its prefix; it must not hold a secret", f"{name}=…")
            continue
        if template or not value or PLACEHOLDER.search(value):
            continue
        secret = name_risk(name.upper()) == "high" or any(rx.search(value) for _, rx, s, _ in SECRETS if s == "high")
        if re.match(r"\w+://", value) and not real_db_url(value):
            secret = False
        if JWT.fullmatch(value):
            secret = jwt_role(value) == "service_role"
        if not secret:
            continue
        if committed:
            hit(4, "high", rel, text, m.start(), f"committed env file holds a secret value ({name}); rotate it and git-ignore the file", f"{name}=…")
        elif committed is None:
            hit(4, "medium", rel, text, m.start(), f"env file holds a secret-looking value ({name}); confirm it is git-ignored", f"{name}=…")


def scan_client_leaks(rel, text, kind):
    if kind == "server" or Path(rel).suffix.lower() not in CODE_EXT:
        return
    sev = "high" if kind == "client" else "medium"
    note = "" if kind == "client" else " (confirm this file never runs in the browser)"
    for m in SERVER_CRED.finditer(text):
        hit(4, sev, rel, text, m.start(), "server-only Supabase credential referenced in client-side code" + note)
    for m in PROVIDER_HOSTS.finditer(text):
        hit(4, sev, rel, text, m.start(),
            "client code calls a paid provider directly, so the key ships inside the front end or app, or the call is unprotected; route it through your own server" + note)


def scan_storage_code(rel, text):
    if Path(rel).suffix.lower() not in CODE_EXT | {".sh", ".yml", ".yaml", ".json", ".tf"}:
        return
    for m in re.finditer(r"createBucket\s*\([^)]{0,200}?public\s*:\s*true", text, re.S):
        hit(2, "medium", rel, text, m.start(), "bucket created as public; anyone with a file URL can download it")
    for m in re.finditer(r"getPublicUrl\s*\(", text):
        buckets = re.findall(r"\.from\(\s*['\"]([^'\"]+)['\"]", text[max(0, m.start() - 200):m.start()])
        which = f" for bucket '{buckets[-1]}'" if buckets else ""
        hit(2, "medium", rel, text, m.start(), f"public URL used{which}; confirm that bucket holds only public assets")
    for m in re.finditer(r"getDownloadURL\s*\(", text):
        hit(2, "medium", rel, text, m.start(), "Firebase download URLs carry a token that does not expire unless revoked; avoid them for sensitive files")
    for m in re.finditer(r"""\bACL\b\s*[:=]\s*['"]public-read(?:-write)?['"]|--acl\s+public-read""", text, re.I):
        hit(2, "high", rel, text, m.start(), "object or bucket ACL is public-read")
    for m in re.finditer(r'"Principal"\s*:\s*(?:"\*"|\{\s*"AWS"\s*:\s*"\*"\s*\})', text):
        hit(2, "high", rel, text, m.start(), "bucket policy allows every principal")
    for i, line in enumerate(text.splitlines(), 1):
        if (re.search(r"['\"/]public['\"/]", line) and re.search(r"upload", line, re.I)
                and re.search(r"writeFile|createWriteStream|\.mv\(|copyFile|rename|shutil|\.save\(", line)):
            hit(2, "medium", rel, "", 0, "uploads appear to be written into a public or static folder, which anyone can download",
                line, i)


def scan_firebase_rules(rel, text):
    check = 2 if "storage" in Path(rel).name.lower() else 1
    for m in re.finditer(r"allow\s+[^:;{}]*:\s*if\s+true\s*;", text):
        hit(check, "high", rel, text, m.start(), "rule lets anyone, even signed-out visitors, do this")
    for m in re.finditer(r"if\s+request\.time\s*<\s*timestamp\.date\(", text):
        hit(check, "high", rel, text, m.start(), "test-mode rule: open to everyone until its expiry date")
    for m in re.finditer(r'"\.(?:read|write)"\s*:\s*(?:true|"true")', text):
        hit(check, "high", rel, text, m.start(), "Realtime Database rule is open to everyone")
    for m in re.finditer(r"allow\s+[^:;{}]*:\s*if\s+request\.auth\s*!=\s*null\s*;", text):
        hit(check, "medium", rel, text, m.start(),
            "any signed-in user passes; wrong for per-user data (compare request.auth.uid with the owner)")


def scan_supabase_config(rel, text):
    for m in re.finditer(r"\[functions\.([\w\-]+)\][^\[]*?verify_jwt\s*=\s*false", text, re.S):
        hit(3, "medium", rel, text, m.start(),
            f"function {m.group(1)} accepts calls without a JWT; confirm it verifies the caller itself or is a signed webhook")
    for m in re.finditer(r"\[storage\.buckets\.([\w\-\"]+)\]([^\[]*)", text):
        if re.search(r"public\s*=\s*true", m.group(2)):
            hit(2, "medium", rel, text, m.start(), f"bucket {m.group(1)} is configured public")


PUBLIC_AUTH_ROUTE = re.compile(r"(?:^|/)(?:auth/(?:callback|confirm|error)|login|signin|sign-in|signup|sign-up|register|logout|signout|forgot|reset-password|verify)(?:/|$)", re.I)


def scan_handler(rel, text, kind, ctx):
    if SKIP_HANDLER.search(rel) or Path(rel).suffix.lower() not in CODE_EXT:
        return False
    first = HANDLER_TEXT.search(text) if kind == "server" else None
    if not (HANDLER_PATH.search(rel) or first):
        return False
    anchor = first.start() if first else 0
    expensive = EXPENSIVE.search(text)
    if not (AUTH_TOKENS.search(text) or FASTAPI_AUTH.search(text) or PUBLIC_AUTH_ROUTE.search(rel)):
        sev = "high" if expensive else "medium"
        why = " and it calls a paid service, so strangers can run up your bill" if expensive else ""
        hit(3, sev, rel, text, anchor,
            f"no server-side auth check recognized in this handler{why}; fine only if the endpoint is intentionally public")
    routes = len(ROUTE_DEF.findall(text))
    if routes >= 2 and not GLOBAL_AUTH.search(text):
        auth_hits = len(AUTH_TOKENS.findall(text)) + len(FASTAPI_AUTH.findall(text))
        if auth_hits < routes:
            hit(3, "medium", rel, text, anchor,
                f"{routes} routes in this file but only {auth_hits} auth reference(s); check that each route verifies the caller")
    if "webhook" in rel.lower() and not SIG_TOKENS.search(text):
        hit(3, "high", rel, text, anchor, "webhook handler with no signature verification found; anyone could post fake events")
    for m in IDOR.finditer(text):
        hit(3, "medium", rel, text, m.start(), "user id read from the request; confirm it is compared with the verified session user")
    if expensive:
        if not RATE_TOKENS.search(text):
            hint = "a limiter library is installed but not used here" if ctx["rate_lib"] else "no limiter library found in the project"
            hit(5, "medium" if ctx["rate_lib"] else "high", rel, text, expensive.start(),
                f"paid, AI, or email handler with no rate limit in this file ({hint}); platform firewall rules are not visible to this scan")
        if re.search(r"new Map\(", text) and re.search(r"rate|limit|throttle", text, re.I):
            hit(5, "medium", rel, text, re.search(r"new Map\(", text).start(),
                "in-memory counter: resets on cold starts and is not shared across serverless instances")
        ai = AI_CALL.search(text)
        if ai and not MAX_TOKENS.search(text):
            hit(5, "medium", rel, text, ai.start(), "AI call without an output cap (max_tokens)")
    scan_input_handler(rel, text)
    return True


def scan_auth_patterns(rel, text, kind):
    if Path(rel).suffix.lower() not in CODE_EXT:
        return
    if kind == "server" or re.search(r"route|middleware|proxy|action", rel, re.I):
        for m in GET_SESSION.finditer(text):
            if kind == "server":
                hit(3, "high", rel, text, m.start(), "getSession() reads an unverified cookie on the server; use getClaims(), or getUser() for sensitive actions")
    for m in META_ROLE.finditer(text):
        hit(3, "high", rel, text, m.start(), "role or plan read from user_metadata, which users can edit; use app_metadata or a table")
    for m in LOCAL_PRIV.finditer(text):
        hit(3, "high", rel, text, m.start(), "privilege read from browser storage, which the user controls")
    if kind == "client":
        m = CLIENT_GUARD.search(text)
        if m:
            hit(3, "info", rel, text, m.start(), "browser-side redirect guard: fine for UX, but the server or database must enforce access")


def scan_policies(rel, text):
    for m in POLICY.finditer(text):
        table = norm(m.group(1))
        body, check = m.group(2), (2 if m.group(1).replace('"', "").lower() == "storage.objects" else 1)
        cm = re.search(r"\bfor\s+(select|insert|update|delete|all)\b", body, re.I)
        cmd = cm.group(1).lower() if cm else "all"
        rm = re.search(r"\bto\s+([\w\",\s]+?)(?=\s+(?:using|with\s+check)\b|$)", body, re.I)
        roles = rm.group(1).lower() if rm else ""
        open_roles = not roles or re.search(r"\b(anon|public)\b", roles)
        always = re.search(r"(?:using|with\s+check)\s*\(\s*true\s*\)", body, re.I)
        writes = cmd in {"insert", "update", "delete", "all"}
        who = "anyone, including logged-out visitors," if open_roles else "every signed-in user"
        if always and writes:
            hit(check, "high", rel, text, m.start(), f"policy lets {who} write to {table} (condition is always true)")
        elif always:
            hit(check, "medium", rel, text, m.start(), f"policy lets {who} read all of {table}; fine only for deliberately public data")
        elif writes and re.search(r"\banon\b", roles):
            hit(check, "medium", rel, text, m.start(), f"policy grants writes on {table} to anon; confirm that is intended")
        if "user_metadata" in body:
            hit(check, "high", rel, text, m.start(), "policy trusts user_metadata, which users can edit; use app_metadata or a roles table")


def norm(name):
    name = name.replace('"', "").lower().rstrip(",;")
    return name if "." in name else "public." + name


def scan_views_functions_buckets(rel, text):
    for m in VIEW.finditer(text):
        name = norm(m.group(1))
        if name.startswith("public.") and "security_invoker" not in m.group(2).lower():
            hit(1, "medium", rel, text, m.start(), f"view {name} runs with its owner's rights and can bypass RLS; use with (security_invoker = true)")
    for m in re.finditer(r"security\s+definer", text, re.I):
        head = text[max(0, m.start() - 800):m.start()]
        if re.search(r"returns\s+trigger", head[max(head.lower().rfind("create"), 0):], re.I):
            continue
        hit(1, "medium", rel, text, m.start(), "SECURITY DEFINER function bypasses RLS; revoke execute from anon and public, and set search_path = ''")
    for m in re.finditer(r"insert\s+into\s+storage\.buckets[^;]*;", text, re.I | re.S):
        if re.search(r"\btrue\b", m.group(0), re.I):
            hit(2, "medium", rel, text, m.start(), "bucket inserted with a true flag (likely public); confirm it holds no private files")
    for m in re.finditer(r"update\s+storage\.buckets\s+set[^;]*\bpublic\s*=\s*true", text, re.I | re.S):
        hit(2, "medium", rel, text, m.start(), "bucket switched to public; confirm it holds no private files")


def scan_sql(files, ctx):
    state, where, disabled = {}, {}, {}
    for rel, text in sorted(files):
        events = []
        for rx, kind in ((CREATE_TABLE, "create"), (ENABLE_RLS, "enable"), (DISABLE_RLS, "disable"), (DROP_TABLE, "drop")):
            events += [(m.start(), kind, norm(m.group(1))) for m in rx.finditer(text)]
        for pos, kind, table in sorted(events):
            if kind == "create":
                state[table] = False
                where[table] = (rel, text, pos)
            elif kind == "enable":
                state[table] = True
                disabled.pop(table, None)
            elif kind == "disable":
                state[table] = False
                disabled[table] = (rel, text, pos)
            else:
                state.pop(table, None)
                where.pop(table, None)
                disabled.pop(table, None)
        scan_policies(rel, text)
        scan_views_functions_buckets(rel, text)
    for table, enabled in state.items():
        if enabled or not table.startswith("public."):
            continue
        if table in disabled:
            rel, text, pos = disabled[table]
            hit(1, "high", rel, text, pos, f"RLS is switched off on {table} and never re-enabled")
        elif table in where:
            rel, text, pos = where[table]
            if ctx["supabase"]:
                hit(1, "high", rel, text, pos,
                    f"table {table} has no `enable row level security` in any SQL file; if the dashboard enabled it, confirm with the RLS status query in references/supabase.md")
            else:
                hit(1, "info", rel, text, pos,
                    f"table {table} has no RLS; fine if only your server connects with a connection string, never if the browser can reach the database")


def stack_hints(names, dep_text, ctx):
    hints = []
    if any(n.startswith("next.config") for n in names) or '"next"' in dep_text:
        hints.append("Next.js")
    if any(n.startswith("vite.config") for n in names):
        hints.append("Vite")
    if ctx["supabase"]:
        hints.append("Supabase")
    if ctx["firebase"]:
        hints.append("Firebase")
    if "expo" in dep_text or "react-native" in dep_text:
        hints.append("React Native/Expo")
    if "Package.swift" in names or "project.pbxproj" in names:
        hints.append("Swift/Xcode")
    for lib, label in (("fastapi", "FastAPI"), ("express", "Express")):
        if lib in dep_text:
            hints.append(label)
    return hints


# ---------- 6. Input validation ----------
VALIDATION = re.compile(
    r"""\bz\.(?:object|string|number|array|enum|union|infer)\b|from\s+["']zod["']|require\(["']zod["']\)"""
    r"""|\.safeParse\(|\bvalibot\b|from\s+["']yup["']|\bJoi\.|\bjoi\b|\bBaseModel\b|\bpydantic\b|\bmarshmallow\b"""
    r"""|class-validator|@Is[A-Z]\w+\(|\bajv\b|\bsuperstruct\b|\btypia\b|express-validator|\bt\.Object\(|@hapi/joi"""
    r"""|from\s+["'][^"']*(?:schema|validat|dto)[^"']*["']|wtforms|\bvalidate_?(?:body|input|request)\b|\bparseInput\b""")
READS_BODY = re.compile(
    r"(?:req|request)\.json\(\)|\breq\.body\b|\brequest\.body\b|\.formData\(\)|request\.get_json\(|request\.form\b"
    r"|await\s+request\.form\(\)|\w+\s*:\s*(?:dict|Dict\[[^\]]*\])\s*[,)=]")
RAW_HTML = re.compile(r"dangerouslySetInnerHTML|\bv-html\s*=|\{@html\s|\.innerHTML\s*[+]?=|insertAdjacentHTML\(|document\.write\(")
SANITIZE = re.compile(r"DOMPurify|dompurify|sanitize|xss\(|purify", re.I)
SQL_TEMPLATE = re.compile(r"(?<![\w$.`])`\s*(?:select|insert|update|delete|with)\b[^`]*\$\{", re.I | re.S)
SQL_FSTRING = re.compile(
    r"""(?<!\w)(?:execute|executemany|executescript|raw|text|exec_driver_sql)\(\s*f["']"""
    r"""|(?:execute|executemany)\(\s*["'][^"'\n]*\b(?:select|insert|update|delete)\b[^"'\n]*["']\s*(?:%\s*[\w(]|\.format\()""", re.I)
SQL_UNSAFE = re.compile(r"\$(?:queryRawUnsafe|executeRawUnsafe)\(|\bsql\.raw\(\s*`[^`]*\$\{|\bknex\.raw\(\s*`[^`]*\$\{|\.unsafe\(\s*`[^`]*\$\{")
PG_FILTER = re.compile(r"\.(?:or|filter|not|textSearch)\(\s*`[^`]*\$\{")
MASS_DIRECT = re.compile(
    r"\.(?:insert|update|upsert|create|createMany|save|findOneAndUpdate|updateOne|set)\(\s*(?:\{\s*\.\.\.)?\s*(?:req|request)\.body\b"
    r"|\bdata\s*:\s*(?:\{\s*\.\.\.)?\s*(?:req|request)\.body\b"
    r"|\.(?:insert|update|upsert|create)\(\s*(?:\{\s*\.\.\.)?\s*await\s+(?:req|request)\.json\(\)"
    r"|\(\s*\*\*\s*(?:await\s+)?request\.(?:json\(\)|get_json\(\)|form)")
MASS_VAR = re.compile(
    r"\.(?:insert|update|upsert|create|createMany|save)\(\s*(?:\{\s*\.\.\.)?\s*(?:body|payload|input|formData)\s*[,)}]"
    r"|\bdata\s*:\s*(?:\{\s*\.\.\.)?\s*(?:body|payload|input)\s*[,}]"
    r"|\(\s*\*\*\s*(?:body|payload|data)\s*\)")
CLIENT_PRICE = re.compile(
    r"(?:req|request)\.(?:body|query)\.(?:price|amount|total|unit_?price|unitPrice|discount|credits|balance|cost|plan|role)\b"
    r"|\{[^}\n]*\b(?:price|amount|total|unitPrice|unit_price|discount|credits|cost|role|isAdmin|is_admin)\b[^}\n]*\}\s*=\s*"
    r"(?:await\s+)?(?:req|request)\.(?:json\(\)|body)")
MONEY = re.compile(r"stripe|checkout|payment|order|invoice|charge|credit|billing|paypal|lemonsqueezy", re.I)
NEXT_PARAM = re.compile(
    r"""(?:searchParams|query|args|params|GET|query_params)\.get\(\s*["'](?:next|redirect|redirect_?to|redirectTo|redirect_url|returnTo|return_to|returnUrl|callbackUrl|continue|dest|destination|url)["']"""
    r"""|(?:req|request)\.query\.(?:next|redirect|redirectTo|returnTo|return_to|callbackUrl|url)\b""")
REDIRECT_CALL = re.compile(r"\bredirect\(|\.redirect\(|Response\.redirect\(|RedirectResponse\(|window\.location(?:\.href)?\s*=|location\.assign\(|router\.(?:push|replace)\(")
SAFE_REDIRECT = re.compile(r"""startsWith\(\s*["']/["']|startswith\(\s*["']/["']|isSafe\w*\(|safeRedirect|is_safe_url|url_has_allowed_host|allowedRedirects|ALLOWED_REDIRECT|new URL\([^)]*\)\.origin\s*===""")
URL_VAR = re.compile(r"\{([^}\n]*\b\w*(?:url|Url|URL|link|href|endpoint|webhook)\w*\b[^}\n]*)\}\s*=\s*(?:await\s+)?(?:req|request)\.(?:json\(\)|body|query)")
FETCHERS = r"(?:fetch|axios(?:\.(?:get|post|request))?|got|ky|undici\.request|requests\.(?:get|post|request)|httpx\.(?:get|post|request|AsyncClient\(\)\.get)|urlopen|aiohttp\.\w+\.get)"
FETCH_DIRECT = re.compile(FETCHERS + r"\(\s*(?:req|request|body|payload|data|params)\s*(?:\.|\[)\s*['\"]?\w*(?:url|link|href|endpoint)", re.I)
UPLOAD = re.compile(r"\.formData\(\)|\bmulter\(|\bbusboy\b|\bformidable\b|\bUploadFile\b|request\.files\b|express-fileupload|@fastify/multipart")
UPLOAD_LIMIT = re.compile(r"size|limit|maxFileSize|fileSize|content_length|contentLength|MAX_\w*(?:BYTES|SIZE)|bytes", re.I)
EVAL_AI = re.compile(r"\b(?:eval|new Function|exec|execSync|vm\.runIn\w+)\(\s*[^)\n]*\b(?:completion|response|output|result|answer|choices|content|generated|code)\b")


def scan_input_code(rel, text, kind):
    ext = Path(rel).suffix.lower()
    if ext not in CODE_EXT:
        return
    for m in RAW_HTML.finditer(text):
        rest = text[m.end():text.find("\n", m.end()) if "\n" in text[m.end():] else len(text)]
        if re.match(r"""\s*(?:'[^'$]*'|"[^"$]*"|`[^`$]*`)\s*;?\s*$""", rest):
            continue
        window = text[max(0, m.start() - 400):m.end() + 200]
        if not SANITIZE.search(window):
            hit(6, "medium", rel, text, m.start(), "content inserted as raw HTML with no sanitizer nearby; user or AI text here can run script in other users' browsers")
    if re.search(r"rehype-raw|rehypeRaw", text) and not re.search(r"rehype-sanitize|rehypeSanitize", text):
        hit(6, "medium", rel, text, re.search(r"rehype-raw|rehypeRaw", text).start(), "markdown renders raw HTML without rehype-sanitize")
    sql_lines = set()
    for rx, msg in ((SQL_UNSAFE, "unsafe raw SQL with interpolated values; use the parameterized form"),
                    (SQL_TEMPLATE, "SQL built with string interpolation; use parameters or a tagged sql template"),
                    (SQL_FSTRING, "SQL built with string formatting; pass values as parameters"),
                    (PG_FILTER, "Supabase/PostgREST filter string built from variables; users can inject extra filter clauses")):
        for m in rx.finditer(text):
            ln = text.count("\n", 0, m.start())
            if ln in sql_lines:
                continue
            sql_lines.add(ln)
            hit(6, "high" if rx is not PG_FILTER else "medium", rel, text, m.start(), msg)
    if re.search(r"openai|anthropic|completion|generateText|streamText|gemini|llm", text, re.I):
        for m in EVAL_AI.finditer(text):
            hit(6, "high", rel, text, m.start(), "model output appears to be executed; treat AI output as untrusted input")


def scan_input_handler(rel, text):
    validated = bool(VALIDATION.search(text))
    body = READS_BODY.search(text)
    if body and not validated:
        hit(6, "medium", rel, text, body.start(), "handler reads request data with no schema validation recognized (zod, pydantic, or similar)")
    for m in MASS_DIRECT.finditer(text):
        hit(6, "high", rel, text, m.start(), "request body written straight to the database; users can set fields like role, price, or user_id")
    if not validated:
        for m in MASS_VAR.finditer(text):
            hit(6, "medium", rel, text, m.start(), "whole input object written to the database without a field list; confirm it is validated and stripped")
    for m in CLIENT_PRICE.finditer(text):
        sev = "high" if MONEY.search(text) else "medium"
        hit(6, sev, rel, text, m.start(), "price, amount, role, or credits read from the request; look these up or compute them on the server")
    nxt = NEXT_PARAM.search(text)
    if nxt and REDIRECT_CALL.search(text) and not SAFE_REDIRECT.search(text):
        hit(6, "medium", rel, text, nxt.start(), "redirect target taken from the request without a same-site check (open redirect)")
    for m in FETCH_DIRECT.finditer(text):
        hit(6, "medium", rel, text, m.start(), "server fetches a URL from the request; block private and metadata addresses (SSRF)")
    for vm in URL_VAR.finditer(text):
        for name in re.findall(r"\b(\w*(?:url|Url|URL|link|href|endpoint|webhook)\w*)\b", vm.group(1)):
            fm = re.search(FETCHERS + r"\(\s*" + re.escape(name) + r"\b", text)
            if fm:
                hit(6, "medium", rel, text, fm.start(), f"server fetches `{name}` from the request; block private and metadata addresses (SSRF)")
    up = UPLOAD.search(text)
    if up and not UPLOAD_LIMIT.search(text):
        hit(6, "medium", rel, text, up.start(), "upload handler with no size limit found; also check the real file type")


# ---------- 7. Logging ----------
LOG_CALL = re.compile(r"\b(?:console\.(?:log|info|debug|warn|error|trace)|logger\.\w+|log\.(?:info|debug|warn|error|trace)|logging\.\w+|print|NSLog|os_log|Log\.[dievw])\(")
SENSITIVE = re.compile(
    r"\b(?:password|passwd|pwd|secret|client_?secret|access_?token|accessToken|refresh_?token|refreshToken|id_?token|token|tokens"
    r"|api_?key|apiKey|authorization|cookie|cookies|ssn|card_?number|cardNumber|cvv|cvc|private_?key|privateKey|otp|session(?!\.))\b", re.I)
REQ_DUMP = re.compile(r"\b(?:req|request)\.(?:headers|body|cookies)\b(?!\.)|await\s+(?:req|request)\.json\(\)|\brequest\.(?:json|form)\b(?!\.)")
EMPTY_CATCH = re.compile(r"catch\s*(?:\(\s*\w*\s*(?::\s*\w+)?\s*\))?\s*\{\s*\}|except(?:\s+(?:Exception|BaseException)(?:\s+as\s+\w+)?)?\s*:\s*\n\s*pass\b")
ERROR_LEAK = re.compile(
    r"(?:json|send|Response\.json|NextResponse\.json|jsonify)\([^)\n]*\b(?:err|error|e|ex|exc)\.(?:message|stack|details|hint)\b"
    r"|\.(?:json|send)\(\s*(?:err|error|e)\s*\)"
    r"|(?:detail|error|message)\s*=\s*(?:str|repr)\(\s*(?:e|err|exc|ex|error)\s*\)"
    r"|traceback\.format_exc\(\)"
    r"|[\"'](?:error|detail|message)[\"']\s*:\s*(?:str|repr)\(\s*(?:e|err|exc|ex|error)\s*\)")
LOG_LIBS = re.compile(r"\bpino\b|winston|bunyan|consola|log4js|structlog|loguru|@axiomhq|@logtail|logtape|tslog|@vercel/otel|opentelemetry|swift-log|\bLogging\b")


def call_args(line, start):
    depth, i, out = 0, start, []
    while i < len(line):
        c = line[i]
        if c == "(":
            depth += 1
        elif c == ")":
            depth -= 1
            if depth == 0:
                break
        out.append(c)
        i += 1
    args = "".join(out)
    exprs = [a or b for a, b in re.findall(r"\$\{([^}]*)\}|\\\(([^)]*)\)", args)]
    for fs in re.findall(r"\b[fF][rR]?(\"(?:\\.|[^\"\\])*\"|'(?:\\.|[^'\\])*')", args):
        exprs += re.findall(r"\{([^{}]*)\}", fs)
    args = re.sub(r"`[^`]*`", " ", args)
    args = re.sub(r"\"(?:\\.|[^\"\\])*\"|'(?:\\.|[^'\\])*'", " ", args)
    return args + " " + " ".join(exprs)


def is_handler(rel, text, kind):
    if Path(rel).suffix.lower() not in CODE_EXT or SKIP_HANDLER.search(rel):
        return False
    return bool(HANDLER_PATH.search(rel) or (kind == "server" and HANDLER_TEXT.search(text)))


def scan_logging(rel, text, kind):
    ext = Path(rel).suffix.lower()
    if ext not in CODE_EXT:
        return
    for i, line in enumerate(text.splitlines(), 1):
        m = LOG_CALL.search(line)
        if not m:
            continue
        args = call_args(line, m.end() - 1)
        where = " (client code: it prints in every visitor's browser console)" if kind == "client" else ""
        s = SENSITIVE.search(args)
        if s:
            hit(7, "high", rel, "", 0, f"log call includes `{s.group(0)}`; redact secrets and tokens before logging{where}", line, i)
        elif REQ_DUMP.search(args):
            hit(7, "medium", rel, "", 0, f"log call dumps request headers or body; log selected fields only{where}", line, i)
    if not is_handler(rel, text, kind):
        return
    for m in EMPTY_CATCH.finditer(text):
        hit(7, "medium", rel, text, m.start(), "error swallowed silently in a request handler; log it so failures and attacks leave a trace")
    for m in ERROR_LEAK.finditer(text):
        hit(7, "medium", rel, text, m.start(), "internal error details returned to the user; send a generic message and log the details")


# ---------- 8. Backups ----------
DESTRUCTIVE = [
    (re.compile(r"\btruncate\s+(?:table\s+)?[\w\".]+", re.I), "medium", "TRUNCATE wipes a table"),
    (re.compile(r"\bdelete\s+from\s+[\w\".]+\s*;", re.I), "medium", "DELETE without WHERE removes every row"),
    (re.compile(r"\bupdate\s+[\w\".]+\s+set\s+[^;]*?;", re.I | re.S), "check_where", "UPDATE without WHERE changes every row"),
    (re.compile(r"\bdrop\s+table\b", re.I), "info", "DROP TABLE"),
    (re.compile(r"\balter\s+table\s+[\w\".]+\s+drop\s+column\b", re.I), "info", "DROP COLUMN"),
]
BACKUP_JOB = re.compile(r"pg_dump|pg_dumpall|supabase\s+db\s+dump|firestore:backups|firestore\s+backups\s+schedules|gcloud\s+firestore\s+export"
                        r"|mongodump|litestream|wal-g|pgbackrest|\brestic\b|\bborg\b|rclone|simplebackups|backupdrill|aws\s+s3\s+sync", re.I)
BACKUP_FILE = re.compile(r"\.(?:ya?ml|sh|bash|toml|json|ts|js|py|cron|conf)$|Dockerfile|Makefile|crontab|Procfile|justfile", re.I)
MCP_FILE = re.compile(r"(?:^|/)(?:\.?mcp\.json|claude_desktop_config\.json|\.cursor/mcp\.json|\.vscode/mcp\.json|\.windsurf/mcp_config\.json|mcp_config\.json)$")


def scan_destructive_sql(rel, text):
    for rx, sev, label in DESTRUCTIVE:
        for m in rx.finditer(text):
            if sev == "check_where":
                if re.search(r"\bwhere\b", m.group(0), re.I):
                    continue
                if re.search(r"\b(?:create|replace)\s+(?:or\s+replace\s+)?(?:function|trigger|procedure)\b", text[max(0, m.start() - 600):m.start()], re.I):
                    continue
                sev_now = "medium"
            else:
                sev_now = sev
            hit(8, sev_now, rel, text, m.start(), f"{label}; confirm a tested backup exists before this runs in production")


def scan_mcp(rel, text):
    if not MCP_FILE.search(rel):
        return
    if re.search(r"supabase", text, re.I) and not re.search(r"read[-_]?only", text, re.I):
        hit(8, "medium", rel, text, re.search(r"supabase", text, re.I).start(),
            "Supabase MCP server configured without read-only mode; an AI agent could change or delete production data")
    m = re.search(r"(?:postgres(?:ql)?|mysql|mongodb(?:\+srv)?)://", text)
    if m:
        hit(8, "medium", rel, text, m.start(), "MCP server has a direct database connection; give agents read-only or development credentials")


def backup_findings(files, ctx, storage_used):
    jobs = [(r, t, m) for r, t in files if BACKUP_FILE.search(r) and not r.endswith(("scan.py", ".md"))
            for m in [BACKUP_JOB.search(t)] if m]
    if jobs:
        r, t, m = jobs[0]
        hit(8, "info", r, t, m.start(), "backup job found; confirm it runs on schedule, stores copies off-site, and has been restored once")
    elif ctx["supabase"]:
        hit(8, "info", "(project)", "", 0,
            "no backup job in the repo: the Supabase Free plan has no restorable backups (Pro keeps 7 days); confirm the plan or schedule `supabase db dump`")
    elif ctx["firebase"]:
        hit(8, "info", "(project)", "", 0,
            "no backup job in the repo: Firestore scheduled backups and point-in-time recovery are off until enabled")
    elif ctx["has_db"]:
        hit(8, "info", "(project)", "", 0, "no backup job found in the repo; confirm the database host backs it up and a restore has been tested")
    if ctx["supabase"] and storage_used:
        r, t, pos = storage_used
        hit(8, "info", r, t, pos, "app uses Supabase Storage: database backups do not include the files; copy buckets separately")


# ---------- 9. Monitoring ----------
ERROR_TRACKING = re.compile(r"@sentry/|sentry-sdk|sentry_sdk|sentry-cocoa|\bSentry\b|bugsnag|rollbar|honeybadger|@highlight-run|logrocket|dd-trace|@datadog/|newrelic|@appsignal|raygun|airbrake|elastic-apm|@betterstack|@logtail|@axiomhq|crashlytics", re.I)
HEALTH = re.compile(r"(?:^|/)(?:health|healthz|healthcheck|status|ping|live|ready)(?:/|\.|$)|[\"'`]/(?:api/)?(?:health|healthz|healthcheck|status|ping)[\"'`]", re.I)


def monitoring_findings(files, dep_text, handlers):
    corpus = dep_text + " " + " ".join(t for r, t in files if Path(r).suffix.lower() in CODE_EXT | {".plist", ".gradle", ".kts"})[:3_000_000]
    if not ERROR_TRACKING.search(corpus):
        hit(9, "medium", "(project)", "", 0, "no error-tracking library found (Sentry or similar); crashes and attacks on the server and in browsers go unnoticed")
    for r, t in files:
        m = re.search(r"sendDefaultPii\s*:\s*true|send_default_pii\s*=\s*True", t)
        if m:
            hit(9, "info", r, t, m.start(), "error tracking sends personal data by default; scrub it (see check 7)")
    if handlers and not any(HEALTH.search(r) or HEALTH.search(t) for r, t in files if Path(r).suffix.lower() in CODE_EXT):
        hit(9, "info", "(project)", "", 0, "no health endpoint found for an uptime monitor; add one that does a cheap database query")


# ---------- 10. Dependencies ----------
LOCKFILES = {"package-lock.json", "npm-shrinkwrap.json", "yarn.lock", "pnpm-lock.yaml", "bun.lockb", "bun.lock"}
KNOWN_HALLUCINATED = {"npm": {"react-codeshift"}, "pypi": {"huggingface-cli"}}
AUDIT_CI = re.compile(r"npm\s+audit|pnpm\s+audit|yarn\s+(?:npm\s+)?audit|bun\s+audit|pip-audit|osv-scanner|snyk\s+test|socket\s|trivy|safety\s+check|dependency-review-action|govulncheck|cargo\s+audit", re.I)
UPDATE_BOTS = re.compile(r"(?:^|/)(?:\.github/dependabot\.ya?ml|renovate\.json5?|\.renovaterc(?:\.json)?|\.github/renovate\.json5?)$")


def ver_tuple(v):
    m = re.match(r"(\d+)\.(\d+)\.(\d+)", v or "")
    return tuple(int(x) for x in m.groups()) if m else None


def resolved_versions(root, pkg_dir, names):
    out = {}
    base = root / pkg_dir
    lock = base / "package-lock.json"
    if lock.is_file():
        try:
            data = json.loads(lock.read_text(errors="ignore"))
            pk = data.get("packages", {})
            for n in names:
                v = pk.get(f"node_modules/{n}", {}).get("version") or data.get("dependencies", {}).get(n, {}).get("version")
                if v:
                    out[n] = (v, "package-lock.json")
        except Exception:
            pass
    for fname, rx in (("pnpm-lock.yaml", r"(?m)^\s+/?{n}@(\d+\.\d+\.\d+[\w.\-]*)"),
                      ("yarn.lock", r"(?m)^\"?{n}@[^\n]*:\n\s+version:?\s+\"?(\d+\.\d+\.\d+[\w.\-]*)"),
                      ("bun.lock", r"\"{n}\":\s*\[\s*\"{n}@(\d+\.\d+\.\d+[\w.\-]*)")):
        f = base / fname
        if f.is_file():
            t = f.read_text(errors="ignore")
            for n in names:
                if n not in out:
                    m = re.search(rx.replace("{n}", re.escape(n)), t)
                    if m:
                        out[n] = (m.group(1), fname)
    return out


def next_findings(rel, text, ver, source, has_app_dir, has_middleware):
    t = ver_tuple(ver)
    shown = f"next {ver} ({source})"
    if not t:
        return
    if "canary" in ver:
        hit(10, "medium", rel, text, 0, "Next.js canary release: check it against CVE-2025-29927 and CVE-2025-55182 advisories", shown)
        return
    mw = ((11, 1, 4) <= t < (12, 3, 5)) or ((13, 0, 0) <= t < (13, 5, 9)) or ((14, 0, 0) <= t < (14, 2, 25)) or ((15, 0, 0) <= t < (15, 2, 3))
    if mw:
        hit(10, "high" if has_middleware else "medium", rel, text, 0,
            "Next.js version has the middleware auth bypass (CVE-2025-29927); upgrade to the latest patch of your major", shown)
    fixed = {(15, 0): (15, 0, 5), (15, 1): (15, 1, 9), (15, 2): (15, 2, 6), (15, 3): (15, 3, 6), (15, 4): (15, 4, 8), (15, 5): (15, 5, 7), (16, 0): (16, 0, 7)}
    key = t[:2]
    if key in fixed and t < fixed[key]:
        hit(10, "high" if has_app_dir else "medium", rel, text, 0,
            "Next.js version is exposed to React2Shell remote code execution (CVE-2025-55182); upgrade to the latest patch release", shown)


def dependency_findings(root, files, all_paths, tracked):
    texts = dict(files)
    path_set = set(all_paths)
    bots = [p for p in all_paths if UPDATE_BOTS.search(p)]
    ci = any(AUDIT_CI.search(t) for r, t in files if r.startswith(".github/workflows/") or r.endswith((".gitlab-ci.yml", "bitbucket-pipelines.yml")) or "/.circleci/" in r)
    any_manifest = False
    for rel in sorted(p for p in all_paths if Path(p).name == "package.json"):
        text = texts.get(rel)
        if text is None:
            continue
        try:
            pkg = json.loads(text)
        except Exception:
            continue
        any_manifest = True
        d = Path(rel).parent.as_posix()
        d = "" if d == "." else d + "/"
        deps = {**pkg.get("dependencies", {}), **pkg.get("devDependencies", {})}
        if not deps:
            continue
        locks = [d + n for n in LOCKFILES if d + n in path_set]
        if not locks:
            hit(10, "high", rel, "", 0, "no lockfile next to package.json; every install can pull different, possibly compromised, versions")
        elif tracked is not None and not any(l in tracked for l in locks):
            hit(10, "medium", locks[0], "", 0, "lockfile exists but is not committed to git")
        for name, spec in deps.items():
            s = str(spec).strip()
            if s in {"*", "latest", "x", ""} or s.startswith(("git+", "git:", "github:", "http:", "https:")):
                hit(10, "medium", rel, text, text.find(f'"{name}"'), f"dependency `{name}` is not pinned to a version range ({s or 'empty'})")
            if name in KNOWN_HALLUCINATED["npm"]:
                hit(10, "high", rel, text, text.find(f'"{name}"'), f"`{name}` is a known AI-hallucinated package name; confirm it is intended")
        for script in ("preinstall", "install", "postinstall"):
            if script in pkg.get("scripts", {}):
                hit(10, "info", rel, text, text.find(f'"{script}"'), f"`{script}` script runs on every install; confirm what it does")
        watch = [n for n in ("next", "react-server-dom-webpack", "react-server-dom-turbopack", "react-server-dom-parcel") if n in deps]
        if watch:
            res = resolved_versions(root, d, watch)
            for n in watch:
                ver, src = res.get(n, (re.sub(r"^[\^~>=<\s]+", "", str(deps[n])), "package.json range; installed version may be newer"))
                if n == "next":
                    has_app = any(p.startswith((d + "app/", d + "src/app/")) for p in all_paths)
                    has_mw = any(re.fullmatch(re.escape(d) + r"(?:src/)?(?:middleware|proxy)\.(?:ts|js|mjs)", p) for p in all_paths)
                    next_findings(rel, text, ver, src, has_app, has_mw)
                elif ver in {"19.0.0", "19.1.0", "19.1.1", "19.2.0"}:
                    hit(10, "high", rel, text, text.find(f'"{n}"'), f"{n} {ver} is affected by React2Shell (CVE-2025-55182); upgrade", f"{n} {ver} ({src})")
    for rel in sorted(p for p in all_paths if Path(p).name.startswith("requirements") and p.endswith(".txt")):
        text = texts.get(rel, "")
        any_manifest = True
        loose = []
        for line in text.splitlines():
            line = line.split("#")[0].strip()
            if not line or line.startswith(("-", "git+", "http")):
                continue
            name = re.split(r"[<>=!~\[;@ ]", line, maxsplit=1)[0]
            if name.lower() in KNOWN_HALLUCINATED["pypi"]:
                hit(10, "high", rel, text, text.find(name), f"`{name}` is a known AI-hallucinated package name; confirm it is intended")
            if "==" not in line and "@" not in line:
                loose.append(name)
        if loose:
            hit(10, "medium", rel, text, 0, f"{len(loose)} unpinned requirement(s) ({', '.join(loose[:5])}); pin versions or use a lockfile (uv, poetry, pip-tools)")
    for rel in sorted(p for p in all_paths if Path(p).name == "pyproject.toml"):
        any_manifest = True
        d = Path(rel).parent.as_posix()
        d = "" if d == "." else d + "/"
        t = texts.get(rel, "")
        if re.search(r"dependencies\s*=\s*\[\s*\"", t) or "[tool.poetry.dependencies]" in t:
            if not any(d + n in path_set for n in ("uv.lock", "poetry.lock", "pdm.lock", "requirements.txt", "requirements.lock")):
                hit(10, "medium", rel, "", 0, "pyproject.toml without a lockfile (uv.lock, poetry.lock); installs are not reproducible")
    for rel in sorted(p for p in all_paths if Path(p).name == "Package.swift"):
        any_manifest = True
        d = Path(rel).parent.as_posix()
        d = "" if d == "." else d + "/"
        if d + "Package.resolved" not in path_set and not any(p.endswith("swiftpm/Package.resolved") for p in all_paths):
            hit(10, "info", rel, "", 0, "no Package.resolved committed; fine for a library, but an app should commit it")
    if any_manifest and not bots and not ci:
        hit(10, "medium", "(project)", "", 0,
            "no Dependabot or Renovate config and no audit step in CI; new advisories won't reach you (repo-level Dependabot alerts are not visible here)")


def all_paths(root, include_build):
    skip = SKIP_DIRS if include_build else SKIP_DIRS | BUILD_DIRS
    out = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in skip or d == ".github"]
        for name in filenames:
            out.append((Path(dirpath) / name).relative_to(root).as_posix())
    return out


LIMIT = 25


def report(root, scanned, hints, show_all, checks):
    print(f"Vibe app security scan: {root}")
    print(f"Files scanned: {scanned}   Stack hints: {', '.join(hints) or 'none detected'}\n")
    for check in checks:
        items = sorted((f for f in findings if f["check"] == check),
                       key=lambda f: (ORDER[f["severity"]], f["file"], f["line"]))
        high = sum(f["severity"] == "high" for f in items)
        print(f"== {check}. {TITLES[check]}: {len(items)} lead(s), {high} high ==")
        shown = items if show_all else items[:LIMIT]
        for f in shown:
            loc = f["file"] + (f":{f['line']}" if f["line"] else "")
            print(f"[{f['severity'].upper()}] {loc}  {f['message']}")
            if f["text"]:
                print(f"        {f['text']}")
        if len(items) > len(shown):
            print(f"... {len(items) - len(shown)} more lower-severity leads (rerun with --all)")
        if not items:
            print("no leads from pattern matching (this is not a PASS; confirm with the check in SKILL.md)")
        print()
    print("These are leads, not verdicts. Live settings (RLS state, bucket visibility, plan backups, "
          "provider spend limits and alerts, uptime monitors, platform firewall) are not visible from code.")


def main():
    if hasattr(signal, "SIGPIPE"):
        signal.signal(signal.SIGPIPE, signal.SIG_DFL)
    ap = argparse.ArgumentParser()
    ap.add_argument("root")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--include-build", action="store_true")
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--checks", default="1,2,3,4,5,6,7,8,9,10")
    args = ap.parse_args()
    try:
        checks = sorted({int(c) for c in args.checks.split(",") if c.strip()} & set(TITLES))
    except ValueError:
        raise SystemExit("--checks takes numbers 1-10, e.g. --checks 1,4,10")
    if not checks:
        raise SystemExit("--checks takes numbers 1-10, e.g. --checks 1,4,10")
    root = Path(args.root).resolve()
    if not root.is_dir():
        raise SystemExit(f"not a directory: {root}")

    files = []
    for path in walk(root, args.include_build):
        text = read_text(path)
        if text is not None:
            files.append((path.relative_to(root).as_posix(), text))

    tracked = tracked_files(root)
    dep_text = " ".join(t.lower() for r, t in files if Path(r).name in DEP_FILES)
    names = {Path(r).name for r, _ in files}
    ctx = {
        "supabase": "supabase" in dep_text or any(r.startswith("supabase/") for r, _ in files),
        "firebase": "firebase" in dep_text or bool(names & {"firebase.json", "firestore.rules", "storage.rules", ".firebaserc"}),
        "rate_lib": bool(RATE_LIBS.search(dep_text)),
        "has_db": bool(re.search(r"prisma|drizzle|typeorm|sequelize|mongoose|knex|\bpg\b|postgres|mysql|sqlalchemy|psycopg|asyncpg|django|mongodb|redis|sqlite", dep_text)),
    }
    paths = all_paths(root, args.include_build)
    storage_used = None

    handlers = 0
    for rel, text in files:
        name = Path(rel).name
        if any(part in BUILD_DIRS for part in Path(rel).parts[:-1]):
            scan_secrets(rel, text, "build")
            continue
        if name.startswith(".env"):
            scan_env_file(rel, text, tracked)
            continue
        kind = classify(rel, text)
        scan_secrets(rel, text, kind)
        scan_public_names(rel, text)
        scan_client_leaks(rel, text, kind)
        scan_storage_code(rel, text)
        scan_auth_patterns(rel, text, kind)
        handlers += scan_handler(rel, text, kind, ctx)
        scan_input_code(rel, text, kind)
        scan_logging(rel, text, kind)
        scan_mcp(rel, text)
        if storage_used is None:
            sm = re.search(r"\.storage\s*\.from\(", text)
            if sm:
                storage_used = (rel, text, sm.start())
        if rel.endswith(".rules") or name == "database.rules.json":
            scan_firebase_rules(rel, text)
        if name == "config.toml" and rel.startswith("supabase/"):
            scan_supabase_config(rel, text)
        if "--no-verify-jwt" in text and name != "scan.py" and not name.endswith((".md", ".mdx")):
            hit(3, "medium", rel, text, text.index("--no-verify-jwt"), "function deployed without JWT verification; confirm it verifies the caller itself")
    scan_sql([(r, t) for r, t in files if r.endswith(".sql")], ctx)
    for r, t in files:
        if r.endswith(".sql"):
            scan_destructive_sql(r, t)
    backup_findings(files, ctx, storage_used)
    monitoring_findings(files, dep_text, handlers)
    dependency_findings(root, files, paths, tracked)

    envs = [r for r, _ in files if Path(r).name.startswith(".env") and not r.endswith((".example", ".sample", ".template", ".dist"))]
    if envs and tracked is None:
        gi = next((t for r, t in files if r == ".gitignore"), "")
        if not re.search(r"^\s*\.env", gi, re.M):
            hit(4, "medium", ".gitignore", "", 0, "no .gitignore rule for .env files; secrets could be committed")
    if ctx["supabase"] and not handlers:
        hit(3, "info", "(project)", "", 0,
            "no server handlers found: access control rests on the database rules, so check 1 is the real gate and route guards are cosmetic")

    selected = [f for f in findings if f["check"] in checks]
    findings[:] = selected
    if args.json:
        print(json.dumps({"root": str(root), "stack": stack_hints(names, dep_text, ctx), "checks": checks, "findings": findings}, indent=2))
    else:
        report(root, len(files), stack_hints(names, dep_text, ctx), args.all, checks)


if __name__ == "__main__":
    main()
