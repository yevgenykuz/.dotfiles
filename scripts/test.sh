#!/usr/bin/env bash
# ~/.dotfiles/scripts/test.sh - tracked scratch stub, not a test suite and not used by anything.
# What it is for: trying out snippets (e.g. the OS-detection idiom below) before moving them into install.sh.

# Check if WSL:
if [[ "$(uname -s)" == *[Ll]inux* ]] 2>/dev/null; then
  readonly WSL=1
  echo "WSL detected"
else
  readonly WSL=0
fi
