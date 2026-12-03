# `.local/` - assets used during setup (tracked, nothing here is symlinked)

What each item is for (JSON and font files can't hold comments, so they are explained here):

- `share/fonts/` - Calibri and Consolas TTFs. Copied to `~/.local/share/fonts/` on Linux by
  `install.sh` (`copy_custom_fonts`), so documents and terminals render as on Windows/macOS.
- `iterm2-profiles/Imported.json` - the iTerm2 profile (colors, font, keys). Imported by hand on macOS:
  iTerm2 > Settings > Profiles > Other Actions > Import JSON Profiles (README.rst, "Appendix: MacOS").
- `github-markdown-css/gh-md.css` - GitHub-style CSS for markdown previews in vim
  (`g:mkdp_markdown_css` in `.vimrc` points here).

Not to be confused with `~/.local/` in your home folder (e.g. `~/.local/bin/claude`), which is not tracked.
