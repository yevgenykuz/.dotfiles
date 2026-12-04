#!/usr/bin/env python3
"""Claude Code PreToolUse hook (Bash): make Claude ask before risky shell commands, and refuse catastrophic ones.

Tracked at ~/.dotfiles/claude/hooks/risk-guard.py; install.sh COPIES it to ~/.claude/hooks/risk-guard.py
(like dir-guard.py: editing the repo version changes nothing until `install.sh --claude-only`).
Wired in ~/.claude/settings.json (from claude/settings.base.json) as a PreToolUse hook on Bash.

Categories (each command can match several; any "deny" wins):
  install      ask   installing or pulling anything: package managers, npx/uvx, images, charts, toolchains,
                     git clone, downloads (wget, curl -o, curl | sh)
  destroy      ask   recursive/forced deletes, find -delete, rsync --delete, shred; git work that can be lost
                     (reset --hard, clean -f, checkout/restore of files, branch -D, stash drop, rebase,
                     filter-branch, reflog expire, gc --prune, push --delete); chmod/chown -R
  catastrophic DENY  dd to a device, mkfs, disk partitioning/erasing, rm -rf of / ~ $HOME,
                     git push --force to main/master
  privilege    ask   sudo/su, cron, launchctl, systemctl, defaults write, git config --global/--system writes,
                     macOS security switches (spctl, csrutil, nvram, tccutil, trusted certs)
  infra        ask   changing kubectl/helm/terraform/aws/gcloud/az/docker resources
  github       ask   actions others see: PRs, issues, releases, repo settings, secrets, workflows, gh api writes
  exfil        ask   data leaving the machine: curl/wget sending data, scp/sftp/rsync to a host, ssh, nc/socat,
                     python -m http.server
  secrets      ask   printing environment/history, tokens (gh/gcloud/az/aws/op/vault/keychain/kube secrets),
                     touching secret files (.env, .npmrc, .netrc, keys, credentials.json)

Matching is a best-effort pattern check anywhere in the command (also after sudo or cd x &&, inside sh -c or
$(...), with a path in front), so a false match only costs a prompt. "deny" patterns only match at a command
position, so text that merely mentions them (a commit message, a grep) isn't refused. Fails safe: an internal
error asks.

Usage:
  risk-guard.py             hook mode: reads the PreToolUse JSON on stdin, prints a decision or nothing
  risk-guard.py --test CMD  prints the decision for CMD (exit 0 if it asks or denies, 1 if it passes)
"""
import json
import re
import sys

# Loose: a program name after start / whitespace / separator / quote / $( / backtick, optionally with a path.
B = r"(?:^|(?<=[\s;&|(`'\"$]))(?:[\w./~-]*/)?"
# Strict (deny only): a real command position - start, after a separator, $(, or sh -c '...' - after optional
# sudo/env/command/exec/nohup/time and a path.
C = (r"(?:^|(?<=[;&|(`])|(?<=\$\()|(?<=-c ')|(?<=-c \"))\s*"
     r"(?:(?:sudo|doas|env|command|exec|nohup|time)\s+(?:-\S+\s+)*)*(?:[\w./~-]*/)?")
OPT = r"(?:\s+-{1,2}[\w.=:/-]+)*"           # flags between a program and its subcommand: pip -q install
KOPT = r"(?:\s+--?[\w-]+(?:[= ][^\s;&|]+)?)*?"  # flags with values: kubectl -n ns, helm --kube-context x
SEG = r"[^;&|\n]*"                           # rest of the same simple command
GIT = r"git(?:\s+-[Cc]\s+\S+|\s+--[\w-]+(?:=\S+)?)*\s+"

RULES = []  # (decision, category, label, regex)


def add(decision, cat, label, rx):
    RULES.append((decision, cat, label, re.compile(rx)))


def prog(cat, names, subs=None, label=None, decision="ask"):
    rx = B + r"(?:" + names + r")"
    rx += (OPT + r"\s+(?:" + subs + r")(?![\w-])") if subs else r"(?=\s|$|[;&|)`'\"])"
    add(decision, cat, label or names.split("|")[0].replace("\\", ""), rx)


# --------------------------------------------------------------------------------------------- install
I = "install"
prog(I, r"pip[0-9.]*", r"install|download|wheel", "pip")
prog(I, r"python[0-9.]*\s+-m\s+pip", r"install|download|wheel", "python -m pip")
prog(I, r"pipx", r"install|run|inject|upgrade|upgrade-all|reinstall")
prog(I, r"uv", r"add|sync|run|lock|tool|python\s+install|pip\s+(?:install|sync)", "uv")
prog(I, r"uvx")
prog(I, r"poetry", r"add|install|update|lock")
prog(I, r"conda|mamba|micromamba", r"install|create|update|env\s+(?:create|update)", "conda")
prog(I, r"npm", r"install|i|ci|add|update|upgrade|exec|x|create|init\s+\S", "npm")
prog(I, r"pnpm", r"install|i|add|update|up|dlx|create|exec", "pnpm")
prog(I, r"yarn", r"add|install|up|upgrade|dlx|create", "yarn")
prog(I, r"yarn(?=\s*(?:$|[;&|)]))", None, "yarn (installs)")
prog(I, r"bun", r"install|i|add|update|x|create", "bun")
prog(I, r"npx|pnpx|bunx")
prog(I, r"corepack", r"enable|prepare|install|use")
prog(I, r"go", r"install|get|mod\s+download|work\s+sync", "go")
prog(I, r"cargo", r"install|add|fetch|binstall", "cargo")
prog(I, r"gem", r"install|update", "gem")
prog(I, r"bundle|bundler", r"install|update|add", "bundle")
prog(I, r"composer", r"require|install|update|create-project", "composer")
prog(I, r"mvn", r"dependency:get|dependency:resolve|dependency:go-offline", "mvn dependency")
prog(I, r"brew", r"install|reinstall|upgrade|tap|bundle|fetch", "brew")
prog(I, r"apt|apt-get|aptitude", r"install|upgrade|dist-upgrade|full-upgrade|build-dep|source|download", "apt")
prog(I, r"dnf|yum|zypper|microdnf", r"install|upgrade|update|groupinstall|in|up", "dnf/yum")
prog(I, r"pacman|yay|paru", r"-S\w*|-U\w*", "pacman")
prog(I, r"apk", r"add|upgrade", "apk")
prog(I, r"snap|flatpak", r"install|refresh|update", "snap/flatpak")
prog(I, r"port", r"install|upgrade", "macports")
prog(I, r"dpkg", r"-i|--install", "dpkg")
prog(I, r"installer", r"-pkg", "macOS installer")
prog(I, r"softwareupdate", r"-i|--install|-ia", "softwareupdate")
prog(I, r"mas", r"install|upgrade|purchase", "mas")
prog(I, r"sdk", r"install|i|upgrade|ug", "sdkman")
prog(I, r"nvm", r"install|i", "nvm")
prog(I, r"rustup", r"install|update|toolchain\s+install|target\s+add|component\s+add", "rustup")
prog(I, r"asdf|mise|rtx", r"install|plugin\s+add|plugin-add|use", "asdf/mise")
prog(I, r"pyenv|rbenv|goenv|nodenv", r"install", "*env")
prog(I, r"docker|podman|nerdctl", r"pull|run|create|build|buildx\s+build|load|import|plugin\s+install"
     r"|compose(?:\s+-\S+(?:\s+\S+)?)*\s+(?:up|pull|run|create|build)", "docker pull/run/build")
prog(I, r"docker-compose", r"up|pull|run|create|build", "docker-compose")
prog(I, r"helm", r"install|pull|fetch|repo\s+add|dependency\s+(?:update|build)|plugin\s+install", "helm install")
prog(I, r"kubectl", r"krew\s+install", "krew")
prog(I, r"terraform|tofu", r"init|get|providers\s+mirror", "terraform init")
prog(I, r"pulumi", r"plugin\s+install|install", "pulumi")
prog(I, r"code|cursor", r"--install-extension", "editor extension")
prog(I, r"git", r"clone|submodule\s+(?:add|update)", "git clone")
prog(I, r"gh", r"repo\s+clone|release\s+download|extension\s+install|gist\s+clone", "gh download")
prog(I, r"wget|aria2c")
add("ask", I, "curl download", B + r"curl\b" + SEG + r"(?:\s-[a-zA-Z]*[oO]\b|\s--output\b|\s--remote-name\b|\s--output-dir\b)")
add("ask", I, "download piped into a shell",
    r"\b(?:curl|wget|fetch|iwr|Invoke-WebRequest)\b.*\|\s*(?:sudo\s+)?(?:[\w./-]*/)?"
    r"(?:sh|bash|zsh|dash|python[0-9.]*|perl|ruby|node)\b")
add("ask", I, "download run by a shell", r"(?:sh|bash|zsh)\s+(?:-\w+\s+)*<\(\s*(?:curl|wget)\b")

# --------------------------------------------------------------------------------------------- destroy
D = "destroy"
add("ask", D, "rm -r/-f", B + r"rm(?=\s)" + SEG + r"\s(?:-[a-zA-Z]*[rRf][a-zA-Z]*|--recursive|--force)(?=\s|$)")
add("ask", D, "find -delete", B + r"find\b" + SEG + r"\s(?:-delete\b|-exec(?:dir)?\s+(?:[\w./-]*/)?(?:rm|shred|unlink)\b)")
add("ask", D, "xargs rm", B + r"xargs\b(?:\s+-\S+)*\s+(?:[\w./-]*/)?(?:rm|shred|unlink)\b")
add("ask", D, "rsync --delete", B + r"rsync\b" + SEG + r"\s--(?:delete|remove-source-files)")
add("ask", D, "shred/truncate", B + r"(?:shred|truncate|srm)(?=\s)")
add("ask", D, "recursive chmod/chown", B + r"(?:chmod|chown|chgrp)(?=\s)" + SEG + r"\s-[a-zA-Z]*R")
add("ask", D, "git: discards or rewrites work", B + GIT + r"(?:"
    r"reset\b" + SEG + r"--hard"
    r"|clean\b" + SEG + r"\s-[a-zA-Z]*f"
    r"|checkout\b" + SEG + r"\s(?:--(?:\s|$)|\.(?:\s|$)|-f\b|--force\b)"
    r"|restore\b(?!" + SEG + r"--staged)"
    r"|branch\b" + SEG + r"\s(?:-[a-zA-Z]*D\b|--delete\b" + SEG + r"--force)"
    r"|stash\s+(?:drop|clear)"
    r"|tag\b" + SEG + r"\s(?:-d\b|--delete\b)"
    r"|push\b" + SEG + r"\s(?:--delete\b|-d\b|:\S|-f\b|--force\b|--force-with-lease\b|--mirror\b|\+\S)"
    r"|rebase\b|filter-branch\b|filter-repo\b"
    r"|reflog\s+(?:expire|delete)"
    r"|gc\b" + SEG + r"--prune"
    r"|update-ref\s+-d"
    r"|worktree\s+remove\b" + SEG + r"--force)")

# ---------------------------------------------------------------------------------------- catastrophic
X = "catastrophic"
add("deny", X, "dd to a device", C + r"dd\b" + SEG + r"\bof=/dev/")
add("deny", X, "make filesystem / partition",
    C + r"(?:mkfs(?:\.\w+)?|newfs(?:_\w+)?|wipefs|fdisk|sfdisk|gdisk|parted)(?=\s|$)")
add("deny", X, "erase disk", C + r"diskutil\s+(?:erase\w*|zeroDisk|randomDisk|secureErase|partitionDisk|reformat"
    r"|apfs\s+(?:deleteContainer|eraseVolume|deleteVolume))")
add("deny", X, "rm -rf of / or home", C + r"rm\s+(?:-\S+\s+)*(?:/|/\*|~/?|~/\*|\$HOME/?|\$\{HOME\}/?|\"\$HOME\"/?)(?=\s|$|;)")
add("deny", X, "force-push to main/master", C + GIT + r"push(?=" + SEG + r"(?:\s-f\b|\s--force\b|\s--force-with-lease\b|\s\+\S))"
    r"(?=" + SEG + r"\b(?:main|master)\b)")

# ------------------------------------------------------------------------------------------- privilege
P = "privilege"
add("ask", P, "sudo/su", B + r"(?:sudo|su|doas|pkexec)(?=\s|$)")
add("ask", P, "crontab", B + r"crontab(?!\s+-l\b)(?=\s|$)")
add("ask", P, "launchctl", B + r"launchctl\s+(?:load|unload|bootstrap|bootout|enable|disable|submit|kickstart|remove)")
add("ask", P, "systemctl", B + r"systemctl(?:\s+--\S+)*\s+(?:enable|disable|start|stop|restart|reload|mask|unmask"
    r"|daemon-reload|edit|set-property|link|preset)")
add("ask", P, "defaults write", B + r"defaults\s+(?:-currentHost\s+)?(?:write|delete|import|rename)")
add("ask", P, "git config --global", B + GIT + r"config\s+--(?:global|system)\b(?!" + SEG
    + r"\s(?:--get\w*|--get-regexp|--list|-l|--show-origin)\b)")
add("ask", P, "macOS security setting", B + r"(?:spctl\s+--master-disable|csrutil\s+disable|nvram\b|tccutil\s+reset"
    r"|security\s+(?:add-trusted-cert|delete-\w+|set-\w+)|pmset\b|chsh\b|dscl\s+\S+\s+-(?:create|delete|passwd|append))")

# ------------------------------------------------------------------------------------------------ infra
N = "infra"
add("ask", N, "kubectl change", B + r"kubectl" + KOPT + r"\s+(?:apply|replace|patch|scale|drain|cordon|uncordon|taint"
    r"|edit|create|delete|label|annotate|set|exec|cp|rollout\s+(?:restart|undo|pause|resume)"
    r"|config\s+(?:use-context|set-context|delete-context|set-cluster|set-credentials|unset|set))\b")
add("ask", N, "helm change", B + r"helm" + KOPT + r"\s+(?:upgrade|rollback|uninstall|delete|repo\s+remove|plugin\s+uninstall)\b")
add("ask", N, "terraform change", B + r"(?:terraform|tofu)(?:\s+-\S+)*\s+(?:apply|destroy|import|taint|untaint|force-unlock"
    r"|state\s+(?:rm|mv|push|replace-provider)|workspace\s+delete)\b")
add("ask", N, "aws change", B + r"aws" + KOPT + r"\s+[\w-]+\s+(?:delete|terminate|remove|deregister|purge|detach|revoke"
    r"|disable|stop|reboot|reset|cancel|put-bucket-policy|put-bucket-acl|update-function-code)[\w-]*")
add("ask", N, "aws s3 delete", B + r"aws\s+s3\s+(?:rm|rb|mv)\b")
add("ask", N, "aws s3 sync --delete", B + r"aws\s+s3\s+sync\b" + SEG + r"--delete")
add("ask", N, "gcloud change", B + r"gcloud\b" + SEG + r"\s(?:delete|remove-[\w-]+|reset|stop|disable|deploy"
    r"|set-iam-policy|add-iam-policy-binding)\b")
add("ask", N, "az change", B + r"az\b" + SEG + r"\s(?:delete|purge|stop|restart|remove|deallocate|set-policy)\b")
add("ask", N, "docker remove", B + r"(?:docker|podman|nerdctl)" + KOPT + r"\s+(?:rm|rmi|kill"
    r"|(?:system|image|container|volume|network|builder|buildx)\s+(?:prune|rm)"
    r"|compose(?:\s+-\S+(?:\s+\S+)?)*\s+(?:down|rm))\b")

# ----------------------------------------------------------------------------------------------- github
G = "github"
add("ask", G, "gh action others see", B + r"gh\s+(?:"
    r"pr\s+(?:create|merge|close|reopen|comment|review|edit|ready|lock)"
    r"|issue\s+(?:create|close|reopen|comment|edit|delete|transfer|lock|pin)"
    r"|release\s+(?:create|delete|edit|upload|delete-asset)"
    r"|repo\s+(?:create|delete|edit|rename|archive|unarchive|fork|sync)"
    r"|gist\s+(?:create|edit|delete)|secret\s+(?:set|delete)|variable\s+(?:set|delete)"
    r"|workflow\s+(?:run|enable|disable)|run\s+(?:cancel|rerun|delete)|label\s+(?:create|edit|delete|clone)"
    r"|ssh-key\s+(?:add|delete)|gpg-key\s+(?:add|delete)|cache\s+delete|ruleset\b)")
add("ask", G, "gh api write", B + r"gh\s+api\b(?=" + SEG + r"\s(?:(?:-X|--method)\s*(?!GET\b)[A-Za-z]+"
    r"|-f|-F|--field|--raw-field|--input)(?=\s|=|$))")

# ------------------------------------------------------------------------------------------------ exfil
E = "exfil"
add("ask", E, "curl sends data", B + r"curl\b" + SEG + r"\s(?:-[a-zA-Z]*[dFT]|--data(?:-[\w-]+)?|--form(?:-string)?"
    r"|--upload-file|--json|(?:-X|--request)\s*(?:POST|PUT|PATCH|DELETE))(?=[\s=@'\"{]|$)")
add("ask", E, "wget sends data", B + r"wget\b" + SEG + r"\s--(?:post-data|post-file|body-data|body-file|method)")
add("ask", E, "scp/sftp", B + r"(?:scp|sftp)(?=\s)")
add("ask", E, "rsync to a host", B + r"rsync\b" + SEG + r"\s[\w.@-]+::?[\w~./-]")
add("ask", E, "ssh", B + r"ssh(?!\s+-[GVQ]\b)(?=\s)")
add("ask", E, "raw network tool", B + r"(?:nc|ncat|netcat|socat|telnet)(?=\s)")
add("ask", E, "local web server", B + r"python[0-9.]*\s+-m\s+http\.server\b")

# ---------------------------------------------------------------------------------------------- secrets
S = "secrets"
add("ask", S, "prints environment", B + r"(?:env|printenv|export\s+-p|set)(?=\s*(?:$|[|;&>)]))")
add("ask", S, "printenv", B + r"printenv(?=\s)")
add("ask", S, "shell history", B + r"(?:history(?=\s|$)|fc\s+-\w*l)")
add("ask", S, "kubernetes secret", B + r"kubectl\b" + SEG + r"\s(?:get|describe|edit)\s+(?:secrets?\b|secret/\S+)")
add("ask", S, "prints a token", B + r"(?:gcloud\s+auth\s+(?:application-default\s+)?print-(?:access|identity)-token"
    r"|az\s+account\s+get-access-token|aws\s+ecr\s+get-login-password|aws\s+sts\s+get-session-token"
    r"|aws\s+configure\s+(?:export-credentials|get)|gh\s+auth\s+token|gh\s+auth\s+status\b" + SEG + r"--show-token"
    r"|op\s+(?:read|item\s+get|inject|run)|vault\s+(?:read|kv\s+get|token|login)"
    r"|security\s+(?:find-(?:generic|internet)-password|dump-keychain|export)"
    r"|kubectl\s+config\s+view\b" + SEG + r"--raw|docker\s+login|npm\s+token)")
add("ask", S, "secret file", r"(?:^|(?<=[\s/'\"=<]))(?:\.env(?:\.(?!example\b|sample\b|template\b|dist\b)[\w-]+)?"
    r"|\.npmrc|\.netrc|\.pgpass|\.pypirc|\.aws/credentials|credentials\.json|id_(?:rsa|ed25519|ecdsa|dsa)\w*"
    r"|[\w-]+\.(?:pem|p12|pfx|key|keystore|jks))(?=[\s'\";|&)]|$)")


def check(cmd):
    """-> (decision or None, [(category, label)])"""
    hits, decision = [], None
    for dec, cat, label, rx in RULES:
        if rx.search(cmd) and (cat, label) not in hits:
            hits.append((cat, label))
            if dec == "deny" or decision is None:
                decision = dec if decision != "deny" else "deny"
    return decision, hits


def describe(hits):
    cats = {}
    for cat, label in hits:
        cats.setdefault(cat, []).append(label)
    return "; ".join(f"{c}: {', '.join(ls)}" for c, ls in cats.items())


def emit(decision, reason):
    print(json.dumps({"hookSpecificOutput": {
        "hookEventName": "PreToolUse",
        "permissionDecision": decision,
        "permissionDecisionReason": reason,
    }}))
    sys.exit(0)


def hook():
    try:
        data = json.load(sys.stdin)
        if data.get("tool_name") != "Bash":
            sys.exit(0)
        cmd = (data.get("tool_input") or {}).get("command")
        if not isinstance(cmd, str):
            sys.exit(0)
        decision, hits = check(cmd)
        if decision == "deny":
            emit("deny", "risk-guard refused a catastrophic command (" + describe(hits) + "). Claude may not run "
                 "this; if it is really needed, the user runs it themselves.")
        if decision == "ask":
            emit("ask", "risk-guard: " + describe(hits) + ". Approve only if you expect this.")
    except SystemExit:
        raise
    except Exception as e:  # fail safe: ask rather than let it through unseen
        emit("ask", f"risk-guard error ({type(e).__name__}: {e}); asking to be safe")
    sys.exit(0)


def main():
    if len(sys.argv) == 3 and sys.argv[1] == "--test":
        decision, hits = check(sys.argv[2])
        print(f"{decision.upper()}: {describe(hits)}" if decision else "pass")
        sys.exit(0 if decision else 1)
    hook()


if __name__ == "__main__":
    main()
