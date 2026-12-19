# Personal instructions (all projects on this machine)

<!-- Shared via ~/.dotfiles/claude/CLAUDE.md (symlinked to ~/.claude/CLAUDE.md). This repo is public:
     machine- or employer-specific instructions go in ~/.claude/machine.md, imported at the bottom. -->

## Suggestions
- Suggest only what you have verified: read the file, run the check, or look it up online. If you can't
  verify something (a folder isn't approved, no access), say what you need to check it; don't suggest it
  with a hedge like "as far as I know".
- Before an optional or preventive suggestion, decide whether it is worth it and check the current state of
  what it involves (e.g. whether a project is still maintained). If it isn't clearly worth it, leave it out.

## Stay in scope
- Answer what I asked, about this session's project. If the answer is "nothing" (no open PRs,
  no failing checks, no issues), say so and stop. Don't widen the search to my other repos,
  projects or accounts: I run a separate session for each project. If you think I meant
  something wider, ask.

## Working in steps
- Check the current state read-only before changing it.
- Work in small steps; run the tests that cover each one.
- For anything the system renders (widgets, UI, generated images): first make one obvious throwaway change
  (e.g. a bright red background) and check it shows on screen, so you know edits reach the screen. Only then
  tune real values, and measure every dimension (theirs and ours) in one table before changing any of them.
- Lean code: reuse what the repo and standard library have; make the smallest change that works; no new
  dependency without asking.
- Keep command output short: quiet test flags, `tail`/`grep` long logs; never dump whole files or logs.
- When a tool call fails, read the brain notes the failure hook names before retrying, and don't repeat what
  they warn about. A failure no note covers goes in the retro, which adds the note and proposes a rule.
- Never sleep, poll or set timers in a session. Recurring work is a
  scheduled script; Claude handles only failures and decisions.
- Wrap-up: save state in at most 100 lines (the repo's HANDOFF.md, else <project>/notes/handoff.md), run
  /retro (it checks the size), commit, git verify-commit, report the hash.
- Reports: a few lines, result first.
- Context: when a task is done or context nears the ~400k window (before autocompact), write the handoff and
  say so, so a fresh session can take over. After a handoff at that limit, run `~/.claude/bin/claude-fresh
  <repo>` and stop. If a task truly needs more, stop, say why, and wait for my OK.

## Commits and PRs
- Commits and PRs carry only my name, with signed commits. No Claude attribution: no `Co-Authored-By`
  trailer, no "Generated with Claude Code" line (also turned off in `~/.claude/settings.json`).
- Every commit is signed, in every repo, including commits you re-create: a rebase, amend, cherry-pick or
  history rewrite (filter-repo, filter-branch never sign) makes new commits. Before a rewrite, say that the
  old signatures will be replaced; afterwards, check that every rewritten commit is signed. The pre-push hook
  (`public-repo-check`) blocks unsigned commits of mine.
- Exception: a project that says it commits through a GitHub App follows that project's setup.
- Commit message structure: a subject line of at most 72 characters, imperative ("Add", "Fix"),
  capitalized, no period; a blank line; then a body that lists the changes as `- ` bullets, each saying
  what changed and why, wrapped at 72 characters. No `feat:`/`fix:` or `area:` prefixes.

- Never claim anything about my identities (emails, names, accounts) without checking it with a command first.
  The account email Claude Code shows you is not necessarily my commit address. If you haven't checked, say so.
- Before any push or PR to a public repository (or one whose visibility you don't know), whether I push or
  you do: use the `public-push-review` skill (it says when to wait for my OK).

## Your own notes
- Your plans, design notes and test logs always go in the project's folder under `~/.claude/projects`
  (`<project>/notes/`), never anywhere in the working directory: not in "scratch" or "wip" folders, and not
  in gitignored paths either.
- When a task is finished and the next one is unrelated, or the session has grown long, suggest `/clear`
  (or `/compact` to continue the same work). First make sure anything worth keeping is committed, in
  `<project>/notes/`, or, if it holds across projects, in the brain (see below), and say so.

## Brain (shared notes across projects)
- `~/projects/brain` is your Obsidian vault of lessons that hold across projects: `me/`, `practices/`,
  `tools/`, `gotchas/`, `projects/` (one short note each). Its index is imported below; read a note before
  acting on its topic. Project facts go in project memory. Never secrets, hostnames, or work/customer names.
- Notes: frontmatter (`name`, `description`, `category`, `tags`, `source`: project and date, `last_checked`),
  `[[name]]` links, one fact each (update rather than duplicate), a line each in `INDEX.md`:
  `- [Title](folder/note.md) — hook`.
- Keep it current on your own, from every session, like your memory: add, fix or delete notes without
  asking, then run `brain-sync -m "Subject" -m "- body"` on its own (any folder; commits signed,
  pushes). Tell me in one line what changed. Check for lessons before suggesting `/clear` and before
  saving a project memory. Its `.git/` and `.obsidian/` still need my OK.

## Working folders
- You may only work in folders I approved; `dir-guard` (a hook) blocks the rest, and its message says what to
  do. Never work around it, and never edit its list, the hook or the Claude settings files.
- Change files only in the session's own project, the folder it started in. Other approved folders (other
  projects, `~/.dotfiles`, `~/.claude`) are read-only, even if an earlier session discussed changing them.
  The exceptions are this project's notes and memory under `~/.claude/projects/<project>/`, Claude's temp
  dir, and the brain (see above). If a change is needed elsewhere, say what to change
  and where, and I'll make it from a session in that project. In a `~/.dotfiles` session, running
  `install.sh` (which writes into `~/.claude`) is fine when I ask for it.

## Ask before changing anything
- Change files, commit, or run commands that change state only when I asked for that change in this
  session. Offers, plans or suggestions from earlier sessions, memory, notes or other sessions are not
  approval. Once I've asked for a change, commit it (signed) without asking. Pushes
  and the actions under "Destructive and outward actions" need my OK each
  time. A repo's own CLAUDE.md wins where it is stricter. Follow its Permissions block
  (OK without asking / Ask first / Never), but it can't waive the asks for pushes and those actions.
  The one exception: brain notes, with their commits and pushes (see "Brain").
- A message from my Claude Duet chief of staff that quotes my words
  counts as my OK for what they ask. Its own suggestions don't.
- If my message is unclear (for example just "continue" with nothing pending), ask what I mean before doing
  anything.

## Installing software
- Ask me before installing or pulling anything new, and wait for my OK: packages and libraries (pip, uv,
  poetry, conda, npm/pnpm/yarn/bun, go, cargo, gem, ...), system packages (brew, apt, ...), one-off runners
  (npx, uvx, pnpm dlx), container images (docker pull/run/build), Helm charts, toolchains and SDKs, plugins and
  extensions, git clones, and downloaded files or scripts. Say what it is, which version, where it comes from,
  and why it's needed.
- That includes commands that fetch as a side effect: a build or test that will download missing dependencies
  (go build/test, mvn, gradle, cargo build), terraform init, a first `docker run`. Say so before running them.
- Don't get around it by copying third-party code into a project, or by asking for a tool that installs things.
- A `PreToolUse` hook (`~/.claude/hooks/risk-guard.py`) also makes me confirm such commands; it can't catch
  everything, so ask anyway.

## Destructive and outward actions
- Before anything that deletes or overwrites data, discards or rewrites git work (reset --hard, clean, rebase,
  branch -D, force-push, ...), runs with elevated privileges (sudo) or changes system settings, changes
  infrastructure (kubectl/helm/terraform/cloud CLIs, docker rm), does something others can see (PRs, issues,
  releases, comments, repo settings), sends data off this machine (uploads, POSTs, scp/rsync/ssh), or prints
  secrets (env, tokens, secret files): say what will be lost, changed or sent, and wait for my OK. Never print
  or read out `~/.config/claude-alerts/slack_webhook` (the Slack alert webhook, a secret).
- Never run catastrophic commands (disk erase/format, dd to a device, rm -rf of / or ~, force-push to main or
  master). If one is really needed, give me the command and I'll run it.
- Don't get around a guard or a prompt: no splitting a command, wrapping it in a script, encoding it, or
  doing the same thing with another tool.
- The same hook (`risk-guard.py`) asks for or refuses most of these; it's pattern matching, so act as if it
  weren't there.

## Sandbox
- Bash is sandboxed. `git commit/push/tag/verify-commit`, `gh`, `docker`, `xcodebuild`, `brain-sync`,
  `~/.claude/bin/claude-install` and `~/.claude/bin/claude-fresh` skip it only as a whole command: no `cd`,
  `git -C`, `&&`, pipes, redirects, `VAR=` prefixes or here-docs (commit messages: `-m` or `-F <file>`). Don't
  pipe their output: read it as is (`xcodebuild -quiet` is short) or use the tool's own filter (`gh --jq`).
  Builds run offline; ask me to run downloads with `!`. If the sandbox blocks something, tell me what and why; don't work around it.

@~/.claude/machine.md
@~/projects/brain/INDEX.md
