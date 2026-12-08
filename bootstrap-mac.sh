#!/usr/bin/env bash
# First command on a blank Mac, as the normal user (sign in to the App Store and iCloud first if you want the App Store apps):
#   curl -fsSL https://raw.githubusercontent.com/guyguy2/machine-setup/main/bootstrap-mac.sh | bash
# Installs the Xcode command line tools if missing, clones this public repo to ~/dev/automation/scripts (that exact
# path: ~/.claude/settings.json hooks point at it) and runs install-homebrew-new-mac.zsh. Extra arguments are passed on,
# e.g. `| bash -s -- --dry-run`. Then follow NEWMAC.md next to this file.
# MACHINE_SETUP_REPO and MACHINE_SETUP_DIR override the clone URL and destination (used by the tests).
set -euo pipefail

repo=${MACHINE_SETUP_REPO:-https://github.com/guyguy2/machine-setup.git}
dest=${MACHINE_SETUP_DIR:-$HOME/dev/automation/scripts}

[[ $(uname) == Darwin ]] || { echo "this script is for macOS" >&2; exit 1; }
[[ $(id -u) -ne 0 ]] || { echo "run as your normal user, not root (Homebrew refuses to run as root)" >&2; exit 1; }

# git comes with the Xcode command line tools; the installer opens a dialog the user must accept.
if ! xcode-select -p >/dev/null 2>&1; then
  echo "Installing the Xcode command line tools: accept the dialog that opens..."
  xcode-select --install || true
  until xcode-select -p >/dev/null 2>&1; do sleep 5; done
fi

if [[ -d $dest/.git ]]; then
  git -C "$dest" pull --ff-only
else
  mkdir -p "$(dirname "$dest")"
  git clone "$repo" "$dest"
fi

# stdin is this script when piped from curl; give the installer the terminal for its prompts (sudo password, Enter).
if { : </dev/tty; } 2>/dev/null; then
  exec "$dest/install-homebrew-new-mac.zsh" "$@" </dev/tty
fi
exec "$dest/install-homebrew-new-mac.zsh" "$@"
