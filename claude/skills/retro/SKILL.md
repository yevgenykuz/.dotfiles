---
name: retro
description: Write a three-line retrospective of this session to the brain (what the user corrected, what went wrong, one rule idea) and push it with brain-sync. Use at wrap-up, before suggesting /clear, or when the user types /retro.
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
```

- Three lines, one short sentence each. Facts from this session only; no guesses about other sessions.
- The brain rules apply: no secrets, hostnames, or work or customer names.
- Don't change CLAUDE.md or other rules here: a rule idea is a suggestion for the user to approve later.
- Then run `brain-sync -m "Add retro for <project>" -m "- <one line>"` and tell the user the entry in one line.
