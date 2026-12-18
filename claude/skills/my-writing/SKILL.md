---
name: my-writing
description: Edit text the user will publish (blog posts, LinkedIn posts, website copy) to follow their own writing rules and remove common AI tells. Use only when the user asks for it or calls /my-writing; not for chat replies, code or commit messages.
---
<!-- ~/.dotfiles/claude/skills/my-writing/SKILL.md -> symlinked to ~/.claude/skills/my-writing/SKILL.md by install.sh.
     The rules themselves live in the brain (me/writing-style.md), read each time, so they are kept in one place.
     This repo is public: no personal data in this file. -->

# My writing

1. Read `<brain>/me/writing-style.md` (the brain is `$CLAUDE_BRAIN_DIR`, else `~/projects/brain`). Its rules
   win over everything below. If the note doesn't exist, say so, apply only the checklist below, and offer to
   save the rules the user states as that note.
2. Before drafting or rewriting, ask which tone, every time: give 2 or 3 short example openings of this text in
   different tones (casual, professional, technical) and let the user pick. Don't assume one from earlier.
3. Edit the text. Keep the user's meaning, facts, claims and voice; don't add new points or flourishes.
4. Remove these common AI tells (unless the user's rules say otherwise):
   1. Openers and closers that say nothing: "In today's fast-paced world", "Let's dive in", "In conclusion",
      "I hope this helps", a closing question to drive engagement.
   2. Inflated words: delve, leverage, robust, seamless, unlock, elevate, game-changer, tapestry, landscape,
      realm, navigate (when nothing is navigated), testament, pivotal, crucial.
   3. Patterns: "It's not just X, it's Y"; triplets used for rhythm; rhetorical questions answered at once;
      every paragraph ending on a summary line.
   4. Formatting: em dashes as the main punctuation, bold scattered through prose, emoji bullets, headings on a
      short post, hashtags beyond what the platform needs.
   5. Hedging and filler: "It's important to note that", "arguably", "a wide range of", "in order to".
5. Give back the edited text ready to paste, then at most three lines on what changed. If a rule conflicts
   with the text's purpose (a quote, a product name), keep the text and say why.
