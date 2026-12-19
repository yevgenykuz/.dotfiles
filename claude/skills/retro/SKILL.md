---
name: retro
description: Write a short retrospective of this session to the brain (what the user corrected, what went wrong, one rule idea, and a review of every failed command with how to prevent it) and push it with brain-sync. Use at wrap-up, before suggesting /clear, or when the user types /retro.
---
<!-- ~/.dotfiles/claude/skills/retro/SKILL.md -> symlinked to ~/.claude/skills/retro/SKILL.md by install.sh.
     The weekly scripts/claude-usage-report adds the week's entries to its Slack summary, and they feed CLAUDE.md
     changes the user approves. This repo is public: no personal data in this file. -->

# Retro

Look back over this session and append one entry to `<brain>/retros/YYYY-MM.md` (the brain is
`$CLAUDE_BRAIN_DIR`, else `~/projects/brain`; the month is today's; create the file and folder if missing):

```
## YYYY-MM-DD <project folder name>
- Corrected: <what the user corrected or had to repeat, or "nothing">
- Went wrong: <a mistake, blocked step or wasted effort, or "nothing">
- Rule idea: <one rule change for CLAUDE.md or a skill that would have helped, or "none">
- Failed commands: <how many, or "none">
  - `<the command, shortened>`: <what happened and why> -> <how to prevent it>
```

- The first three lines: one short sentence each. Facts from this session only; no guesses about other sessions.
- Failed commands: go through the whole session and list every tool call that failed or was refused: a non-zero
  exit you didn't expect, a hook or guard denial, a sandbox block, a timeout, a test that failed on the first run.
  Leave out deliberate checks, where failing was the answer you wanted. For each, give the cause you found, not
  a guess (say "cause unknown" if you didn't find it), and one concrete prevention: a command shape, a rule, a
  test or a guard/settings change, and say whether it is a habit for you or a change the user would approve.
  Group repeats of the same failure on one line with a count.
- Teach the brain each failure, so the `failure-lookup` hook (on PostToolUseFailure) points the next session to
  the fix. If a brain note already covers it, mark the line "(known: <note>)": the session should have read it
  sooner. If that note has no `errors:` list that matches what you saw, add one. If no note covers it and its
  cause is known and not a one-off typo, add or extend a note (in `gotchas/` or `tools/`) with an `errors:`
  list in its frontmatter: one regex per item, single-quoted, matched case-insensitively (`^` and `$` per line)
  against the failed call's input (the command, for Bash) and its error text. Make it specific to this
  failure, so it doesn't fire for unrelated ones. Then add its `INDEX.md` line:
  ```
  errors:
    - 'index\.lock.*Operation not permitted'
  ```
  The hook only sees calls that ran and failed. A hook or guard denial never reaches it, so its prevention
  belongs in a rule or the denial's own message.
- The brain rules apply: no secrets, hostnames, or work or customer names, and no paths or names from the
  failure in `errors:`.
- Don't change CLAUDE.md or other rules here: a rule idea is a suggestion for the user to approve later. Give
  each failure's prevention, whether it is a CLAUDE.md line, a skill or a guard change, in the review below for
  their OK.
- Check the handoff (the repo's HANDOFF.md, else `<project>/notes/handoff.md`, written at this wrap-up): a new
  session's start hook shows it only up to 100 lines and 8,000 characters (`wc -lc`). If it is longer, say so
  plainly with both counts, and ask the user to pick: drop what isn't needed, or keep everything a new session
  must know in the first 100 lines and end them with a "More details below: <what>" line, so the new session
  reads further only for those topics. Change the handoff only after they pick.
- Then run `brain-sync -m "Add retro for <project>" -m "- <one line>"`. Tell the user the entry in one line,
  then the failed-commands review as a numbered list, each with its prevention, marking which need their OK.
