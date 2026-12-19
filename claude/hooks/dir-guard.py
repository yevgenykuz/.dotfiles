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
    /media/..., /run/media/..., /mnt/...), or one of the READ_ONLY_ROOTS (/Applications/Xcode.app). Anything else
    (/, /etc, /opt, ...) is ignored even if listed.
  * READ_ONLY_ROOTS may be approved for reading only: nothing in them is ever written, and no session runs in them.
  * Cloud-synced folders (~/Library/Mobile Documents = iCloud Drive, ~/Library/CloudStorage = OneDrive,
    Google Drive, Dropbox, ...) are always excluded.
  * Built-in allowances that Claude Code itself needs: its per-user temp dir (/tmp/claude-<uid>) and this
    session's project folder under ~/.claude/projects (transcripts, tool output, memory).
  * Images pasted into a prompt may be read, never written: Claude Code saves them in macOS's per-user temp dir as
    <DARWIN_USER_TEMP_DIR>/<one folder>/pasted-image-*.png (or .jpg/.jpeg/.gif/.webp). Nothing else there is allowed.
  * The guard, its list, and Claude's user settings are never written (reading them follows the approved-folder
    rules, so comparing the live hooks with the repo works). Claude may run the read-only
    `claude-approve check|list` on any folder (only by that bare name, without a prefix command or VAR=, and only
    when every mention of it in the command is such a call and nothing sets PATH, sources or evals code);
    `claude-approve add|exclude|remove` in a Bash command is always denied.
  * Writes stay in the session's project: the folder it started in (CLAUDE_PROJECT_DIR, which Claude Code
    sets for hooks), its current folder, and the two built-in allowances above. Other approved folders are
    read-only. Writes are: Edit/MultiEdit/Write/NotebookEdit, and in Bash, output redirects, the targets of
    common file commands (rm, mv, cp, mkdir, touch, tee, sed -i, ...) and git commands other than read-only
    ones (status, log, diff, ...), checked against the repo they run in (-C or the folder cd'd to).
  * The brain (~/projects/brain, or $CLAUDE_BRAIN_DIR) is Claude's shared Obsidian vault of cross-project
    knowledge, tracked in git. Any session may read it and write its notes (when approved, like any folder), so
    Claude keeps it up to date and commits and pushes it on its own. What could run code still asks the user: writes
    under its .git/ (hooks, config) or .obsidian/ (Obsidian plugins), live config (below), and git commands in it
    other than add/commit/push/pull/fetch/rm/mv/restore, or with -c/--git-dir/--work-tree/--exec-path options or
    GIT_* variables set in the command.
  * Live Claude config is asked the same way: writes to any project's .claude/settings*.json, .claude/hooks/ and
    .mcp.json (they can run code). These still have to pass every other rule (a write outside the session's project
    is denied). The global files symlinked from ~/.dotfiles/claude (~/.claude/CLAUDE.md, statusline.sh, the skills'
    SKILL.md, ~/.config/claude-alerts/notify.sh) are not asked, on purpose (the user's choice): a ~/.dotfiles session
    edits them like any other repo file, and every other session is denied them as outside its project.
  * Paths are resolved with realpath, so symlinks and `..` cannot escape.
  * Fails closed: a missing list or any internal error denies the tool call.

Bash commands are checked by best effort, not sandboxed. The body of a quoted here-doc that a plain `cat` line
writes into a regular file (`cat > f.py <<'EOF'`) is skipped as file content; a quoted here-doc that is the script
of python/node/ruby/perl (`python3 - <<'EOF'`, not with -c/-e or a script file) counts only for its quoted path
literals ('/etc/x', '~/x', outside ''' text blocks), as reads; every other here-doc body is read. Words that look
like paths but are patterns are skipped in reads: tokens with regex characters (^ | \\ ; an end $) that don't exist,
missing top-level paths ('/build/'), and echo/printf arguments; writes are always checked. $VAR set earlier in the
command (VAR=value) is filled in, and $TMPDIR is Claude's temp dir unless set there.

Usage:
  dir-guard.py              hook mode: reads the PreToolUse JSON on stdin; exit 2 + reason = deny,
                            exit 0 + a permissionDecision "ask" JSON on stdout = ask the user (brain .git/.obsidian, live config)
  dir-guard.py --check P    exit 0 if P is an allowed location, 1 otherwise (prints the reason)
  dir-guard.py --list       show the effective approved / excluded / ignored entries
"""
import json
import os
import re
import shlex
import subprocess
import sys

HOME = os.path.realpath(os.path.expanduser("~"))
LIST = os.environ.get("CLAUDE_DIR_GUARD_LIST", os.path.join(HOME, ".claude", "approved-dirs"))
EXTERNAL_MOUNTS = ("/Volumes", "/media", "/run/media", "/mnt")
# outside $HOME but approvable, for reading only (realpath: a symlinked Xcode.app counts as its target)
READ_ONLY_ROOTS = [os.path.realpath("/Applications/Xcode.app")]
CLOUD_SYNCED = [os.path.join(HOME, "Library", "Mobile Documents"), os.path.join(HOME, "Library", "CloudStorage")]
DEVICES = {"/dev/null", "/dev/stdin", "/dev/stdout", "/dev/stderr", "/dev/tty", "/dev/zero", "/dev/random", "/dev/urandom"}
PROTECTED = [os.path.realpath(LIST), os.path.join(HOME, ".claude", "hooks"),
             os.path.join(HOME, ".claude", "settings.json"), os.path.join(HOME, ".claude", "settings.machine.json")]
CLAUDE_TMP = [os.path.realpath(f"/tmp/claude-{os.getuid()}")]
PROJECTS = os.path.join(HOME, ".claude", "projects")
# images pasted into a prompt, as Claude Code names them; readable only (see pasted_image)
PASTED_IMAGE = re.compile(r"pasted-image-[\w-]+\.(png|jpe?g|gif|webp)")
# Claude's shared knowledge vault: any session writes its notes; its .git/ and .obsidian/ need the user's OK (an "ask")
BRAIN = os.path.realpath(os.path.expanduser(os.environ.get("CLAUDE_BRAIN_DIR") or "~/projects/brain"))
BRAIN_ASK = (".git", ".obsidian")  # inside the brain: these hold hooks, git config and plugins, which run code
# git subcommands that only record or sync notes; any other git command in the brain asks (git config, remote, ...)
BRAIN_GIT_OK = {"add", "commit", "push", "pull", "fetch", "rm", "mv", "restore"}
PATH_KEYS = ("file_path", "path", "notebook_path", "directory", "dir", "cwd", "root")
SEPARATORS = {";", "&&", "||", "|", "|&", "&", "(", ")", ";;", "\n"}
PREFIX_CMDS = {"sudo", "env", "time", "nohup", "exec", "command", "builtin", "nice", "caffeinate", "xargs", "timeout",
               "doas", "stdbuf", "ionice"}
# their options that take a value as the next word (sudo -u user rm x: the program is rm)
PREFIX_OPT_VALUE = {"sudo": {"-u", "-g", "-C", "-h", "-p", "-U", "-r", "-t", "-D", "-R", "-T"}, "doas": {"-u", "-C"},
                    "env": {"-u", "-C", "-S", "-P"}, "nice": {"-n"}, "ionice": {"-c", "-n", "-p"},
                    "xargs": {"-I", "-L", "-n", "-P", "-s", "-E", "-d", "-a", "-J", "-R", "-S"},
                    "timeout": {"-s", "-k", "--signal", "--kill-after"}, "caffeinate": {"-t", "-w"},
                    "stdbuf": {"-i", "-o", "-e"}, "exec": {"-a"}}
# shell keywords a program can follow (`do rm x`: the program is rm, so its target is a write)
SHELL_KEYWORDS = {"do", "then", "else", "elif", "if", "while", "until", "!", "{"}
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
# what could make `claude-approve` another program: a changed PATH, or code run from a file or a string (source, .,
# eval) that may define a function of that name; other definitions (function, alias, hash, zsh's functions[...])
# name it, which approve_calls_only() catches
APPROVE_RISKY = re.compile(r"\bPATH=|\b(source|eval)\b|(^|[\s;&|(])\.\s")


def approve_calls_only(cmd, segments):
    """True when every mention of claude-approve in cmd is a `claude-approve check|list` call by that bare name."""
    calls = sum(1 for seg in segments if seg[:1] == ["claude-approve"] and seg[1:2] in (["check"], ["list"]))
    return not APPROVE_RISKY.search(cmd) and cmd.count("claude-approve") == calls


def real(p, cwd):
    p = os.path.expanduser(p.replace("${HOME}", HOME).replace("$HOME", HOME))
    if not os.path.isabs(p):
        p = os.path.join(cwd, p)
    return os.path.realpath(p)


def under(p, root):
    return p == root or p.startswith(root.rstrip("/") + "/")


def valid_root(p):
    if under(p, HOME) or any(under(p, r) for r in READ_ONLY_ROOTS):
        return True
    # external drive: must name a drive below the mount point, and must not resolve back to the system disk
    return any(p.startswith(m + "/") and len(p) > len(m) + 1 for m in EXTERNAL_MOUNTS)


def user_tmp():
    """macOS's per-user temp dir (/var/folders/.../T), where Claude Code saves pasted images; None elsewhere.
    Asked of the system, not $TMPDIR (the sandbox changes that). CLAUDE_DIR_GUARD_USER_TMP overrides it (tests)."""
    d = os.environ.get("CLAUDE_DIR_GUARD_USER_TMP")
    if not d and sys.platform == "darwin":
        try:
            d = subprocess.run(["/usr/bin/getconf", "DARWIN_USER_TEMP_DIR"], capture_output=True, text=True,
                               timeout=5).stdout.strip()
        except (OSError, subprocess.SubprocessError):
            d = None
    return os.path.realpath(d) if d else None


def pasted_image(p):
    """True for <user temp>/<one folder>/pasted-image-*.<image ext>. p is a realpath: a link with that name that
    points elsewhere is judged by its target, so it doesn't match."""
    if not PASTED_IMAGE.fullmatch(os.path.basename(p)):
        return False
    t = user_tmp()
    return bool(t) and os.path.dirname(os.path.dirname(p)) == t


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


def is_device(p):
    return p in DEVICES or p.startswith("/dev/fd/")  # /dev/fd/1 and the like: the command's own streams


def verdict(p, rules, extra_ok=(), write=True):
    """None if allowed, else a reason string. The protected files may be read (where approved), never written."""
    approved, excluded, _ = rules
    if is_device(p):
        return None
    if write and any(under(p, x) for x in PROTECTED):
        return f"{p} is protected (Claude guard config / settings)"
    if write and any(under(p, r) for r in READ_ONLY_ROOTS):
        return f"{p} is in a read-only folder (approved for reading only)"
    if any(under(p, x) for x in list(CLAUDE_TMP) + list(extra_ok)):
        return None
    for x in excluded:
        if under(p, x):
            return f"{p} is in an excluded folder ({x})"
    if any(under(p, a) for a in approved):
        return None
    if not write and pasted_image(p):  # read only; checked last, so getconf runs only for a path that would be denied
        return None
    return f"{p} is not in an approved folder"


# Characters that make a token a regex or sed script, not a path: ^ | \ ; an end-of-line $ (not $VAR), or a
# quantifier after ] or ) ('/TODO.md$', '/a/{n;s/x/y/}', "/Users/|myhost", '/fonts/[a-z]*\.woff2').
REGEXY = re.compile(r"[\^|\\;]|\$(?![{\w])|[\])][+*?]")


def looks_like_path(tok, write=True):
    """Filter out regexes like '/^foo/d' or sed expressions: an absolute token must exist or have an existing parent.
    A read token with regex characters must exist as written."""
    if not write and REGEXY.search(tok) and not os.path.lexists(tok):
        return False
    head = tok
    for ch in "*?[{":
        head = head.split(ch, 1)[0]
    head = head.rstrip("/") or "/"
    if not write and head != "/" and os.path.dirname(head) == "/" and not os.path.lexists(head):
        return False  # '/build/', '/tags': a pattern or text; reading a missing top-level path reads nothing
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
# `[cmd && cmd; ...] python3 [args] <<'EOF' [args]` on its own line: the quoted here-doc body is code for the
# interpreter (its stdin), not shell. The commands before it (cd, mkdir, VAR=...) are still checked as usual.
# Arguments: plain words, '...' or "..." with at most $VAR in them (no $(...), backticks, redirects or pipes).
_ARG = r"(?:'[^'\n]*'|\"[^\"`\\\n$]*(?:\$\w+[^\"`\\\n$]*)*\"|[^\s'\"`;&|()<>\\]+)"
_CMDS_BEFORE = rf"(?:{_ARG}(?:[ \t]+{_ARG})*[ \t]*(?:&&|\|\||;)[ \t]*)*"
# Only when the here-doc is the script itself: options without c/e/p/E (no -c CODE, whose stdin would be data for
# that code), then nothing or `-` (read the script from stdin) and its arguments; never a script file.
INTERP_HEREDOC = re.compile(rf"[ \t]*{_CMDS_BEFORE}(?:[^\s'\"`;&|()<>\\]*/)?"
                            rf"(?:python[0-9.]*|node|ruby|perl)(?:[ \t]+-[A-DF-Zabdf-oq-z0-9]+)*"
                            rf"(?P<stdin>[ \t]+-(?:[ \t]+{_ARG})*?)?[ \t]+<<(?P<dash>-?)[ \t]*(?P<q>['\"])"
                            rf"(?P<delim>[A-Za-z0-9_]+)(?P=q)(?P<after>(?:[ \t]+{_ARG})*)[ \t]*")
TRIPLE_QUOTED = re.compile(r"'''.*?'''|\"\"\".*?\"\"\"", re.S)       # Python text blocks: file content, not paths
PATH_LITERAL = re.compile(r"(['\"])((?:/|~/)[^'\"\s]*)\1")


def code_paths(body):
    """Paths in interpreter code: string literals that are a whole absolute or ~ path, outside triple-quoted text."""
    return [m.group(2) for m in PATH_LITERAL.finditer(TRIPLE_QUOTED.sub("", body))]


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
    commands or paths. A quoted here-doc fed to python/node/ruby/perl is code: only its path literals stay, as reads.
    Conservative: stops at the first other here-doc, since its body's end decides what follows."""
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
        m = INTERP_HEREDOC.fullmatch(line)
        # words after the here-doc are script arguments only after `-` (else `python3 <<'X' -c CODE` is possible)
        if m and (m.group("stdin") or not m.group("after").strip()) and prefix_closed("\n".join(out)):
            delim, dash = m.group("delim"), m.group("dash")
            end = next((j for j in range(i + 1, len(lines))
                        if (lines[j].lstrip("\t") if dash else lines[j]) == delim), None)
            if end is not None:  # keep the line, and the code's path literals as read-only `: path` lines
                out.append(line)
                out.extend(": " + shlex.quote(p) for p in code_paths("\n".join(lines[i + 1:end])))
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
    cur, env = cwd, {}
    approve_ok = approve_calls_only(cmd, segments)
    for seg in segments:
        found, cur = segment_paths(seg, cur, env, approve_ok)
        yield from found


def is_redirect(tok):
    return tok.lstrip("0123456789") in REDIRECTS


def expand_vars(tok, env):
    """tok with $VAR / ${VAR} set earlier in the command (VAR=value) filled in. $TMPDIR, unless set there, is Claude's
    temp dir (what the sandbox gives commands). Other variables stay as written (read as a relative path)."""
    def var(m):
        name = m.group(1) or m.group(2)
        if name in env:
            return env[name]
        return CLAUDE_TMP[0] if name == "TMPDIR" else m.group(0)
    return re.sub(r"\$\{(\w+)\}|\$(\w+)", var, tok)


def is_assignment(tok):
    return "=" in tok and not tok.startswith("=") and tok.split("=", 1)[0].isidentifier()


def segment_paths(seg, cur, env=None, approve_ok=False):
    """Paths of one simple command: ([(path, is_write)], working dir after it). env: variables set so far.
    approve_ok: nothing in the whole command could make `claude-approve` another program (approve_calls_only)."""
    env = {} if env is None else env
    found, words, name, redirect, prefix, value, program = [], [], None, None, None, False, None
    for tok in seg:  # collect redirect targets, skip VAR=value and prefix commands, find the program
        tok = expand_vars(tok, env)
        if is_assignment(tok) and (name is None or name in ("export", "local", "readonly", "declare")):
            env[tok.split("=", 1)[0]] = tok.split("=", 1)[1]
        if is_redirect(tok):
            redirect = tok.lstrip("0123456789")
            continue
        if redirect:
            if not tok.isdigit() and tok != "-":  # 2>&1, >&-: file descriptors, not files
                found.append((real(tok, cur), redirect not in ("<", "<<<")))
            redirect = None
        elif name is None:
            if is_assignment(tok):
                continue  # VAR=value prefix, command still to come
            if prefix and (tok.startswith("-") or value):  # a prefix command's option (sudo -u x, nice -n 5)
                value = not value and tok in PREFIX_OPT_VALUE.get(prefix, ())
                if tok.startswith(("/", "~")):
                    found.append((real(tok, cur), False))  # an option's path (env -C dir) is still a read
                continue
            if prefix in ("timeout", "nice") and re.fullmatch(r"[\d.]+[smhd]?", tok):
                continue  # timeout's duration
            if os.path.basename(tok) in PREFIX_CMDS:
                prefix = os.path.basename(tok)
            elif tok not in SHELL_KEYWORDS:
                name, program = os.path.basename(tok), tok  # the program itself is not checked
        else:
            words.append(tok)
    writes = write_args(name, words)
    new_cur = cur
    if name in ("echo", "printf"):  # their arguments are text, never files read (redirect targets are checked above)
        words = []
    if (approve_ok and program == "claude-approve" and prefix is None and words and words[0] in ("check", "list")
            and not any(is_assignment(t) for t in seg)):
        words = []  # it only compares the folder with the list (the message for a denied folder tells Claude to run it)
    for i, w in enumerate(words):
        is_cd = name == "cd" and i == 0
        for j, part in enumerate(w.split("=")):
            if not part:
                continue
            candidate = part.startswith(("/", "~")) or ".." in part.split("/")
            if not (candidate or is_cd or i in writes):
                continue
            if part.startswith("/") and not looks_like_path(part, i in writes):
                continue
            p = real(part, cur)
            found.append((p, i in writes and (name != "dd" or j > 0)))
            if is_cd:
                new_cur = p
    if name == "git" and git_options(words)[1] not in GIT_READ:
        repo = git_dir(words, cur)
        found.append((repo, True))
        if git_options(words)[1] not in BRAIN_GIT_OK or any(k.startswith("GIT_") for k in env) or any(
                w.split("=")[0] in ("-c", "--git-dir", "--work-tree", "--exec-path", "--config-env")
                or (w.startswith("-c") and w != "-c" and not w.startswith("--")) for w in words[1:]):
            found.append((os.path.join(repo, ".git"), True))  # can change git config/hooks: asked in the brain
    return found, new_cur


def write_args(name, words):
    """Indexes of the words a command writes to (best effort)."""
    args = [i for i, w in enumerate(words) if not w.startswith("-")]
    if name in WRITE_ALL:
        return set(args)
    if name == "sed" and any(w.startswith(("-i", "--in-place")) for w in words):
        return sed_files(words)
    if name == "perl" and any(w.startswith("-") and not w.startswith("--") and "i" in w for w in words):
        return set(args)
    if name == "dd":
        return {i for i, w in enumerate(words) if w.startswith("of=")}
    if name in WRITE_LAST:
        out = {i + 1 for i, w in enumerate(words[:-1]) if w in ("-t", "--target-directory")}
        out |= {i for i, w in enumerate(words) if w.startswith("--target-directory=")}
        return out or set(args[-1:])
    return set()


def sed_files(words):
    """Indexes of the files sed -i edits: not its script (-e X, -f X, --expression=X, or the first argument without
    -e/-f) and not the backup suffix of BSD `sed -i ''`."""
    out, script_given, skip = [], False, False
    for i, w in enumerate(words):
        if skip:
            skip = False
        elif w in ("-e", "-f", "--expression", "--file"):
            script_given, skip = True, True
        elif w.startswith(("-e", "-f", "--expression=", "--file=")):
            script_given = True
        elif w.startswith("-") or (w == "" and i and words[i - 1] == "-i"):
            continue
        else:
            out.append(i)
    return set(out if script_given else out[1:])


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
    """The repo a git command writes to: after -C, the --work-tree (or else --git-dir) it names, if any."""
    for d in git_options(words)[0]:
        cur = real(d, cur)
    named = {}
    for i, w in enumerate(words):
        for opt in ("--git-dir", "--work-tree"):
            if w.startswith(opt + "="):
                named[opt] = w.split("=", 1)[1]
            elif w == opt and i + 1 < len(words):
                named[opt] = words[i + 1]
    if "--work-tree" in named:
        return real(named["--work-tree"], cur)
    if "--git-dir" in named:
        return os.path.dirname(real(named["--git-dir"].rstrip("/"), cur))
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


def live_config(p):
    """A description if p is live Claude config (asked on write), else None."""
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
    if is_device(p) or any(under(p, r) for r in roots):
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


def project_store(transcript):
    """The session's project folder under ~/.claude/projects. A Remote Control session's transcript sits deeper,
    in <project>/<session>/remote-control/, so take the first folder below ~/.claude/projects."""
    d = os.path.dirname(os.path.realpath(transcript))
    rel = os.path.relpath(d, PROJECTS)
    return d if rel == "." or rel.startswith("..") else os.path.join(PROJECTS, rel.split(os.sep)[0])


def hook():
    try:
        data = json.load(sys.stdin)
        rules = load()
        tool = data.get("tool_name") or ""
        ti = data.get("tool_input") or {}
        cwd = os.path.realpath(data.get("cwd") or os.getcwd())
        extra = []
        if data.get("transcript_path"):  # this project's folder under ~/.claude/projects
            extra.append(project_store(data["transcript_path"]))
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
        for p, write in tool_paths(tool, ti, cwd):
            r = verdict(p, rules, extra, write)
            if r:
                deny(r)
            if write and under(p, BRAIN):  # any session may write notes; what could run code is asked
                # lower case: macOS volumes are case-insensitive, so brain/.GIT/hooks is brain/.git/hooks
                if any(under(p.lower(), os.path.join(BRAIN, d).lower()) for d in BRAIN_ASK):
                    brain_writes.append(p)
                elif live_config(p):
                    config_writes.append(f"{p} ({live_config(p)})")
                continue
            r = write_verdict(p, roots) if write else None
            if r:
                deny(r, hint=False)
            what = live_config(p) if write else None
            if what:
                config_writes.append(f"{p} ({what})")
        # only after every path passed: a call that also breaks a rule is denied, not asked
        asks = []
        if brain_writes:
            asks.append(f"Change to the brain's git or Obsidian setup (hooks, config, plugins): {', '.join(sorted(set(brain_writes)))}")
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
