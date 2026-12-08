# Packages for a new Mac. install-homebrew-new-mac.zsh runs `brew bundle` on this file and lists anything that
# failed at the end. Every name was checked against Homebrew; keep it that way (brew info --formula|--cask NAME).
#
# Compare with this Mac: brew bundle dump --file=- | diff - Brewfile    (backup-dev-environment.zsh also saves a dump)
# Preview what is missing: brew bundle check --file=Brewfile --verbose
#
# Public repo: package names only, nothing personal.

# --- Taps (third-party formulae and casks below come from these) -------------------------------------------
tap "openclaw/tap"
tap "stevelr/tap"
tap "unsecretised/tap"

# --- Formulae: core development ----------------------------------------------------------------------------
brew "git"
brew "git-lfs"        # ~/.gitconfig sets the lfs filter as required
brew "git-crypt"
brew "gh"
brew "gitleaks"       # push-mac-backup.zsh refuses to push without it
brew "shellcheck"      # the pre-commit hook and CI run it on bash scripts
brew "node"
brew "python"
brew "uv"
brew "bun"
brew "go"
brew "ruff"
brew "xcodegen"
brew "just"

# --- Formulae: shell and CLI utilities ---------------------------------------------------------------------
brew "zsh"
brew "zsh-autosuggestions"   # sourced by ~/.zshrc (the zsh-syntax-highlighting plugin is cloned by the installer)
brew "coreutils"             # gtimeout, used by ~/.zshrc
brew "eza"
brew "ripgrep"
brew "fd"
brew "bat"
brew "fzf"
brew "zoxide"
brew "atuin"
brew "sd"
brew "jq"
brew "yq"
brew "miller"                # the mlr command
brew "ast-grep"
brew "dust"
brew "procs"
brew "mprocs"
brew "ncdu"
brew "btop"
brew "macmon"
brew "tree"
brew "glow"
brew "yazi"
brew "ekphos"
brew "parallel"
brew "tmux"                  # claude-resume.py sends keys to tmux panes
brew "zellij"
brew "lazygit"
brew "lazydocker"
brew "ffmpeg"
brew "yt-dlp"
brew "exiftool"
brew "qpdf"
brew "scrcpy"
brew "telnet"
brew "mas"                   # installs the App Store apps listed at the bottom

# --- Formulae: AI and agent CLIs ---------------------------------------------------------------------------
brew "fabric-ai"
brew "opencode"
brew "pi-coding-agent"
brew "todoist-cli"
brew "himalaya"
brew "tele"
brew "gogcli"
brew "googleworkspace-cli"   # gws
brew "mole"
brew "openclaw/tap/wacli"    # WhatsApp CLI (the formula called whatsapp-cli does not exist)
brew "stevelr/tap/anyr"      # Anytype CLI

# --- Formulae: backup, sync and network --------------------------------------------------------------------
brew "restic"
brew "rclone"
brew "cloudflared"
brew "tailscale"             # CLI only; start it with: sudo brew services start tailscale

# --- Formulae: other ---------------------------------------------------------------------------------------
brew "thefuck"

# --- Casks: terminals --------------------------------------------------------------------------------------
cask "rex-app"               # Superlogical Rex (not the unrelated Perl `rex` formula)
cask "warp"
cask "ghostty"
cask "iterm2"

# --- Casks: development ------------------------------------------------------------------------------------
cask "visual-studio-code"
cask "zed"
cask "docker-desktop"
cask "jetbrains-toolbox"
cask "android-studio"        # ~/.zshrc points JAVA_HOME at its bundled JBR
cask "android-platform-tools"
cask "claude"
cask "claude-code@latest"
cask "antigravity"
cask "antigravity-cli"
cask "opencode-desktop"
cask "cmux"
cask "herdr-app"
cask "gcloud-cli"
cask "bruno"

# --- Casks: productivity and utilities ---------------------------------------------------------------------
cask "todoist-app"
cask "dropbox"
cask "google-drive"
cask "obsidian"
cask "macwhisper"
cask "handy"
cask "iina"
cask "localsend"
cask "bettercmdtab"
cask "hammerspoon"
cask "karabiner-elements"
cask "appcleaner"
cask "caskhub"
cask "bramble"
cask "bentobox"
cask "onlyoffice"
cask "unsecretised/tap/sxitch"

# --- Casks: communication and browsers ---------------------------------------------------------------------
cask "google-chrome"
cask "microsoft-edge"
cask "whatsapp"
cask "telegram"
cask "zoom"

# --- Casks: fonts ------------------------------------------------------------------------------------------
cask "font-jetbrains-mono-nerd-font"
cask "font-symbols-only-nerd-font"

# --- Mac App Store (sign in to the App Store first; `brew bundle` installs these through mas) -------------
mas "Bear", id: 1091189122
mas "DaisyDisk", id: 411643860
mas "Day One", id: 1055511498
mas "Drafts", id: 1435957248
mas "Dropover", id: 1355679052
mas "Framous", id: 6636520519
mas "GarageBand", id: 682658836
mas "iMovie", id: 408981434
mas "Keynote", id: 361285480
mas "Microsoft OneNote", id: 784801555
mas "Numbers", id: 361304891
mas "oto", id: 6749171372
mas "Pages", id: 361309726
mas "Snippety", id: 1530751461
mas "Streaks", id: 963034692
mas "Things", id: 904280696
mas "UpNote", id: 1398373917
mas "Xcode", id: 497799835
# Installed here but not found by id in the App Store, so install by hand: Fudget, GCal for Google Calendar
