#!/usr/bin/env python3
"""Claude Code PreToolUse hook: confine all Claude work to explicitly approved folders.

Tracked at ~/.dotfiles/claude/hooks/dir-guard.py; install.sh COPIES it to ~/.claude/hooks/dir-guard.py (a copy,
not a symlink, so editing the repo version doesn't change the live guard until `install.sh --claude-only`).
Wired in ~/.claude/settings.json (from claude/settings.base.json) as a PreToolUse hook on every tool.
The list of approved folders, ~/.claude/approved-dirs, is per machine and managed with `claude-approve`.

Rules:
  * Approved folders are listed in ~/.claude/approved-dirs: one path per line, `~` allowed, each entry
    covers all its subfolders. A line starting with `!` excludes a path; exclusions always win.
  * An approved folder must be inside $HOME, or on an external-drive mount (/Volumes/<drive>/...,
    /media/..., /run/media/..., /mnt/...). Anything else (/, /etc, /opt, ...) is ignored even if listed.
  * Cloud-synced folders (~/Library/Mobile Documents = iCloud Drive, ~/Library/CloudStorage = OneDrive,
    Google Drive, Dropbox, ...) are always excluded.
  * Built-in allowances that Claude Code itself needs: its per-user temp dir (/tmp/claude-<uid>) and this
    session's project folder under ~/.claude/projects (transcripts, tool output, memory).
  * The guard, its list, and Claude's user settings are always protected. Claude may run the read-only
    `claude-approve check|list`; `claude-approve add|exclude|remove` in a Bash command is always denied.
  * Paths are resolved with realpath, so symlinks and `..` cannot escape.
  * Fails closed: a missing list or any internal error denies the tool call.

Bash commands are checked by best effort, not sandboxed.

Usage:
  dir-guard.py              hook mode: reads the PreToolUse JSON on stdin; exit 2 + reason = deny
  dir-guard.py --check P    exit 0 if P is an allowed location, 1 otherwise (prints the reason)
  dir-guard.py --list       show the effective approved / excluded / ignored entries
"""
import json
import os
import re
import shlex
import sys

HOME = os.path.realpath(os.path.expanduser("~"))
LIST = os.environ.get("CLAUDE_DIR_GUARD_LIST", os.path.join(HOME, ".claude", "approved-dirs"))
EXTERNAL_MOUNTS = ("/Volumes", "/media", "/run/media", "/mnt")
CLOUD_SYNCED = [os.path.join(HOME, "Library", "Mobile Documents"), os.path.join(HOME, "Library", "CloudStorage")]
DEVICES = {"/dev/null", "/dev/stdin", "/dev/stdout", "/dev/stderr", "/dev/tty", "/dev/zero", "/dev/random", "/dev/urandom"}
PROTECTED = [os.path.realpath(LIST), os.path.join(HOME, ".claude", "hooks"),
             os.path.join(HOME, ".claude", "settings.json"), os.path.join(HOME, ".claude", "settings.machine.json")]
CLAUDE_TMP = [os.path.realpath(f"/tmp/claude-{os.getuid()}")]
PATH_KEYS = ("file_path", "path", "notebook_path", "directory", "dir", "cwd", "root")
SEPARATORS = {";", "&&", "||", "|", "|&", "&", "(", ")", ";;", "\n"}
PREFIX_CMDS = {"sudo", "env", "time", "nohup", "exec", "command", "builtin", "nice", "caffeinate"}
REDIRECTS = {">", ">>", "<", "&>", ">&", "<<<", "&>>"}
# claude-approve's list-changing subcommands are the user's alone; anywhere in a command, any path to the script
APPROVE_CHANGE = re.compile(r"claude-approve[\"']?\s+[\"']?(add|exclude|remove)\b")


def real(p, cwd):
    p = os.path.expanduser(p.replace("${HOME}", HOME).replace("$HOME", HOME))
    if not os.path.isabs(p):
        p = os.path.join(cwd, p)
    return os.path.realpath(p)


def under(p, root):
    return p == root or p.startswith(root.rstrip("/") + "/")


def valid_root(p):
    if under(p, HOME):
        return True
    # external drive: must name a drive below the mount point, and must not resolve back to the system disk
    return any(p.startswith(m + "/") and len(p) > len(m) + 1 for m in EXTERNAL_MOUNTS)


def load():
    """Returns (approved, excluded, ignored). Raises FileNotFoundError if the list is missing."""
    approved, excluded, ignored = [], list(CLOUD_SYNCED), []
    with open(LIST) as f:
        for raw in f:
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            neg = line.startswith("!")
            p = real(line[1:].strip() if neg else line, HOME)
            if neg:
                excluded.append(p)
            elif valid_root(p):
                approved.append(p)
            else:
                ignored.append(line)
    return approved, excluded, ignored


def verdict(p, rules, extra_ok=()):
    """None if allowed, else a reason string."""
    approved, excluded, _ = rules
    if p in DEVICES:
        return None
    if any(under(p, x) for x in PROTECTED):
        return f"{p} is protected (Claude guard config / settings)"
    if any(under(p, x) for x in list(CLAUDE_TMP) + list(extra_ok)):
        return None
    for x in excluded:
        if under(p, x):
            return f"{p} is in an excluded folder ({x})"
    if any(under(p, a) for a in approved):
        return None
    return f"{p} is not in an approved folder"


def looks_like_path(tok):
    """Filter out regexes like '/^foo/d' or sed expressions: an absolute token must exist or have an existing parent."""
    head = tok
    for ch in "*?[{":
        head = head.split(ch, 1)[0]
    head = head.rstrip("/") or "/"
    return os.path.exists(head) or os.path.isdir(os.path.dirname(head))


def bash_paths(cmd, cwd):
    """Yield resolved paths referenced by a shell command (best effort)."""
    cmd = cmd.replace("\n", " ; ")  # newlines separate commands like ;
    lex = shlex.shlex(cmd.replace("${HOME}", HOME).replace("$HOME", HOME), posix=True, punctuation_chars=";&|()<>")
    lex.whitespace_split = True
    lex.commenters = ""
    try:
        toks = list(lex)
    except ValueError:  # unbalanced quotes: fall back to a plain split
        toks = cmd.split()
    at_cmd, prev, cur = True, None, cwd
    for tok in toks:
        if tok in SEPARATORS or set(tok) <= set(";&|()"):
            at_cmd, prev = True, tok
            continue
        if at_cmd:
            if "=" in tok and not tok.startswith("=") and tok.split("=", 1)[0].isidentifier():
                prev = tok
                continue  # VAR=value prefix, command still to come
            at_cmd = tok in PREFIX_CMDS
            prev = tok
            continue  # the program itself is not checked
        is_redirect_target = prev in REDIRECTS or (prev and prev.rstrip("0123456789") in REDIRECTS)
        for part in tok.split("="):
            if not part:
                continue
            candidate = part.startswith(("/", "~")) or ".." in part.split("/")
            if not candidate and not (prev == "cd" or is_redirect_target):
                continue
            p = real(part, cur)
            if part.startswith("/") and not looks_like_path(part):
                continue
            yield p
            if prev == "cd":
                cur = p
        prev = tok


def tool_paths(tool, ti, cwd):
    if tool == "Bash" and isinstance(ti.get("command"), str):
        yield from bash_paths(ti["command"], cwd)
        return
    for k, v in ti.items():
        if isinstance(v, str) and (k in PATH_KEYS or (tool.startswith("mcp__") and any(s in k.lower() for s in ("path", "dir", "file")))):
            yield real(v, cwd)
    pat = ti.get("pattern")
    if tool == "Glob" and isinstance(pat, str) and pat.startswith(("/", "~")):
        base = pat
        for ch in "*?[{":
            base = base.split(ch, 1)[0]
        yield real(base or "/", cwd)


def deny(reason, hint=True):
    msg = f"Blocked by dir-guard: {reason}."
    if hint:
        msg += (" Folders must be approved explicitly with `claude-approve add <dir>` (run by the user, not by "
                "Claude). Before asking for one, check what is already covered: `claude-approve check <dir>` "
                "or `claude-approve list` (read-only, allowed).")
    print(msg, file=sys.stderr)
    sys.exit(2)


def hook():
    try:
        data = json.load(sys.stdin)
        rules = load()
        tool = data.get("tool_name") or ""
        ti = data.get("tool_input") or {}
        cwd = os.path.realpath(data.get("cwd") or os.getcwd())
        extra = []
        if data.get("transcript_path"):  # this project's folder under ~/.claude/projects
            extra.append(os.path.dirname(os.path.realpath(data["transcript_path"])))
        r = verdict(cwd, rules, extra)
        if r:
            deny(f"session folder: {r}")
        if tool == "Bash" and isinstance(ti.get("command"), str):
            m = APPROVE_CHANGE.search(ti["command"])
            if m:
                deny(f"`claude-approve {m.group(1)}` changes the approved-folders list, which only the user may do; "
                     f"ask the user to run it (`claude-approve check|list` are fine)", hint=False)
        for p in tool_paths(tool, ti, cwd):
            r = verdict(p, rules, extra)
            if r:
                deny(r)
    except SystemExit:
        raise
    except FileNotFoundError:
        deny(f"no approved-folders list at {LIST}")
    except Exception as e:  # fail closed
        deny(f"guard error ({type(e).__name__}: {e})")
    sys.exit(0)


def main():
    args = sys.argv[1:]
    if not args:
        return hook()
    if args[0] == "--valid-root" and len(args) == 2:  # needs no list: used by claude-approve before the first add
        sys.exit(0 if valid_root(real(args[1], os.getcwd())) else 1)
    try:
        rules = load()
    except FileNotFoundError:
        print(f"No list at {LIST}. Create it with: claude-approve add <dir>", file=sys.stderr)
        sys.exit(1)
    if args[0] == "--check" and len(args) == 2:
        r = verdict(real(args[1], os.getcwd()), rules)
        if r:
            print(r)
            sys.exit(1)
        sys.exit(0)
    if args[0] == "--list":
        approved, excluded, ignored = rules
        print("Approved (with all subfolders):", *approved or ["(none)"], sep="\n  ")
        print("Excluded (always wins):", *excluded, sep="\n  ")
        if ignored:
            print("Ignored (outside $HOME and not an external drive):", *ignored, sep="\n  ")
        sys.exit(0)
    print(__doc__, file=sys.stderr)
    sys.exit(1)


if __name__ == "__main__":
    main()
