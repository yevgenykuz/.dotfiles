#!/bin/zsh
# ~/.dotfiles/sdkman.sh - tracked; run manually: zsh ~/.dotfiles/sdkman.sh (install.sh's install_java calls it).
# What it is for: the JVM toolchain via SDKMAN - latest Temurin JDK 11/17/21/25 (25 = default), removes
# superseded builds, plus maven and gradle. Re-run to upgrade.

echo "Installing SDKMAN! and basic Java dependencies"
# Install SDKMAN!
# HTTPS only, complete download before it runs (no published checksum for the installer script)
sdkman_installer="$(mktemp)"
curl --proto '=https' --tlsv1.2 -fsSL "https://get.sdkman.io?rcupdate=false" -o "$sdkman_installer" \
  && bash "$sdkman_installer"
rm -f "$sdkman_installer"
source "$HOME/.sdkman/bin/sdkman-init.sh" || sdk version || echo "Try running \"source \
\"$HOME/.sdkman/bin/sdkman-init.sh\"\""

# Resolve the latest available Temurin (-tem) identifier for a given JDK major
# version from `sdk list java`. Echoes the identifier (e.g. 21.0.13.1+2-tem; older builds have no +N) or nothing.
latest_tem() {
  local major="$1"
  sdk list java 2>/dev/null \
    | grep -oE '[0-9]+(\.[0-9]+)*(\+[0-9]+)?-tem' \
    | grep -E "^${major}\." \
    | sort -V | tail -1
}

# Install JDKs (latest Temurin build per major), then make 25 the default.
managed_majors=(11 17 21 25)
keep_ids=()
default_jdk=""
for major in "${managed_majors[@]}"; do
  id="$(latest_tem "$major")"
  if [ -z "$id" ]; then
    echo "Could not resolve a Temurin build for JDK ${major}, skipping"
    continue
  fi
  echo "Installing JDK ${major}: ${id}"
  yes | sdk install java "$id" || true
  keep_ids+=("$id")
  [ "$major" = "25" ] && default_jdk="$id"
done
# jdks can be found at: ~/.sdkman/candidates/java
if [ -n "$default_jdk" ]; then
  sdk default java "$default_jdk" || true
fi

# Clean up superseded Temurin builds: for the majors we manage, remove any
# installed -tem version other than the one we just installed. Other vendors
# and other majors are left untouched.
for dir in "$HOME/.sdkman/candidates/java"/*(/N); do
  installed_id="${dir:t}"
  [ "$installed_id" = "current" ] && continue
  case "$installed_id" in *-tem) ;; *) continue ;; esac
  major="${installed_id%%.*}"
  (( ${managed_majors[(Ie)$major]} )) || continue          # skip unmanaged majors
  (( ${keep_ids[(Ie)$installed_id]} )) && continue         # keep current build
  echo "Removing superseded JDK: ${installed_id}"
  yes | sdk uninstall java "$installed_id" || true
done

# Newest installed version of a candidate (`sdk default` needs an explicit version since SDKMAN's native CLI).
latest_installed() {
  local dirs=("$HOME/.sdkman/candidates/$1"/*(/N:t))
  print -l "${dirs[@]:#current}" | sort -V | tail -1
}

# Install maven and gradle (latest), then make the newest installed version the default
for candidate in maven gradle; do
  yes | sdk install "$candidate" || true
  version="$(latest_installed "$candidate")"
  [ -n "$version" ] && { sdk default "$candidate" "$version" || true; }
done
# maven and gradle can be found at: ~/.sdkman/candidates/{maven,gradle}
