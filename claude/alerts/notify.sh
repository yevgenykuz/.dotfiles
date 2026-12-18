#!/usr/bin/env bash
# ~/.dotfiles/claude/alerts/notify.sh -> symlinked to ~/.config/claude-alerts/notify.sh by install.sh.
# What it is for: lets Claude Code reach your phone. Notification hooks in ~/.claude/settings.json (from
# claude/settings.base.json) run it with --hook when a session waits for a permission or an answer, or has sat
# idle waiting for your next prompt (a finished job, a question for you). Each machine posts to its own Slack
# workspace: only the untracked webhook file differs (written by dotfiles-guide, step 5).
# Send a one-line message to the private Slack channel behind ~/.config/claude-alerts/slack_webhook.
#   notify.sh "message"        by hand, e.g. a test (message is prefixed with the current folder's name)
#   notify.sh --hook           as a Claude Code Notification hook (reads the hook JSON from stdin)
#   notify.sh --as <label> "message"   prefixed with [label] instead (scripts/claude-usage-report uses it)
# The webhook URL is a secret: it is only read from the file, never printed, and handed to curl on stdin (as a
# curl config line), not as an argument, so it doesn't show in `ps`.
set -euo pipefail
# The file may start with comment lines; the URL is its first line starting with https://
url="$(grep -m1 '^https://' "$HOME/.config/claude-alerts/slack_webhook" | tr -d '[:space:]')"
# It goes into a quoted curl config value: refuse anything that could break out of the quotes
if ! [[ "$url" =~ ^https://[A-Za-z0-9._~:/?#@!\&\'()*+,\;=%-]+$ ]]; then
  echo "notify.sh: no usable https:// URL in ~/.config/claude-alerts/slack_webhook" >&2
  exit 1
fi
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
elif [ "${1:-}" = "--as" ]; then
  msg="[${2:-claude}] ${3:-Claude Code needs your attention}"
else
  msg="[$(basename "$PWD")] ${1:-Claude Code needs your attention}"
fi
payload="$(python3 -c 'import json,sys; print(json.dumps({"text": sys.argv[1][:1500]}))' "$msg")"
# Slack answers 200 when it took the message; anything else (404/410: webhook revoked) is reported, never the URL.
# As a hook it still exits 0, so a Slack problem never gets in a session's way; by hand or from a script it exits 1.
code="$(printf 'url = "%s"\n' "$url" |
  curl -sS -o /dev/null -w '%{http_code}' --max-time 10 -X POST -H 'Content-type: application/json' \
    --data "$payload" -K -)" || code="${code:-000}"
if [ "$code" != "200" ]; then
  echo "notify.sh: Slack did not take the message (HTTP $code); check ~/.config/claude-alerts/slack_webhook" >&2
  [ "${1:-}" = "--hook" ] || exit 1
fi
