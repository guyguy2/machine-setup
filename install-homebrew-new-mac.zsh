#!/bin/zsh

# Mac Setup Script
# Author: Auto-generated improvement
# Version: 2.0.0
# Description: Installs Homebrew and various tools/apps on a new Mac with enhanced features

set -euo pipefail  # Exit on error, undefined vars, pipe failures
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"

# Exit codes
EXIT_SUCCESS=0
EXIT_GENERAL_ERROR=1
EXIT_MISSING_DEPENDENCY=2
EXIT_NETWORK_ERROR=3
EXIT_INSTALL_FAILED=4
EXIT_DISK_SPACE_ERROR=5

# Global options
VERBOSE=false
DRY_RUN=false
SKIP_HOMEBREW=false
SKIP_SHELL_FRAMEWORK=false
SKIP_TERMINAL=false
SKIP_CLI_TOOLS=false
SKIP_GUI_APPS=false

# Package arrays organized by theme/group

# Development Tools - Core
DEV_CORE_TOOLS=("git" "gh" "node" "python" "uv" "bun")

# Development Tools - CLI Utilities
DEV_CLI_UTILS=("eza" "ripgrep" "tree" "ffmpeg" "bat" "fzf" "ast-grep" "jq" "yq" "fd" "zoxide" "sd" "dust" "parallel" "procs" "mprocs" "ncdu" "lazydocker" "lazygit" "fabric-ai" "btop" "ekphos" "yazi" "pi-coding-agent" "git-crypt" "opencode" "zellij" "macmon" "todoist-cli" "whatsapp-cli" "glow" "herdr" "mlr" "inshellisense" "scrcpy")

# Cloud Tools
CLOUD_TOOLS=()

# Development Tools - Containers
CONTAINER_TOOLS=("docker")

# Network Tools
NETWORK_TOOLS=("telnet" "tailscale")

# Terminal Applications (Homebrew Casks)
# Note: Rex (by Superlogical) is installed via install_rex_app() below because it has
# no Homebrew cask yet (`brew install rex` is the unrelated Perl rexify.org tool).
TERMINAL_APPS=("warp" "ghostty")

# Third-party Homebrew taps required before installation
BREW_TAPS=("manaflow-ai/cmux" "alielsokary/tap")

# GUI Applications - Development
DEV_GUI_APPS=("visual-studio-code" "docker-desktop" "jetbrains-toolbox" "claude" "claude-code@latest" "gcloud-cli" "cmux" "antigravity-cli")

# GUI Applications - Productivity
PRODUCTIVITY_APPS=("todoist-app" "dropbox" "macwhisper" "iina" "microsoft-onenote" "localsend" "mole" "antigravity" "bettercmdtab" "caskhub" "handy" "bramble" "bentobox")

# GUI Applications - Communication
COMMUNICATION_APPS=("whatsapp" "zoom" "google-chrome" "googleworkspace-cli")

# Legacy arrays for backward compatibility (combined from groups)
CLI_TOOLS=("${DEV_CORE_TOOLS[@]}" "${DEV_CLI_UTILS[@]}" "${CLOUD_TOOLS[@]}" "${CONTAINER_TOOLS[@]}" "${NETWORK_TOOLS[@]}")
GUI_APPS=("${DEV_GUI_APPS[@]}" "${PRODUCTIVITY_APPS[@]}" "${COMMUNICATION_APPS[@]}")

# Minimum disk space required (in GB)
MIN_DISK_SPACE_GB=5

# Logging functions
log_info() {
    echo "[INFO] $*"
}

log_verbose() {
    if [[ "$VERBOSE" == true ]]; then
        echo "[VERBOSE] $*"
    fi
}

log_error() {
    echo "[ERROR] $*" >&2
}

log_warning() {
    echo "[WARNING] $*" >&2
}

log_success() {
    echo "[SUCCESS] $*"
}

# Progress indicator
show_progress() {
    local current=$1
    local total=$2
    local desc=$3
    local percent=$((current * 100 / total))
    echo "[PROGRESS] ($current/$total - $percent%) $desc"
}

# Help function
show_help() {
    cat << EOF
Mac Setup Script v2.0.0

Usage: $0 [OPTIONS]

OPTIONS:
    -h, --help              Show this help message
    -v, --verbose           Enable verbose output
    -d, --dry-run           Show what would be installed without executing
    --skip-homebrew         Skip Homebrew installation
    --skip-shell-framework  Skip Oh My Zsh installation
    --skip-terminal         Skip terminal applications (Warp, Ghostty, Rex)
    --skip-cli-tools        Skip command line tools
    --skip-gui-apps         Skip GUI applications

EXAMPLES:
    $0                              # Install everything
    $0 --dry-run                    # Show what would be installed
    $0 --skip-gui-apps --verbose    # Skip GUI apps with verbose output

EXIT CODES:
    0  Success
    1  General error
    2  Missing dependency
    3  Network error
    4  Installation failed
    5  Insufficient disk space
EOF
}

# Check system requirements
check_system_requirements() {
    log_verbose "Checking system requirements..."

    # Check if running on macOS
    if [[ $(uname) != "Darwin" ]]; then
        log_error "This script is designed for macOS only"
        exit $EXIT_GENERAL_ERROR
    fi

    # Check available disk space
    local available_space_kb
    available_space_kb=$(df -k / | awk 'NR==2 {print $4}')
    local available_space_gb=$((available_space_kb / 1024 / 1024))

    log_verbose "Available disk space: ${available_space_gb}GB"

    if [[ $available_space_gb -lt $MIN_DISK_SPACE_GB ]]; then
        log_error "Insufficient disk space. Required: ${MIN_DISK_SPACE_GB}GB, Available: ${available_space_gb}GB"
        exit $EXIT_DISK_SPACE_ERROR
    fi

    # Check for curl
    if ! command -v curl &> /dev/null; then
        log_error "curl is required but not installed"
        exit $EXIT_MISSING_DEPENDENCY
    fi

    log_verbose "System requirements check passed"
}

# Check network connectivity
check_network() {
    log_verbose "Checking network connectivity..."

    if ! curl -s --connect-timeout 5 https://github.com > /dev/null; then
        log_error "Cannot connect to GitHub. Please check your internet connection."
        exit $EXIT_NETWORK_ERROR
    fi

    log_verbose "Network connectivity confirmed"
}

# Install Homebrew
install_homebrew() {
    if [[ "$SKIP_HOMEBREW" == true ]]; then
        log_verbose "Skipping Homebrew installation"
        return
    fi

    log_info "🍺 Installing Homebrew..."

    # Check if Homebrew is already installed
    if command -v brew &> /dev/null; then
        log_success "Homebrew is already installed"
        return
    fi

    if [[ "$DRY_RUN" == true ]]; then
        log_info "[DRY RUN] Would install Homebrew"
        return
    fi

    # Install Homebrew
    log_verbose "Downloading and installing Homebrew..."
    if ! /bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"; then
        log_error "Failed to install Homebrew"
        exit $EXIT_INSTALL_FAILED
    fi

    # Add Homebrew to PATH
    local brew_path
    if [[ $(uname -m) == "arm64" ]]; then
        brew_path="/opt/homebrew/bin/brew"
    else
        brew_path="/usr/local/bin/brew"
    fi

    if [[ -x "$brew_path" ]]; then
        local shellenv_line="eval \"\$($brew_path shellenv)\""
        touch "$HOME/.zprofile"
        if ! grep -qxF "$shellenv_line" "$HOME/.zprofile" 2>/dev/null; then
            echo "$shellenv_line" >> "$HOME/.zprofile"
        fi
        eval "$($brew_path shellenv)"
        log_success "Homebrew installed and configured successfully"
    else
        log_error "Homebrew installation failed - executable not found"
        exit $EXIT_INSTALL_FAILED
    fi
}

# Install Oh My Zsh
install_oh_my_zsh() {
    if [[ "$SKIP_SHELL_FRAMEWORK" == true ]]; then
        log_verbose "Skipping Oh My Zsh installation"
        return
    fi

    log_info "💻 Installing Oh My Zsh..."

    # Check if Oh My Zsh is already installed
    if [[ -d "$HOME/.oh-my-zsh" ]]; then
        log_success "Oh My Zsh is already installed"
        return
    fi

    if [[ "$DRY_RUN" == true ]]; then
        log_info "[DRY RUN] Would install Oh My Zsh"
        return
    fi

    # Install Oh My Zsh
    log_verbose "Downloading and installing Oh My Zsh..."

    # Download and run the installer in unattended mode
    if ! sh -c "$(curl -fsSL https://raw.githubusercontent.com/ohmyzsh/ohmyzsh/master/tools/install.sh)" "" --unattended; then
        log_error "Failed to install Oh My Zsh"
        exit $EXIT_INSTALL_FAILED
    fi

    # Verify installation
    if [[ -d "$HOME/.oh-my-zsh" ]]; then
        log_success "Oh My Zsh installed successfully"
        log_info "You can customize your Oh My Zsh configuration in ~/.zshrc"

        # Copy custom .zshrc if it exists alongside this script
        if [[ -f "$SCRIPT_DIR/.zshrc" ]]; then
            log_info "Found .zshrc in $SCRIPT_DIR, copying to home directory..."

            if [[ "$DRY_RUN" == true ]]; then
                log_info "[DRY RUN] Would back up ~/.zshrc (if present) and copy $SCRIPT_DIR/.zshrc to ~/.zshrc"
            else
                if [[ -f "$HOME/.zshrc" ]]; then
                    local zshrc_backup="$HOME/.zshrc.backup.$(date +%Y%m%d-%H%M%S)"
                    log_verbose "Backing up existing ~/.zshrc to $zshrc_backup"
                    cp "$HOME/.zshrc" "$zshrc_backup"
                fi
                log_verbose "Copying $SCRIPT_DIR/.zshrc to $HOME/.zshrc"
                if cp "$SCRIPT_DIR/.zshrc" "$HOME/.zshrc"; then
                    log_success "Custom .zshrc copied successfully"
                else
                    log_warning "Failed to copy .zshrc, you may need to do this manually"
                fi
            fi
        else
            log_verbose "No .zshrc found in $SCRIPT_DIR, skipping custom configuration"
        fi
    else
        log_error "Oh My Zsh installation failed - directory not found"
        exit $EXIT_INSTALL_FAILED
    fi
}

# Install shell framework (Oh My Zsh)
install_shell_framework() {
    if [[ "$SKIP_SHELL_FRAMEWORK" == true ]]; then
        log_verbose "Skipping shell framework installation"
        return
    fi

    install_oh_my_zsh
}

# Install terminal applications
install_terminal_apps() {
    if [[ "$SKIP_TERMINAL" == true ]]; then
        log_verbose "Skipping terminal applications"
        return
    fi

    log_info "🚀 Installing terminal applications..."

    local total=${#TERMINAL_APPS[@]}
    local current=0

    for app in "${TERMINAL_APPS[@]}"; do
        current=$((current + 1))
        show_progress $current $total "Installing $app"

        if [[ "$DRY_RUN" == true ]]; then
            log_info "[DRY RUN] Would install terminal app: $app"
            continue
        fi

        log_verbose "Installing $app..."
        if ! brew install --cask "$app"; then
            log_warning "Failed to install $app, continuing..."
            continue
        fi

        # Verify installation
        if brew list --cask | grep -q "^$app$"; then
            log_verbose "$app installed successfully"
        else
            log_warning "$app installation could not be verified"
        fi
    done

    # Install Rex (Superlogical) via direct DMG — no Homebrew cask exists yet
    install_rex_app

    log_success "Terminal applications installation completed"
}

# Install Rex terminal app (Superlogical) directly from official DMG
# https://www.superlogical.com
install_rex_app() {
    if [[ -d "/Applications/Rex.app" ]]; then
        log_success "Rex is already installed (/Applications/Rex.app)"
        return
    fi

    local arch
    if [[ $(uname -m) == "arm64" ]]; then
        arch="arm64"
    else
        arch="x86_64"
    fi

    local appcast_url="https://blob.superlogical.com/public/rex-app/preview-${arch}/appcast.xml"
    local fallback_dmg_url="https://blob.superlogical.com/download/rex-app/preview/latest.dmg"

    if [[ "$DRY_RUN" == true ]]; then
        log_info "[DRY RUN] Would install terminal app: Rex (direct DMG from Superlogical, arch: $arch)"
        return
    fi

    log_info "Installing Rex (direct DMG, arch: $arch)..."

    # Resolve latest architecture-specific DMG from Sparkle appcast, falling back to latest.dmg
    local dmg_url=""
    dmg_url="$(curl -fsSL "$appcast_url" 2>/dev/null | grep -oE 'url="https://[^"]+\.dmg"' | head -n 1 | sed -E 's/^url="(.*)"$/\1/' || true)"
    if [[ -z "$dmg_url" ]]; then
        log_verbose "Could not parse Rex appcast, falling back to $fallback_dmg_url"
        dmg_url="$fallback_dmg_url"
    fi

    local tmp_dir mount_dir dmg_path
    tmp_dir=$(mktemp -d)
    mount_dir="$tmp_dir/mount"
    dmg_path="$tmp_dir/Rex.dmg"
    mkdir -p "$mount_dir"

    log_verbose "Downloading Rex from $dmg_url..."
    if ! curl -fsSL "$dmg_url" -o "$dmg_path"; then
        log_warning "Failed to download Rex DMG, continuing..."
        rm -rf "$tmp_dir"
        return
    fi

    log_verbose "Mounting Rex DMG..."
    if ! hdiutil attach "$dmg_path" -mountpoint "$mount_dir" -nobrowse -quiet; then
        log_warning "Failed to mount Rex DMG, continuing..."
        rm -rf "$tmp_dir"
        return
    fi

    if [[ -d "$mount_dir/Rex.app" ]]; then
        log_verbose "Copying Rex.app to /Applications/Rex.app..."
        if cp -R "$mount_dir/Rex.app" "/Applications/Rex.app"; then
            log_success "Rex installed successfully to /Applications/Rex.app"
        else
            log_warning "Failed to copy Rex.app to /Applications, continuing..."
        fi
    else
        log_warning "Rex.app not found inside mounted DMG, continuing..."
    fi

    hdiutil detach "$mount_dir" -quiet 2>/dev/null || true
    rm -rf "$tmp_dir"
}

# Install command line tools
# Note: Homebrew installs the latest stable version by default
install_cli_tools() {
    if [[ "$SKIP_CLI_TOOLS" == true ]]; then
        log_verbose "Skipping command line tools"
        return
    fi

    log_info "🛠️ Installing command line tools (latest versions)..."
    log_verbose "Package groups: Development Core, CLI Utilities, Cloud Tools, Containers, Network Tools"

    local total=${#CLI_TOOLS[@]}
    local current=0

    for tool in "${CLI_TOOLS[@]}"; do
        current=$((current + 1))
        show_progress $current $total "Installing $tool"

        if [[ "$DRY_RUN" == true ]]; then
            log_info "[DRY RUN] Would install CLI tool: $tool"
            continue
        fi

        log_verbose "Installing latest version of $tool..."
        if ! brew install "$tool"; then
            log_warning "Failed to install $tool, continuing..."
            continue
        fi

        # Verify installation
        if brew list | grep -q "^$tool$"; then
            log_verbose "$tool installed successfully"
        else
            log_warning "$tool installation could not be verified"
        fi
    done

    log_success "Command line tools installation completed"
}

# Add third-party Homebrew taps
setup_taps() {
    if [[ "$SKIP_GUI_APPS" == true ]]; then
        log_verbose "Skipping taps (GUI apps skipped)"
        return
    fi

    log_info "Adding Homebrew taps..."

    for tap in "${BREW_TAPS[@]}"; do
        if [[ "$DRY_RUN" == true ]]; then
            log_info "[DRY RUN] Would tap: $tap"
            continue
        fi

        log_verbose "Tapping $tap..."
        if ! brew tap "$tap"; then
            log_warning "Failed to tap $tap, continuing..."
        fi
    done
}

# Install GUI applications
# Note: Homebrew Cask installs the latest stable version by default
install_gui_apps() {
    if [[ "$SKIP_GUI_APPS" == true ]]; then
        log_verbose "Skipping GUI applications"
        return
    fi

    log_info "📱 Installing GUI applications (latest versions)..."
    log_verbose "Package groups: Development, Productivity, Communication"

    local total=${#GUI_APPS[@]}
    local current=0

    for app in "${GUI_APPS[@]}"; do
        current=$((current + 1))
        show_progress $current $total "Installing $app"

        if [[ "$DRY_RUN" == true ]]; then
            log_info "[DRY RUN] Would install GUI app: $app"
            continue
        fi

        log_verbose "Installing latest version of $app..."
        if ! brew install --cask "$app"; then
            log_warning "Failed to install $app, continuing..."
            continue
        fi

        # Verify installation
        if brew list --cask | grep -q "^$app$"; then
            log_verbose "$app installed successfully"
        else
            log_warning "$app installation could not be verified"
        fi
    done

    log_success "GUI applications installation completed"
}

# Install tools not available via Homebrew
install_extra_tools() {
    if [[ "$SKIP_CLI_TOOLS" == true ]]; then
        log_verbose "Skipping extra tools"
        return
    fi

    log_info "Installing extra tools (non-Homebrew)..."

    # claude-mem - persistent cross-session memory for Claude Code
    # https://github.com/claude-mem/claude-mem
    if [[ "$DRY_RUN" == true ]]; then
        log_info "[DRY RUN] Would install claude-mem via npx claude-mem@latest install"
    else
        if ! command -v npx &> /dev/null; then
            log_warning "npx not found - skipping claude-mem (install Node.js first)"
        else
            log_verbose "Installing claude-mem..."
            if npx claude-mem@latest install; then
                log_verbose "claude-mem installed successfully"
            else
                log_warning "Failed to install claude-mem, continuing..."
            fi
        fi
    fi

    log_success "Extra tools installation completed"
}

# Run cleanup and final steps
cleanup_and_finalize() {
    log_info "🧹 Running cleanup and finalization..."

    if [[ "$DRY_RUN" == true ]]; then
        log_info "[DRY RUN] Would run brew cleanup"
        return
    fi

    # Clean up Homebrew caches
    log_verbose "Cleaning up Homebrew caches..."
    brew cleanup || log_warning "Homebrew cleanup failed"

    # Update Homebrew
    log_verbose "Updating Homebrew..."
    brew update || log_warning "Homebrew update failed"

    log_success "Cleanup and finalization completed"
}

# Parse command line arguments
parse_args() {
    while [[ $# -gt 0 ]]; do
        case $1 in
            -h|--help)
                show_help
                exit $EXIT_SUCCESS
                ;;
            -v|--verbose)
                VERBOSE=true
                shift
                ;;
            -d|--dry-run)
                DRY_RUN=true
                shift
                ;;
            --skip-homebrew)
                SKIP_HOMEBREW=true
                shift
                ;;
            --skip-shell-framework)
                SKIP_SHELL_FRAMEWORK=true
                shift
                ;;
            --skip-terminal)
                SKIP_TERMINAL=true
                shift
                ;;
            --skip-cli-tools)
                SKIP_CLI_TOOLS=true
                shift
                ;;
            --skip-gui-apps)
                SKIP_GUI_APPS=true
                shift
                ;;
            *)
                log_error "Unknown option: $1"
                show_help
                exit $EXIT_GENERAL_ERROR
                ;;
        esac
    done
}

# Main function
main() {
    log_info "Mac Setup Script v2.0.0"

    # System checks
    check_system_requirements
    check_network

    if [[ "$DRY_RUN" == true ]]; then
        log_info "🔍 DRY RUN MODE - No actual installations will be performed"
    fi

    # Installation phases
    install_homebrew
    install_shell_framework
    install_terminal_apps
    install_cli_tools
    install_extra_tools
    setup_taps
    install_gui_apps
    cleanup_and_finalize

    # Final summary
    log_info ""
    log_success "🎉 Installation complete!"

    if [[ "$DRY_RUN" != true ]]; then
        log_info "You can now launch applications from your Applications folder."
        log_info "Command line tools are available in your terminal."
        log_info "You may need to restart your terminal for PATH changes to take effect."
    fi
}

# Parse arguments and run main function
parse_args "$@"
main