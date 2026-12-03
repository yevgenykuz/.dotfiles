#!/usr/bin/env python3
"""Merge Claude Code user settings: existing target <- base <- machine (later wins).

Tracked at ~/.dotfiles/claude/merge-settings.py; run by install.sh (install_claude_config / --claude-only) as
  merge-settings.py --base claude/settings.base.json --machine ~/.claude/settings.machine.json \
                    --target ~/.claude/settings.json
Why merge instead of symlink: settings files can't include each other, and Claude Code writes to
~/.claude/settings.json itself (e.g. /config changes), so those changes are kept and the baseline re-applied.

  * objects merge recursively
  * lists of hook groups ({"matcher": ...}) merge by matcher (later replaces earlier)
  * other lists are unioned, order kept (so permission allow/deny/ask lists only grow)
  * base["_remove"] lists dotted keys to delete from the result; keys starting with "_" are never written
  * the previous target is backed up next to it when the content changes

Usage: merge-settings.py --base BASE [--machine MACHINE] --target TARGET [--dry-run]
"""
import argparse
import json
import os
import shutil
import sys
import time


def load(path):
    if not path or not os.path.exists(path):
        return {}
    with open(path) as f:
        text = f.read().strip()
    return json.loads(text) if text else {}


def merge_lists(a, b):
    if all(isinstance(x, dict) and "matcher" in x for x in a + b):
        out = {x["matcher"]: x for x in a}
        out.update({x["matcher"]: x for x in b})
        return list(out.values())
    return a + [x for x in b if x not in a]


def merge(a, b):
    if isinstance(a, dict) and isinstance(b, dict):
        out = dict(a)
        for k, v in b.items():
            out[k] = merge(a[k], v) if k in a else v
        return out
    if isinstance(a, list) and isinstance(b, list):
        return merge_lists(a, b)
    return b


def remove(d, dotted):
    parts = dotted.split(".")
    for p in parts[:-1]:
        d = d.get(p)
        if not isinstance(d, dict):
            return
    d.pop(parts[-1], None)


def strip_directives(d):
    if isinstance(d, dict):
        return {k: strip_directives(v) for k, v in d.items() if not k.startswith("_")}
    if isinstance(d, list):
        return [strip_directives(x) for x in d]
    return d


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", required=True)
    ap.add_argument("--machine")
    ap.add_argument("--target", required=True)
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()

    existing, base, machine = load(a.target), load(a.base), load(a.machine)
    result = merge(merge(existing, base), machine)
    for key in base.get("_remove", []) + machine.get("_remove", []):
        remove(result, key)
    result = strip_directives(result)
    text = json.dumps(result, indent=2) + "\n"

    if a.dry_run:
        sys.stdout.write(text)
        return
    if os.path.exists(a.target):
        with open(a.target) as f:
            if f.read() == text:
                print(f"{a.target}: already up to date")
                return
        backup = f"{a.target}.bak-{time.strftime('%Y%m%d-%H%M%S')}"
        shutil.copy2(a.target, backup)
        print(f"{a.target}: updated (previous version saved as {backup})")
    else:
        print(f"{a.target}: created")
    os.makedirs(os.path.dirname(a.target), exist_ok=True)
    tmp = a.target + ".tmp"
    with open(tmp, "w") as f:
        f.write(text)
    os.replace(tmp, a.target)


if __name__ == "__main__":
    main()
