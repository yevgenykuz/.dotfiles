#!/usr/bin/env python3
"""Claude Code PostToolUseFailure hook: point a session at the brain note that covers a failure it just hit.
Tracked at ~/.dotfiles/claude/hooks/failure-lookup.py; install.sh COPIES it to ~/.claude/hooks/failure-lookup.py.
Wired in ~/.claude/settings.json (from claude/settings.base.json) on PostToolUseFailure (any tool).
A brain note (in $CLAUDE_BRAIN_DIR, else ~/projects/brain; retros/ and dot folders skipped) opts in with an
`errors:` list in its frontmatter, one regex per item, matched case-insensitively (multi-line: ^ and $ match at
each line) against the failed call's input (the command, for Bash) and its error text:
  errors:
    - 'index\\.lock.*Operation not permitted'
When one matches, Claude gets the note's name, path and description, and is told to read it before retrying.
No match prints nothing: many failures are expected, and new ones are recorded by the retro skill.
Never fails the session: any error prints nothing and exits 0. Python 3 stdlib only.
"""
import json
import os
import re
import sys

MAX_NOTES, MAX_TEXT = 3, 20000


def brain_dir():
    return os.environ.get("CLAUDE_BRAIN_DIR") or os.path.join(os.path.expanduser("~"), "projects", "brain")


def unquote(s):
    s = s.strip()
    if len(s) >= 2 and s[0] == s[-1] == "'":
        return s[1:-1].replace("''", "'")
    if len(s) >= 2 and s[0] == s[-1] == '"':
        return s[1:-1].replace('\\"', '"').replace("\\\\", "\\")
    return s


def frontmatter(path):
    """name, description and the errors list from a note's frontmatter, or None without an errors list."""
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            lines = f.read(65536).splitlines()
    except OSError:
        return None
    if not lines or lines[0].strip() != "---":
        return None
    meta, errors, in_errors = {}, [], False
    for line in lines[1:]:
        if line.strip() == "---":
            break
        if in_errors and re.match(r"\s+-\s", line):
            errors.append(unquote(line.split("-", 1)[1]))
            continue
        in_errors = False
        key, sep, value = line.partition(":")
        if not sep or line[:1].isspace():
            continue
        if key.strip() == "errors":
            in_errors = True
        else:
            meta[key.strip()] = unquote(value)
    if not errors:
        return None
    meta["errors"] = errors
    return meta


def notes(root):
    for top, dirs, files in os.walk(root):
        dirs[:] = sorted(d for d in dirs if not d.startswith(".") and not (top == root and d == "retros"))
        for name in sorted(files):
            if name.endswith(".md"):
                path = os.path.join(top, name)
                meta = frontmatter(path)
                if meta:
                    yield path, meta


def failure_text(data):
    tool_input = data.get("tool_input")
    if isinstance(tool_input, dict):
        if isinstance(tool_input.get("command"), str):
            call = tool_input["command"]
        else:
            call = "\n".join(str(v) for v in tool_input.values())
    else:
        call = str(tool_input or "")
    return (call[:MAX_TEXT] + "\n" + str(data.get("error") or "")[:MAX_TEXT])


def matches(data, root):
    text, found = failure_text(data), []
    for path, meta in notes(root):
        for pattern in meta["errors"]:
            try:
                if re.search(pattern, text, re.I | re.M):
                    found.append((path, meta))
                    break
            except re.error:
                continue
        if len(found) == MAX_NOTES:
            break
    return found


def context(found, root):
    home = os.path.expanduser("~")
    out = ["Brain notes cover this failure; read them before retrying, and don't repeat what they warn about:"]
    for path, meta in found:
        name = meta.get("name") or os.path.splitext(os.path.basename(path))[0]
        out.append(f"- {name} ({path.replace(home, '~', 1)}): {meta.get('description', '')}".rstrip(": "))
    return "\n".join(out)


def main():
    try:
        raw = sys.stdin.read()
        data = json.loads(raw) if raw.strip() else {}
        if not isinstance(data, dict) or data.get("is_interrupt"):
            return 0
        root = brain_dir()
        found = matches(data, root) if os.path.isdir(root) else []
        if found:
            print(json.dumps({"hookSpecificOutput": {"hookEventName": "PostToolUseFailure",
                                                     "additionalContext": context(found, root)}}))
    except Exception:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
