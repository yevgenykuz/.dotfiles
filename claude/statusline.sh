#!/usr/bin/env bash
# ~/.dotfiles/claude/statusline.sh -> symlinked to ~/.claude/statusline.sh by install.sh (install_claude_config).
# What it is for: Claude Code's status line (the "statusLine" key in claude/settings.base.json). It shows how much
# of the claude.ai subscription quota is used, e.g.
#   5h ▰▰▱▱▱ 23% ↻2h14m │ wk ▰▰▰▱▱ 41% ↻3d4h
# 5h = the rolling 5-hour window, wk = the 7-day window, ↻ = time until that window resets. A third "spend" part
# only appears behind a Claude apps gateway with a spend limit (daily/weekly/monthly); Pro/Max have none.
# Claude Code pipes session JSON on stdin and re-runs this after every reply, and every 60s (refreshInterval) so
# the countdowns tick. rate_limits only arrives after the session's first reply, and only on Pro/Max subscriptions.
# Colors: green < 50%, yellow < 80%, red from 80%. Needs jq.

# One jq call: "pct resets_at" per window, "-" when the window is absent.
read -r h5 h5r wk wkr sp spr spp < <(jq -r '
  def w(x): if x.used_percentage == null then "- -" else "\(x.used_percentage) \(x.resets_at // 0)" end;
  .rate_limits // {} | "\(w(.five_hour // {})) \(w(.seven_day // {})) \(w(.spend_limit // {})) \(.spend_limit.period // "-")"
' 2>/dev/null)

now=$(date +%s)

left() { # seconds until $1 -> 2h14m / 3d4h / 12m
  local s=$(( $1 - now ))
  (( $1 == 0 || s <= 0 )) && return
  if (( s >= 86400 )); then printf '↻%dd%dh' $((s / 86400)) $((s % 86400 / 3600))
  elif (( s >= 3600 )); then printf '↻%dh%dm' $((s / 3600)) $((s % 3600 / 60))
  else printf '↻%dm' $(( (s + 59) / 60 )); fi
}

part() { # label pct resets_at -> colored "5h ▰▰▱▱▱ 23% ↻2h14m"
  local label=$1 pct=${2%.*} reset=$3 color bar="" i filled
  if (( pct >= 80 )); then color=31; elif (( pct >= 50 )); then color=33; else color=32; fi
  filled=$(( (pct + 10) / 20 ))   # 5 blocks of 20%; spend can pass 100%, the bar just stays full
  for i in 1 2 3 4 5; do (( i <= filled )) && bar+="▰" || bar+="▱"; done
  printf '\033[2m%s\033[0m \033[%sm%s %d%%\033[0m \033[2m%s\033[0m' "$label" "$color" "$bar" "$pct" "$(left "$reset")"
}

out=()
[ "${h5:--}" != "-" ] && out+=("$(part 5h "$h5" "$h5r")")
[ "${wk:--}" != "-" ] && out+=("$(part wk "$wk" "$wkr")")
if [ "${sp:--}" != "-" ]; then
  case "$spp" in daily) l=day ;; weekly) l=week ;; monthly) l=month ;; *) l=spend ;; esac
  out+=("$(part "$l" "$sp" "$spr")")
fi

if (( ${#out[@]} == 0 )); then
  printf '\033[2mquota: after first reply\033[0m\n'
else
  sep=$'  \033[2m│\033[0m  '
  printf '%s' "${out[0]}"; for p in "${out[@]:1}"; do printf '%s%s' "$sep" "$p"; done; printf '\n'
fi
