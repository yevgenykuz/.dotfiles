<!-- ~/.dotfiles/claude/templates/repo-permissions.md - tracked template, not installed. Copy the block below into a
     repo's own CLAUDE.md and fill it in for that repo. The global ~/.claude/CLAUDE.md tells Claude to follow it;
     it can't waive the asks for pushes or destructive and outward actions. Public: no personal data here. -->

## Permissions

- OK without asking: <read anything in the repo; run the tests and linters (name the commands); edit files and
  commit (signed) for a change I asked for>
- Ask first: <push; add or upgrade a dependency; change CI, release or deploy files; anything that writes outside
  the repo>
- Never: <commit secrets, real data or machine-specific details; push to the default branch directly; ...>
