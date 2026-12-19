#!/usr/bin/env bash

# ~/.dotfiles/install.sh - tracked. The entry point for setting up a machine (see README.rst).
# What it is for: everything that can run unattended (apart from sudo prompts): packages (brew / apt),
# shell + prompt, symlinks of the dotfiles into $HOME, Java/Go/Node, vim/tmux plugins, Claude Code and its
# baseline config. It ends by offering the guided setup (scripts/dotfiles-guide), which handles the
# interactive parts and writes the machine's untracked files (identity, secrets, approvals).
# Structure: a library of functions, then a branch per OS (macOS / Linux full or minimal / WSL) calling an
# ordered subset - a new step must be added to every branch that needs it. Idempotent: safe to re-run.
#   bash install.sh                 full run
#   bash install.sh --claude-only   only re-apply the Claude Code config (after editing ~/.dotfiles/claude/)
#   bash install.sh --guide         only the guided setup
# Supports MacOS, Ubuntu flavored Linux, and WSL.

# https://vaneyckt.io/posts/safer_bash_scripts_with_set_euxo_pipefail/
set -ueE -o pipefail
#set -euxo pipefail # uncomment for debugging

# ---- Downloads: HTTPS only, fail on HTTP errors, always to a file first (never curl | sh: a cut-off download
# would run half a script), and verified wherever the vendor publishes a way to (checksum, signing key, Apple
# signature). A failed check skips that install with a message instead of stopping the whole run.
GH_CLI_KEY_FPR="2C6106201985B60E6C7AC87323F3D4EA75716059"   # GitHub CLI apt repo key (cli.github.com)
AWS_PKG_TEAM="94KV3E626L"                                    # Apple Developer ID team signing AWSCLIV2.pkg
DOCKER_APP_AUTHORITY="Developer ID Application: Docker Inc (9BNSXJN65R)"  # signs Docker.app (team ID)
NVM_VERSION="v0.40.5"
NVM_INSTALL_SHA256="582070e4c44452c1d8d68e16fc786c2216ecba6bc6bf18dc280a03fdba6ed1a9"  # update with NVM_VERSION

function fetch() {  # fetch <url> <file>
  curl --proto '=https' --tlsv1.2 -fsSL "$1" -o "$2"
}
function run_fetched() {  # run_fetched <url> <shell> [args...]: download completely, then run it
  local url="$1" shell="$2" f rc=0
  shift 2
  f="$(mktemp)"
  { fetch "$url" "$f" && "$shell" "$f" "$@"; } || rc=$?
  rm -f "$f"
  return $rc
}
function verify_sha256() {  # verify_sha256 <file> <expected>
  local got
  if command -v sha256sum &>/dev/null; then got="$(sha256sum "$1" | cut -d' ' -f1)"
  else got="$(shasum -a 256 "$1" | cut -d' ' -f1)"; fi
  [ -n "$2" ] && [ "$got" = "$2" ] && return 0
  echo " CHECKSUM MISMATCH for $(basename "$1"): expected ${2:-<none published>}, got $got - not installing it"
  return 1
}
function pkg_verified() {  # pkg_verified <pkg> <team id>: notarized by Apple and signed by that developer
  local out
  out="$(pkgutil --check-signature "$1" 2>/dev/null)" || true
  [[ "$out" == *"Notarization: trusted"* && "$out" == *"($2)"* ]] && return 0
  echo " $(basename "$1") is not notarized and signed by developer team $2 - not installing it"
  return 1
}
function app_verified() {  # app_verified <app> <authority>: intact signature, Gatekeeper OK, signed by that developer
  codesign --verify --deep --strict "$1" 2>/dev/null \
    && spctl --assess --type execute "$1" 2>/dev/null \
    && codesign -dv --verbose=2 "$1" 2>&1 | grep -q "^Authority=$2" && return 0
  echo " $1 failed its signature check (expected: $2) - not installing it"
  return 1
}

# Install GitHub CLI on Debian/Ubuntu from GitHub's official apt repo (distro packages lag far behind):
function install_gh_linux() {
  command -v gh &>/dev/null && return 0
  echo "-----> Install GitHub CLI (gh)"
  local keyring=/etc/apt/keyrings/githubcli-archive-keyring.gpg tmp fpr
  tmp="$(mktemp)"
  fetch https://cli.github.com/packages/githubcli-archive-keyring.gpg "$tmp" || { rm -f "$tmp"; echo " Failed to download the gh apt key"; return 0; }
  # apt trusts this key for every gh package, so it must be GitHub CLI's own key (primary key fingerprint)
  fpr="$(gpg --show-keys --with-colons "$tmp" 2>/dev/null | awk -F: '$1 == "pub" {p = 1; next} p && $1 == "fpr" {print $10; exit}')" || true
  if [ "$fpr" != "$GH_CLI_KEY_FPR" ]; then
    rm -f "$tmp"; echo " gh apt key has fingerprint '${fpr:-none}', expected $GH_CLI_KEY_FPR - not installing gh"; return 0
  fi
  sudo mkdir -p -m 755 /etc/apt/keyrings
  sudo install -m 644 "$tmp" "$keyring"
  rm -f "$tmp"
  echo "deb [arch=$(dpkg --print-architecture) signed-by=${keyring}] https://cli.github.com/packages stable main" \
| sudo tee /etc/apt/sources.list.d/github-cli.list > /dev/null
  sudo apt-get update
  sudo apt-get install -y gh
}

# GitHub auth: HTTPS + gh credential helper (wired in .gitconfig), no SSH keys.
# Non-interactive part only; the `gh auth login` itself is done by the guided setup (scripts/dotfiles-guide).
function setup_github_auth() {
  echo "-----> Configure GitHub over HTTPS (no SSH keys)"
  if command -v gh &>/dev/null; then
    gh config set --host github.com git_protocol https || true
  fi
  # The dotfiles repo itself should use HTTPS too (older clones used SSH):
  git -C "$HOME/.dotfiles" remote set-url origin https://github.com/yevgenykuz/.dotfiles.git || true
}

# Install Claude Code with the official native installer (self-updating, installs to ~/.local/bin):
function install_claude_code() {
  echo "-----> Install Claude Code"
  if command -v claude &>/dev/null || [ -x "$HOME/.local/bin/claude" ]; then
    echo "Claude Code already installed, skipping (it updates itself)"
    return 0
  fi
  # no published checksum for the installer script (it checks the binary it downloads): HTTPS, complete download
  run_fetched https://claude.ai/install.sh bash \
    || echo " Failed to install Claude Code. See https://code.claude.com/docs/en/setup"
}

# Claude Code baseline config from ~/.dotfiles/claude (see README.rst, "Claude Code"):
#   symlinks: global CLAUDE.md, Slack notify script | copy: folder guard hook (so editing the repo copy
#   doesn't change the live guard until this runs again) | merge: settings.json | templates: machine.md
#   | macOS: LaunchAgents for the usage report, overnight queue and job watchdog (install_launch_agents)
# Never touches the per-machine secrets/state: slack_webhook, approved-dirs, settings.machine.json.
function install_claude_config() {
  echo "-----> Configure Claude Code (instructions, settings baseline, Slack alerts, folder guard)"
  local src="$HOME/.dotfiles/claude" dest="$HOME/.claude" f target skill
  local links=("CLAUDE.md:$dest/CLAUDE.md" "alerts/notify.sh:$HOME/.config/claude-alerts/notify.sh"
    "statusline.sh:$dest/statusline.sh")
  mkdir -p "$dest/hooks" "$HOME/.config/claude-alerts"
  chmod 700 "$HOME/.config/claude-alerts"
  # Skills: a real folder per skill in ~/.claude/skills, with its SKILL.md symlinked from the repo
  for skill in "$src"/skills/*/; do
    [ -f "$skill/SKILL.md" ] || continue
    skill="$(basename "$skill")"
    mkdir -p "$dest/skills/$skill"
    links+=("skills/$skill/SKILL.md:$dest/skills/$skill/SKILL.md")
  done
  for f in "${links[@]}"; do
    target="${f#*:}"
    if [ -e "$target" ] && [ ! -L "$target" ]; then
      mv -f "$target" "$target.bak-$(date +%Y%m%d-%H%M%S)"
      echo "Backed up existing $target"
    fi
    ln -sfn "$src/${f%%:*}" "$target"
  done
  install -m 755 "$src/hooks/dir-guard.py" "$dest/hooks/dir-guard.py"
  install -m 755 "$src/hooks/risk-guard.py" "$dest/hooks/risk-guard.py"
  install -m 755 "$src/hooks/session-start.py" "$dest/hooks/session-start.py"
  install -m 755 "$src/hooks/failure-lookup.py" "$dest/hooks/failure-lookup.py"
  mkdir -p "$dest/bin"   # claude-install: lets Claude re-apply this config, but only what is pushed (see the file)
  install -m 755 "$src/install-verified.py" "$dest/bin/claude-install"
  install -m 755 "$HOME/.dotfiles/scripts/claude-fresh" "$dest/bin/claude-fresh"   # copied, like claude-install
  rm -f "$dest/hooks/install-guard.py"   # replaced by risk-guard.py
  [ -f "$dest/machine.md" ] || install -m 644 "$src/machine.md.example" "$dest/machine.md"
  python3 "$src/merge-settings.py" --base "$src/settings.base.json" \
    --machine "$dest/settings.machine.json" --target "$dest/settings.json"
  if [[ "$(uname -s)" == *[Dd]arwin* ]]; then install_launch_agents; fi
  [ -s "$dest/approved-dirs" ] || echo " NOTE: no approved folders yet - Claude can't use any tool until you \
run the guided setup (dotfiles-guide) or: claude-approve add <dir>"
}

# macOS: user LaunchAgents for the scheduled jobs. Each job runs through scripts/job-run, which writes the heartbeat
# that scripts/job-watchdog checks against ~/.config/dotfiles/jobs.conf:
#   local.dotfiles.claude-usage-report  Mondays 09:00  weekly token use per project + the week's /retro entries
#   local.dotfiles.claude-overnight     daily 02:00    the overnight Claude queue (~/.config/dotfiles/overnight-queue)
#   local.dotfiles.job-watchdog         every hour     posts to Slack only when a job missed its time or failed
# launchd catches up on a calendar job after sleep. The plists are generated here (they hold this machine's paths),
# never tracked; the two config files are seeded from claude/*.example only when missing (never overwritten).
# DOTFILES_NO_LAUNCHCTL=1 writes the plists without loading them (the tests use it).
function install_launch_agents() {
  local scripts="$HOME/.dotfiles/scripts" conf="$HOME/.config/dotfiles"
  mkdir -p "$conf"
  [ -f "$conf/jobs.conf" ] || install -m 644 "$HOME/.dotfiles/claude/jobs.conf.example" "$conf/jobs.conf"
  [ -f "$conf/overnight-queue" ] ||
    install -m 600 "$HOME/.dotfiles/claude/overnight-queue.example" "$conf/overnight-queue"
  local monday='<key>StartCalendarInterval</key>
  <dict><key>Weekday</key><integer>1</integer><key>Hour</key><integer>9</integer><key>Minute</key><integer>0</integer></dict>'
  local nightly='<key>StartCalendarInterval</key>
  <dict><key>Hour</key><integer>2</integer><key>Minute</key><integer>0</integer></dict>'
  write_launch_agent claude-usage-report "weekly Claude Code usage report to Slack" "$monday" \
    "$scripts/job-run" claude-usage-report "$scripts/claude-usage-report"
  write_launch_agent claude-overnight "nightly queue of headless Claude Code jobs" "$nightly" \
    "$scripts/job-run" claude-overnight "$scripts/claude-overnight"
  write_launch_agent job-watchdog "hourly check that scheduled jobs ran and succeeded" \
    '<key>StartInterval</key><integer>3600</integer>' "$scripts/job-watchdog"
}

# write_launch_agent <name> <what it does> <schedule plist keys> <program> [args...]: writes and (re)loads
# ~/Library/LaunchAgents/local.dotfiles.<name>.plist, logging to ~/Library/Logs/<name>.log. macOS names a background
# item (Login Items & Extensions, the "can run in the background" notice) after the plist's first program, so the
# plist starts a generated launcher, ~/.local/share/dotfiles/launchers/dotfiles-<name>, that execs the command:
# several jobs through job-run then still show as "dotfiles-claude-overnight" and so on, not all as "job-run".
function write_launch_agent() {
  local name="$1" what="$2" when="$3" label="local.dotfiles.$1"
  shift 3
  local plist="$HOME/Library/LaunchAgents/$label.plist"
  local launcher="$HOME/.local/share/dotfiles/launchers/dotfiles-$name"
  mkdir -p "$(dirname "$launcher")"
  printf '#!/bin/bash\n# Generated by ~/.dotfiles/install.sh (write_launch_agent) for %s: %s.\n# macOS names the background item after this file. Edit install.sh, not this file.\nexec %s\n' \
    "$label" "$what" "$(printf '%q ' "$@")" > "$launcher"
  chmod 755 "$launcher"
  local args="<string>$launcher</string>"
  mkdir -p "$HOME/Library/LaunchAgents" "$HOME/Library/Logs"
  cat > "$plist" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!-- Written by ~/.dotfiles/install.sh (install_launch_agents): $what. -->
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key><string>$label</string>
  <key>ProgramArguments</key>
  <array>$args</array>
  <key>EnvironmentVariables</key>
  <dict><key>PATH</key><string>$HOME/.local/bin:/usr/bin:/bin:/usr/sbin:/sbin:/opt/homebrew/bin:/usr/local/bin</string></dict>
  $when
  <key>StandardOutPath</key><string>$HOME/Library/Logs/$name.log</string>
  <key>StandardErrorPath</key><string>$HOME/Library/Logs/$name.log</string>
</dict>
</plist>
EOF
  if [ "${DOTFILES_NO_LAUNCHCTL:-}" = "1" ]; then
    return 0
  fi
  launchctl bootout "gui/$(id -u)/$label" 2>/dev/null || true
  launchctl bootstrap "gui/$(id -u)" "$plist" \
    && echo "Loaded $label ($what; log: ~/Library/Logs/$name.log)" \
    || echo " Could not load $plist; try: launchctl bootstrap gui/$(id -u) $plist"
}

# Offer the interactive post-install walkthrough (re-runnable any time with `dotfiles-guide`):
function offer_guided_setup() {
  local answer=""
  echo
  if [ -t 0 ] && read -r -p "Run the guided setup now (GPG, git identity, GitHub, Claude Code, Slack)? [Y/n] " answer \
      && [[ ! "${answer:-y}" =~ ^[Nn] ]]; then
    bash "$HOME/.dotfiles/scripts/dotfiles-guide" || true
  else
    echo "Run the guided setup any time with: dotfiles-guide   (or bash ~/.dotfiles/scripts/dotfiles-guide)"
  fi
}

# Accept EULA for Microsoft fonts before installation:
function accept_ms_eula() {
  echo "-----> Accept EULA for Microsoft fonts"
  echo msttcorefonts msttcorefonts/accepted-mscorefonts-eula select true | \
sudo debconf-set-selections
}

# Install Debian packages:
function install_packages() {
  echo "-----> Install packages with apt"
  local packages=(
    curl wget
    git zsh gnome-terminal
    vim-gtk3 nano man feh
    build-essential zlib1g-dev x11-utils xz-utils
    zip unzip unrar p7zip-full p7zip-rar gzip pigz bzip2
    python3-pip python3-dev python3-venv
    pandoc python3-docutils rst2pdf
    g++ clang cmake
    ruby-full hugo
    xclip traceroute
    silversearcher-ag ack gawk
    htop tree hardinfo blueman
    dos2unix jq tidy
    ascii screenfetch
    dconf-cli dconf-editor
    tmux freerdp2-x11 dbus-x11
    flashplugin-installer
    ttf-mscorefonts-installer fonts-symbola
    docker.io docker-compose
    awscli ec2-ami-tools
    fd-find bat fzf ripgrep
    bubblewrap socat
    gparted deluge bleachbit filezilla
    remmina remmina-plugin-rdp remmina-plugin-vnc
    vlc
    mypaint gimp-plugin-registry
    virtualbox keepassxc
  )

  sudo apt-get update
  sudo bash -c 'DEBIAN_FRONTEND=noninteractive apt-get -o DPkg::options::=--force-confdef \
-o DPkg::options::=--force-confold upgrade -y'
  sudo apt-get upgrade -y
  sudo apt-get install -y "${packages[@]}" || (echo -e " Try cleaning dpkg cache:\n\
sudo dpkg -i --force-overwrite PROBLEMATIC_PACKAGE_FROM_ERROR_MESSAGE\n\
To fix broken packages run:\n\
sudo apt -f install\n\
Then, run the install.sh script again" && return 1)

  sudo apt-get autoremove -y
  sudo apt-get autoclean
}

# Install minimal Debian packages:
function install_minimal_packages() {
  echo "-----> Install minimal packages with apt"
  local packages=(
    curl wget
    git zsh
    vim nano man feh
    build-essential zlib1g-dev xz-utils
    zip unzip unrar p7zip-full p7zip-rar gzip pigz bzip2
    python3-pip python3-dev python3-venv
    pandoc python3-docutils rst2pdf
    g++ clang cmake
    ruby-full hugo
    xclip traceroute
    silversearcher-ag ack gawk
    htop tree hardinfo
    dos2unix jq tidy
    ascii screenfetch
    dconf-cli dconf-editor
    tmux xdg-utils
    ttf-mscorefonts-installer fonts-symbola
    docker.io docker-compose
    awscli ec2-ami-tools
    fd-find bat fzf ripgrep
    bubblewrap socat
  )

  sudo apt-get update
  sudo bash -c 'DEBIAN_FRONTEND=noninteractive apt-get -o DPkg::options::=--force-confdef \
-o DPkg::options::=--force-confold upgrade -y'
  sudo apt-get upgrade -y
  sudo apt-get install -y "${packages[@]}" || (echo -e " Try cleaning dpkg cache:\n\
sudo dpkg -i --force-overwrite PROBLEMATIC_PACKAGE_FROM_ERROR_MESSAGE\n\
To fix broken packages run:\n\
sudo apt -f install\n\
Then, run the install.sh script again" && return 1)

  sudo apt-get autoremove -y
  sudo apt-get autoclean
}

# Install Debian packages of WSL:
function install_packages_in_wsl() {
  echo "-----> Install packages with apt in WSL"
  local packages=(
    curl wget
    git zsh gnome-terminal
    vim-gtk3 nano man feh
    build-essential zlib1g-dev x11-utils xz-utils
    zip unzip unrar p7zip-full p7zip-rar gzip pigz bzip2
    python3-pip python3-dev python3-venv
    pandoc python3-docutils rst2pdf
    g++ clang cmake
    ruby-full hugo
    xclip traceroute
    silversearcher-ag ack gawk
    htop tree hardinfo
    dos2unix jq tidy
    ascii screenfetch
    dconf-cli xdg-utils
    tmux dbus-x11
    awscli ec2-ami-tools
    fd-find bat fzf ripgrep
    bubblewrap socat
  )

  sudo apt-get update
  sudo bash -c 'DEBIAN_FRONTEND=noninteractive apt-get -o DPkg::options::=--force-confdef \
-o DPkg::options::=--force-confold upgrade -y'
  sudo apt-get upgrade -y
  sudo apt-get install -y "${packages[@]}" || (echo -e " Try cleaning dpkg cache:\n\
sudo dpkg -i --force-overwrite PROBLEMATIC_PACKAGE_FROM_ERROR_MESSAGE\n\
To fix broken packages run:\n\
sudo apt -f install\n\
Then, run the install.sh script again" && return 1)
  sudo apt-get autoremove -y
  sudo apt-get autoclean
}

# Install MacOS packages:
function install_macos_packages() {
  echo "-----> Install MacOS packages with brew"
  # One unavailable name makes `brew install` fail for the whole list, so keep these current. Removed in 2026:
  # bumpversion (-> bump-my-version), tldr (-> tlrc), ec2-ami-tools; casks rar and deluge are disabled by
  # Homebrew (fail Gatekeeper; keka opens rar files).
  local formulae=(
    python virtualenv virtualenvwrapper poetry black bump-my-version pipx
    go go-task
    curl wget
    gpg pinentry-mac
    pam-reattach
    git svn zsh bash
    nano tlrc
    zip unzip gzip pigz bzip2 p7zip gnu-tar gnu-sed
    pandoc docutils
    make cmake
    swig scons icu4c krb5
    ruby hugo dart-sass  # dart-sass: the sass command newer Hugo versions need
    perl lua
    xclip coreutils
    ack gawk grep
    htop tree bottom broot
    dos2unix jq yq tidy-html5
    ascii screenfetch
    tmux parallel thefuck telnet shellcheck
    kubelogin
    fd bat fzf ripgrep
    kubernetes-cli kubectx helm k3d k9s eksctl
    gh git-lfs git-remote-codecommit circleci
    aws-nuke crane apko dive terragrunt rqlite
    grype trivy syft
  )

  local casks=(
    font-sauce-code-pro-nerd-font font-jetbrains-mono-nerd-font
    keka kekaexternalhelper
    iterm2
    brave-browser
    macvim syntax-highlight
    obsidian
    vlc gimp
    drawio
    zoom slack
    postman cyberduck proxyman
    visual-studio-code
    claude
    devtoys utm
  )

  brew update
  brew upgrade --yes   # --yes: skip the confirmation prompt (brew ask mode)
  brew install --yes "${formulae[@]}" || (echo -e " Failed to install packages.\n\
Run 'brew doctor' to check brew status.\n\
Try to install failed packages manually.\n\
Then, run the install.sh script again" && return 1)
  brew install --yes --cask "${casks[@]}" || (echo -e " Failed to install casks.\n\
Run 'brew doctor' to check brew status.\n\
Try to install failed packages manually.\n\
Then, run the install.sh script again" && return 1)
  brew cleanup
}

# AWS CLI and Docker Desktop are installed via their official (non-brew) installers
# rather than the brew formula/cask, to match how they are provisioned on this machine.
function install_macos_non_brew() {
  echo "-----> Install MacOS non-brew packages (AWS CLI, Docker Desktop)"
  local tmp
  tmp="$(mktemp -d)"
  trap 'rm -rf "${tmp}"' RETURN

  # AWS CLI v2 (official .pkg installer). The .pkg installs over an existing
  # install, so running it unconditionally upgrades in place to the latest.
  echo "Installing/updating AWS CLI"
  fetch "https://awscli.amazonaws.com/AWSCLIV2.pkg" "${tmp}/AWSCLIV2.pkg" \
    && pkg_verified "${tmp}/AWSCLIV2.pkg" "$AWS_PKG_TEAM" \
    && sudo installer -pkg "${tmp}/AWSCLIV2.pkg" -target / \
    || echo " Failed to install AWS CLI. Install it manually from https://aws.amazon.com/cli/"

  # Docker Desktop (official .dmg installer). Guarded to avoid the large .dmg
  # download when already present; Docker Desktop self-updates in-app thereafter.
  if [ ! -d "/Applications/Docker.app" ]; then
    echo "Installing Docker Desktop"
    local docker_arch="amd64"
    [[ "$(uname -m)" == "arm64" ]] && docker_arch="arm64"
    if fetch "https://desktop.docker.com/mac/main/${docker_arch}/Docker.dmg" "${tmp}/Docker.dmg"; then
      # verify the app inside the image before running its installer as root
      if sudo hdiutil attach -nobrowse "${tmp}/Docker.dmg" >/dev/null; then
        app_verified /Volumes/Docker/Docker.app "$DOCKER_APP_AUTHORITY" \
          && sudo /Volumes/Docker/Docker.app/Contents/MacOS/install \
          || echo " Failed to install Docker Desktop. Install it manually from https://www.docker.com/products/docker-desktop/"
        sudo hdiutil detach /Volumes/Docker >/dev/null || true
      else
        echo " Failed to open the Docker Desktop image. Install it manually from https://www.docker.com/products/docker-desktop/"
      fi
    else
      echo " Failed to download Docker Desktop. Install it manually from https://www.docker.com/products/docker-desktop/"
    fi
  else
    echo "Docker Desktop already installed, skipping (updates in-app)"
  fi
}

# Finder settings from README.rst ("Appendix: MacOS"). Writes only the values that differ, and restarts Finder
# only then. Sidebar items stay manual: they have no simple setting.
function configure_macos_finder() {
  echo "-----> Configure Finder (hidden files, extensions, path bar, new windows)"
  local changed=0 line domain key type val want cur
  local settings=(  # "domain key type value"
    "com.apple.finder AppleShowAllFiles bool true"          # show hidden files
    "NSGlobalDomain AppleShowAllExtensions bool true"       # show all filename extensions
    "com.apple.finder ShowPathbar bool true"                # View > Show Path Bar
    "com.apple.finder NewWindowTarget string PfHm"          # new windows open the home folder...
    "com.apple.finder NewWindowTargetPath string file://$HOME/"
    "com.apple.finder FinderSpawnTab bool false"            # ...and folders open in windows, not tabs
  )
  for line in "${settings[@]}"; do
    read -r domain key type val <<< "$line"
    want="$val"
    [ "$type" = bool ] && { [ "$val" = true ] && want=1 || want=0; }
    cur="$(defaults read "$domain" "$key" 2>/dev/null || true)"
    [ "$cur" = "$want" ] && continue
    defaults write "$domain" "$key" "-$type" "$val" && changed=1 || echo " Couldn't set Finder's $key"
  done
  if [ $changed = 1 ]; then killall Finder 2>/dev/null || true; echo "Finder settings updated"
  else echo "Finder settings already set, skipping"; fi
}

# Remove unused packages:
function remove_packages() {
  local packages_to_remove=(
    blueberry rhythmbox transmission-gtk transmission-common
  )

  for pkg in "${packages_to_remove[@]}"; do
    $(dpkg --status $pkg &> /dev/null) || continue
    sudo apt-get remove -y $pkg
  done
  sudo apt-get autoremove -y
  sudo apt-get autoclean
}

# Install custom applets and extensions:
function install_applets_and_extensions() {
  echo "-----> Install custom applets and extensions"
  local applets=(
    multicore-sys-monitor@ccadeptic23 qredshift@quintao SpicesUpdate@claudiux weather@mockturtl
  )
  local extensions=(
    transparent-panels@germanfr
  )
  # applets - download, extract and delete zip:
  pushd ${HOME}/.local/share/cinnamon/applets
  for i in "${applets[@]}"
  do
    [ ! -d "$i" ] && wget --https-only "https://cinnamon-spices.linuxmint.com/files/applets/$i.zip" && \
unzip -q "$i.zip" && rm -f "$i.zip" || true
  done
  popd
  # extensions - download, extract and delete zip:
  pushd ${HOME}/.local/share/cinnamon/extensions
  for i in "${extensions[@]}"
  do
    [ ! -d "$i" ] && wget --https-only "https://cinnamon-spices.linuxmint.com/files/extensions/$i.zip" && \
unzip -q "$i.zip" && rm -f "$i.zip" || true
  done
  popd
}

# Load dconf configuration files:
function load_dconf_files() {
  echo "-----> Load dconf configuration files"
  # load gnome-terminal profile:
  dconf load /org/gnome/terminal/legacy/profiles:/ < \
$HOME/.dotfiles/dconf-files/gnome-terminal-profiles.dconf
  # load cinnamon configuration (key-bindings, panels, enabled applets, terminal launcher
  # configuration):
  dconf load /org/cinnamon/ < $HOME/.dotfiles/dconf-files/cinnamon.dconf
}

# Edit desktop shortcuts to start GNOME terminal and VIM maximized:
function edit_gnome_terminal_shortcuts() {
  echo "-----> Edit gnome-terminal shortcuts"
  mkdir -p $HOME/.local/share/applications
  # Edit system menu shortcut:
  cp /usr/share/applications/org.gnome.Terminal.desktop \
$HOME/.local/share/applications/org.gnome.Terminal.desktop
  sed -i 's/Exec=gnome-terminal/Exec=gnome-terminal --window --maximize/g' \
$HOME/.local/share/applications/org.gnome.Terminal.desktop
  # Edit VIM shortcut:
  cp /usr/share/applications/vim.desktop $HOME/.local/share/applications/
  perl -i -0777 -pe "s/Exec=vim %F\nTerminal=true/Exec=gnome-terminal --window --maximize -e \
'vim %F'\nTerminal=false/g" $HOME/.local/share/applications/vim.desktop
}

# Install SDKMAN and Java JDK and build tools (must be run from zsh):
function install_java() {
  echo "-----> Install SDKMAN and Java JDK and build tools"
  zsh $HOME/.dotfiles/sdkman.sh
  # Linux only: gives Java to programs that don't load the shell config. macOS's /usr/bin is read-only (SIP).
  if [[ "$(uname -s)" != *[Dd]arwin* ]]; then
    sudo ln -s $HOME/.sdkman/candidates/java/current/bin/* /usr/bin/ 2>/dev/null || true
  fi
}

# Install go:
function install_go() {
  local version=1.26.4
  ! command -v go &>/dev/null || [[ "$(go version)" != *"$version"* ]] || return 0
  echo "-----> Install Golang $version"
  dwfile="go${version}.linux-amd64.tar.gz"
  # checksum from go.dev's release list, checked before the old install is removed
  local want
  want="$(curl --proto '=https' --tlsv1.2 -fsSL 'https://go.dev/dl/?mode=json&include=all' | python3 -c \
    "import json,sys; f=sys.argv[1]; print(next((x['sha256'] for r in json.load(sys.stdin) for x in r['files'] if x['filename']==f), ''))" \
    "$dwfile")" || want=""
  if ! { fetch "https://go.dev/dl/${dwfile}" "$dwfile" && verify_sha256 "$dwfile" "$want"; }; then
    rm -f "$dwfile"; echo " Failed to install Go $version"; return 0
  fi
  sudo rm -rf /usr/local/go
  sudo tar -C /usr/local -xzf $dwfile
  rm $dwfile
}

# Copy custom fonts:
function copy_custom_fonts() {
  echo "-----> Copy custom fonts"
  # Get shell font
  mkdir -p $HOME/.local/share/fonts
  curl --proto '=https' --tlsv1.2 -fLo "$HOME/.local/share/fonts/Sauce Code Pro Nerd Font Complete.ttf" \
https://github.com/ryanoasis/nerd-fonts/blob/master/patched-fonts/SourceCodePro/Regular/complete\
/Sauce%20Code%20Pro%20Nerd%20Font%20Complete.ttf?raw=true
  yes | cp -fa $HOME/.dotfiles/.local/share/fonts/. $HOME/.local/share/fonts && echo "Done"
  sudo fc-cache -f -v
}

# Beautify ZSH:
function beautify_shell() {
  echo "-----> Beautify shell"
  # Install oh-my-zsh
  # no published checksum (tracks master): HTTPS, complete download before it runs
  [ ! -d "$HOME/.oh-my-zsh" ] && \
run_fetched https://raw.githubusercontent.com/ohmyzsh/ohmyzsh/master/tools/install.sh sh --unattended || true
  # zsh-syntax-highlighting ships with oh-my-zsh (since 2026-09) and updates with it: don't clone it into
  # oh-my-zsh's plugins/ (a clone there makes oh-my-zsh's update abort).
  # Install powerlevel10k theme
  [ ! -d "$HOME/.oh-my-zsh/themes/powerlevel10k" ] && git clone --depth=1 \
https://github.com/romkatv/powerlevel10k.git $HOME/.oh-my-zsh/themes/powerlevel10k || true
}

# Set ZSH as default shell:
function change_shell() {
  echo "-----> Change shell to zsh"
  chsh -s $(which zsh) || echo "Failed changing shell" && return
}

# Link $HOME dotfiles to .dotfiles folder:
function create_links() {
  echo "-----> Create symlinks"
  declare -A src2dest
  src2dest[".bashrc"]="$HOME/.bashrc"
  src2dest[".zshrc"]="$HOME/.zshrc"
  src2dest[".p10k.zsh"]="$HOME/.p10k.zsh"
  src2dest[".gitconfig"]="$HOME/.gitconfig"
  src2dest[".tmux.conf"]="$HOME/.tmux.conf"
  src2dest[".vimrc"]="$HOME/.vimrc"

  backup_dir=$HOME/.dotfiles_backup
  rm -rf $backup_dir
  mkdir -p $backup_dir
  for key in "${!src2dest[@]}"; do
    [ -L "${src2dest[$key]}" ] && rm "${src2dest[$key]}"
    if [ -f "${src2dest[$key]}" ] || [ -d "${src2dest[$key]}" ]; then
      echo "Backing up original file: ${src2dest[$key]}"
      temp_dir=$(dirname ${src2dest[$key]})
      mkdir -p "$backup_dir/$temp_dir"
      mv -f "${src2dest[$key]}" "$backup_dir/$temp_dir"
    fi
    ln -s "$HOME/.dotfiles/$key" "${src2dest[$key]}" || echo "Can not create symlink. File still exists at \
${src2dest[$key]}"
  done
  rmdir $backup_dir || echo "Old dotfiles where backed up to $backup_dir"
}

# Install nvm and then npm and yarn:
function install_nvm_npm_yarn() {
  local node_version=24
  ! command -v node &>/dev/null || [[ "$(node -v)" != *"$node_version"* ]] || return 0
  local f; f="$(mktemp)"
  # pinned version + checksum: when bumping NVM_VERSION (top of file), update NVM_INSTALL_SHA256 with it
  if ! { fetch "https://raw.githubusercontent.com/nvm-sh/nvm/${NVM_VERSION}/install.sh" "$f" \
      && verify_sha256 "$f" "$NVM_INSTALL_SHA256" && bash "$f"; }; then
    rm -f "$f"; echo " Failed to install nvm ${NVM_VERSION}"; return 0
  fi
  rm -f "$f"
  source ~/.nvm/nvm.sh
  nvm install ${node_version}
  nvm alias default
  nvm use default
  npm install --global yarn
}

# Create vim undo directory for temporary vim files:
function create_vim_undo_dir() {
  echo "-----> Create vim undo directory"
  mkdir -p "$HOME/.vim/undodir"
}

# Run vim :PlugInstall to install vim plugins:
function install_vim_plugins() {
  echo "-----> Install/refresh vim plugins"
  # Upgrade vim-plug itself, install missing, update existing, prune removed.
  vim +PlugUpgrade +PlugInstall +PlugUpdate +PlugClean! +qall!
}

# Install tmux plugin manager and plugins on initial setup:
function install_tmux_plugins() {
  if [[ -v TMUX && "$TMUX" != "" ]]; then
    return 0;
  fi
  echo "-----> Install/refresh tmux plugin manager and plugins"
  TMUX_DIR=${HOME}/.tmux
  rm -rf "${TMUX_DIR}/plugins/tpm" 2>/dev/null || true
  git clone --depth=1 https://github.com/tmux-plugins/tpm ${TMUX_DIR}/plugins/tpm && \
bash ${TMUX_DIR}/plugins/tpm/bin/install_plugins && \
bash ${TMUX_DIR}/plugins/tpm/bin/update_plugins all && \
bash ${TMUX_DIR}/plugins/tpm/bin/clean_plugins || true
}

# Force generate en_GB and en_US locales
function generate_locale() {
  sudo locale-gen en_GB.UTF-8 en_US.UTF-8
}

# Run script:
if [[ "$(id -u)" == 0 ]]; then
  echo "$BASH_SOURCE: Please run as non-root" >&2
  exit 1
fi

if [ ! -d $HOME ]; then
  echo "Home directory doesn't exist or \$HOME variable not set"
  exit 1
fi

umask g-w,o-w

# Partial runs: re-apply only the Claude Code config, or only the guided setup.
case "${1:-}" in
  --claude-only) install_claude_config; exit 0 ;;
  --guide) bash "$HOME/.dotfiles/scripts/dotfiles-guide"; exit $? ;;
  "") ;;
  *) echo "Usage: $0 [--claude-only | --guide]" >&2; exit 1 ;;
esac

if [[ "$(uname -s)" == *[Dd]arwin* ]] 2>/dev/null; then # Check if Darwin (MacOS)
  echo "MacOS detected"
  install_macos_packages
  install_macos_non_brew
  configure_macos_finder
  install_java
  beautify_shell
  create_links
  setup_github_auth
  install_nvm_npm_yarn
  install_claude_code
  install_claude_config
  create_vim_undo_dir
  install_vim_plugins
  install_tmux_plugins
elif [[ "$(uname -s)" == *[Ll]inux* ]] 2>/dev/null; then # Check if Linux
  echo "Linux detected"
  # Selection menu:
  COLUMNS=1
  echo "Options:"
  PS3="Please select a number and press Enter: "
  options=(
  "Full installation, visual aspects like applets and themes, i/o drivers, cinnamon configuration"
  "Minimal installation, suitable for virtual machines"
  "Exit")
  select opt in "${options[@]}"
  do
    case $opt in
      "Full installation, visual aspects like applets and themes, i/o drivers, cinnamon configuration")
        echo "Full installation"
        accept_ms_eula
        install_packages
        remove_packages
        install_applets_and_extensions
        load_dconf_files
        edit_gnome_terminal_shortcuts
        install_java
        install_go
        copy_custom_fonts
        beautify_shell
        change_shell
        install_gh_linux
        create_links
        setup_github_auth
        install_nvm_npm_yarn
        install_claude_code
        install_claude_config
        create_vim_undo_dir
        install_vim_plugins
        install_tmux_plugins
        break
        ;;
      "Minimal installation, suitable for virtual machines")
        echo "Minimal installation"
        accept_ms_eula
        install_minimal_packages
        remove_packages
        install_java
        install_go
        copy_custom_fonts
        beautify_shell
        change_shell
        create_links
        install_nvm_npm_yarn
        install_claude_code
        install_claude_config
        create_vim_undo_dir
        install_vim_plugins
        install_tmux_plugins
        setup_github_auth
        generate_locale
        break
        ;;
      "Exit")
        exit 0
        ;;
      *) echo "Invalid option $REPLY";;
    esac
  done
else # Assume WSL
  echo "WSL detected"
  install_packages_in_wsl
  remove_packages
  install_java
  install_go
  copy_custom_fonts
  beautify_shell
  change_shell
  create_links
  install_nvm_npm_yarn
  install_claude_code
  install_claude_config
  create_vim_undo_dir
  install_vim_plugins
  install_tmux_plugins
  setup_github_auth
fi

offer_guided_setup
echo "Success"
echo "Please reboot to apply all changes"
