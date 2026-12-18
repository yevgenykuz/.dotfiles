#!/usr/bin/env python3
"""Claude Code SessionStart hook: print a short orientation so a session starts knowing where it is.
Tracked at ~/.dotfiles/claude/hooks/session-start.py; install.sh COPIES it to ~/.claude/hooks/session-start.py.
Wired in ~/.claude/settings.json (from claude/settings.base.json) on SessionStart (startup, clear, compact).
Claude Code adds what it prints to the session's context, so it stays small:
  repo name and branch, `git status --short` (at most 15 lines), the last 3 commits, and the first 20 lines of
  the repo's HANDOFF.md, else of the session's ~/.claude/projects/<project>/notes/handoff.md.
Silent outside git repos. Never fails the session: any error prints nothing and exits 0. Python 3 stdlib only.
"""
import json
import os
import re
import subprocess
import sys

STATUS_LINES, COMMITS, HANDOFF_LINES = 15, 3, 20


def git(cwd, *args):
    r = subprocess.run(["git", "-C", cwd, *args], capture_output=True, text=True, timeout=5)
    return r.stdout.rstrip("\n") if r.returncode == 0 else None


def head(path, n):
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return [line.rstrip("\n") for _, line in zip(range(n), f)]
    except OSError:
        return None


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
    cwd = data.get("cwd") or os.getcwd()
    top = git(cwd, "rev-parse", "--show-toplevel")
    if not top:
        return ""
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
    for path in (os.path.join(top, "HANDOFF.md"), notes_handoff(data, top)):
        lines = head(path, HANDOFF_LINES)
        if lines:
            out += [f"Handoff ({path.replace(os.path.expanduser('~'), '~')}, first {HANDOFF_LINES} lines):", *lines]
            break
    return "\n".join(out)


def main():
    try:
        raw = sys.stdin.read()
        data = json.loads(raw) if raw.strip() else {}
        text = orientation(data if isinstance(data, dict) else {})
        if text:
            print(text)
    except Exception:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
