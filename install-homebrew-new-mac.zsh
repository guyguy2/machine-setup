#!/bin/zsh

# Mac Setup Script
# Author: Auto-generated improvement
# Version: 2.1.0
# Description: Installs Homebrew, Oh My Zsh and everything in the Brewfile (formulae, casks, App Store apps) on a new Mac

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
SKIP_CLI_TOOLS=false
SKIP_GUI_APPS=false

# Packages live in the Brewfile next to this script (taps, formulae, casks, Mac App Store apps); BREWFILE overrides it
BREWFILE="${BREWFILE:-$SCRIPT_DIR/Brewfile}"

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

# Items that failed to install, listed in the final summary
FAILED_ITEMS=()

# Progress indicator
show_progress() {
    local current=$1
    local total=$2
    local desc=$3
    local percent=$((current * 100 / total))
    echo "[PROGRESS] ($current/$total - $percent%) $desc"
}

# Help function
# Inside a function $0 is the function name, so capture the script name here
SCRIPT_NAME=$(basename "$0")

show_help() {
    cat << EOF
Mac Setup Script v2.1.0

Installs Homebrew, Oh My Zsh and every package in the Brewfile next to this script.
Failed packages are listed at the end and the exit code is 4.

Usage: ${SCRIPT_NAME} [OPTIONS]

OPTIONS:
    -h, --help              Show this help message
    -v, --verbose           Enable verbose output
    -d, --dry-run           Show what would be installed without executing
    --skip-homebrew         Skip Homebrew installation
    --skip-shell-framework  Skip Oh My Zsh installation
    --skip-cli-tools        Skip the Brewfile formulae (command line tools)
    --skip-gui-apps         Skip the Brewfile casks and Mac App Store apps

EXAMPLES:
    ${SCRIPT_NAME}                              # Install everything
    ${SCRIPT_NAME} --dry-run                    # Show what would be installed
    ${SCRIPT_NAME} --skip-gui-apps --verbose    # Skip casks and App Store apps, verbose output

EXIT CODES:
    0  Success
    1  General error
    2  Missing dependency
    3  Network error
    4  Installation failed (one or more packages did not install)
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

    log_info "Installing Homebrew..."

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

    log_info "Installing Oh My Zsh..."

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
        log_info "Restore your own ~/.zshrc from the mac-backup dotfiles afterwards (see NEWMAC.md)"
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

# Install the zsh-syntax-highlighting plugin that ~/.zshrc lists in plugins=(...)
install_zsh_plugins() {
    if [[ "$SKIP_SHELL_FRAMEWORK" == true ]]; then
        return
    fi

    local plugin_dir="${ZSH_CUSTOM:-$HOME/.oh-my-zsh/custom}/plugins/zsh-syntax-highlighting"

    if [[ -d "$plugin_dir" ]]; then
        log_verbose "zsh-syntax-highlighting is already installed"
        return
    fi

    if [[ "$DRY_RUN" == true ]]; then
        log_info "[DRY RUN] Would clone zsh-syntax-highlighting into $plugin_dir"
        return
    fi

    if [[ ! -d "$HOME/.oh-my-zsh" ]]; then
        log_warning "Oh My Zsh is not installed, skipping the zsh-syntax-highlighting plugin"
        return
    fi

    log_info "Installing the zsh-syntax-highlighting plugin..."
    if git clone --depth 1 https://github.com/zsh-users/zsh-syntax-highlighting.git "$plugin_dir"; then
        log_success "zsh-syntax-highlighting installed"
    else
        log_warning "Failed to install zsh-syntax-highlighting, continuing..."
        FAILED_ITEMS+=("zsh-syntax-highlighting (Oh My Zsh plugin)")
    fi
}

# Names of one kind of Brewfile entry: tap, formula, cask or mas (mas entries print their ids).
# Reads the file directly so a dry run works before Homebrew exists.
brewfile_names() {
    case $1 in
        tap)     grep -E '^tap '  "$BREWFILE" | sed -E 's/^tap +"([^"]+)".*/\1/' ;;
        formula) grep -E '^brew ' "$BREWFILE" | sed -E 's/^brew +"([^"]+)".*/\1/' ;;
        cask)    grep -E '^cask ' "$BREWFILE" | sed -E 's/^cask +"([^"]+)".*/\1/' ;;
        mas)     grep -E '^mas '  "$BREWFILE" | sed -E 's/.*id: *([0-9]+).*/\1/' ;;
    esac
}

# Install everything in the Brewfile with `brew bundle` and list what failed
install_packages() {
    if [[ "$SKIP_CLI_TOOLS" == true && "$SKIP_GUI_APPS" == true ]]; then
        log_verbose "Skipping all packages"
        return
    fi

    if [[ ! -f "$BREWFILE" ]]; then
        log_error "Brewfile not found: $BREWFILE"
        exit $EXIT_GENERAL_ERROR
    fi

    local -a formulae casks mas_ids taps
    formulae=("${(@f)$(brewfile_names formula)}")
    casks=("${(@f)$(brewfile_names cask)}")
    mas_ids=("${(@f)$(brewfile_names mas)}")
    taps=("${(@f)$(brewfile_names tap)}")

    # brew bundle skips entries named in these variables (space separated)
    local skip_brew="" skip_cask="" skip_mas=""
    if [[ "$SKIP_CLI_TOOLS" == true ]]; then
        skip_brew="${(j: :)formulae}"
    fi
    if [[ "$SKIP_GUI_APPS" == true ]]; then
        skip_cask="${(j: :)casks}"
        skip_mas="${(j: :)mas_ids}"
    fi

    log_info "Installing packages from $BREWFILE..."
    log_info "Brewfile: ${#taps[@]} taps, ${#formulae[@]} formulae, ${#casks[@]} casks, ${#mas_ids[@]} App Store apps"
    log_info "App Store apps need you to be signed in to the App Store first"

    if [[ "$DRY_RUN" == true ]]; then
        log_info "[DRY RUN] Would run: brew bundle install --file=$BREWFILE --no-upgrade"
        [[ "$SKIP_CLI_TOOLS" == true ]] && log_info "[DRY RUN] Skipping formulae (--skip-cli-tools)"
        [[ "$SKIP_GUI_APPS" == true ]] && log_info "[DRY RUN] Skipping casks and App Store apps (--skip-gui-apps)"
        if [[ "$VERBOSE" == true ]]; then
            local name
            for name in "${taps[@]}"; do log_verbose "tap: $name"; done
            for name in "${formulae[@]}"; do log_verbose "formula: $name"; done
            for name in "${casks[@]}"; do log_verbose "cask: $name"; done
            for name in "${mas_ids[@]}"; do log_verbose "app store id: $name"; done
        fi
        return
    fi

    local -a bundle_args=(bundle install --file="$BREWFILE" --no-upgrade)
    if [[ "$VERBOSE" == true ]]; then
        bundle_args+=(--verbose)
    fi

    local bundle_log
    bundle_log=$(mktemp)
    if HOMEBREW_BUNDLE_BREW_SKIP="$skip_brew" HOMEBREW_BUNDLE_CASK_SKIP="$skip_cask" \
        HOMEBREW_BUNDLE_MAS_SKIP="$skip_mas" brew "${bundle_args[@]}" 2>&1 | tee "$bundle_log"; then
        log_success "Package installation completed"
    else
        local failed_line
        while IFS= read -r failed_line; do
            [[ -n "$failed_line" ]] && FAILED_ITEMS+=("$failed_line")
        done < <(sed -n 's/^Installing \(.*\) has failed!$/\1/p' "$bundle_log")
        if [[ ${#FAILED_ITEMS[@]} -eq 0 ]]; then
            FAILED_ITEMS+=("brew bundle (see its output above)")
        fi
        log_warning "Some packages failed to install"
    fi
    rm -f "$bundle_log"
}

# Run cleanup and final steps
cleanup_and_finalize() {
    log_info "Running cleanup and finalization..."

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
    log_info "Mac Setup Script v2.1.0"

    # System checks
    check_system_requirements
    check_network

    if [[ "$DRY_RUN" == true ]]; then
        log_info "DRY RUN MODE - No actual installations will be performed"
    fi

    # Installation phases
    install_homebrew
    install_shell_framework
    install_zsh_plugins
    install_packages
    cleanup_and_finalize

    # Final summary
    log_info ""
    if [[ ${#FAILED_ITEMS[@]} -gt 0 ]]; then
        log_error "Installation finished, but ${#FAILED_ITEMS[@]} item(s) failed:"
        local item
        for item in "${FAILED_ITEMS[@]}"; do
            log_error "  - $item"
        done
        log_error "Fix the names in the Brewfile or install them by hand, then re-run (it is safe to repeat)."
        exit $EXIT_INSTALL_FAILED
    fi
    log_success "Installation complete!"

    if [[ "$DRY_RUN" != true ]]; then
        log_info "You can now launch applications from your Applications folder."
        log_info "Command line tools are available in your terminal."
        log_info "You may need to restart your terminal for PATH changes to take effect."
    fi
}

# Parse arguments and run main function
parse_args "$@"
main