# App Lifecycle Skills for Claude Code

Nine skills that take an app from idea to launch and keep it secure afterwards. `app-lifecycle-orchestrator` tells Claude which of the other eight to run, in what order, and how to merge their findings.

| Group | Skill | Use it for |
|-------|-------|------------|
| Discover | `pre-launch-icp-research` | Who to build for, positioning, v1 scope |
| Protect | `vibe-app-security-check` | Ten-point static ship check: DB rules, storage, server auth, secrets, rate limits, validation, logging, backups, monitoring, dependencies |
| | `secure-app-server-comm` | TLS, pinning, token storage, leak checks in the client |
| | `security-self-test` | ZAP scan, authorization/IDOR/JWT test harness, CI security (staging only) |
| | `launch-data-protection-audit` | Data inventory, vendors, privacy policy vs code, deletion/export, evidence pack |
| Experience | `ui-states-audit` | Empty, loading, error, offline, permission, session-expired and other non-happy-path states |
| Perform | `optimistic-app-launch` | Native cold launch blocked on network calls |
| | `web-perf-pass` | Measured web/backend/DB speed-up |
| Orchestrate | `app-lifecycle-orchestrator` | SDLC documents (PRD, TRD, App Flow, UI/UX Design Brief, Implementation Plan), build order, pre-launch gate, deployment with WAF + adaptive rate limiting + DDoS runbook, maintenance triggers |

The orchestrator's phases: Discover → Requirements (PRD, TRD) → Design and plan (App Flow, Design Brief, Implementation Plan) → Build → Pre-launch gate → Deploy and edge defense → Launch. Templates live in `skills/app-lifecycle-orchestrator/references/`.

## Install

### Claude Code plugin (recommended)

```
/plugin install app-lifecycle-skills --marketplace s96Abrar/app-lifecycle-skills
```

On older Claude Code versions, use two steps:

```
/plugin marketplace add s96Abrar/app-lifecycle-skills
/plugin install app-lifecycle-skills@app-lifecycle-skills
```

Update later with `/plugin marketplace update app-lifecycle-skills`.

### skills.sh (Claude Code, Cursor, Codex and other agents)

Needs Node.js. Installs into the current project by default; add `-g` to install for your user (every project).

```bash
npx skills add s96Abrar/app-lifecycle-skills            # pick skills and agents interactively
npx skills add s96Abrar/app-lifecycle-skills --list     # list the skills without installing
npx skills add s96Abrar/app-lifecycle-skills -g --all   # all skills, all detected agents, no prompts
npx skills add s96Abrar/app-lifecycle-skills -g -a claude-code -s '*' -y   # all skills, Claude Code only
npx skills add s96Abrar/app-lifecycle-skills -s vibe-app-security-check     # one skill
```

Update later with `npx skills update`. Remove with `npx skills remove <skill>`.

### Install script

macOS / Linux:

```bash
unzip app-lifecycle-skills.zip
cd app-lifecycle-skills
chmod +x install.sh
./install.sh --dry-run          # preview
./install.sh                    # personal: ~/.claude/skills (every project)
./install.sh --project ~/code/my-app   # or: one repo's .claude/skills (commit to share)
```

Existing skills with the same name are skipped. Add `--force` to replace them; the old copies go to `.backup-<timestamp>/` in the same folder.

Manual install (any OS, including Windows): copy each folder inside `skills/` to `~/.claude/skills/` (Windows: `%USERPROFILE%\.claude\skills\`). Each skill must sit at `skills/<name>/SKILL.md`, not nested one level deeper.

Then restart Claude Code or open a new session, and run `/skills` to confirm all nine are listed.

## Updating the orchestrator on claude.ai

`app-lifecycle-orchestrator.zip` (separate download) contains only the orchestrator with its `references/` folder. On claude.ai: Customize → Skills → delete the existing `app-lifecycle-orchestrator` → "+" → Create skill → Upload a skill → choose the zip.

Skills enabled on claude.ai also load in Claude Code when you're signed in with the same account (they show under claude.ai sync in `/skills`). If you install this bundle locally as well, you may see both copies; keep one route.

## Requirements by skill

Nothing is required to install. Some steps call tools on your machine when they run:

| Skill | Tools it uses |
|-------|---------------|
| vibe-app-security-check | Python 3 for `scripts/scan.py`; optional `npm audit`, `pip-audit`, `osv-scanner` |
| security-self-test | Docker (`zaproxy/zap-stable`), a staging URL, test accounts |
| secure-app-server-comm | `rg` (ripgrep), `openssl`; mitmproxy / Charles / Proxyman for the interception test |
| web-perf-pass | Node (`npx lighthouse`, `depcheck`), Chrome |
| optimistic-app-launch | Xcode Instruments, Network Link Conditioner |
| launch-data-protection-audit | `rg`; optional `gitleaks` / `trufflehog` |
| app-lifecycle-orchestrator (Phase 5) | An account with your host's WAF (Vercel Firewall, Cloudflare, AWS WAF…); optional Terraform or the provider CLI; Redis for the anomaly scorer |

## Use

Name the skill or describe the job; Claude Code picks skills by their descriptions.

```text
Run app-lifecycle-orchestrator Workflow A for <idea>. App shape: native + API. Stop at every phase gate.
Workflow B on this repo, audit only, no code changes, staging at https://staging.example.com.
I added Sentry and a /api/chat endpoint. Apply the Workflow C triggers.
Write the PRD and TRD for <idea> from positioning.md; stop for approval after each.
Run Phase 5 for my app on Cloudflare in front of Coolify. Staging first.
Run the Phase 4 gate and Phase 5 checklist for v1.4 against staging.
```

Single skills work on their own too: "run vibe-app-security-check", "ui-states-audit on the onboarding flow", and so on.

## Notes

- `security-self-test` writes to `security-reports/`, which can contain tokens. Add it to `.gitignore`.
- Active scans and the authorization harness run against staging only. The skills stop and ask before touching production.
- If you also use these skills on claude.ai, the copies there are separate. Update both when you change one.

## License

MIT. See [LICENSE](LICENSE).
