# `dconf-files/` - exported Linux desktop settings (tracked, Linux full install only)

What each file is for (they are raw `dconf dump` output, loaded with `dconf load`, so they hold no comments):

- `cinnamon.dconf` - Cinnamon desktop settings (panels, applets, alt-tab, ...). Loaded into
  `/org/cinnamon/` by `install.sh` (`load_dconf_files`).
- `gnome-terminal-profiles.dconf` - the GNOME Terminal profile (colors, font). Loaded into the
  gnome-terminal profiles path by the same function.

To refresh after changing settings on a Linux machine:
`dconf dump /org/cinnamon/ > ~/.dotfiles/dconf-files/cinnamon.dconf` (same idea for the terminal profiles).
