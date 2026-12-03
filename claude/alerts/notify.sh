#!/usr/bin/env bash
# ~/.dotfiles/claude/alerts/notify.sh -> symlinked to ~/.config/claude-alerts/notify.sh by install.sh.
# What it is for: lets Claude Code (and you) reach your phone. Claude runs it when a long job finishes or it is
# blocked (rule in ~/.claude/CLAUDE.md), and Notification hooks in ~/.claude/settings.json run it with --hook
# when a session waits for a permission or an answer. Each machine posts to its own Slack workspace: only the
# untracked webhook file differs (written by dotfiles-guide, step 5).
# Send a one-line message to the private Slack channel behind ~/.config/claude-alerts/slack_webhook.
#   notify.sh "message"        from any Claude Code session (message is prefixed with the session's folder)
#   notify.sh --hook           as a Claude Code Notification hook (reads the hook JSON from stdin)
# The webhook URL is a secret: it is only read from the file, never printed.
set -euo pipefail
# The file may start with comment lines; the URL is its first line starting with https://
url="$(grep -m1 '^https://' "$HOME/.config/claude-alerts/slack_webhook" | tr -d '[:space:]')"
if [ "${1:-}" = "--hook" ]; then
  read -r -d '' input || true
  where="$(printf '%s' "$input" | python3 -c 'import json,os,sys
try: d=json.load(sys.stdin)
except Exception: d={}
print(os.path.basename(d.get("cwd") or os.getcwd()))' 2>/dev/null || basename "$PWD")"
  what="$(printf '%s' "$input" | python3 -c 'import json,sys
try: print(json.load(sys.stdin).get("message") or "waiting for your input")
except Exception: print("waiting for your input")' 2>/dev/null || echo 'waiting for your input')"
  msg="⏳ [$where] $what"
else
  msg="[$(basename "$PWD")] ${1:-Claude Code needs your attention}"
fi
payload="$(python3 -c 'import json,sys; print(json.dumps({"text": sys.argv[1][:1500]}))' "$msg")"
curl -sS -o /dev/null --max-time 10 -X POST -H 'Content-type: application/json' --data "$payload" "$url" || true
