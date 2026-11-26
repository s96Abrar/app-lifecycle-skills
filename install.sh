#!/usr/bin/env bash
set -euo pipefail

usage() {
  cat <<'EOF'
Usage: ./install.sh [--user | --project DIR] [--force] [--dry-run]

  --user          Install to ~/.claude/skills (available in every project). Default.
  --project DIR   Install to DIR/.claude/skills (only that repo; commit it to share with the team).
  --force         Replace skills that already exist (old copy is backed up first).
  --dry-run       Show what would happen without changing anything.
EOF
}

SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/skills"
DEST="$HOME/.claude/skills"
FORCE=0
DRY=0

while [[ $# -gt 0 ]]; do
  case "$1" in
    --user) DEST="$HOME/.claude/skills"; shift ;;
    --project)
      [[ $# -ge 2 ]] || { usage; exit 1; }
      [[ -d "$2" ]] || { echo "Not a directory: $2" >&2; exit 1; }
      DEST="$(cd "$2" && pwd)/.claude/skills"; shift 2 ;;
    --force) FORCE=1; shift ;;
    --dry-run) DRY=1; shift ;;
    -h|--help) usage; exit 0 ;;
    *) echo "Unknown option: $1" >&2; usage; exit 1 ;;
  esac
done

[[ -d "$SRC" ]] || { echo "skills/ folder not found next to install.sh" >&2; exit 1; }

run() { if [[ $DRY -eq 1 ]]; then echo "  would run: $*"; else "$@"; fi; }

echo "Installing into $DEST"
run mkdir -p "$DEST"

STAMP="$(date +%Y%m%d-%H%M%S)"
installed=0; skipped=0

for dir in "$SRC"/*/; do
  name="$(basename "$dir")"
  target="$DEST/$name"
  if [[ -e "$target" ]]; then
    if [[ $FORCE -eq 1 ]]; then
      backup="$DEST/.backup-$STAMP/$name"
      echo "  replace  $name (backup: $backup)"
      run mkdir -p "$DEST/.backup-$STAMP"
      run mv "$target" "$backup"
    else
      echo "  skip     $name (exists; use --force to replace)"
      skipped=$((skipped + 1))
      continue
    fi
  else
    echo "  install  $name"
  fi
  run cp -R "$dir" "$target"
  [[ -f "$target/scripts/scan.py" && $DRY -eq 0 ]] && chmod +x "$target/scripts/scan.py"
  installed=$((installed + 1))
done

echo
if [[ $DRY -eq 1 ]]; then echo "Dry run: $installed would be installed, $skipped skipped."; exit 0; fi
echo "Done: $installed installed, $skipped skipped."
echo "Restart Claude Code (or start a new session) to load them; check with /skills."
