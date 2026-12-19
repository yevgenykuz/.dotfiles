#!/usr/bin/env python3
"""Claude Code SessionStart hook: print a short orientation so a session starts knowing where it is.
Tracked at ~/.dotfiles/claude/hooks/session-start.py; install.sh COPIES it to ~/.claude/hooks/session-start.py.
Wired in ~/.claude/settings.json (from claude/settings.base.json) on SessionStart (startup, clear, compact).
It prints JSON: additionalContext goes into the session's context, systemMessage is shown to the user.
The context stays small: repo name and branch, `git status --short` (at most 15 lines), the last 3 commits, and
the handoff (the repo's HANDOFF.md, else the session's ~/.claude/projects/<project>/notes/handoff.md) up to 100
lines and 8,000 characters. A handoff is meant to fit that (/retro checks); if it is longer, the context says
which lines were left out, so the session reads them when the shown part points there ("more details below").
Claude Code shows Claude only a preview of hook output over 10,000 characters, hence the character cap.
The user sees one line: which handoff was read and whether all of it fit, or that there is none.
Silent outside git repos. Never fails the session: any error prints nothing and exits 0. Python 3 stdlib only.
"""
import json
import os
import re
import subprocess
import sys

STATUS_LINES, COMMITS, HANDOFF_LINES, HANDOFF_CHARS = 15, 3, 100, 8000


def git(cwd, *args):
    r = subprocess.run(["git", "-C", cwd, *args], capture_output=True, text=True, timeout=5)
    return r.stdout.rstrip("\n") if r.returncode == 0 else None


def read_lines(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return f.read().splitlines()
    except OSError:
        return None


def fit(lines):
    """The handoff lines that fit HANDOFF_LINES and HANDOFF_CHARS."""
    shown, size = [], 0
    for line in lines[:HANDOFF_LINES]:
        size += len(line) + 1
        if size > HANDOFF_CHARS:
            break
        shown.append(line)
    return shown


def notes_handoff(data, cwd):
    """~/.claude/projects/<project>/notes/handoff.md: the project folder is the first folder below
    ~/.claude/projects on the transcript's path (Remote Control nests transcripts deeper), else the cwd encoded
    the way Claude Code names that folder."""
    store = os.path.join(os.path.expanduser("~"), ".claude", "projects")
    transcript = data.get("transcript_path") or ""
    rel = os.path.relpath(os.path.realpath(transcript), os.path.realpath(store)) if transcript else ".."
    folder = rel.split(os.sep)[0] if not rel.startswith("..") else re.sub(r"[^A-Za-z0-9]", "-", cwd)
    return os.path.join(store, folder, "notes", "handoff.md")


def orientation(data):
    """(context for Claude, message for the user); both empty outside a git repo."""
    cwd = data.get("cwd") or os.getcwd()
    top = git(cwd, "rev-parse", "--show-toplevel")
    if not top:
        return "", ""
    branch = git(top, "branch", "--show-current") or "(detached)"
    out = [f"Session start: {os.path.basename(top)} on {branch}"]
    status = (git(top, "status", "--short") or "").splitlines()
    if status:
        out.append(f"git status ({len(status)} changed):")
        out += status[:STATUS_LINES] + ([f"... {len(status) - STATUS_LINES} more"] if len(status) > STATUS_LINES else [])
    else:
        out.append("git status: clean")
    log = git(top, "log", f"-{COMMITS}", "--format=%h %s")
    if log:
        out += ["Last commits:", *log.splitlines()]
    paths = (os.path.join(top, "HANDOFF.md"), notes_handoff(data, top))
    message = "No handoff found (" + " or ".join(p.replace(os.path.expanduser("~"), "~") for p in paths) + ")"
    for path in paths:
        lines = read_lines(path)
        if not lines:
            continue
        name, shown = path.replace(os.path.expanduser("~"), "~"), fit(lines)
        if len(shown) == len(lines):
            out += [f"Handoff ({name}, all {len(lines)} lines):", *shown]
            message = f"Handoff read: {name} (all {len(lines)} lines)"
        else:
            out += [f"Handoff ({name}, lines 1-{len(shown)} of {len(lines)}):", *shown,
                    f"[Handoff cut at line {len(shown)} of {len(lines)}, past the 100-line or 8,000-character limit."
                    f" Read lines {len(shown) + 1}-{len(lines)} of {name} where the part above points to them.]"]
            message = (f"Handoff read: {name} (lines 1-{len(shown)} of {len(lines)}; it is over the limit, "
                       f"so Claude reads the rest only where the handoff points to it)")
        break
    return "\n".join(out), message


def main():
    try:
        raw = sys.stdin.read()
        data = json.loads(raw) if raw.strip() else {}
        text, message = orientation(data if isinstance(data, dict) else {})
        if text:
            print(json.dumps({"systemMessage": message,
                              "hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": text}}))
    except Exception:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
