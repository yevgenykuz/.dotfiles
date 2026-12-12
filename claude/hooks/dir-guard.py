#!/usr/bin/env python3
"""Claude Code PreToolUse hook: confine all Claude work to explicitly approved folders, and writes to the session's project.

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
  * Writes stay in the session's project: the folder it started in (CLAUDE_PROJECT_DIR, which Claude Code
    sets for hooks), its current folder, and the two built-in allowances above. Other approved folders are
    read-only. Writes are: Edit/MultiEdit/Write/NotebookEdit, and in Bash, output redirects, the targets of
    common file commands (rm, mv, cp, mkdir, touch, tee, sed -i, ...) and git commands other than read-only
    ones (status, log, diff, ...), checked against the repo they run in (-C or the folder cd'd to).
  * The brain (~/projects/brain, or $CLAUDE_BRAIN_DIR) is Claude's shared Obsidian vault of cross-project
    knowledge. Any session may read it (when approved, like any folder), and every write to it, from any session
    (including one opened in the brain) and by any tool, makes Claude Code ask the user, never allowed silently.
  * Live Claude config is asked the same way: writes to the files ~/.claude/CLAUDE.md, ~/.claude/statusline.sh,
    ~/.config/claude-alerts/notify.sh and ~/.claude/skills/*/SKILL.md point to (symlinks into ~/.dotfiles/claude, so
    editing the repo copy changes them at once), and to any project's .claude/settings*.json, .claude/hooks/ and
    .mcp.json. These still have to pass every other rule (a write outside the session's project is denied).
  * Paths are resolved with realpath, so symlinks and `..` cannot escape.
  * Fails closed: a missing list or any internal error denies the tool call.

Bash commands are checked by best effort, not sandboxed. The body of a quoted here-doc that a plain `cat` line
writes into a regular file (`cat > f.py <<'EOF'`) is skipped as file content; every other here-doc body is read.

Usage:
  dir-guard.py              hook mode: reads the PreToolUse JSON on stdin; exit 2 + reason = deny,
                            exit 0 + a permissionDecision "ask" JSON on stdout = ask the user (brain, live config)
  dir-guard.py --check P    exit 0 if P is an allowed location, 1 otherwise (prints the reason)
  dir-guard.py --list       show the effective approved / excluded / ignored entries
"""
import glob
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
# Claude's shared knowledge vault: writes there always need the user's OK (an "ask"), from every session
BRAIN = os.path.realpath(os.path.expanduser(os.environ.get("CLAUDE_BRAIN_DIR") or "~/projects/brain"))
LIVE_LINKS = [os.path.join(HOME, ".claude", "CLAUDE.md"), os.path.join(HOME, ".claude", "statusline.sh"),
              os.path.join(HOME, ".config", "claude-alerts", "notify.sh"),
              os.path.join(HOME, ".claude", "skills", "*", "SKILL.md")]
PATH_KEYS = ("file_path", "path", "notebook_path", "directory", "dir", "cwd", "root")
SEPARATORS = {";", "&&", "||", "|", "|&", "&", "(", ")", ";;", "\n"}
PREFIX_CMDS = {"sudo", "env", "time", "nohup", "exec", "command", "builtin", "nice", "caffeinate"}
REDIRECTS = {">", ">>", "<", "&>", ">&", "<<<", "&>>", ">|"}
# Writes are allowed only in the session's project (CLAUDE_PROJECT_DIR), its current folder, its notes and temp dir
WRITE_TOOLS = {"Edit", "MultiEdit", "Write", "NotebookEdit"}
WRITE_ALL = {"rm", "rmdir", "mv", "mkdir", "touch", "tee", "chmod", "chown", "chgrp", "truncate", "unlink", "shred",
             "mkfifo"}
WRITE_LAST = {"cp", "ln", "install", "rsync", "scp", "ditto"}  # the target: the last argument, or -t <dir>
GIT_READ = {None, "status", "log", "diff", "show", "rev-parse", "ls-files", "ls-tree", "ls-remote", "blame", "grep",
            "describe", "shortlog", "cat-file", "reflog", "rev-list", "help", "version", "check-ignore",
            "for-each-ref", "name-rev", "merge-base", "whatchanged", "var"}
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
    if under(os.path.realpath(head), BRAIN):  # a brain path always counts, even in folders not created yet
        return True
    return os.path.exists(head) or os.path.isdir(os.path.dirname(head))


# `cat [args] >file <<'EOF'` alone on its line: the quoted here-doc body is data that goes only into that file
# plain words only: no quotes, expansions, globs or zsh's >! / =cmd, so the target checked is the file written
_WORD = r"(?:[^\s'\"`$;&|(){}<>\\!=*?\[\]#])+"
_REDIR = rf"[12]?>>?[ \t]*{_WORD}"
DATA_HEREDOC = re.compile(rf"[ \t]*cat((?:[ \t]+(?:{_REDIR}|{_WORD}))*?)[ \t]+<<(-?)[ \t]*(['\"])([A-Za-z0-9_]+)\3"
                          rf"((?:[ \t]+(?:{_REDIR}|{_WORD}))*)[ \t]*")
HEREDOC_OP = re.compile(r"(?<!<)<<(?!<)")


def data_heredoc_target_ok(args, cwd):
    """True if the cat line sends its stdout to regular files only (none under /dev or /proc, no FIFO)."""
    targets = [(m.group(1), m.group(2)) for m in re.finditer(rf"([12]?)>>?[ \t]*({_WORD})", args)]
    if not any(fd in ("", "1") for fd, _ in targets):
        return False
    for _, t in targets:
        p = real(t, cwd)
        if under(p, "/dev") or under(p, "/proc") or (os.path.lexists(p) and not os.path.isfile(p)):
            return False
    return True


def prefix_closed(prefix):
    """True if the text before a line leaves no open quote or backslash continuation (best effort)."""
    if prefix.rstrip(" \t").endswith("\\"):
        return False
    lex = shlex.shlex(prefix, posix=True, punctuation_chars=";&|()<>")
    lex.whitespace_split = True
    lex.commenters = ""
    try:
        list(lex)
    except ValueError:
        return False
    return True


def strip_data_heredocs(cmd, cwd):
    """Drop the bodies of quoted here-docs that `cat` writes straight into a file: they are file content, not
    commands or paths. Conservative: stops at the first other here-doc, since its body's end decides what follows."""
    if "mkfifo" in cmd:
        return cmd
    lines, out, i = cmd.split("\n"), [], 0
    while i < len(lines):
        line = lines[i]
        m = DATA_HEREDOC.fullmatch(line)
        if m and data_heredoc_target_ok(m.group(1) + " " + m.group(5), cwd) and prefix_closed("\n".join(out)):
            delim, dash = m.group(4), m.group(2)
            end = next((j for j in range(i + 1, len(lines))
                        if (lines[j].lstrip("\t") if dash else lines[j]) == delim), None)
            if end is not None:
                out.append(line)
                i = end + 1
                continue
        if HEREDOC_OP.search(line):
            return "\n".join(out + lines[i:])
        out.append(line)
        i += 1
    return "\n".join(out)


def bash_paths(cmd, cwd):
    """Yield (resolved path, is_write) for paths referenced by a shell command (best effort)."""
    cmd = strip_data_heredocs(cmd, cwd)
    cmd = cmd.replace("\n", " ; ")  # newlines separate commands like ;
    cmd = cmd.replace("${HOME}", HOME).replace("$HOME", HOME)
    lex = shlex.shlex(cmd, posix=True, punctuation_chars=";&|()<>")
    lex.whitespace_split = True
    lex.commenters = ""
    try:
        toks = list(lex)
    except ValueError:  # unbalanced quotes (e.g. a heredoc body): split on whitespace and shell operators
        toks = re.findall(r"[;&|()<>]+|[^\s;&|()<>]+", cmd)
    segments, seg = [], []
    for tok in toks:
        if tok in SEPARATORS or (tok and set(tok) <= set(";&|()")):  # '' (an empty argument) is not one
            segments.append(seg)
            seg = []
        else:
            seg.append(tok)
    segments.append(seg)
    cur = cwd
    for seg in segments:
        found, cur = segment_paths(seg, cur)
        yield from found


def is_redirect(tok):
    return tok.lstrip("0123456789") in REDIRECTS


def segment_paths(seg, cur):
    """Paths of one simple command: ([(path, is_write)], working dir after it)."""
    found, words, name, redirect = [], [], None, None
    for tok in seg:  # collect redirect targets, skip VAR=value and prefix commands, find the program
        if is_redirect(tok):
            redirect = tok.lstrip("0123456789")
            continue
        if redirect:
            if not tok.isdigit() and tok != "-":  # 2>&1, >&-: file descriptors, not files
                found.append((real(tok, cur), redirect not in ("<", "<<<")))
            redirect = None
        elif name is None:
            if "=" in tok and not tok.startswith("=") and tok.split("=", 1)[0].isidentifier():
                continue  # VAR=value prefix, command still to come
            if tok not in PREFIX_CMDS:
                name = os.path.basename(tok)  # the program itself is not checked
        else:
            words.append(tok)
    writes = write_args(name, words)
    new_cur = cur
    for i, w in enumerate(words):
        is_cd = name == "cd" and i == 0
        for j, part in enumerate(w.split("=")):
            if not part:
                continue
            candidate = part.startswith(("/", "~")) or ".." in part.split("/")
            if not (candidate or is_cd or i in writes):
                continue
            if part.startswith("/") and not looks_like_path(part):
                continue
            p = real(part, cur)
            found.append((p, i in writes and (name != "dd" or j > 0)))
            if is_cd:
                new_cur = p
    if name == "git" and git_options(words)[1] not in GIT_READ:
        found.append((git_dir(words, cur), True))
    return found, new_cur


def write_args(name, words):
    """Indexes of the words a command writes to (best effort)."""
    args = [i for i, w in enumerate(words) if not w.startswith("-")]
    if name in WRITE_ALL:
        return set(args)
    if name == "sed" and any(w.startswith(("-i", "--in-place")) for w in words):
        return set(args)
    if name == "perl" and any(w.startswith("-") and not w.startswith("--") and "i" in w for w in words):
        return set(args)
    if name == "dd":
        return {i for i, w in enumerate(words) if w.startswith("of=")}
    if name in WRITE_LAST:
        out = {i + 1 for i, w in enumerate(words[:-1]) if w in ("-t", "--target-directory")}
        out |= {i for i, w in enumerate(words) if w.startswith("--target-directory=")}
        return out or set(args[-1:])
    return set()


def git_options(words):
    """(-C dirs, subcommand) of a git command."""
    dirs, i = [], 0
    while i < len(words):
        w = words[i]
        if w in ("-C", "-c", "--git-dir", "--work-tree"):
            if w == "-C" and i + 1 < len(words):
                dirs.append(words[i + 1])
            i += 2
        elif w.startswith("-"):
            i += 1
        else:
            return dirs, w
    return dirs, None


def git_dir(words, cur):
    for d in git_options(words)[0]:
        cur = real(d, cur)
    return cur


def tool_paths(tool, ti, cwd):
    """Yield (resolved path, is_write) for the paths a tool call touches."""
    if tool == "Bash" and isinstance(ti.get("command"), str):
        yield from bash_paths(ti["command"], cwd)
        return
    write = tool in WRITE_TOOLS
    for k, v in ti.items():
        if isinstance(v, str) and (k in PATH_KEYS or (tool.startswith("mcp__") and any(s in k.lower() for s in ("path", "dir", "file")))):
            yield real(v, cwd), write
    pat = ti.get("pattern")
    if tool == "Glob" and isinstance(pat, str) and pat.startswith(("/", "~")):
        base = pat
        for ch in "*?[{":
            base = base.split(ch, 1)[0]
        yield real(base or "/", cwd), False


def live_config(p, live):
    """A description if p is live Claude config (asked on write), else None."""
    if p in live:
        return "global Claude config"
    parts = p.split(os.sep)
    if parts[-1] == ".mcp.json":
        return "project MCP servers"
    for i, part in enumerate(parts[:-1]):
        if part == ".claude" and (parts[i + 1] == "hooks"
                                  or (i + 2 == len(parts) and re.fullmatch(r"settings.*\.json", parts[i + 1]))):
            return "project Claude settings/hooks"
    return None


def write_verdict(p, roots):
    """None if this session may write to p, else a reason string."""
    if p in DEVICES or any(under(p, r) for r in roots):
        return None
    return (f"{p} is outside this session's project ({roots[0]}). A session changes files only in its own project "
            f"(plus its notes and memory under ~/.claude/projects and Claude's temp dir); other approved folders are "
            f"read-only. Don't work around this: tell the user what to change and where, and they will make the "
            f"change from a session in that project")


def deny(reason, hint=True):
    msg = f"Blocked by dir-guard: {reason}."
    if hint:
        msg += (" Don't work around this. Folders must be approved explicitly with `claude-approve add <dir>` (run "
                "by the user, not by Claude). First check what is already covered: `claude-approve check <dir>` "
                "or `claude-approve list` (read-only, allowed); then tell the user which folder you need and why, "
                "and let them decide.")
    print(msg, file=sys.stderr)
    sys.exit(2)


def ask(reason):
    """Make Claude Code ask the user before the call (same output as risk-guard.py's "ask")."""
    print(json.dumps({"hookSpecificOutput": {
        "hookEventName": "PreToolUse",
        "permissionDecision": "ask",
        "permissionDecisionReason": f"dir-guard: {reason}",
    }}))
    sys.exit(0)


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
        project = os.path.realpath(os.environ.get("CLAUDE_PROJECT_DIR") or cwd)
        r = verdict(project, rules, extra)
        if r:
            deny(f"session project folder: {r}")
        roots = [project, cwd] + CLAUDE_TMP + extra
        brain_writes, config_writes = [], []
        live = {os.path.realpath(f) for pattern in LIVE_LINKS for f in (glob.glob(pattern) or [pattern])}
        for p, write in tool_paths(tool, ti, cwd):
            r = verdict(p, rules, extra)
            if r:
                deny(r)
            if write and under(p, BRAIN):  # never allowed silently, not even in a session opened in the brain
                brain_writes.append(p)
                continue
            r = write_verdict(p, roots) if write else None
            if r:
                deny(r, hint=False)
            what = live_config(p, live) if write else None
            if what:
                config_writes.append(f"{p} ({what})")
        # only after every path passed: a call that also breaks a rule is denied, not asked
        asks = []
        if brain_writes:
            asks.append(f"Change to the brain (Claude's shared notes): {', '.join(sorted(set(brain_writes)))}")
        if config_writes:
            asks.append(f"Change to live Claude config: {', '.join(sorted(set(config_writes)))}")
        if asks:
            ask(". ".join(asks) + ". Approve only if you agreed to this change")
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
