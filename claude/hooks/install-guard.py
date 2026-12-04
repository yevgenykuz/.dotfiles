#!/usr/bin/env python3
"""Claude Code PreToolUse hook (Bash): make Claude ask before installing or pulling anything.

Tracked at ~/.dotfiles/claude/hooks/install-guard.py; install.sh COPIES it to ~/.claude/hooks/install-guard.py
(like dir-guard.py: editing the repo version changes nothing until `install.sh --claude-only`).
Wired in ~/.claude/settings.json (from claude/settings.base.json) as a PreToolUse hook on Bash.

When a shell command installs software or pulls something new - packages and libraries (pip, uv, poetry,
conda, npm/pnpm/yarn/bun, go, cargo, gem, composer), system packages (brew, apt, dnf, ...), one-off runners
(npx, uvx, pnpm dlx, ...), container images (docker/podman pull, run, build, compose), Helm charts, toolchains
and SDKs (sdk, nvm, rustup, asdf, mise), plugins (terraform init, helm plugin), git clones, or downloaded
files and scripts (wget, curl -o, curl | sh) - it answers "ask": the user sees the command and approves or
rejects it, even if a permission rule would allow it. Anything else passes through untouched.

Matching is a best-effort pattern check anywhere in the command (also inside sh -c, $(...), after sudo or
a path), so a false match only costs a prompt. Fails safe: an internal error also asks.
Not covered: builds that fetch dependencies as a side effect (go build/test, mvn, gradle, cargo build) -
the global CLAUDE.md asks Claude to raise those itself.

Usage:
  install-guard.py            hook mode: reads the PreToolUse JSON on stdin, prints an "ask" decision or nothing
  install-guard.py --test CMD prints what would be asked about CMD (exit 0 if it asks, 1 if not)
"""
import json
import re
import sys

# A program name at a command position: start, after a separator / quote / $( / backtick / sudo etc.,
# optionally with a path in front (./node_modules/.bin/npm, /usr/bin/pip3).
B = r"(?:^|(?<=[\s;&|(`'\"$]))(?:[\w./~-]*/)?"
OPT = r"(?:\s+-{1,2}[\w.=:/-]+)*"  # flags between the program and its subcommand: pip -q install


def prog(names, subs=None, label=None):
    """names: program regex; subs: subcommand regex (None = any use of the program counts)."""
    rx = B + r"(?:" + names + r")"
    rx += (OPT + r"\s+(?:" + subs + r")(?![\w-])") if subs else r"(?=\s|$|[;&|)`'\"])"
    return (re.compile(rx), label or names.split("|")[0].replace("\\", ""))


RULES = [
    # Python
    prog(r"pip[0-9.]*", r"install|download|wheel", "pip"),
    prog(r"python[0-9.]*\s+-m\s+pip", r"install|download|wheel", "python -m pip"),
    prog(r"pipx", r"install|run|inject|upgrade|upgrade-all|reinstall"),
    prog(r"uv", r"add|sync|run|lock|tool|python\s+install|pip\s+(?:install|sync)", "uv"),
    prog(r"uvx"),
    prog(r"poetry", r"add|install|update|lock"),
    prog(r"conda|mamba|micromamba", r"install|create|update|env\s+(?:create|update)", "conda"),
    # JavaScript
    prog(r"npm", r"install|i|ci|add|update|upgrade|exec|x|create|init\s+\S", "npm"),
    prog(r"pnpm", r"install|i|add|update|up|dlx|create|exec", "pnpm"),
    prog(r"yarn", r"add|install|up|upgrade|dlx|create", "yarn"),
    prog(r"yarn(?=\s*(?:$|[;&|)]))", None, "yarn (installs)"),
    prog(r"bun", r"install|i|add|update|x|create", "bun"),
    prog(r"npx|pnpx|bunx"),
    prog(r"corepack", r"enable|prepare|install|use"),
    # Go, Rust, Ruby, PHP, JVM
    prog(r"go", r"install|get|mod\s+download|work\s+sync", "go"),
    prog(r"cargo", r"install|add|fetch|binstall", "cargo"),
    prog(r"gem", r"install|update", "gem"),
    prog(r"bundle|bundler", r"install|update|add", "bundle"),
    prog(r"composer", r"require|install|update|create-project", "composer"),
    prog(r"mvn", r"dependency:get|dependency:resolve|dependency:go-offline", "mvn dependency"),
    # System packages
    prog(r"brew", r"install|reinstall|upgrade|tap|bundle|fetch", "brew"),
    prog(r"apt|apt-get|aptitude", r"install|upgrade|dist-upgrade|full-upgrade|build-dep|source|download", "apt"),
    prog(r"dnf|yum|zypper|microdnf", r"install|upgrade|update|groupinstall|in|up", "dnf/yum"),
    prog(r"pacman|yay|paru", r"-S\w*|-U\w*", "pacman"),
    prog(r"apk", r"add|upgrade", "apk"),
    prog(r"snap|flatpak", r"install|refresh|update", "snap/flatpak"),
    prog(r"port", r"install|upgrade", "macports"),
    prog(r"dpkg", r"-i|--install", "dpkg"),
    prog(r"installer", r"-pkg", "macOS installer"),
    prog(r"softwareupdate", r"-i|--install|-ia", "softwareupdate"),
    prog(r"mas", r"install|upgrade|purchase", "mas"),
    # Toolchains, SDKs, version managers
    prog(r"sdk", r"install|i|upgrade|ug", "sdkman"),
    prog(r"nvm", r"install|i", "nvm"),
    prog(r"rustup", r"install|update|toolchain\s+install|target\s+add|component\s+add", "rustup"),
    prog(r"asdf|mise|rtx", r"install|plugin\s+add|plugin-add|use", "asdf/mise"),
    prog(r"pyenv|rbenv|goenv|nodenv", r"install", "*env"),
    # Containers, Kubernetes, infrastructure
    prog(r"docker|podman|nerdctl", r"pull|run|create|build|buildx\s+build|load|import|plugin\s+install"
         r"|compose(?:\s+-\S+(?:\s+\S+)?)*\s+(?:up|pull|run|create|build)", "docker"),
    prog(r"docker-compose", r"up|pull|run|create|build", "docker-compose"),
    prog(r"helm", r"install|upgrade|pull|fetch|repo\s+add|dependency\s+(?:update|build)|plugin\s+install", "helm"),
    prog(r"kubectl", r"krew\s+install", "krew"),
    prog(r"terraform|tofu", r"init|get|providers\s+mirror", "terraform"),
    prog(r"pulumi", r"plugin\s+install|install", "pulumi"),
    prog(r"code|cursor", r"--install-extension", "editor extension"),
    # Code and files from the network
    prog(r"git", r"clone|submodule\s+(?:add|update)", "git clone"),
    prog(r"gh", r"repo\s+clone|release\s+download|extension\s+install|gist\s+clone", "gh"),
    prog(r"wget|aria2c"),
]
# curl only when it saves a file or feeds a shell/interpreter (plain API calls and reading pages pass)
CURL = re.compile(B + r"curl\b[^;&|]*(?:\s-[a-zA-Z]*[oO]\b|\s--output\b|\s--remote-name\b|\s--output-dir\b)")
PIPE_TO_SHELL = re.compile(r"\|\s*(?:sudo\s+)?(?:[\w./-]*/)?(?:sh|bash|zsh|dash|python[0-9.]*|perl|ruby|node)\b")
BASH_FETCH = re.compile(r"(?:sh|bash|zsh)\s+(?:-\w+\s+)*<\(\s*(?:curl|wget)\b")


def matches(cmd):
    found = []
    for rx, label in RULES:
        if rx.search(cmd) and label not in found:
            found.append(label)
    if CURL.search(cmd):
        found.append("curl download")
    if PIPE_TO_SHELL.search(cmd) and re.search(r"\b(?:curl|wget|fetch|iwr|Invoke-WebRequest)\b", cmd):
        found.append("download piped into a shell")
    if BASH_FETCH.search(cmd):
        found.append("download run by a shell")
    return found


def ask(reason):
    print(json.dumps({"hookSpecificOutput": {
        "hookEventName": "PreToolUse",
        "permissionDecision": "ask",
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
        found = matches(cmd)
        if found:
            ask("install-guard: this command installs or pulls something new (" + ", ".join(found) + "). "
                "Approve only if you expect it.")
    except SystemExit:
        raise
    except Exception as e:  # fail safe: ask rather than let it through unseen
        ask(f"install-guard error ({type(e).__name__}: {e}); asking to be safe")
    sys.exit(0)


def main():
    if len(sys.argv) == 3 and sys.argv[1] == "--test":
        found = matches(sys.argv[2])
        print("ASK: " + ", ".join(found) if found else "pass")
        sys.exit(0 if found else 1)
    hook()


if __name__ == "__main__":
    main()
