#!/usr/bin/env bash

# ~/.dotfiles/scripts/update_system.sh - tracked, on PATH via .zshrc/.bashrc.
# What it is for: one command to update the machine: brew (macOS) or apt (Linux) update + upgrade + cleanup,
# then vim plugins and oh-my-zsh (whose own auto-update is disabled in .zshrc).

echo -e "\e[91;1mUpdating System... \e[0m"
if [[ "$(uname -s)" == *[Dd]arwin* ]] 2>/dev/null; then # Darwin (MacOS)
  brew update;
  brew upgrade --yes;   # --yes: skip the confirmation prompt (brew ask mode)
  brew cleanup;
else # Linux
  sudo sh -c 'apt-get update -y ; apt-get upgrade -y ; apt-get dist-upgrade -y ; \
  apt-get autoremove -y ; apt-get clean -y'
fi

echo -e "\e[91;1mUpdating vim plugins... \e[0m"
vim +PlugUpgrade +PlugInstall +PlugUpdate +PlugClean! +qall!

echo -e "\e[91;1mUpdating oh-my-zsh... \e[0m"
env ZSH="$HOME/.oh-my-zsh" sh "$HOME/.oh-my-zsh/tools/upgrade.sh" --unattended

echo -e "\e[92;1mDone ! \e[0m"
