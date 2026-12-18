---
name: public-push-review
description: Review everything a git push or PR to a public repository would publish (each outgoing commit's diff, message and new files, and all author/committer emails) for details that identify or reach the user's machines, networks or accounts, then report before it goes out. Use before any push or PR to a public repository (or one whose visibility is unknown), whether the user pushes or Claude does.
---
<!-- ~/.dotfiles/claude/skills/public-push-review/SKILL.md -> symlinked to
     ~/.claude/skills/public-push-review/SKILL.md by install.sh. Loaded only when a push or PR to a public repo is
     coming up; the global ~/.claude/CLAUDE.md points here. This repo is public: no personal data in this file. -->

# Review before pushing to a public repository

Check visibility with `gh repo view --json visibility`; if unsure, treat the repository as public. Then review
everything the push would publish, and report to the user before it goes out:

- Review the outgoing commits one by one (`git log -p @{u}..` or against the target branch): diffs, commit
  messages and new files. The history gets published too, not just the final files.
- Look for anything that identifies or helps reach the user's machines, networks or accounts (work or personal):
  machine names and hostnames, usernames and home paths, internal IPs, domains and hosts, employer, customer or
  work-account names, OS, hardware and version details of a specific machine, key IDs and fingerprints, public
  keys, tokens, webhooks, passwords, and paths to where secrets are kept. Check your own files and notes too.
- Check author and committer emails across the whole history, not just the diffs:
  `git log --format='%an <%ae> | %cn <%ce>' | sort | uniq -c`, and list them in your report. GitHub's own
  `noreply@github.com` as committer (commits made on github.com, such as web merges) is expected.
- Never claim anything about the user's identities (emails, names, accounts) without checking it with a command
  first. The account email Claude Code shows you is not necessarily their commit address. If you haven't
  checked, say so.
- Already public on purpose: the user's name, personal email, GitHub username and personal GPG key fingerprint.
- Fix findings in the unpushed commits (edit, then amend or rebase), not with a follow-up commit, which would
  leave them in the history. Commit only with the user's OK, as always (and re-sign: see the global CLAUDE.md).
- Anything sensitive already in the public history: tell the user once; rewrite published history only if they
  ask.
- A public repo with real application or library code (not only dotfiles, shell or automation scripts, config or
  docs): also run Claude Code's built-in `/security-review` on the same changes and report its findings next to
  yours. It looks for code vulnerabilities (injection, auth, crypto, deserialization, XSS, data exposure); this
  review looks for private details. Neither replaces the other. Skip it for script and docs repos like dotfiles.
- A `pre-commit` + `pre-push` hook (`public-repo-check`) also scans for common patterns. It doesn't replace
  your review: it can't judge context (employer names, work hosts), so review anyway.

Report: the commits reviewed, the author/committer emails found, and any findings with what you propose. If the
user already asked for this push and the review finds nothing, push right after the report: don't ask again.
Otherwise (any finding, a PR, or nobody asked to push yet), wait for the user's OK before pushing.
