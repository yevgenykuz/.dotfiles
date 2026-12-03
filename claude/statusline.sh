#!/usr/bin/env bash
# ~/.dotfiles/claude/statusline.sh -> symlinked to ~/.claude/statusline.sh by install.sh (install_claude_config).
# What it is for: Claude Code's status line (the "statusLine" key in claude/settings.base.json). It shows how much
# of the claude.ai subscription quota is used, then how full the context window is, e.g.
#   5h ▰▰▱▱▱ 23% ↻2h14m │ wk ▰▰▰▱▱ 41% ↻3d4h │ ctx ▰▰▱▱▱ 34%
# 5h = the rolling 5-hour window, wk = the 7-day window, ↻ = time until that window resets. A "spend" part
# (day/week/month) only appears behind a Claude apps gateway with a spend limit; Pro/Max have none.
# Fallback: rate_limits only comes on Pro/Max/Ultra (or behind such a gateway), not on Team/Enterprise seats or
# API keys. With no quota data the line shows the estimated session cost instead:
#   ctx ▰▰▱▱▱ 34% │ $1.20 session
# That cost is Claude Code's estimate at list price: not your bill or seat allowance, and it resets on /clear.
# Claude Code pipes session JSON on stdin and re-runs this after every reply, and every 60s (refreshInterval) so
# the countdowns tick. It runs locally only: no API calls, no tokens. Quota and context data arrive after the
# session's first reply. Colors: green < 50%, yellow < 80%, red from 80%. Needs jq.

# One jq call: "pct resets_at" per quota window, spend period, context %, session cost; "-" when absent.
read -r h5 h5r wk wkr sp spr spp ctx cost < <(jq -r '
  def w(x): if x.used_percentage == null then "- -" else "\(x.used_percentage) \(x.resets_at // 0)" end;
  (.rate_limits // {}) as $r
  | "\(w($r.five_hour // {})) \(w($r.seven_day // {})) \(w($r.spend_limit // {})) \($r.spend_limit.period // "-")"
    + " \(.context_window.used_percentage // "-") \(.cost.total_cost_usd // "-")"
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
  printf '\033[2m%s\033[0m \033[%sm%s %d%%\033[0m' "$label" "$color" "$bar" "$pct"
  reset="$(left "$reset")"
  [ -n "$reset" ] && printf ' \033[2m%s\033[0m' "$reset"
  return 0
}

out=()
[ "${h5:--}" != "-" ] && out+=("$(part 5h "$h5" "$h5r")")
[ "${wk:--}" != "-" ] && out+=("$(part wk "$wk" "$wkr")")
if [ "${sp:--}" != "-" ]; then
  case "$spp" in daily) l=day ;; weekly) l=week ;; monthly) l=month ;; *) l=spend ;; esac
  out+=("$(part "$l" "$sp" "$spr")")
fi
quota=${#out[@]}
[ "${ctx:--}" != "-" ] && out+=("$(part ctx "$ctx" 0)")
# fallback: no quota data on this plan (Team/Enterprise seat, API key) -> estimated session cost
if (( quota == 0 )) && [ "${cost:--}" != "-" ]; then
  out+=("$(printf '$%.2f \033[2msession\033[0m' "$cost")")
fi

if (( ${#out[@]} == 0 )); then
  printf '\033[2musage: after first reply\033[0m\n'
else
  sep=$'  \033[2m│\033[0m  '
  printf '%s' "${out[0]}"; for p in "${out[@]:1}"; do printf '%s%s' "$sep" "$p"; done; printf '\n'
fi
