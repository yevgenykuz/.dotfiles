.. ~/.dotfiles/README.rst - tracked. What it is for: the human-facing setup procedure (manual steps,
   install.sh, the guided setup, Claude Code, GitHub/GPG). reStructuredText, renders on GitHub.

Initial setup and configuration
###############################

| This is my initial setup procedure of a my development machine.
| It supports the following flavours:

* A home box running Linux Mint >20 machine with Cinnamon, including visual aspects like applets and themes, i/o drivers, cinnamon configuration
* Minimal procedure suitable for virtual machines
* Minimal procedure suitable for WSL on windows
* A home box running MacOS

| Perform the steps in the following order.
| If used for a virtual machine or WSL, skip GitHub auth and GPG key setup and start from `Install Git`_.

-----


.. contents::

.. section-numbering::


Initial configuration
=====================

Manual configuration - MacOS
----------------------------

See `Appendix: MacOS`_.

Manual configuration - Linux Mint
---------------------------------

See `Appendix: Linux Mint`_.

GitHub auth and GPG keys
------------------------

| GitHub is accessed over HTTPS with the GitHub CLI (``gh``) as the git credential helper - **no SSH keys**.
| ``install.sh`` runs the ``gh`` login for you. GPG keys are still used for commit signing.
| See `Appendix: GitHub auth and GPG keys`_.


Install git
===========

.. code-block:: bash

    # linux:
    sudo apt install -y git
    # mac:
    brew install git


Sync with dotfiles (this) repo
==============================

.. code-block:: bash

    rm -rf ~/.dotfiles
    # public repo: anonymous https clone, no auth needed yet (install.sh sets up gh auth later)
    git clone https://github.com/yevgenykuz/.dotfiles.git ~/.dotfiles
    # make sure all .sh files have execute permission. If not, give it with:
    chmod +x ~/.dotfiles/*.sh
    chmod +x ~/.dotfiles/scripts/*.sh


Automatic package installation and configuration
================================================

Run install.sh
--------------
| Run and select between a full installation for a desktop environment or a minimal installation for a virtual machine.
| WSL or MacOS is detected automatically.
|

.. code-block:: bash

    bash ~/.dotfiles/install.sh
    # this script may take some time, resulting in multiple requests for sudo password
    # partial runs:
    bash ~/.dotfiles/install.sh --claude-only   # re-apply only the Claude Code config (see `Claude Code`_)
    bash ~/.dotfiles/install.sh --guide         # only the guided setup below

Guided setup
------------
| At the end, ``install.sh`` offers the guided setup (``scripts/dotfiles-guide``, on ``PATH`` as ``dotfiles-guide``).
| It walks through everything that needs a decision, a secret or a browser login. Every step first checks the
  current state, shows what is already done, and only asks about what is missing - so it is safe to re-run.
| Anything you skip is listed at the end as "Still open".
|

.. code-block:: bash

    dotfiles-guide            # walk through all steps
    dotfiles-guide --status   # show the status of every step, change nothing
    dotfiles-guide --new-ssh-key <name>   # macOS: an extra Touch ID SSH key, see `Appendix: Touch ID (macOS)`_
    dotfiles-guide --security             # only the read-only security check (step 10)
    dotfiles-guide --retire-secrets       # mark step 10's credential findings you revoked; they stop being listed
    dotfiles-guide --redact-revoked       # replace those revoked values in history/transcripts (asks; no backup)
    dotfiles-guide --iterm2               # macOS: apply the iTerm2 profile and settings (step 12), iTerm2 closed

=====  ===========================  ==============================================================================
Step   What                         What it does / asks
=====  ===========================  ==============================================================================
1      Machine role                 ``personal`` or ``work`` (stored in ``~/.config/dotfiles/role``); sets defaults
2      GPG signing key              configures ``pinentry-mac`` on macOS; if git's signing key is missing:
                                    **import** it from a file exported on another machine (trusted as your own,
                                    file deleted afterwards) or **create** a new one
3      Git identity                 writes ``~/.gitconfig.local``: email and signing key (signing is always on);
                                    test-signs a commit; flags signing that is off, the old "sign only in work
                                    repos" setup and a leftover ``~/projects/work/.gitconfig``
4      GitHub                       ``gh auth login`` (browser); work: adds the personal account and switches back;
                                    optionally uploads the GPG key; flags leftover SSH keys
5      Claude Code + Slack          checks Claude Code and its config; stores the Slack webhook (hidden input,
                                    mode 600) and sends a test message, then asks whether it arrived; if not (or
                                    if you want another one), takes a new webhook and notes the old one as revoked
                                    once you removed it in Slack
6      Claude machine notes         writes ``~/.claude/machine.md``: machine description, Slack workspace, and
                                    (work) the GitHub App exception to the commit rules
7      Claude approved folders      approves ``~/.dotfiles`` / ``~/projects`` and any extra folders, exclusions
8      Go private modules (work)    sets ``GOPRIVATE`` (no tokens needed, git uses the gh login)
9      Touch ID (macOS)             Touch ID for ``sudo`` (``/etc/pam.d/sudo_local``; works in tmux, the
                                    password still works); an SSH key in the Secure Enclave that needs Touch ID,
                                    added to ``~/.ssh/config``. See `Appendix: Touch ID (macOS)`_
10     Security check (read only)   macOS only: FileVault, firewall + stealth mode, SIP, Gatekeeper, remote-access
                                    services, automatic security updates, screen lock (up to 1 min grace), guest
                                    account, auto login. All OSes: SSH client settings and permissions, shell
                                    history, credentials left in shell history or Claude Code's transcripts
                                    (masked; secrets marked revoked are skipped). Changes nothing
11     Claude's brain               sets up ``~/projects/brain``, Claude's shared notes across projects (an Obsidian
                                    vault). Personal machines: clones your **private** GitHub repo ``brain`` if it
                                    exists; else creates the vault (README, INDEX, folders, a git repo with a signed
                                    first commit) and offers to create that private repo and push. Checks Obsidian
                                    (macOS) and that the remote stays private. See `Brain (shared notes)`_
12     iTerm2 (macOS)               checks that the tracked profile (``.local/iterm2-profiles/Imported.json``) is the
                                    default and the settings listed in `Appendix: MacOS`_ are set. iTerm2 writes its
                                    settings back when it quits, so they are applied only while it is closed: quit it
                                    and run ``dotfiles-guide --iterm2`` from Terminal.app. The profile is set only once
                                    macOS can load its font (new fonts load after a restart), else it would keep Menlo
13     Xcode (macOS)                copies the tracked theme (``.local/xcode/Gruvbox Dark.xcworkspacecolortheme``) into
                                    Xcode's theme folder (an edited copy is kept as ``.backup-<date>``) and writes the
                                    chosen Xcode settings, only while Xcode is closed; checks the theme is chosen
                                    (that part is by hand; Xcode 27.3 stores the choice by id, so with other
                                    custom themes installed it can't tell which). See `Appendix: MacOS`_
14     Manual leftovers             points to the appendices below
=====  ===========================  ==============================================================================

| Every file the guide creates starts with a comment saying what it is for, who wrote it and when.
| To carry your existing GPG key to a new machine, on the old one run
  ``gpg --export-secret-keys --armor <KEYID> > key.asc``, move the file over (AirDrop / USB), and choose
  "import" in step 2.

Set per-machine git identity
----------------------------
| The tracked ``.gitconfig`` holds the public defaults (personal email, personal GPG key, signing on).
| Anything machine-specific (e.g. a work identity on a work laptop) goes in ``~/.gitconfig.local``, which is
  **not tracked** and is included by ``.gitconfig`` after the defaults, so its values win.
| Every commit is signed, on every machine and in every repo: ``~/.gitconfig.local`` keeps ``gpgsign = true`` and
  only picks the key. The push check below blocks unsigned commits.
| Other **work-repo-only** settings (e.g. a ``core.excludesFile`` ignore list) go in the untracked
  ``~/.gitconfig.work-repos``, included for ``~/projects/work/`` too. Keep them there, not in ``~/.gitconfig.local``:
  a setting there applies to every repo, including this one.
| This replaces the old untracked ``~/projects/work/.gitconfig``: the guide moves its ``core.excludesFile`` into
  ``~/.gitconfig.work-repos`` (reading only that value), then you revoke any token in the old file and delete it.
| The guide regenerates ``~/.gitconfig.local`` on request; hand edits **below its marker line** are kept, and the
  previous version is saved as ``~/.gitconfig.local.bak-*``.
| If ``~/.gitconfig.local`` does not exist, git silently uses the public defaults - nothing breaks.
| **Personal repos always use the personal identity:** for any repo with a remote under
  ``github.com/yevgenykuz/``, ``.gitconfig`` includes ``git/personal-repos.gitconfig`` last, so it wins over a work
  identity in ``~/.gitconfig.local``. (GitHub shows a commit under the account that owns its author email, so a
  work email would show the work account in this repo's history.) The commit and push check below also blocks
  commits there whose author or committer email isn't the personal one or its GitHub no-reply address.
| **Commit and push check for public repos:** ``.gitconfig`` registers ``scripts/public-repo-check`` as a
  ``pre-commit`` **and** ``pre-push`` hook for every repo (a double check on purpose: the push check also covers
  commits made with ``--no-verify`` or before a repo went public). For public repos only (private GitHub repos are
  skipped, other hosts count as public; at commit time a repo with no remote yet is skipped) it scans the staged
  changes / outgoing commits - added lines, commit messages, new file names - for this machine's name, your
  login name, home paths, private IPs, private keys, tokens and webhooks, public SSH keys and key fingerprints,
  password-like values and secret-looking files, and blocks the commit / push if it finds any. The patterns live
  in ``scripts/secret-scan``. Your ``user.name``, ``user.email`` and ``user.signingkey`` are always allowed. In
  every repo, public or private, the push check also blocks commits you committed (your ``user.email`` or an
  allowed ``authorEmail``) that have no signature, such as a history rewrite; re-sign them with
  ``git rebase -f -S --rebase-merges @{u}``. Other people's commits are not checked. It is
  a named (config-based) hook, so each repo's own hooks still run; a git without config-based hooks ignores it
  (the guide, step 3, warns).

.. code-block:: bash

    public-repo-check --scan origin/main..HEAD          # scan commits by hand
    secret-scan --staged                                 # scan staged changes by hand
    secret-scan --files ~/.zsh_history ~/.claude         # credentials in local files (values masked)
    secret-scan --list ~/.zsh_history ~/.claude          # the same as label, place, masked value, sha256, revoked
    secret-scan --redact-retired <file>...               # replace revoked secrets in place (no backup, no asking)
    git commit --no-verify / git push --no-verify        # skip once
    git config --add public-repo-check.allow '<regex>'   # allow a pattern (in one repo, or --global)
    git config hook.public-repo-check.enabled false      # turn it off in one repo
    git hook list --show-scope pre-push                  # which pre-push hooks run here (same for pre-commit)

| The guided setup (step 3) creates it for you; manually:
|

.. code-block:: bash

    # personal machine: nothing to do, the defaults apply
    # work (or any other) machine: create the local override from the template and edit it
    cp ~/.dotfiles/.gitconfig.local.example ~/.gitconfig.local
    vim ~/.gitconfig.local   # set user.email, user.signingkey (see `GPG key`_), commit.gpgsign
    # verify which file each value comes from:
    git config --show-origin --get-all user.email
    git config user.signingkey


Claude Code
===========
| ``install.sh`` installs Claude Code (official native installer, self-updating, ``~/.local/bin/claude``) and
  applies a baseline config from ``~/.dotfiles/claude/``. Log in once by running ``claude``.
|

Files
-----
* ``~/.claude/CLAUDE.md`` - **symlink**: global instructions (commit rules, folders, installs);
  imports ``~/.claude/machine.md`` and the brain's ``~/projects/brain/INDEX.md``
* ``~/.claude/settings.json`` - **merged**: ``claude/settings.base.json`` merged into the existing file (backup kept),
  then ``~/.claude/settings.machine.json`` on top
* ``~/.claude/bin/claude-install`` - **copied** from ``claude/install-verified.py``: lets Claude re-apply this config
  itself (it runs outside the sandbox), but only when ``install.sh`` and every file under ``claude/`` match what is
  pushed to GitHub's ``main``, so guard and settings changes go live only after a push you approved
* ``~/.claude/hooks/session-start.py`` - **copied**: a ``SessionStart`` hook that prints a short orientation (repo,
  branch, ``git status`` capped at 15 lines, last 3 commits, and ``HANDOFF.md`` or the project's ``notes/handoff.md``
  up to 100 lines and 8,000 characters, saying which lines it left out) and shows you one line on which handoff was
  read; silent outside git repos, never fails the session
* ``~/.claude/hooks/dir-guard.py`` and ``risk-guard.py`` - **copied**: the folder guard and the risky-command guard
  (editing the repo copies doesn't change the live hooks until you re-run ``--claude-only``)
* ``~/.config/claude-alerts/notify.sh`` - **symlink**: posts one line to Slack (run by ``Notification`` hooks)
* ``~/.claude/skills/<name>/SKILL.md`` - **symlink** (in a real folder): skills from ``claude/skills/``, loaded
  only when needed - ``public-push-review`` (the review before pushing to a public repo) and ``retro`` (what went
  wrong in a session and a review of its failed commands with how to prevent each, appended to the brain's
  ``retros/YYYY-MM.md`` at wrap-up) and ``my-writing`` (edits text you'll publish to your rules in the brain's ``me/writing-style.md`` and strips common AI tells)
* ``~/Library/LaunchAgents/local.dotfiles.claude-usage-report.plist`` - **generated, macOS**: runs
  ``claude-usage-report`` on Mondays at 09:00 - tokens per project over the last 7 days from the local session logs,
  plus the week's retros, posted to Slack through ``notify.sh`` (no Claude tokens; ``--dry-run`` prints it instead).
  Log: ``~/Library/Logs/claude-usage-report.log``
* ``~/Library/LaunchAgents/local.dotfiles.job-watchdog.plist`` - **generated, macOS**: runs ``job-watchdog`` every
  hour. Scheduled jobs run through ``job-run <name> <command>``, which writes a heartbeat (finish time, exit status)
  to ``~/.local/state/dotfiles-jobs/``; the watchdog checks each against its schedule in ``~/.config/dotfiles/jobs.conf``
  (untracked, seeded from ``claude/jobs.conf.example``) and posts to Slack only when a job missed its time or failed.
  No Claude. To watch another project's job, put ``~/.dotfiles/scripts/job-run <name>`` in front of its LaunchAgent's
  program and add a line to ``jobs.conf``. Each plist here starts a generated launcher,
  ``~/.local/share/dotfiles/launchers/dotfiles-<job>``, because macOS names a background item (Login Items &
  Extensions) after the plist's first program: through ``job-run`` directly, every job would show as "job-run"
* ``~/Library/LaunchAgents/local.dotfiles.claude-overnight.plist`` - **generated, macOS**: runs ``claude-overnight``
  nightly at 02:00: each job in ``~/.config/dotfiles/overnight-queue`` (untracked, empty by default; one line each:
  repo, token cap, task) runs with headless Claude Code on its own new branch in a worktree, with the repo's
  permission block and never a push; the result (branch, summary, PASS/FAIL, tokens) goes to Slack and
  ``~/Library/Logs/claude-overnight.log``. ``claude-overnight --list`` shows the queue
* ``~/.claude/bin/claude-fresh`` - **copied** from ``scripts/claude-fresh``: ``claude-fresh <repo>`` starts a new
  Remote Control session in tmux that reads the handoff first, so a session at its context limit can hand over
  without ``/clear``; Claude may run this copy outside the sandbox (tmux's socket is blocked inside it)
* ``claude/templates/repo-permissions.md`` - **template, not installed**: the "OK without asking / Ask first / Never"
  block for a repo's own ``CLAUDE.md``; the global ``CLAUDE.md`` tells Claude to follow it
* ``~/.claude/statusline.sh`` - **symlink**: the status line - subscription quota used in the 5-hour and weekly
  windows, with time to reset (the 60s ``refreshInterval`` in ``settings.base.json`` keeps it ticking), then how
  full the context window is. Plans without quota data (Team/Enterprise seats, API keys) show the session's
  estimated cost instead (list price, not your bill). Runs locally: no API calls, no tokens
* ``~/.claude/machine.md`` - **created once from a template, not tracked**: per-machine / employer-specific instructions
* ``~/.claude/settings.machine.json`` - **optional, not tracked**: per-machine overrides (model, extra allows);
  template: ``claude/settings.machine.json.example``
* ``~/.claude/approved-dirs`` - **not tracked**: folders Claude may work in (``claude-approve``)
* ``~/.config/claude-alerts/slack_webhook`` - **not tracked, secret**: the Slack webhook URL (mode 600)
* ``~/.config/dotfiles/retired-secrets`` - **not tracked**: sha256 of secrets you revoked (never the values);
  ``secret-scan --files`` skips their copies. Written by ``dotfiles-guide`` (step 5, ``--retire-secrets``)

| After changing anything under ``claude/`` or ``settings.machine.json``: ``bash ~/.dotfiles/install.sh --claude-only``.
| Never synced: ``~/.claude.json`` (account/login), ``~/.claude/projects/`` (transcripts, memory), ``history.jsonl``,
  and the org-delivered ``policy-limits.json`` / ``remote-settings.json`` on work machines.

Baseline settings
-----------------
* Transcripts kept 180 days (``cleanupPeriodDays``), so long projects can still be resumed.
* No Claude attribution in commits/PRs; default model ``opus``.
* Asks before ``git push``, ``rm -rf``, ``kubectl delete``, ``helm uninstall``, ``terraform apply/destroy``.
* Never reads ``~/.ssh``, ``~/.gnupg``, AWS credentials, the Slack webhook, ``~/.gitconfig.local``, ``.env`` / ``.env.*`` files
  (``.env.local``, but also ``.env.example``).
* Asks first (you can approve one use) before reading other credential files - ``~/.config/gh``, ``~/.kube``,
  ``~/.docker/config.json``, ``~/.npmrc``, ``~/.netrc``, ``~/.aws/config`` - or running commands that print secrets:
  ``gh auth token``, ``security find-*-password`` / ``dump-keychain``, ``kubectl config view --raw``,
  ``aws configure export-credentials`` / ``get``, ``aws sts get-session-token``, ``docker login``.
  To always allow one on a machine, add it to ``permissions.allow`` in ``~/.claude/settings.machine.json``.
* ``risk-guard.py`` (a hook on every shell command; the global ``CLAUDE.md`` tells Claude the same):

  - **asks** before installing or pulling anything (package managers, npx/uvx, docker pull/run/build, helm,
    terraform init, git clone, wget, ``curl -o``, ``curl | sh``) and builds that may download dependencies
    (mvn, gradle, go, cargo, dotnet, swift, sbt) unless run offline; deleting recursively or by force (not below
    Claude's temp dir, or a ``__pycache__``), or losing git
    work (``reset --hard``, ``clean``, ``rebase``, ``branch -D``, force-push, ...); ``sudo`` and system settings
    (cron, launchctl, systemctl, ``defaults write``, ``git config --global``); changing infrastructure
    (kubectl/helm/terraform/aws/gcloud/az, ``docker rm``); GitHub actions others see (PRs, issues, releases,
    repo settings, ``gh api`` writes); sending data off the machine (curl/wget uploads, scp, rsync to a host,
    ssh, nc); and printing secrets (``env``, history, tokens, ``.env`` and key files)
  - **refuses** catastrophic commands: disk erase/format/partition, ``dd`` to a device, ``rm -rf`` of ``/`` or
    ``~``, force-push to ``main``/``master`` (run those yourself if you really need one)
  - checks only the command itself: quoted text (a commit message, a grep pattern, a here-doc fed to ``cat``)
    is ignored, while text that runs (``bash -c "..."``, ``eval``, ``$(...)``, a here-doc fed to a shell) is checked.
    Python/node code (``-c`` or a here-doc) that can start a process is checked like a shell command; other code
    only for secret files it opens (``open(".env")``). A command it can't parse is checked as raw text.
  - not caught: builds started by make, scripts or npm scripts - the instruction covers them.
    Check a command with ``python3 ~/.dotfiles/claude/hooks/risk-guard.py --test '<command>'``
* The "bypass all permissions" mode is disabled; MCP servers from a cloned repo's ``.mcp.json`` need approval.
* Slack alert when a session waits for a permission or an answer, or sits idle waiting for your next prompt
  (a job finished, a question for you) - ``Notification`` hooks, including ``idle_prompt``.
* Status line with subscription quota (5-hour and weekly windows) and context usage; no feedback surveys or
  feedback drafts; no background memory consolidation (``autoDreamEnabled: false``), so an idle session uses no
  quota for it.

Slack alerts
------------
| Each machine posts to a private channel in its own Slack workspace (work workspace on the work laptop,
  personal workspace elsewhere). Only the webhook differs; the guided setup (step 5) stores it.
| To create a webhook: api.slack.com/apps > Create New App > From scratch > pick the workspace >
  Incoming Webhooks > On > Add New Webhook > pick the private channel > copy the ``https://hooks.slack.com/...`` URL.

.. code-block:: bash

    ~/.config/claude-alerts/notify.sh "test message"   # test by hand; the URL is never printed or put in ps

Approved folders
----------------
| Claude may only work inside explicitly approved folders and their subfolders. Nothing is approved by default,
  and every new folder must be added by you. Enforced on every tool call by ``dir-guard.py`` (a ``PreToolUse`` hook):

* never above ``$HOME``, except approved external drives (``/Volumes/<drive>``, ``/media``, ``/run/media``, ``/mnt``)
  and ``/Applications/Xcode.app``, which can only be approved for reading
* images pasted into a prompt (``pasted-image-*.png`` one folder below macOS's per-user temp dir,
  ``getconf DARWIN_USER_TEMP_DIR``) may always be read, never written; nothing else in that temp dir is allowed
* iCloud Drive (``~/Library/Mobile Documents``) and ``~/Library/CloudStorage`` (OneDrive, Google Drive, Dropbox)
  are always blocked; if iCloud "Desktop & Documents" sync is on, don't approve ``~/Desktop`` / ``~/Documents``
* exclusions win over approvals; symlinks and ``..`` are resolved, so they can't escape
* writes stay in the session's own project (the folder it started in, ``CLAUDE_PROJECT_DIR``, or its current
  folder) plus its notes/memory under ``~/.claude/projects`` and Claude's temp dir; other approved folders are
  read-only for that session. File-writing tools are always checked; in shell commands, redirects, common file
  commands (``rm``, ``mv``, ``cp``, ``mkdir``, ``tee``, ``sed -i``, ...) and non-read-only ``git`` commands are
  checked by best effort. A change another project needs is made from a session in that project
* the brain (``~/projects/brain``) is the exception: any session writes its notes without asking, and Claude
  commits and pushes them with ``brain-sync``. Writes under its ``.git/`` or
  ``.obsidian/`` (hooks, git config, plugins) and other git commands there still **ask you**
* writes to any project's ``.claude/settings*.json``, ``.claude/hooks/`` and ``.mcp.json`` also **ask you**. The
  global files linked from ``~/.dotfiles/claude`` (``~/.claude/CLAUDE.md``, ``statusline.sh``, ``notify.sh``, the
  skills) don't: a ``~/.dotfiles`` session edits them like any repo file, and other sessions can't write them
* a session started in an unapproved folder can't use any tool; a missing list or guard error blocks everything
* Claude can't edit the list, the guard or its settings, and can't run ``claude-approve add|exclude|remove``
  (deny rules + the guard). It may read them where approved (to compare the live hooks with this repo), run the
  read-only ``check`` / ``list``, and is told to before asking you to approve a folder
* shell commands are read for paths by best effort: code in ``python3 - <<'EOF'`` counts only for its quoted
  paths, grep/sed patterns and ``echo``/``printf`` text are not paths, and ``$VAR`` set earlier in the command
  (and ``$TMPDIR``) is filled in. Check one with a hook call (see the tests in ``claude/tests/``)

.. code-block:: bash

    claude-approve add [dir]       # approve a folder + subfolders (default: current folder)
    claude-approve exclude <dir>   # carve out a subfolder
    claude-approve remove <dir>
    claude-approve check [dir]     # read-only: Claude may run it
    claude-approve list            # read-only: Claude may run it

| **Limit:** shell commands are checked by best effort, not sandboxed. File tools (Read/Edit/Write/Glob/Grep) are
  always checked.

Brain (shared notes)
--------------------
| ``~/projects/brain`` is an Obsidian vault of what Claude learns that helps across projects: ``me/``,
  ``practices/``, ``tools/``, ``gotchas/``, ``projects/``. The guided setup (step 11) creates it, or on another
  personal machine clones it from GitHub.
| Every session loads only its ``INDEX.md`` (one line per note, imported by ``~/.claude/CLAUDE.md``) and reads a
  note when its topic comes up. Rules that must always apply stay in ``CLAUDE.md``; facts about one project stay
  in that project's memory.
| Claude writes notes there without asking, from any session, and commits and pushes them with
  ``brain-sync``. Writes under its ``.git/`` or ``.obsidian/`` still ask you.
| On a personal machine it is pushed to a **private** repo of the personal GitHub account (keep it private:
  ``public-repo-check`` only scans public repos). A work machine keeps its own vault, never pushed there.
| Obsidian (``brew install --cask obsidian``, in ``install.sh`` on macOS): "Open folder as vault" > ``~/projects/brain``.
  Its settings in ``.obsidian/`` are tracked; its window layout (``workspace*``) is not.


Appendix: MacOS
===============

Apple ID
--------
* Create an Apple ID, login to apple music once to add shipping and payment addresses (without credit card)
* Login to App Store, update everything

Manual terminal setup
---------------------
Install homebrew:

* Get it (accept xcode cmd tools, type password for sudo): ``/bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/master/install.sh)"``
* Follow instructions to add to path and then test it: ``brew doctor``

Bash and iTerm2:

* Update bash before running ``install.sh``: ``brew install bash``
* Install iTerm2: ``brew install --cask iterm2``

Manual system settings configuration
------------------------------------
Go to "System Preferences":

* [General] Language & Region > Add your language(s) and update units
* [General] Date & Time > Set time zone automatically using your current location (enable location services if needed)
* [General] Sharing > Local hostname > Edit if needed
* [Appearance] Appearance > Dark
* [Control Center] Bluetooth > Show in Menu Bar
* [Control Center] Sound > Always Show in Menu Bar
* [Control Center] Spotlight > Don't Show in Menu Bar
* [Privacy & Security] Analytics & Improvements > Disable all
* [Privacy & Security] Apple Advertising > Disable all
* [Desktop & Dock] Adjust dock size
* [Desktop & Dock] Automatically hide and show the Dock
* [Desktop & Dock] Show suggested and recent apps in Dock - Disable
* [Desktop & Dock] Shortcuts > Disable all
* [Desktop & Dock] Hot Corners > Disable all
* [Displays] Night Shift > Set a custom schedule from 6:00AM to 5:55AM
* [Touch ID & Password] Setup new fingerprint, use for all
* [Users & Groups] Disable guest user login
* [Keyboard] Key Repeat > Fast
* [Keyboard] Delay Until Repeat > Short
* [Keyboard] Press fn key to > Show Emoji & Symbols
* [Keyboard] Keyboard navigation > Enable
* [Keyboard] Keyboard shortcuts > Disable all
* [Trackpad] Point & Click > Tap to click
* [Trackpad] More Gestures > Enable all

Manual built-in apps configuration
----------------------------------
Finder:

* ``install.sh`` sets these (``configure_macos_finder``): new windows open the home folder, folders open in windows
  (not tabs), all filename extensions shown, Path Bar shown, hidden files shown
* Settings > Sidebar > Edit sidebar items (by hand)

Screenshot:

* Change screenshot save location - open the app > Options > Select folder under ``Save to``

iTerm2 (do these after running ``install.sh`` **and restarting**: the Nerd Fonts it installs load only at the next
login, and a profile set before that falls back to Menlo and keeps it):

* Open iTerm2 once, then Window > Save Window Arrangement, and quit it (Cmd+Q)
* In Terminal.app: ``dotfiles-guide --iterm2`` (guide step 12). It makes the tracked profile
  (``~/.dotfiles/.local/iterm2-profiles/Imported.json``) the default and sets:

  * General > Selection > Copy to pasteboard on selection; Applications in terminal may access clipboard
  * General > Closing > no confirmations; quit when all windows are closed
  * General > Startup > Window restoration policy > Open default window arrangement (needs the saved one)
  * Appearance > General > Theme > Minimal
  * Pointer > General > Three-finger tap emulates middle click; Focus follows mouse
  * Advanced > Allow sessions to survive logging out and back in > ``No``

* Open iTerm2, then click in menu bar > Make iTerm2 Default Term
* After changing the profile in iTerm2: Settings > Profiles > Other Actions... > Save Profile as JSON, over
  ``Imported.json``, and commit it (``--iterm2`` replaces the profile with the repo copy)
* To copy all of iTerm2's settings to another Mac at once instead (private, never into this repo, and not via an
  iCloud-synced folder such as Desktop): ``defaults export com.googlecode.iterm2 iterm2.plist``, and on the other
  Mac, after the restart and with iTerm2 closed, ``defaults import com.googlecode.iterm2 iterm2.plist``

Xcode (27 or later; guide step 13 does the file part):

* Quit Xcode and run ``dotfiles-guide``: step 13 copies the Gruvbox Dark theme into
  ``~/Library/Developer/Xcode/UserData/FontAndColorThemes/``
* Xcode > Settings > Appearance: Appearance ``Dark``, Theme > Choose... > ``Gruvbox Dark``. Don't use Import...:
  in Xcode 27.0 it reads this file as an old-format theme and uses default colors
* To change the theme: edit the colors in ``.local/xcode/gruvbox-theme.py``, run it, commit both files, and run the
  guide again (it keeps your old copy as ``.backup-<date>``)
* Never export or import the whole ``com.apple.dt.Xcode`` domain into this repo: it holds Apple IDs, teams and
  known SSH hosts. Settings go into ``XCODE_SETTINGS`` in ``scripts/dotfiles-guide`` one key at a time


Appendix: Linux Mint
====================

Install from official sites
---------------------------
* Slack

Manual system settings configuration
------------------------------------
Go to "System Settings":

* [Keyboard] Add keyboard layouts and set switching shortcut to "Alt+Shift"
* [Preferred Applications] Configure preferred applications
* [Applets/Extensions] Configure applets and extensions
* [Desktop] Remove "Computer" and "Home" shortcuts from desktop

Misc.
-----
* Complete Linux Mint system report tasks


Appendix: GitHub auth and GPG keys
==================================

GitHub auth with gh
-------------------
| Git talks to GitHub over HTTPS only. ``.gitconfig`` wires ``gh auth git-credential`` as the credential helper and
  rewrites any ``git@github.com:`` / ``ssh://git@github.com/`` URL to HTTPS, so SSH keys are never used for GitHub.
| The token lives in the OS keychain (not in a file), is scoped, and is listed and revocable per device under
  GitHub > Settings > Applications > Authorized OAuth Apps > GitHub CLI. Note: it does not expire on its own -
  revoke it there when a machine is retired.

* Login (``install.sh`` does this automatically if no account is logged in):

.. code-block:: bash

    gh auth login --hostname github.com --git-protocol https --web --skip-ssh-key
    gh auth status

* Multiple accounts on one machine (e.g. work laptop with a work account + the personal ``yevgenykuz`` account):

.. code-block:: bash

    # add the second account (this makes it the ACTIVE one):
    gh auth login --hostname github.com --git-protocol https --web --skip-ssh-key
    # switch the active account back to the one that should be the default on this machine:
    gh auth switch --hostname github.com --user <default-account>
    # repos under github.com/yevgenykuz/ always use the yevgenykuz account (``credential`` section in .gitconfig),
    # every other repo uses the active account. Check what git will get for a URL:
    printf 'url=https://github.com/yevgenykuz/<private-repo>.git\n\n' | git credential fill | grep username

* Scopes: keep them minimal. Add or drop scopes without re-login:

.. code-block:: bash

    gh auth refresh --scopes write:gpg_key        # e.g. to upload a GPG key (below)
    gh auth refresh --remove-scopes write:gpg_key # ...and drop it again right after (the guide, step 4, offers it)
    gh auth status --active                       # "Token scopes": the defaults are gist, read:org, repo, workflow

* Migrating an existing machine off SSH keys:

.. code-block:: bash

    # existing clones keep working unchanged thanks to the insteadOf rewrite; optionally make it explicit:
    git remote set-url origin https://github.com/<owner>/<repo>.git
    # remove the SSH key(s) from GitHub (Settings > SSH and GPG keys), or:
    gh auth refresh --scopes admin:public_key && gh ssh-key list
    gh ssh-key delete <ID>
    # then delete the local key pair (keep ~/.ssh/known_hosts and ~/.ssh/config for non-GitHub hosts):
    rm ~/.ssh/id_rsa ~/.ssh/id_rsa.pub

GPG key
-------

* Creation:

.. code-block:: bash

    gpg --full-generate-key
    # Select key kind - RSA and RSA
    # Set key size to 4096
    # Set key expiration 1y
    # Set name to "Yevgeny Kuznetsov"
    # Set email to "yevgenyku@gmail.com"
    # Leave comment empty
    # Type a pass phrase
    # --> Done (move mouse during key generation)
    # To use it, get ID for created key (can be found after "sec   rsa4096/<KEYID>":
    gpg --list-secret-keys --keyid-format LONG
    # Copy GPG public key to system clipboard:
    gpg --armor --export <KEYID> | xclip -sel clip
    # or, if xclip complains about "Error: Can't open display: (null)" just show the contents and copy manually
    gpg --armor --export <KEYID>
    # Paste into target location, or upload it to GitHub directly (needs the write:gpg_key scope, see above):
    # (no --title: GitHub's public API shows a GPG key's title, so don't name it after the machine)
    gpg --armor --export <KEYID> | gh gpg-key add -
    gh auth refresh --remove-scopes write:gpg_key   # done with the scope
    # then set it in ~/.gitconfig.local (user.signingkey) if it is not the default key - see `Set per-machine git identity`_

* Current key ID retrieval:

.. code-block:: bash

    gpg --list-secret-keys --keyid-format LONG

* Deletion:

.. code-block:: bash

    # Get current key ID, and then delete the secret key:
    gpg --delete-secret-key <KEYID>
    # Confirm multiple times
    # Delete the public key too:
    gpg --delete-keys <KEYID>

* Password testing:

.. code-block:: bash

    # Get current key ID, and then try with the key:
    echo "Test" | gpg --no-use-agent -o /dev/null --local-user <KEYID> -as - && echo "OK"

* Key publishing:

.. code-block:: bash

    # Get current key ID, and upload it to the following key servers:
    gpg --keyserver keyserver.ubuntu.com --send-keys <KEYID>
    gpg --keyserver keys.openpgp.org --send-keys <KEYID>
    gpg --keyserver pgp.mit.edu --send-keys <KEYID>
    # "No route to host": dirmngr is trying IPv6 - add "disable-ipv6" to ~/.gnupg/dirmngr.conf, then: gpgconf --kill dirmngr
    # pgp.mit.edu is often down and just hangs - skip it.
    # keys.openpgp.org strips the user ID (and with it the main key's expiry) until the email is verified:
    # upload once at https://keys.openpgp.org/upload and click the link it emails.

* Expiry renewal (git then fails with "gpg failed to sign the data ... KEYEXPIRED"):

.. code-block:: bash

    # Extending keeps the same key, so old signatures stay valid. Get both fingerprints
    # (show-unusable-subkeys: expired subkeys are hidden otherwise):
    gpg --list-keys --with-subkey-fingerprints --list-options show-unusable-subkeys <KEYID>
    # Extend the main key AND the encryption subkey. Name the subkey explicitly: '*' skips already-expired subkeys.
    gpg --quick-set-expire <KEY_FPR> 2y
    gpg --quick-set-expire <KEY_FPR> 2y <SUBKEY_FPR>
    # Check: both lines should say "expires", not "expired":
    gpg --list-keys --keyid-format LONG --list-options show-unusable-subkeys <KEYID>
    # GitHub does not refresh an uploaded key - replace it (needs the admin:gpg_key scope:
    # gh auth refresh -h github.com -s admin:gpg_key):
    gh gpg-key delete <KEYID> --yes
    gpg --armor --export <KEYID> | gh gpg-key add -
    gh auth refresh -h github.com --remove-scopes admin:gpg_key   # don't keep the scope
    # Then re-publish it to the key servers (see Key publishing above).

* MacOS integration (the guided setup, step 2, does this automatically):

.. code-block:: bash

   # After installing pinentry-mac add the following to ~/.gnupg/gpg-agent.conf (validate with "which pinentry-mac"):
   pinentry-program /opt/homebrew/bin/pinentry-mac
   # Then run:
   gpgconf --kill gpg-agent


Appendix: Touch ID (macOS)
==========================

| The guided setup (step 9) sets up Touch ID, or Apple Watch approval, for ``sudo`` and for SSH. GPG is left as
  it is: pinentry-mac reads the passphrase from the Keychain.

* ``sudo``: ``/etc/pam.d/sudo_local`` (kept across macOS updates, included by ``/etc/pam.d/sudo``):

.. code-block:: bash

    # optional + reattach: makes Touch ID work inside tmux too (brew install pam-reattach, done by install.sh)
    auth       optional       /opt/homebrew/lib/pam/pam_reattach.so ignore_ssh
    # sufficient: a fingerprint is enough, but cancelling the dialog falls back to your password
    auth       sufficient     pam_tid.so

    sudo -k; sudo true                 # test (sudo -k makes sudo forget it just authenticated you)
    sudo rm /etc/pam.d/sudo_local      # undo

* If the dialog offers only the Apple Watch (or the password): macOS has locked Touch ID until you unlock the
  screen with your password once (after a restart, or after a long time without a password unlock). Lock with
  ``Ctrl+Cmd+Q``, unlock by typing the password.
* For a root shell use ``sudo -i``, not ``sudo -s``: on macOS ``sudo -s`` keeps your ``HOME``, so root loads your
  ``.zshrc`` and leaves root-owned files in ``~/.oh-my-zsh/cache`` and ``~/.cache`` (fix:
  ``sudo chown -R $USER:staff ~/.oh-my-zsh/cache``).
* SSH (macOS 26+): a key created by macOS inside the Secure Enclave. It can't be copied off the Mac (one key per
  machine, named ``ssh-<hostname>``) and every use needs Touch ID. ``~/.ssh/id_ecdsa_sk_rk_ssh-<hostname>`` is only a
  handle to it; the guide adds ``SecurityKeyProvider /usr/lib/ssh-keychain.dylib`` and that ``IdentityFile`` to
  ``~/.ssh/config``. Put the ``.pub`` line in the server's ``~/.ssh/authorized_keys``.
  The key's certificate has a "Valid To" date a year out: SSH ignores it (tested with an expired one).

.. code-block:: bash

    sc_auth list-ctk-identities                    # keys in the Secure Enclave (label, hash, Touch ID = bio)
    sc_auth list-ctk-identities -t ssh             # the same, with SSH fingerprints
    # an EXTRA key (the default stays one per machine): creates ssh-<name>, prints its public key, and asks
    # which hosts should use it (added to ~/.ssh/config above the default "Host *" block):
    dotfiles-guide --new-ssh-key work
    # replace this machine's default key: delete it, then run dotfiles-guide again (step 9 makes a new one)
    sc_auth delete-ctk-identity -h <hash> && rm ~/.ssh/id_ecdsa_sk_rk_ssh-$(hostname -s)*
    # remove any key: delete it as above, its block in ~/.ssh/config, and its line in servers' authorized_keys

* Test without a server: a throwaway OpenSSH server in Docker (only reachable from this Mac):

.. code-block:: bash

    docker run -d --rm --name sshtest -p 127.0.0.1:2222:2222 -e USER_NAME=test \
      -e PUBLIC_KEY="$(cat ~/.ssh/id_ecdsa_sk_rk_ssh-$(hostname -s).pub)" lscr.io/linuxserver/openssh-server
    ssh -p 2222 -o PreferredAuthentications=publickey -o StrictHostKeyChecking=no \
      -o UserKnownHostsFile=/dev/null test@localhost 'echo LOGIN_OK'      # Touch ID, then LOGIN_OK
    docker stop sshtest


Meta
====

Authors
-------

`yevgenykuz <https://github.com/yevgenykuz>`_

-----
