#!/usr/bin/env python3
"""Claude Code PreToolUse hook (Bash): make Claude ask before risky shell commands, and refuse catastrophic ones.

Tracked at ~/.dotfiles/claude/hooks/risk-guard.py; install.sh COPIES it to ~/.claude/hooks/risk-guard.py
(like dir-guard.py: editing the repo version changes nothing until `install.sh --claude-only`).
Wired in ~/.claude/settings.json (from claude/settings.base.json) as a PreToolUse hook on Bash.

Categories (each command can match several; any "deny" wins):
  install      ask   installing or pulling anything: package managers, npx/uvx, images, charts, toolchains,
                     git clone, downloads (wget, curl | sh, curl saving anything but a data file such as
                     .json/.xml/.csv/.txt/.html, by -o/-O, > or tee); builds that may download dependencies
                     (mvn/gradle and wrappers, go build/test/..., cargo, dotnet, swift, sbt) unless run offline
                     (mvn -o, gradle --offline, cargo --offline/--frozen, GOPROXY=off go, dotnet --no-restore)
  destroy      ask   recursive/forced deletes (not of paths below Claude's temp dir or of __pycache__), find -delete, rsync --delete, shred; git work that can be lost
                     (reset --hard, clean -f, checkout/restore of files, branch -D, stash drop, rebase,
                     filter-branch, reflog expire, gc --prune, push --delete); chmod/chown -R
  catastrophic DENY  dd to a device, mkfs, disk partitioning/erasing, rm -rf of / ~ $HOME,
                     git push --force to main/master
  privilege    ask   sudo/su, cron, launchctl, systemctl, defaults write, git config --global/--system writes,
                     macOS security switches (spctl, csrutil, nvram, tccutil, trusted certs, pmset changes;
                     `pmset -g ...` only reads and passes)
  infra        ask   changing kubectl/helm/terraform/aws/gcloud/az/docker resources
  github       ask   actions others see: PRs, issues, releases, repo settings, secrets, workflows, gh api writes
  exfil        ask   data leaving the machine: curl/wget sending data, scp/sftp/rsync to a host, ssh, nc/socat,
                     python -m http.server
  secrets      ask   printing environment/history, tokens (gh/gcloud/az/aws/op/vault/keychain/kube secrets),
                     touching secret files (.env, .npmrc, .netrc, keys, credentials.json, *_webhook)

Only the command itself is checked, not text it carries: the command is parsed like a shell would (quotes,
escapes, $(...), backticks, here-docs), and a quoted argument with spaces or shell operators in it (a commit
message, a grep pattern, a here-doc body fed to cat) counts as data. Text that is run as a command is checked as
one: sh/bash/zsh -c '...', eval, watch, tmux (send-keys, new-window, ...), screen, script -c, flock -c,
parallel, ssh, a here-doc or here-string fed to a shell, $(...), `...`, <(...); code given to
python/node/perl/ruby (-c/-e or a here-doc) is checked as raw text. Code that can start a process (os.system,
subprocess, exec, spawn, child_process, getattr/eval..., and backticks or %x except in python/node/deno/lua/R/
osascript, where they are text such as Markdown in a string), or whose command pipes into a shell, gets every
rule; other code only the secret-file rule, and there a name counts only quoted or after a / (open(".env") asks;
m.key, or "pip install" in a string written to a README, passes). A quoted path with spaces ("~/my dir/.env")
is still checked as a path. Python code is judged on its code alone: comments and text strings (ones holding
whitespace, not f-strings) can't make it look like code that starts a process. An unquoted here-doc fed to an
interpreter still has its $(...) and `...` run by the shell, so those are checked as commands. Privilege rules
match only a program at a command position (after ; && | ( $(...) and the like, keywords, VAR=value, redirects,
or a runner such as env/nice/xargs/find -exec), so `grep crontab` passes; they match anywhere when the parse
can't say what runs (a parse error, code that starts a process, a $variable as the program, text piped into a
shell). Within that, matching is a best-effort pattern check (also after sudo, cd x &&, or a path in front), so
a false match only costs a prompt. "deny" patterns only match at a command position. Fails
safe: a command that can't be parsed (e.g. an unclosed quote) is checked as raw text, and an internal error asks.
Tests: python3 ~/.dotfiles/claude/tests/test_claude_config.py

Usage:
  risk-guard.py             hook mode: reads the PreToolUse JSON on stdin, prints a decision or nothing
  risk-guard.py --test CMD  prints the decision for CMD (exit 0 if it asks or denies, 1 if it passes)
"""
import json
import os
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

# (decision, category, label, regex, where, unless). where: "shell" (shell commands, and interpreter code that can
# start a process), "code" (interpreter code that can't) or "both". unless(view): True if the match is harmless.
RULES = []


def add(decision, cat, label, rx, where="shell", unless=None, loose=None):
    """loose: a looser regex used instead of rx on views whose parse can't be trusted (see match)."""
    RULES.append((decision, cat, label, re.compile(rx), where, unless, re.compile(loose) if loose else None))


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
prog(I, r"brew", r"install|reinstall|upgrade|tap(?=\s+[^\s;&|<>-])|bundle|fetch", "brew")  # bare `brew tap` lists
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
# curl saving a file asks unless the file is plainly data (by its name), so research fetches (SEC JSON, XML
# feeds) pass and scripts, archives, installers or a nameless file still ask. Same rule for -o/--output and for a
# stdout redirect (> >> >| 1> &>; 2> is stderr) or | tee. A server-chosen name (-O, -J, --remote-name*, --output-dir)
# always asks. A quoted name with spaces shows up as _TEXT_ and asks. Saving a file under a data name and then
# renaming or running it is not caught: this rule stops accidental installs, not a determined script.
DATA_FILE = r"(?:[^\s;&|<>]*\.(?:json|jsonl|xml|csv|tsv|txt|html?)|/dev/null|-)(?=[\s;&|)<>]|$)"
CURL_SEG = r"(?:[^;&|\n]|(?<=>)&|&(?=>))*"   # like SEG, but 2>&1 and &> don't end the command
add("ask", I, "curl download", B + r"curl\b" + CURL_SEG
    + r"(?:\s-[a-zA-Z]*(?:O|J)|\s--remote-name|\s--remote-header-name|\s--output-dir"
    + r"|\s(?:-[a-zA-Z]*o|--output)(?:\s+|=)?(?!" + DATA_FILE + r")[^\s;&|<>]+"
    # the parser writes 2>x as "2 > x": a lone digit other than 1 before > is another stream (stderr), not stdout
    + r"|(?:^|\s)(?<!\s[02-9]\s)(?:1\s+|&)?>>?\|?\s*(?!" + DATA_FILE + r")[^\s;&|<>]+)")
add("ask", I, "curl download", B + r"curl\b" + SEG + r"\|\s*(?:[\w./~-]*/)?tee(?:\s+\S+)*?\s+(?!-)(?!"
    + DATA_FILE + r")[^\s;&|<>]+")
add("ask", I, "download piped into a shell",
    r"\b(?:curl|wget|fetch|iwr|Invoke-WebRequest)\b.*\|\s*(?:sudo\s+)?(?:[\w./-]*/)?"
    r"(?:sh|bash|zsh|dash|python[0-9.]*|perl|ruby|node)\b")
add("ask", I, "download run by a shell", r"(?:sh|bash|zsh)\s+(?:-\w+\s+)*<\(\s*(?:curl|wget)\b")

# Builds that may download dependencies (or the build tool itself, via mvnw/gradlew). An offline run passes: it
# can only use what is cached already. Info-only calls (--version, --help, gradle --stop/--status) pass too.
# Matched only where the program runs (start of a command, after sudo/env/time/xargs/VAR=value, find -exec), so
# `which mvn` or `ls gradle` pass. Not seen: builds started by make, scripts or npm scripts.
BUILD = "build that may download dependencies"
END = r"(?=\s|$|[;&|)`'\"])"                              # end of a program name
BOPT = r"(?:\s+(?:-{1,2}[\w.=:/-]+|\+\S+))*"              # flags before the subcommand: cargo +nightly -q build
SEGSTART = r"(?:^|(?<=[;&|(`\n])|(?<=-exec\s)|(?<=-execdir\s)|(?<=-ok\s))"  # start of a simple command
# A word in front that runs the rest: sudo/env/nohup/time/xargs/timeout 5m/arch -arm64/xcrun ..., or VAR=value
RUNNER = (r"(?:sudo|doas|env|exec|nohup|time|nice|ionice|caffeinate|xargs|timeout|stdbuf|parallel|watch|arch"
          r"|xcrun|chronic)(?:\s+-\S+)*(?:\s+\d+(?:\.\d+)?[smhd]?)?\s+")
PFX = r"(?:" + RUNNER + r"|\w+=\S*\s+)*"
CMDPOS = SEGSTART + r"\s*" + PFX + r"(?:[\w./~-]*/)?"
ARGS = r"(?:(?!\s--(?:\s|$))[^;&|\n])*"                   # the tool's own arguments: up to `--` (program args)


def offline(flags):
    """Lookahead: the tool's own arguments (before any `--`) do not include one of these offline flags."""
    return r"(?!" + ARGS + r"\s(?:" + flags + r")(?=[\s;&|)]|$))"


REDIRS = r"(?:\s+\d*\s*(?:&>>?|>&|>>?\|?|<)\s*[^\s;&|)]+)*"  # 2>&1, 2>/dev/null, > out.txt (spaced or not)


def info_only(flags):
    """Lookahead: the command is not just info flags (and redirects, and nothing else)."""
    return r"(?!(?:\s+(?:" + flags + r"))+" + REDIRS + r"\s*(?:$|[;&|)]))"


# Maven (mvn, mvnw, mvnd) and Gradle (gradle, gradlew): any goal or task. Offline: mvn -o/--offline,
# gradle --offline.
add("ask", I, BUILD + " (maven)", CMDPOS + r"mvn[wd]?" + END + offline(r"-o|--offline")
    + info_only(r"-v|--version|-V|--show-version|-h|--help|-\?"))
add("ask", I, BUILD + " (gradle)", CMDPOS + r"gradlew?" + END + offline(r"--offline")
    + info_only(r"-v|--version|-h|--help|-\?|--stop|--status"))
# sbt: any command; no offline flag is relied on.
add("ask", I, BUILD + " (sbt)", CMDPOS + r"sbt" + END + info_only(r"-v|--version|-version|-h|--help|-help"))
# Go: module-aware commands fetch missing modules (and the toolchain go.mod asks for). Only GOPROXY=off, set in
# front of this go command (and not set again after it), keeps it offline. go install/get/mod download are in
# the "go" rule above.
PFX_NO_GOPROXY = r"(?:" + RUNNER + r"|(?!GOPROXY=)\w+=\S*\s+)*"
add("ask", I, BUILD + " (go)", SEGSTART + r"(?!\s*" + PFX + r"GOPROXY=off\s+" + PFX_NO_GOPROXY
    + r"(?:[\w./~-]*/)?go\s)\s*" + PFX + r"(?:[\w./~-]*/)?go" + BOPT
    + r"\s+(?:build|test|run|vet|generate|tool|list(?=" + SEG + r"\s-m(?=\s|$))"
    r"|mod\s+(?:tidy|vendor|graph|why|verify)|work\s+vendor)(?![\w-])")
# Cargo: offline with --offline or --frozen (= --locked --offline).
add("ask", I, BUILD + " (cargo)", CMDPOS + r"cargo" + END + offline(r"--offline|--frozen") + BOPT
    + r"\s+(?:build|b|test|t|run|r|check|c|clippy|doc|d|bench|update|tree|vendor|generate-lockfile|metadata"
    r"|fetch)(?![\w-])")
# dotnet: restore always fetches; build/test/run/publish/pack restore first unless --no-restore.
add("ask", I, BUILD + " (dotnet)", CMDPOS + r"dotnet" + BOPT + r"\s+(?:restore|add\s+(?:\S+\s+)?package"
    r"|tool\s+(?:install|update|restore)|workload\s+(?:install|update|restore))(?![\w-])")
add("ask", I, BUILD + " (dotnet)", CMDPOS + r"dotnet" + END + offline(r"--no-restore") + BOPT
    + r"\s+(?:build|test|run|publish|pack)(?![\w-])")
# SwiftPM: no offline flag (--disable-automatic-resolution and --skip-update only limit resolution), so always ask.
add("ask", I, BUILD + " (swift)", CMDPOS + r"swift" + BOPT
    + r"\s+(?:build|test|run|package\s+(?:resolve|update|fetch))(?![\w-])")
BUILD_HINT = (" If the dependencies are probably cached already, an offline run needs no approval: mvn -o, "
              "gradle --offline, cargo --offline, GOPROXY=off go ..., dotnet ... --no-restore.")

# --------------------------------------------------------------------------------------------- destroy
D = "destroy"
RM_FLAG = re.compile(r"-[a-zA-Z]*[rRf][a-zA-Z]*|--recursive|--force")
SEPS = {";", ";;", "&&", "||", "|", "|&", "&", "(", ")", "{", "}", "do", "then", "else"}
TEMP_ROOTS = ("\0TMP", f"/private/tmp/claude-{os.getuid()}", f"/tmp/claude-{os.getuid()}")
CACHES = {"__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache"}  # regenerated by the tools that made them


def expand(word, env):
    """word with $VAR / ${VAR} replaced from env (VAR=value set earlier in the command); $TMPDIR, unless set there,
    becomes the marker of Claude's temp dir. None if a variable is unknown."""
    def var(m):
        name = m.group(1) or m.group(2)
        if env.get(name) is not None:
            return env[name]
        if name == "TMPDIR" and name not in env:
            return "\0TMP"
        raise KeyError(name)
    try:
        return re.sub(r"\$\{(\w+)\}|\$(\w+)", var, word)
    except KeyError:
        return None


def temp_target(t):
    """True if rm -rf of t can only remove something below Claude's temp dir, or a tool cache."""
    if t is None or ".." in t.split("/") or t.endswith(("/", "/.")) or re.search(r"\$|`|_TEXT_|\\", t):
        return False
    if os.path.basename(t) in CACHES and not re.search(r"[*?\[]", t):
        return True
    for root in TEMP_ROOTS:
        if t.startswith(root + "/"):
            first = t[len(root) + 1:].split("/")[0]
            return bool(first) and not re.search(r"[*?\[{]", first)
    return False


def rm_only_temp(view):
    """unless() of the rm rule: every rm -r/-f in the view only deletes below Claude's temp dir ($TMPDIR, the
    scratchpad, also through a VAR=path set earlier in the same command) or tool caches (__pycache__, ...)."""
    env, seg = {}, []
    for tok in view.split() + [";"]:
        if tok not in SEPS:
            seg.append(tok)
            continue
        words = seg[1:] if seg[:1] in (["export"], ["local"], ["readonly"]) else seg
        while words and re.fullmatch(r"\w+=\S*", words[0]):
            name, value = words[0].split("=", 1)
            env[name] = expand(value, env)
            words = words[1:]
        while words and words[0] in ("command", "builtin", "nohup", "time"):
            words = words[1:]
        if any(re.sub(r".*/", "", w) == "rm" for w in words[1:]):  # git rm -f, xargs rm, ...: not judged here
            return False
        if words and re.sub(r".*/", "", words[0]) == "rm":
            args, opts = [], True
            for w in words[1:]:
                if opts and w == "--":
                    opts = False
                elif not (opts and w.startswith("-")):
                    args.append(w)
            if any(RM_FLAG.fullmatch(w) for w in words[1:]) and not all(temp_target(expand(a, env)) for a in args):
                return False
        seg = []
    return True


add("ask", D, "rm -r/-f", B + r"rm(?=\s)" + SEG + r"\s(?:-[a-zA-Z]*[rRf][a-zA-Z]*|--recursive|--force)(?=\s|$)",
    unless=rm_only_temp)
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
# Privilege rules match only a program at a command position of a parsed shell view (see cmd_positions), so
# `grep crontab x` or `echo run sudo` passes. Where the parse can't say what runs (raw text after a parse error,
# code that can start a process, a command line whose program is a $variable, text piped into a shell), the
# loose form matches the name anywhere, as the other rules do.
LOOSE = r"(?:^|(?<=[\s;&|(`'\"$=]))(?:[\w./~-]*/)?"  # B, and after = (c=crontab; $c -e)


def priv(label, body):
    add("ask", P, label, r"(?:[\w./~-]*/)?" + body, loose=LOOSE + body)


priv("sudo/su", r"(?:sudo|su|doas|pkexec)(?=\s|$)")
priv("crontab", r"crontab(?!\s+-l\b)(?=\s|$)")
priv("launchctl", r"launchctl\s+(?:load|unload|bootstrap|bootout|enable|disable|submit|kickstart|remove)")
priv("systemctl", r"systemctl(?:\s+--\S+)*\s+(?:enable|disable|start|stop|restart|reload|mask|unmask"
     r"|daemon-reload|edit|set-property|link|preset)")
priv("defaults write", r"defaults\s+(?:-currentHost\s+)?(?:write|delete|import|rename)")
priv("git config --global", GIT + r"config\s+--(?:global|system)\b(?!" + SEG
     + r"\s(?:--get\w*|--get-regexp|--list|-l|--show-origin)\b)")
priv("macOS security setting", r"(?:spctl\s+--master-disable|csrutil\s+disable|nvram\b|tccutil\s+reset"
     r"|security\s+(?:add-trusted-cert|delete-\w+|set-\w+)|pmset\b(?!\s+-g\w*(?:\s+\w+)?" + REDIRS
     + r"(?=\s*(?:$|[;&|)])))|chsh\b|dscl\s+\S+\s+-(?:create|delete|passwd|append))")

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
    r"|ssh-key\s+(?:add|delete)|gpg-key\s+(?:add|delete)|cache\s+delete|ruleset\b)"
    r"(?!" + SEG + r"\s(?:--help|-h)(?=\s|$))")  # gh ... --help only prints the usage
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
# (?<!\w\() : a name right before the ( makes it a function call in code given to python -c etc.
# (defaultdict(set), foo(env)), not a subshell; (set), $(env) and `set` still ask.
# Only where a command starts (not `grep -i env`), after sudo/exec-style words; a quote counts as a start for code
# given to os.system('env') and the like.
CMD_START = (r"(?:^|(?<=[;&|(`\n'\"])|(?<=\$\())\s*(?:(?:sudo|doas|command|builtin|exec|nohup|time)\s+(?:-\S+\s+)*)*"
             r"(?:[\w./~-]*/)?")
add("ask", S, "prints environment", r"(?<!\w\()" + CMD_START + r"(?:env|printenv|export\s+-p|set)(?=\s*(?:$|[|;&>)'\"]))")
add("ask", S, "printenv", CMD_START + r"printenv(?=\s)")
add("ask", S, "shell history", B + r"(?:history(?=\s|$)|fc\s+-\w*l)")
add("ask", S, "kubernetes secret", B + r"kubectl\b" + SEG + r"\s(?:get|describe|edit)\s+(?:secrets?\b|secret/\S+)")
add("ask", S, "prints a token", B + r"(?:gcloud\s+auth\s+(?:application-default\s+)?print-(?:access|identity)-token"
    r"|az\s+account\s+get-access-token|aws\s+ecr\s+get-login-password|aws\s+sts\s+get-session-token"
    r"|aws\s+configure\s+(?:export-credentials|get)|gh\s+auth\s+token|gh\s+auth\s+status\b" + SEG + r"--show-token"
    r"|op\s+(?:read|item\s+get|inject|run)|vault\s+(?:read|kv\s+get|token|login)"
    r"|security\s+(?:find-(?:generic|internet)-password|dump-keychain|export)"
    r"|kubectl\s+config\s+view\b" + SEG + r"--raw|docker\s+login|npm\s+token)")
# In a shell command any mention counts. In code that can't start a process (python -c, a here-doc fed to node, ...)
# only a quoted name or one after a / (open(".env"), f"{d}/tls.pem"): `m.key` there is attribute access, and
# "copy .env.example to .env" in a string is text. In Python, text strings don't count at all (code_text_view):
# a multi-line string, or a sentence that doesn't end in the name, so a doc it writes may mention slack_webhook.
SECRET_NAME = (r"(?:\.env(?:\.(?!example\b|sample\b|template\b|dist\b)[\w-]+)?|\.npmrc|\.netrc|\.pgpass|\.pypirc"
               r"|\.aws/credentials|credentials\.json|id_(?:rsa|ed25519|ecdsa|dsa)\w*|[\w-]*_webhook"
               r"|[\w-]+\.(?:pem|p12|pfx|key|keystore|jks))")
SECRET_FILE = SECRET_NAME + r"(?=[\s'\";|&)`]|$)"
add("ask", S, "secret file", r"(?:^|(?<=[\s/'\"=<]))" + SECRET_FILE)
add("ask", S, "secret file", r"(?<=[/'\"])" + SECRET_FILE, where="code")


# ------------------------------------------------------------------------------------- command parsing
SHELL_RX = re.compile(r"(?:.*/)?(?:sh|bash|zsh|dash|ksh|mksh|yash|fish|csh|tcsh|su|runuser)")
CODE_RX = re.compile(r"(?:.*/)?(?:python[0-9.]*|pypy[0-9.]*|node|nodejs|deno|perl|ruby|php|lua|osascript|Rscript)")
SHELL_OPT = re.compile(r"-[a-zA-Z]*c|--command")                        # bash -c / -lc / -ec, su -c, fish --command
CODE_OPT = re.compile(r"-[a-zA-Z]*[ceEr]|-p|--eval|--print|--command")  # python -c, node -e/-p, perl -e, php -r
# Run a quoted argument as a shell command: eval, watch, tmux send-keys/new-window/split-window/run-shell,
# screen -X stuff, script -c, flock -c, parallel, ssh (on the remote host). A false match only costs a prompt.
RUNS_ARGS = {"eval", "watch", "tmux", "screen", "script", "flock", "parallel", "ssh"}
# Words that may come before such a runner: sudo/env/nohup-style prefixes, VAR=value, options and numbers
RUNNER_PREFIX = re.compile(r"(?:.*/)?(?:sudo|env|nohup|time|nice|exec|command|builtin|caffeinate|timeout)"
                           r"|\w+=.*|-\S*|\d+[smhd]?")
TEXTY = re.compile(r"[\s;&|()<>`]")                     # a quoted part holding one of these is text, not a word
PATHLIKE = re.compile(r"(?:/|~/|\./|\.\./|\$HOME\b|\$\{HOME\})[^\n]*")
OPERATOR = re.compile(r";;|;|&&|\|\||\|&|\||&>>|&>|&|>>|>&|>\||>|<&|<>|<")
TEXT = "_TEXT_"                                         # stands in for a quoted text argument in a view
DYNAMIC = re.compile(r"(?:^|[;&|()])\s*(?:\w+=\S*\s+)*\$")  # a program given by a $variable or $(...)


# Words in front of a program that run the rest of their simple command as a command (sudo, env, nice, xargs,
# find -exec, timeout 5, ...), or whose output may run as one (which crontab in $(...)): every later word of that
# simple command counts as a command position. Shell keywords and VAR=value only come before the program.
PRIV_RUNNERS = {"sudo", "doas", "env", "command", "builtin", "exec", "nohup", "time", "nice", "ionice", "renice",
                "timeout", "gtimeout", "caffeinate", "xargs", "find", "stdbuf", "watch", "eval", "parallel",
                "chronic", "unbuffer", "script", "flock", "setsid", "chroot", "runuser", "su", "strace", "dtruss",
                "busybox", "toybox", "arch", "xcrun", "which", "whence", "type", "whereis", "realpath", "readlink"}
SHELL_KEYWORDS = {"then", "do", "else", "elif", "if", "while", "until", "!", "{", "}", "time"}
SEPARATOR = re.compile(r"[;&|()]+")
REDIRECT_OP = re.compile(r"\d*(?:&>>?|>&|>>?\|?|<&|<>|<)")


def cmd_positions(view):
    """Offsets in a parsed shell view where a program may start: the first word of each simple command after
    keywords, VAR=value and redirects, and every word after a runner (PRIV_RUNNERS) in its simple command.
    Linear in the view's length, and errs towards more positions."""
    out, start, runner, skip = [], True, False, False
    words = list(re.finditer(r"\S+", view))
    for k, m in enumerate(words):
        w = m.group()
        if SEPARATOR.fullmatch(w):
            start, runner, skip = True, False, False
            continue
        if skip:  # a redirect's target
            skip = False
            continue
        if runner:
            out.append(m.start())
        if not start:
            continue
        if w in SHELL_KEYWORDS or re.fullmatch(r"\w+=\S*", w):
            continue
        if REDIRECT_OP.fullmatch(w):
            skip = True
            continue
        if w.isdigit() and k + 1 < len(words) and REDIRECT_OP.fullmatch(words[k + 1].group()):
            continue  # the 2 of 2>/dev/null
        if not runner:
            out.append(m.start())
        start = False
        runner = re.sub(r".*/", "", w) in PRIV_RUNNERS
    return out


class Raw(str):
    """A view that couldn't be parsed (an unclosed quote, nesting too deep): raw text, matched loosely."""


class Code(str):
    """A view that is interpreter code (python -c, a here-doc fed to node, ...), not a shell command. lang is the
    interpreter's name (python3, node, ...), or "" if unknown."""

    def __new__(cls, text, lang=""):
        self = super().__new__(cls, text)
        self.lang = lang
        return self


# Code that can start a process (os.system, subprocess, exec*, spawn*, child_process, backticks, qx, ...) may hold
# shell commands in its strings, and dynamic calls (getattr, __import__, eval) can hide one: such code is checked
# like a shell command, not with the looser code-only rules.
SPAWNS = re.compile(r"\b(?:system|popen|subprocess|spawn\w*|exec\w*|child_process|shell_exec|passthru|proc_open|qx"
                    r"|pty|commands|sh|plumbum|sarge|invoke|fabric|do\s+shell\s+script"
                    r"|getattr|__import__|importlib|eval|compile|globals|require)\b", re.I)
# Backticks (and Ruby's %x) run a command only in Perl, Ruby and PHP; in Python, JavaScript (template strings),
# Lua, R and AppleScript they are text, such as Markdown/RST code in a string. Unknown language: they count.
BACKTICK_SPAWNS = re.compile(r"`|%x")
BACKTICK_TEXT = re.compile(r"(?:python[0-9.]*|pypy[0-9.]*|node|nodejs|deno|lua|osascript|Rscript)")
# Output piped into a shell runs as commands: then code in the same command line is checked like a shell command.
TO_SHELL = re.compile(r"\|&?\s*(?:sudo\s+)?(?:[\w./-]*/)?(?:sh|bash|zsh|dash|ksh|fish|xargs|source|\.)(?=\s|$)")


# Python reaching a function by name without writing it as code: os.__dict__["system"], vars(os)[...], ...
PY_DYNAMIC = re.compile(r"\b(?:__dict__|vars|locals|__builtins__|builtins|ctypes|cffi|attrgetter|methodcaller"
                        r"|__getattribute__|setattr)\b")
PY_LANG = re.compile(r"(?:python|pypy)[0-9.]*")


def python_names(code, is_text=None):
    """Python code without its comments and its plain text strings, so that doc text it writes ("add a cron job
    with these commands") doesn't make it look like code that starts a process. Only a string literal holding
    whitespace counts as text; a one-word string ("system") may be a name looked up at run time, and f-/t-strings
    run the code in their {...}, so both stay. is_text(literal), if given, must also say yes. None if the code
    isn't valid Python tokens (check all of it)."""
    import io
    import tokenize
    try:
        out = []
        for tok in tokenize.generate_tokens(io.StringIO(code).readline):
            if tok.type == tokenize.COMMENT:
                continue
            if tok.type == tokenize.STRING:
                prefix = re.match(r"[A-Za-z]*", tok.string).group().lower()
                if ("f" not in prefix and "t" not in prefix and re.search(r"\s", tok.string)
                        and (is_text is None or is_text(tok.string[len(prefix):]))):
                    out.append('""')
                    continue
            out.append(tok.string)
        return " ".join(out)
    except Exception:
        return None


SECRET_AT_END = re.compile(SECRET_NAME + r"\s*['\"]*$")


def names_a_file(literal):
    """Could this string literal (quotes included) be a file name: one line that is a path, or ends in a secret
    file's name ("/Users/x/My Docs/.env", "cp .env.example .env")? Then it is not text."""
    body = literal.strip("'\"")
    return "\n" not in body and bool(PATHLIKE.fullmatch(body) or SECRET_AT_END.search(literal))


def code_text_view(view):
    """What code-only rules (the secret-file name) see of interpreter code: Python without comments and text
    strings, so a doc it writes that mentions ~/.config/x/slack_webhook passes, while open(".env") or a
    one-line path still counts. Other languages, or code Python can't tokenize: all of it."""
    if isinstance(view, Code) and PY_LANG.fullmatch(view.lang):
        names = python_names(view, lambda s: not names_a_file(s))
        if names is not None:
            return names
    return view


def spawns(code):
    """Can this interpreter code start a process?"""
    lang = getattr(code, "lang", "")
    names = python_names(code) if PY_LANG.fullmatch(lang) else None
    if names is not None:
        return bool(SPAWNS.search(names) or PY_DYNAMIC.search(names))
    return bool(SPAWNS.search(code) or (not BACKTICK_TEXT.fullmatch(lang) and BACKTICK_SPAWNS.search(code)))


def is_code(view, to_shell=False):
    return isinstance(view, Code) and not to_shell and not spawns(view)


class ParseError(Exception):
    pass


class Parser:
    """Turns a command line into views: strings to match RULES against. The first is the command with each quoted
    text argument replaced by TEXT; the others are the command strings it runs (sh -c, $(...), here-docs, ...)."""

    def __init__(self, s, depth=0):
        if depth > 10:
            raise ParseError("nested too deep")
        self.s, self.i, self.depth, self.views = s, 0, depth, []

    def run(self):
        return [self.parse_list(None)] + self.views

    def sub(self, text):
        """A string that runs as a shell command."""
        try:
            self.views.extend(Parser(text, self.depth + 1).run())
        except ParseError:
            self.views.append(Raw(text))

    def parse_list(self, until):
        """Parse commands up to the end, or (until=")") the ")" that closes a $( or <(. Returns the view."""
        s, out, words, kinds, pending, paren = self.s, [], [], [], [], 0

        def flush():
            if words:
                view, kind = self.finish(words)
                out.append(view)
                kinds.append(kind)
                words.clear()

        while True:
            if self.i >= len(s):
                if until:
                    raise ParseError("unclosed $(")
                flush()
                return " ".join(out)
            c = s[self.i]
            if c in " \t":
                self.i += 1
            elif s.startswith("\\\n", self.i):
                self.i += 2
            elif c == "#":  # a comment (we are between words here)
                j = s.find("\n", self.i)
                self.i = len(s) if j < 0 else j
            elif c == "\n":
                self.i += 1
                flush()
                for delim, strip, quoted, first in pending:
                    self.heredoc(delim, strip, quoted, kinds[first:])
                pending.clear()
                out.append(";")
            elif c == ")":
                self.i += 1
                flush()
                if until and paren == 0:
                    return " ".join(out)
                paren -= 1
                out.append(")")
            elif c == "(":
                self.i += 1
                flush()
                paren += 1
                out.append("(")
            elif c in "<>" and s.startswith("(", self.i + 1):  # process substitution
                self.i += 2
                self.views.append(self.parse_list(")"))
                words.append(("$SUB", False, None))
            elif s.startswith("<<<", self.i):
                self.i += 3
                self.skip_blanks()
                value, texty = self.read_word()
                words.append(("<<<", False, None))
                words.append((value, texty, "herestring"))
            elif s.startswith("<<", self.i):
                strip = s.startswith("<<-", self.i)
                self.i += 3 if strip else 2
                self.skip_blanks()
                start = self.i
                delim, _ = self.read_word()
                pending.append((delim, strip, any(q in s[start:self.i] for q in "'\"\\"), len(kinds)))
                words.append(("<<", False, None))
            elif c in ";&|<>":
                op = OPERATOR.match(s, self.i).group()
                self.i += len(op)
                if op in (";", ";;", "&&", "||", "|", "|&", "&"):
                    flush()
                    out.append(op)
                else:  # a redirect stays part of its command
                    words.append((op, False, None))
            else:
                value, texty = self.read_word()
                words.append((value, texty, None))

    def skip_blanks(self):
        while self.i < len(self.s) and self.s[self.i] in " \t":
            self.i += 1

    def read_word(self):
        """-> (value with quotes removed, whether a quoted part held spaces or shell operators)."""
        s, val, texty = self.s, [], False
        while self.i < len(s):
            c = s[self.i]
            if c in " \t\n;&|()<>":
                break
            if c == "\\":
                nxt = s[self.i + 1:self.i + 2]
                self.i += 2
                if nxt != "\n":
                    val.append(nxt)
                    texty |= bool(nxt and TEXTY.match(nxt))
            elif c == "'" or s.startswith("$'", self.i):
                start = j = self.i + (1 if c == "'" else 2)
                while j < len(s) and s[j] != "'":
                    j += 2 if c == "$" and s[j] == "\\" else 1
                if j >= len(s):
                    raise ParseError("unclosed '")
                val.append(s[start:j])
                texty |= bool(TEXTY.search(s[start:j]))
                self.i = j + 1
            elif c == '"' or s.startswith('$"', self.i):
                self.i += 1 if c == '"' else 2
                part, t = self.read_dq('"')
                val.append(part)
                texty |= t
            elif c in "$`":
                val.append(self.read_dollar())
            else:
                val.append(c)
                self.i += 1
        return "".join(val), texty

    def read_dq(self, term):
        """Read double-quoted text (term='"') or a here-doc body (term=None); runs $(...) and `...` as commands."""
        s, val, texty = self.s, [], False
        while True:
            if self.i >= len(s):
                if term:
                    raise ParseError('unclosed "')
                break
            c = s[self.i]
            if c == term:
                self.i += 1
                break
            if c == "\\":
                nxt = s[self.i + 1:self.i + 2]
                self.i += 2
                if nxt != "\n":
                    val.append(nxt if nxt in '"\\$`' else "\\" + nxt)
                    texty |= bool(nxt and TEXTY.match(nxt))
            elif c in "$`":
                val.append(self.read_dollar())
            else:
                val.append(c)
                texty |= bool(TEXTY.match(c))
                self.i += 1
        return "".join(val), texty

    def read_dollar(self):
        s, i = self.s, self.i
        if s[i] == "`":
            j = i + 1
            while j < len(s) and s[j] != "`":
                j += 2 if s[j] == "\\" else 1
            if j >= len(s):
                raise ParseError("unclosed `")
            self.sub(s[i + 1:j].replace("\\`", "`"))
            self.i = j + 1
            return "$SUB"
        if s.startswith("$((", i):
            j = s.find("))", i)
            if j < 0:
                raise ParseError("unclosed $((")
            self.i = j + 2
            return "$ARITH"
        if s.startswith("$(", i):
            self.i += 2
            self.views.append(self.parse_list(")"))
            return "$SUB"
        if s.startswith("${", i):
            j = s.find("}", i)
            if j < 0:
                raise ParseError("unclosed ${")
            self.i = j + 1
            return re.sub(r"\s", "_", s[i:j + 1])
        self.i += 1
        return "$"

    def heredoc(self, delim, strip, quoted, kinds):
        """Consume a here-doc body: commands if a shell on its line reads it, raw code for an interpreter, else data."""
        s, lines = self.s, []
        while self.i < len(s):
            j = s.find("\n", self.i)
            line = s[self.i:len(s) if j < 0 else j]
            self.i = len(s) if j < 0 else j + 1
            if (line.lstrip("\t") if strip else line) == delim:
                break
            lines.append(line)
        body = "\n".join(lines)
        if "shell" in kinds:
            self.sub(body)
        elif any(k and k.startswith("code") for k in kinds):
            lang = next(k for k in kinds if k and k.startswith("code"))[len("code:"):]
            self.views.append(Code(body, lang))
            if not quoted:  # the shell runs its $(...) and `...` before the interpreter reads it
                p = Parser(body, self.depth + 1)
                p.read_dq(None)
                self.views.extend(p.views)
        elif not quoted:  # an unquoted here-doc still runs its $(...) and `...`
            p = Parser(body, self.depth + 1)
            p.read_dq(None)
            self.views.extend(p.views)

    def finish(self, words):
        """-> (view of one simple command, "shell" / "code:<interpreter>" / None: whether it runs a shell or an
        interpreter)."""
        kind, shell, code, lang, runs_args, parts = None, False, False, "", False, []
        for k, (value, texty, tag) in enumerate(words):
            prev = words[k - 1][0] if k else ""
            if (shell and SHELL_OPT.fullmatch(prev)) or (shell and tag == "herestring"):
                self.sub(value)
            elif runs_args and texty:  # typed keys end lines with a literal \n, \r or ^M: treat them as newlines
                self.sub(re.sub(r"\\[nr]|\^M", "\n", value))
            elif (code and CODE_OPT.fullmatch(prev)) or (code and tag == "herestring"):
                self.views.append(Code(value, lang))
            if SHELL_RX.fullmatch(value):
                shell, kind = True, kind or "shell"
            elif CODE_RX.fullmatch(value):
                lang = re.sub(r".*/", "", value)
                code, kind = True, kind or "code:" + lang
            runs_args |= (re.sub(r".*/", "", value) in RUNS_ARGS
                          and all(RUNNER_PREFIX.fullmatch(p) for p in parts))
            if not texty:
                parts.append(value)
            elif PATHLIKE.fullmatch(value):
                parts.append(re.sub(r"\s", "_", value))  # a quoted path with spaces is still a path
            else:
                parts.append(TEXT)
        return " ".join(parts), kind


def views(cmd):
    try:
        return Parser(cmd).run()
    except Exception:  # can't parse it (unclosed quote, ...): check the raw text, as a fail-safe
        return [Raw(cmd)]


def match(rx, loose, view, unsure):
    """Rules with a loose form match at command positions of a parsed view, loosely where the parse can't say."""
    if not loose:
        return rx.search(view)
    if unsure or isinstance(view, (Code, Raw)):
        return loose.search(view)
    return any(rx.match(view, i) for i in cmd_positions(view))


# Commands Claude Code runs outside its sandbox (sandbox.excludedCommands in ~/.claude/settings.json). It exempts one
# only when it is the whole command: in a pipe or chain, after cd &&, behind a VAR= or sudo/env prefix, as git -C, with
# a redirect or here-doc, or inside $(...) or bash -c, it runs sandboxed and fails (no writes to ~/.claude, no commit
# signing, gh can't confirm a repo). Such a command is refused with a hint, so it is sent again as a call of its own.
SETTINGS = os.path.join(os.path.expanduser("~"), ".claude", "settings.json")
ALONE_SEPS = {";", ";;", "&&", "||", "|", "|&", "&", "(", ")", "{", "}"}


def same_path(w):
    """~/x, $HOME/x and <the home path>/x name the same program."""
    for pre in ("$HOME/", "${HOME}/", os.path.expanduser("~") + "/"):
        if w.startswith(pre):
            return "~/" + w[len(pre):]
    return w


def excluded_commands():
    """[[word, ...], ...] from the sandbox's excludedCommands patterns ("git commit *" -> ["git", "commit"])."""
    try:
        with open(SETTINGS) as f:
            pats = (json.load(f).get("sandbox") or {}).get("excludedCommands") or []
    except (OSError, ValueError, AttributeError):
        return []
    out = []
    for pat in pats:
        words = pat.split() if isinstance(pat, str) else []
        if words and words[-1] == "*":
            words.pop()
        if words:
            out.append([same_path(w) for w in words])
    return out


def not_alone(cmd):
    """The excluded command that cmd runs other than as the whole command (so it would run sandboxed), or None."""
    pats = excluded_commands()
    if not pats:
        return None
    texts = [t for t in views(cmd) if not isinstance(t, (Code, Raw))]
    for n, view in enumerate(texts):
        segs, seg, split = [], [], False
        for w in view.split():
            if w in ALONE_SEPS:  # a pipe, chain, background job, subshell or group
                segs.append(seg)
                split = True
                seg = []
            else:
                seg.append(w)
        segs = [x for x in segs + [seg] if x]
        for seg in segs:
            k = 0
            while k < len(seg) and (re.fullmatch(r"\w+=\S*", seg[k]) or seg[k] in SHELL_KEYWORDS
                                    or re.sub(r".*/", "", seg[k]) in PRIV_RUNNERS):
                k += 1
            words, prefixed = seg[k:], k > 0
            if words[:1] == ["git"]:  # git -C dir commit / git -c k=v push: the pattern starts with git commit
                j = 1
                while j < len(words) and words[j].startswith("-"):
                    j += 2 if words[j] in ("-C", "-c") else 1
                prefixed |= j > 1
                words = ["git"] + words[j:]
            written, words = words, [same_path(w) for w in words]
            for pat in pats:
                # /usr/bin/git is git too (the sandbox runs it sandboxed: the pattern says git)
                name = words[:1] if "/" in pat[0] else [re.sub(r".*/", "", w) for w in words[:1]]
                if name + words[1:len(pat)] != pat:
                    continue
                extra = any(REDIRECT_OP.fullmatch(w) or w.startswith("<<") for w in words)
                # the exclusion matches text: $HOME/.claude/bin/x is not ~/.claude/bin/x to it
                if n > 0 or split or len(texts) > 1 or prefixed or extra or written[:len(pat)] != pat:
                    return " ".join(pat)
    return None


def check(cmd):
    """-> (decision or None, [(category, label)])"""
    hits, decision = [], None
    texts = views(cmd)
    to_shell = any(TO_SHELL.search(t) for t in texts if not isinstance(t, Code))
    # Can't tell what runs: a program given by a $variable or $(...), or text piped into a shell. Then rules with a
    # loose form match it on every view, and on the raw command line (its quoted text may be what runs).
    unsure = to_shell or any(DYNAMIC.search(t) for t in texts if not isinstance(t, Code))
    raw = [Raw(cmd)] if unsure else []
    # an argument list (subprocess.run(['pip', 'install', 'x'])) read as the command line it runs
    texts += [Code(re.sub(r"['\"]\s*,\s*['\"]", " ", t), t.lang) for t in texts if isinstance(t, Code) and spawns(t)]
    for dec, cat, label, rx, where, unless, loose in RULES:
        if (cat, label) in hits:
            continue
        if any(match(rx, loose, code_text_view(t) if where == "code" else t, unsure)
               and not (unless and not isinstance(t, Code) and unless(t)) for t in texts + (raw if loose else [])
               if where == "both" or (where == "code") == is_code(t, to_shell)):
            hits.append((cat, label))
            if dec == "deny" or decision is None:
                decision = dec if decision != "deny" else "deny"
    return decision, hits


def describe(hits):
    cats = {}
    for cat, label in hits:
        cats.setdefault(cat, []).append(label)
    return "; ".join(f"{c}: {', '.join(ls)}" for c, ls in cats.items())


ALONE_HINT = ("risk-guard: `{}` runs outside the sandbox only as a Bash call of its own; here it would run sandboxed "
              "and fail. Send it alone, spelled as in the setting: no pipe, chain, `cd ... &&`, VAR= or sudo/env prefix, git -C, redirect, "
              "here-doc, $(...) or bash -c (commit messages: -m or -F <file>; gh output: --jq or --template, not a pipe).")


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
        alone = not_alone(cmd)
        if alone:
            emit("deny", ALONE_HINT.format(alone))
        decision, hits = check(cmd)
        if decision == "deny":
            emit("deny", "risk-guard refused a catastrophic command (" + describe(hits) + "). Claude may not run "
                 "this; if it is really needed, the user runs it themselves.")
        if decision == "ask":
            hint = BUILD_HINT if any(label.startswith(BUILD) for _, label in hits) else ""
            emit("ask", "risk-guard: " + describe(hits) + ". Approve only if you expect this." + hint)
    except SystemExit:
        raise
    except Exception as e:  # fail safe: ask rather than let it through unseen
        emit("ask", f"risk-guard error ({type(e).__name__}: {e}); asking to be safe")
    sys.exit(0)


def main():
    if len(sys.argv) == 3 and sys.argv[1] == "--test":
        alone = not_alone(sys.argv[2])
        if alone:
            print("DENY: " + ALONE_HINT.format(alone))
            sys.exit(0)
        decision, hits = check(sys.argv[2])
        print(f"{decision.upper()}: {describe(hits)}" if decision else "pass")
        sys.exit(0 if decision else 1)
    hook()


if __name__ == "__main__":
    main()
