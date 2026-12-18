#!/usr/bin/env python3
"""claude-install: re-apply the Claude Code config (install.sh --claude-only), but only what is pushed to GitHub.

Tracked at ~/.dotfiles/claude/install-verified.py; install.sh COPIES it to ~/.claude/bin/claude-install, which a
Claude session can't write (sandbox + dir-guard). claude/settings.base.json runs exactly `~/.claude/bin/claude-install`
outside the sandbox and allows it, so Claude can apply config changes without the user typing the command.

Why the check: install.sh copies the guard hooks and merges the settings (permissions, sandbox), and a ~/.dotfiles
session may edit those files in the repo. Installing them is only safe once the user has seen them, which is at push
time (pushes need their OK and the public-push review). So this compares install.sh and every file under claude/ with
what GitHub has on main, and installs nothing if any file differs, is missing or is extra.

The comparison reads GitHub's API directly and hashes files itself: it never runs git in the repo, whose refs
(origin/main) and config (fsmonitor, hooks, includes) a session could change. Python 3 standard library only.
Known limit: a process started earlier could swap a file between this check and install.sh reading it.
"""
import hashlib
import json
import os
import subprocess
import sys
import urllib.request

REPO_SLUG = "yevgenykuz/.dotfiles"  # the public repo; never read from git config, which a session can edit
BRANCH = "main"
DOTFILES = os.path.join(os.path.expanduser("~"), ".dotfiles")
SKIP_DIRS = {"__pycache__"}
SKIP_FILES = {".DS_Store"}


def blob_sha(data):
    """The hash git gives a file's content (what GitHub's tree API lists)."""
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def pushed_files():
    """{path: sha} of install.sh and claude/** on GitHub's main."""
    url = f"https://api.github.com/repos/{REPO_SLUG}/git/trees/{BRANCH}?recursive=1"
    req = urllib.request.Request(url, headers={"Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(req, timeout=15) as r:
        tree = json.load(r)
    if tree.get("truncated"):
        raise RuntimeError("GitHub returned a truncated tree")
    return {e["path"]: e["sha"] for e in tree["tree"]
            if e.get("type") == "blob" and (e["path"] == "install.sh" or e["path"].startswith("claude/"))}


def local_files(root):
    """{path: sha} of install.sh and claude/** on disk; a symlink counts as a difference (sha None)."""
    out = {}
    paths = [os.path.join(root, "install.sh")]
    for d, dirs, files in os.walk(os.path.join(root, "claude")):
        # a symlinked folder isn't walked, but install.sh would follow it (skills/*/): count it as a difference
        paths += [os.path.join(d, x) for x in dirs if os.path.islink(os.path.join(d, x))]
        dirs[:] = sorted(x for x in dirs if x not in SKIP_DIRS and not os.path.islink(os.path.join(d, x)))
        paths += [os.path.join(d, f) for f in files if f not in SKIP_FILES]
    for p in paths:
        rel = os.path.relpath(p, root)
        if os.path.islink(p) or not os.path.isfile(p):
            out[rel] = None
            continue
        with open(p, "rb") as f:
            out[rel] = blob_sha(f.read())
    return out


def differences(pushed, local):
    """Sorted list of 'path: reason' where the disk differs from what is pushed."""
    diffs = []
    for path in sorted(set(pushed) | set(local)):
        if path not in local:
            diffs.append(f"{path}: pushed but missing here")
        elif path not in pushed:
            diffs.append(f"{path}: not pushed")
        elif local[path] != pushed[path]:
            diffs.append(f"{path}: differs from the pushed version")
    return diffs


def main():
    try:
        pushed = pushed_files()
    except Exception as e:  # no network, rate limit, API change: install nothing
        print(f"claude-install: can't read {REPO_SLUG}@{BRANCH} from GitHub ({e}); nothing installed", file=sys.stderr)
        return 1
    diffs = differences(pushed, local_files(DOTFILES))
    if diffs:
        print("claude-install: nothing installed; these files aren't what is pushed to GitHub:", file=sys.stderr)
        for d in diffs:
            print(f"  {d}", file=sys.stderr)
        print("Push them first (that needs the user's OK), or have the user run: "
              "bash ~/.dotfiles/install.sh --claude-only", file=sys.stderr)
        return 1
    return subprocess.run(["bash", os.path.join(DOTFILES, "install.sh"), "--claude-only"]).returncode


if __name__ == "__main__":
    sys.exit(main())
