# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

Personal dotfiles for `yevgenykuz`. Cloned to `~/.dotfiles`, from which `install.sh`
symlinks the config files into `$HOME`. There is no build step, no test suite, and no
package to publish — the "code" is shell config and one large idempotent provisioning
script. Supports MacOS (Homebrew), Ubuntu-flavored Linux (apt), and WSL, all detected at
runtime via `uname -s`.

## Common commands

```bash
bash ~/.dotfiles/install.sh   # full provision: install packages, symlink dotfiles, set up tools
update_system                 # on PATH via scripts/; brew/apt update+upgrade+cleanup, then vim plugins + oh-my-zsh
vim +PlugInstall +qall!       # reinstall vim plugins (vim-plug)
zsh ~/.dotfiles/sdkman.sh     # SDKMAN + latest Temurin JDK 11/17/21/25 (25 default, old builds pruned) + maven + gradle
bash ~/.dotfiles/install.sh --claude-only   # re-apply only the Claude Code config
~/.claude/bin/claude-install   # the same, run by Claude outside the sandbox: only if install.sh + claude/ match GitHub's main
dotfiles-guide [--status]     # guided post-install setup (GPG, git identity, gh, Claude, Slack, folders, Touch ID, brain)
dotfiles-guide --new-ssh-key <name>   # macOS: an extra Touch ID SSH key (default: one per machine, step 9)
dotfiles-guide --security    # read-only security check (macOS posture on Macs; SSH, history, leftover secrets)
dotfiles-guide --retire-secrets   # mark leftover-secret findings you revoked (sha256 only); step 10 skips them
dotfiles-guide --redact-revoked   # replace those revoked values in history/transcripts in place (asks; no backup)
brain-sync -m "Subject" [-m "- body"] | -F <file>   # commit + push Claude's brain vault (used by Claude, any folder)
claude-usage-report [--dry-run] [--days N]   # tokens per project + the week's retros, to Slack (macOS LaunchAgent: Mondays 09:00)
job-run <name> <cmd...>       # run a scheduled job and write its heartbeat (~/.local/state/dotfiles-jobs/<name>.json)
job-watchdog [--dry-run]      # hourly LaunchAgent: Slack only when a job in ~/.config/dotfiles/jobs.conf missed its time or failed
claude-overnight [--list]     # nightly 02:00 LaunchAgent: ~/.config/dotfiles/overnight-queue jobs via claude -p, own branch, no push
claude-fresh <repo>           # new Remote Control session in tmux that reads the handoff first (Claude runs ~/.claude/bin/claude-fresh)
secret-scan --range <revs> | --staged | --files <path>... | --list <path>... | --redact-retired <file>...   # the pattern scanner behind the git hooks
claude-approve add|exclude|remove|check|list [dir]   # folders Claude may work in
```

There is no lint target. The only tests cover the Claude Code baseline:
`python3 claude/tests/test_claude_config.py` (risk-guard, dir-guard, notify.sh, settings, `install.sh --claude-only`,
all against a throwaway `$HOME`). `scripts/test.sh` is a scratch stub, not a test runner.

## Architecture

- **`install.sh`** is the entry point and the source of truth for how a machine is set up.
  Its whole body is a library of `function`s (e.g. `install_macos_packages`, `create_links`,
  `beautify_shell`, `install_java`), and the bottom of the file branches on OS
  (Darwin / Linux / WSL) to call a specific ordered subset of them. Linux additionally
  offers a full-vs-minimal interactive menu. **To change what gets installed or configured,
  edit the relevant function AND make sure it is called in each OS branch that needs it** —
  the branches do not share a single list. On macOS, `install_macos_non_brew` installs AWS CLI
  (official .pkg) and Docker Desktop (official .dmg) deliberately outside brew.

- **`create_links()`** (in `install.sh`) defines the `src2dest` map that decides which
  dotfiles get symlinked into `$HOME` (`.bashrc`, `.zshrc`, `.p10k.zsh`, `.gitconfig`,
  `.tmux.conf`, `.vimrc`). Originals are backed up to `~/.dotfiles_backup`. **A new tracked
  dotfile is not actually linked into `$HOME` until it is added to this map.**

- **OS detection pattern**: shell code throughout the repo branches with
  `if [[ "$(uname -s)" == *[Dd]arwin* ]]`. `.zshrc` and `.bashrc` use this to switch
  aliases and tool paths (e.g. `gls` vs `ls`, `bat` vs `batcat`, `GOROOT` location).
  Preserve this idiom rather than assuming one platform.

- **`.zshrc`** is the primary interactive shell config: oh-my-zsh with the
  `powerlevel10k` theme, a large curated `plugins=(...)` list (dev tooling: git, kubectl,
  helm, aws, azure, gcloud, sdk, etc.), PATH exports, and aliases. nvm is NOT an omz plugin:
  it is lazy-loaded by a shim function near the bottom of `.zshrc` for startup speed. omz
  auto-update is disabled (`DISABLE_AUTO_UPDATE`); `update_system` runs it. It auto-attaches
  to tmux on launch only if a tmux server is already running (guarded by `tmux ls`, so a new
  shell never starts a server and triggers a slow continuum restore), and never in JetBrains. `.bashrc` is a
  lighter fallback for non-zsh contexts.

- **Version managers are intentionally layered**: SDKMAN for the JVM stack (`sdkman.sh`),
  `nvm` for Node (installed by `install_nvm_npm_yarn`), Homebrew/apt for everything else.
  Don't replace these with direct installs.

- **`claude/`** is the shared Claude Code baseline, applied by `install_claude_config`:
  `CLAUDE.md`, `alerts/notify.sh`, `statusline.sh` (the quota + context status line) and each
  `skills/<name>/SKILL.md` (into a real `~/.claude/skills/<name>/` folder: `public-push-review`, `retro`, `my-writing`) are symlinked,
  `hooks/dir-guard.py`, `hooks/risk-guard.py`, `hooks/session-start.py` (a short orientation on SessionStart) and
  `hooks/failure-lookup.py` (on PostToolUseFailure: names the brain notes whose frontmatter `errors:` regexes match
  the failed call and its error; silent otherwise) are *copied* (so editing them here doesn't change the live
  hooks until `--claude-only` runs), `settings.base.json` is merged into `~/.claude/settings.json` by
  `merge-settings.py` (existing <- base <- `~/.claude/settings.machine.json`; lists unioned, hooks merged by
  matcher, `_`-prefixed keys are merge directives); on macOS it also writes and loads the LaunchAgents for the usage
  report, the overnight queue and the job watchdog, each job wrapped in `scripts/job-run` for its heartbeat
  (`install_launch_agents`; `DOTFILES_NO_LAUNCHCTL=1` skips loading), and seeds `~/.config/dotfiles/jobs.conf` and
  `overnight-queue` from `claude/*.example` when missing. It also copies `scripts/claude-fresh` to
  `~/.claude/bin/claude-fresh` (sandbox-excluded and allowed, like claude-install). It copies `claude/install-verified.py` to
  `~/.claude/bin/claude-install`, the one command the sandbox lets Claude run outside it to re-apply this config: it
  asks GitHub's API (never the repo's git, whose refs and config a session can change) for `install.sh` and `claude/**`
  on main and installs nothing unless every file matches, so a guard or settings change goes live only once pushed. `dir-guard.py` is a
  fail-closed `PreToolUse` hook confining Claude to `~/.claude/approved-dirs`, and writes to the session's
  project (`CLAUDE_PROJECT_DIR` or the current folder, plus its `~/.claude/projects` folder and Claude's temp
  dir); images pasted into a prompt (`pasted-image-*` one folder below macOS's `DARWIN_USER_TEMP_DIR`)
  are readable, never writable; its Bash checks are heuristic. The brain vault (`~/projects/brain`, or
  `$CLAUDE_BRAIN_DIR`) is writable from any session without asking, so Claude keeps it current on its own and
  commits/pushes it with `scripts/brain-sync` (sandbox-excluded and allowed in `settings.base.json`; it commits
  signed and never stages `.obsidian/`). What could run code there still returns a
  permission "ask": writes under its `.git/` or `.obsidian/`, and git commands other than add/commit/push/pull/
  fetch/rm/mv/restore or with `-c`/`--git-dir`/`--work-tree`/`--exec-path`/`GIT_*`. So do writes
  to any project's `.claude/settings*.json`, `.claude/hooks/` and `.mcp.json`. The symlinked global files above
  (CLAUDE.md, statusline.sh, notify.sh, skills) are not asked: a `~/.dotfiles` session edits them like any repo
  file (the user's choice), and other sessions are denied them as outside their project. It also
  denies `claude-approve add|exclude|remove` in any Bash command (Claude may run `check`/`list`). `risk-guard.py` is a `PreToolUse` hook on Bash: "ask" for installs/pulls,
  builds that may download dependencies (mvn, gradle, go, cargo, dotnet, swift, sbt; offline runs pass), destructive and git-history-losing commands, sudo/system settings, infra changes, GitHub actions, data leaving
  the machine and secret-printing; "deny" (strict command-position match only) for catastrophic ones. It parses the command
  shell-style and ignores quoted text (commit messages, grep patterns, here-docs fed to cat), but checks text that
  runs (`sh -c`, `eval`, `$(...)`, here-docs fed to a shell). It also denies, with a hint, a
  command from `sandbox.excludedCommands` (read from `~/.claude/settings.json`) that isn't the whole command (piped,
  chained, after `cd &&`, a `VAR=`/sudo prefix, `git -C`, a redirect or here-doc, `$(...)`, `bash -c`, another
  spelling of its path): the sandbox exempts only the whole command, so it would run sandboxed and fail. Test a
  command with `--test '<cmd>'`. Keep both hooks dependency-free Python 3. `settings.base.json` also turns on
  Claude Code's Bash sandbox (a starter setup: writes confined to the project, temp and build caches, a network
  allowlist, localhost binding for Gradle/hugo server, no unsandboxed retries, signing/verify-commit/gh/docker/xcodebuild
  excluded; Java and Go can't download through its proxy, so builds run offline and the user runs downloads); on Linux it needs `bubblewrap` and `socat`,
  which the apt package lists install. It confines writes and network, not reads: dir-guard stays the folder
  boundary.

- **`scripts/dotfiles-guide`** is the interactive post-install walkthrough (offered at the end of
  `install.sh`). Each step checks state first, so it must stay idempotent and `--status` must never
  change anything. Everything interactive (browser logins, secrets, key creation/import) belongs here,
  not in `install.sh`. It writes all the machine's untracked files. On macOS it also sets up Touch ID
  (`/etc/pam.d/sudo_local` via sudo, and a Secure Enclave SSH key + a block in `~/.ssh/config`).
  Step 11 creates Claude's brain, `~/projects/brain`: a private Obsidian vault (and git repo, pushed to a
  private repo on personal machines) whose `INDEX.md` `claude/CLAUDE.md` imports. It is never part of this repo.

- **Every file explains itself**: tracked and generated files start with a header saying what the file
  is for, where it lives / is linked, and who writes it. Keep that up when adding or generating files.
  Files that can't hold comments (JSON, fonts, dconf dumps) are explained in a README.md in their folder,
  or via a `_comment` key in our own JSON (`_`-keys are stripped by merge-settings.py).

- **`.local/`** holds assets copied/referenced during install (fonts, iTerm2 profile,
  Xcode theme + its generator, github-markdown css). **`dconf-files/`** holds exported Linux Cinnamon/GNOME-terminal
  settings loaded via `dconf load`. **`.wip/`** is an in-progress scratch area — not linked
  or installed.

## Editor, terminal, and git specifics

- **`.vimrc`** is organized into folded sections (`{{{ ... }}}`) — keep new config inside
  the relevant section. Plugins are managed by **vim-plug** (`~/.vim/plugged`,
  auto-bootstrapped on first launch). Leader is **Space**. Notable behaviors that affect
  editing here: trailing whitespace is stripped on every save (vim-better-whitespace),
  files use 2-space indent, and `undodir=~/.vim/undodir` must exist (created by
  `install.sh`'s `create_vim_undo_dir`). Go uses `goimports` on save (vim-go).

- **vimwiki TODO workflow** (`.vimrc`): notes live in `~/projects/todos/` as Markdown.
  Custom functions `VimwikiFind*/Sort/MoveCompletedTasks` (mapped under `<leader>w*`) drive
  a `- [ ]` / `- [X]` task system, including moving completed tasks into a
  `YYYY-MM-DD-TODO.md` file. Preserve the `- [ ]` list format these functions grep for.

- **`.tmux.conf`** uses **TPM** (`~/.tmux/plugins/tpm`); the `run '.../tpm/tpm'` line must
  stay last, except for overrides of plugin key bindings (`prefix + c` re-bound after tmux-pain-control, adding
  the rename prompt). New-window prompts are key bindings, never an `after-new-window` hook: a hook also fires
  for script-created windows and hangs tmux-resurrect's restore. `tmux-continuum` auto-starts the server on boot
  and restores sessions, which is why `.zshrc` auto-attaches on shell launch. Clipboard bindings use `pbcopy`/
  `pbpaste` where they exist (macOS), else `xclip` (Linux); the resurrect window-geometry hooks only act on X11
  Linux (`$WINDOWID` + xdotool/wmctrl). Keep shell commands in single quotes (tmux expands `$vars` in double
  quotes when it reads the file). Windows/panes are 1-indexed. `<F12>` toggles all keybindings off for nested/
  remote sessions.

- **`.gitconfig`** (public repo!) holds the *personal* defaults: Gmail identity, personal GPG
  key, `commit.gpgsign = true`. Per-machine overrides live in the untracked
  `~/.gitconfig.local` (template: `.gitconfig.local.example`, setup in README.rst), included
  after the defaults. Signing is always on, on every machine and in every repo: there is no per-machine signing
  policy (the guide flags signing that is off). Work-repo-only settings go in the untracked
  `~/.gitconfig.work-repos`, included by an `includeIf "gitdir:~/projects/work/"` in `~/.gitconfig.local` (the
  old untracked `~/projects/work/.gitconfig` is no longer included). Repos with a remote under `github.com/yevgenykuz/`
  always get the personal identity: `.gitconfig` ends with `includeIf "hasconfig:remote.*.url:..."` blocks for
  `git/personal-repos.gitconfig` (they must stay after the `~/.gitconfig.local` include), which also sets
  `public-repo-check.authorEmail` so the hook blocks any other author/committer email. dotfiles-guide regenerates
  `~/.gitconfig.local` but keeps everything below its marker line.
  Never put a work identity, key id, or token into the tracked `.gitconfig`. `.gitconfig` also registers
  `scripts/public-repo-check` as a named, config-based `pre-commit` + `pre-push` hook (not `core.hooksPath`, which would
  silence every repo's own hooks): it scans commits and pushes to public repos for private details and blocks them.
  Its push check also blocks, in every repo, outgoing commits whose committer is you and that have no signature. Keep
  that script free of personal data (it reads machine/user names at run time). Merges use `diff3`
  conflict style and `vimdiff`.
- **GitHub auth is HTTPS + `gh` only, no SSH keys.** `.gitconfig` sets `gh auth git-credential` as
  the github.com credential helper, rewrites `git@github.com:`/`ssh://git@github.com/` URLs to
  HTTPS (`insteadOf`), and pins `github.com/yevgenykuz/*` to the `yevgenykuz` gh account (the
  helper returns the token for the requested username; other repos use the active account).
  `install.sh` calls `setup_github_auth` (and `install_gh_linux` on full Linux) instead of the
  old `check_ssh_key`. Don't reintroduce SSH remotes or key checks. GPG is still used for signing.

## Conventions

- Downloads in `install.sh` (and `sdkman.sh`) go through `fetch` / `run_fetched`: HTTPS only, failing on HTTP
  errors, to a file before anything runs - never `curl | sh`. Verify wherever the vendor allows: `verify_sha256`
  (Go from go.dev's list, nvm pinned with its version), the gh apt key fingerprint, `pkg_verified` (Apple
  notarization + developer team) and `app_verified` (codesign + Gatekeeper + authority). A failed check skips
  that one install with a message; it must not abort the whole run. When bumping a pinned version, update its
  checksum constant at the top of `install.sh`.
- Mac-only steps (guide and install) must be gated on macOS (`IS_MAC` in the guide, the Darwin branch in
  `install.sh`): the same repo provisions Linux machines.
- `install.sh` runs under `set -ueE -o pipefail`. New functions must be safe under it
  (guard optional commands, append `|| true` where a non-zero exit is acceptable, as the
  existing functions do).
- Keep provisioning idempotent: functions check for existing state before installing
  (e.g. `[ ! -d ... ] && git clone ...`, version checks before downloading Go/Node).
- `README.rst` (reStructuredText, not Markdown) documents the manual, non-scriptable setup
  steps (macOS system prefs, SSH/GPG key creation, iTerm2 GUI settings). Update it when
  manual steps change.
- Guard changes (`claude/hooks/risk-guard.py`, `dir-guard.py`): passing `claude/tests/` is not enough. When a
  change makes a guard ask or block less, say in the report what newly passes. Before calling it done, try to get
  around it with `--test` (other tools that run their arguments as commands, other quoting, `sudo`/`env`
  prefixes), add what you find as test cases, and list what you tried (background: brain note
  `probe-guard-changes`).

## Permissions

- OK without asking: read anything in the repo; run `python3 claude/tests/test_claude_config.py`, `bash -n`,
  `risk-guard.py --test`, `claude-usage-report --dry-run` and, after a push, `~/.claude/bin/claude-install`; edit files and commit (signed) for a change I asked for.
- Ask first: push (run `public-push-review` first); run `install.sh` or `dotfiles-guide`; a guard change that
  makes it ask or block less; anything that writes outside the repo (except notes, memory and the brain).
- Never: put secrets, webhook URLs, session-log data, or machine- or employer-specific details in tracked files;
  edit the live `~/.claude` config directly; run `claude-approve add|exclude|remove`.

## Repo hygiene

- The repo is **public**. Machine-specific or employer-specific state stays out of tracked files:
  `~/.gitconfig.local`, `~/.config/dotfiles/role`, `~/.claude/machine.md`,
  `~/.claude/settings.machine.json`, `~/.claude/approved-dirs`, and the Slack webhook in
  `~/.config/claude-alerts/`. `.claude/settings.local.json` is gitignored.
