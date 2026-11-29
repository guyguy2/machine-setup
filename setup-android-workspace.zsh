#!/usr/bin/env zsh

# setup-android-workspace.zsh
# Bootstraps the Android workspace framework (~/dev/android) on a fresh or existing Mac
# by cloning the core hub repos from GitHub, creating the workspace directory layout,
# and running android-hub/bootstrap.sh.

set -euo pipefail

# Logging functions
log_info() {
    echo "[INFO] $*"
}

log_error() {
    echo "[ERROR] $*" >&2
}

log_success() {
    echo "[SUCCESS] $*"
}

log_warning() {
    echo "[WARNING] $*" >&2
}

# Defaults (repo URLs can be overridden via env vars for testing or custom forks)
SCRIPT_NAME="$(basename "$0")"
WORKSPACE_DIR="${HOME}/dev/android"
ANDROID_HUB_REPO="${ANDROID_HUB_REPO:-https://github.com/guyguy2/android-hub.git}"
ANDROID_CICD_REPO="${ANDROID_CICD_REPO:-https://github.com/guyguy2/android-cicd.git}"
VERBOSE=false
DRY_RUN=false
PULL_EXISTING=false
SKIP_CICD=false

show_help() {
    cat << EOF
Usage: ${SCRIPT_NAME} [OPTIONS]

Bootstraps the Android workspace structure and shared framework on a new or
existing Mac. Individual app repos live on GitHub and are cloned separately
into prod/, games/, wip/, or prototypes/ as needed.

What this sets up:
  1. Workspace directory layout under ~/dev/android (or --dir):
       prod/, wip/, games/, prototypes/
  2. Clones the core framework repos from GitHub (skips if already present):
       - android-hub/  (shared skills, AGENTS.md, README.md, scripts/, tools/kanban)
       - cicd/         (local CI/CD scripts, workspace state, Rex pipeline)
  3. Writes .agents/skills.json if missing (registers root + cicd skill paths)
  4. Runs android-hub/bootstrap.sh to wire workspace symlinks (.agents/skills,
     .claude/skills, AGENTS.md, CLAUDE.md, README.md, STATE.md, scripts/,
     tools/, ~/.local/bin/kanban) and sync skills into any cloned sub-repos.

Options:
  -d, --dir DIR         Target workspace directory (default: ~/dev/android)
  --pull                Fast-forward pull existing android-hub/ and cicd/ clones
  --skip-cicd           Skip cloning cicd/ (only set up android-hub/)
  --dry-run             Preview actions without modifying files or cloning repos
  -v, --verbose         Verbose output
  -h, --help            Show this help message

Examples:
  ${SCRIPT_NAME}                              # Bootstrap ~/dev/android
  ${SCRIPT_NAME} --dry-run                    # Preview actions
  ${SCRIPT_NAME} --pull                       # Update existing core clones and re-link
  ${SCRIPT_NAME} --dir ~/work/android         # Bootstrap into a custom path

After bootstrapping:
  - Clone individual app repos into prod/, games/, or wip/ as needed, then run:
      bash ~/dev/android/android-hub/bootstrap.sh
  - Restore signing keystores to ~/.config/android-cicd/keystores/ if releasing to Play.

Exit codes:
  0 - Success
  1 - General / invalid argument error
  2 - Missing dependency (git or bash)
  3 - Git clone / pull failed
  4 - Bootstrap failed

EOF
}

log_verbose() {
    if [[ "$VERBOSE" == true ]]; then
        echo "[VERBOSE] $*"
    fi
}

# Parse command-line arguments
while [[ $# -gt 0 ]]; do
    case $1 in
        -h|--help)
            show_help
            exit 0
            ;;
        -v|--verbose)
            VERBOSE=true
            shift
            ;;
        --dry-run)
            DRY_RUN=true
            shift
            ;;
        --pull)
            PULL_EXISTING=true
            shift
            ;;
        --skip-cicd)
            SKIP_CICD=true
            shift
            ;;
        -d|--dir)
            if [[ $# -lt 2 || -z "${2:-}" ]]; then
                log_error "--dir requires a directory path"
                exit 1
            fi
            WORKSPACE_DIR="$2"
            shift 2
            ;;
        *)
            log_error "Unknown option: $1"
            echo "Use --help for usage information"
            exit 1
            ;;
    esac
done

# Expand leading tilde if passed literally
WORKSPACE_DIR="${WORKSPACE_DIR/#\~/$HOME}"

# Check required dependencies
if ! command -v git >/dev/null 2>&1; then
    log_error "git is required but not installed"
    exit 2
fi

if ! command -v bash >/dev/null 2>&1; then
    log_error "bash is required but not installed"
    exit 2
fi

clone_or_update_repo() {
    local name="$1"
    local repo_url="$2"
    local dest="$WORKSPACE_DIR/$name"

    if [[ -d "$dest/.git" ]]; then
        if [[ "$PULL_EXISTING" == true ]]; then
            local dirty
            dirty="$(git -C "$dest" status --porcelain 2>/dev/null || true)"
            if [[ -n "$dirty" ]]; then
                log_warning "$name/ has uncommitted changes; skipping git pull"
                return 0
            fi
            if [[ "$DRY_RUN" == true ]]; then
                log_info "[dry-run] git -C $dest pull --ff-only"
            else
                log_info "Updating $name/ (git pull --ff-only)..."
                if ! git -C "$dest" pull --ff-only; then
                    log_error "Failed to update $name/"
                    return 3
                fi
            fi
        else
            log_info "$name/ already cloned (skipping; pass --pull to update)"
        fi
        return 0
    fi

    if [[ -e "$dest" ]]; then
        log_error "$dest exists and is not a git repository; move or remove it first"
        return 1
    fi

    if [[ "$DRY_RUN" == true ]]; then
        log_info "[dry-run] git clone $repo_url $dest"
    else
        log_info "Cloning $name/ from $repo_url..."
        if ! git clone "$repo_url" "$dest"; then
            log_error "Failed to clone $repo_url into $dest"
            return 3
        fi
    fi
}

log_info "Setting up Android workspace framework in: $WORKSPACE_DIR"
log_verbose "android-hub repo: $ANDROID_HUB_REPO"
log_verbose "android-cicd repo: $ANDROID_CICD_REPO"

# 1. Create workspace root and standard category directories
WORKSPACE_SUBDIRS=(prod wip games prototypes)
if [[ "$DRY_RUN" == true ]]; then
    log_info "[dry-run] mkdir -p $WORKSPACE_DIR/{prod,wip,games,prototypes}"
else
    mkdir -p "$WORKSPACE_DIR"
    for subdir in "${WORKSPACE_SUBDIRS[@]}"; do
        mkdir -p "$WORKSPACE_DIR/$subdir"
        log_verbose "Ensured directory: $WORKSPACE_DIR/$subdir"
    done
fi

# 2. Clone core framework repositories
clone_or_update_repo "android-hub" "$ANDROID_HUB_REPO"

if [[ "$SKIP_CICD" == false ]]; then
    clone_or_update_repo "cicd" "$ANDROID_CICD_REPO"
else
    log_verbose "Skipping cicd/ (--skip-cicd)"
fi

# 3. Ensure .agents/skills.json exists so agents discover both hub and cicd skills
SKILLS_JSON="$WORKSPACE_DIR/.agents/skills.json"
if [[ ! -f "$SKILLS_JSON" ]]; then
    if [[ "$DRY_RUN" == true ]]; then
        log_info "[dry-run] Create $SKILLS_JSON"
    else
        mkdir -p "$WORKSPACE_DIR/.agents"
        if [[ "$SKIP_CICD" == false ]]; then
            cat > "$SKILLS_JSON" << 'EOF'
{
  "entries": [
    {
      "path": ".agents/skills"
    },
    {
      "path": ".claude/skills"
    },
    {
      "path": "cicd/.agents/skills"
    }
  ]
}
EOF
        else
            cat > "$SKILLS_JSON" << 'EOF'
{
  "entries": [
    {
      "path": ".agents/skills"
    },
    {
      "path": ".claude/skills"
    }
  ]
}
EOF
        fi
        log_info "Created $SKILLS_JSON"
    fi
else
    log_verbose "$SKILLS_JSON already exists"
fi

# 4. Run android-hub/bootstrap.sh to create workspace symlinks and sync sub-repos
BOOTSTRAP_SCRIPT="$WORKSPACE_DIR/android-hub/bootstrap.sh"
if [[ "$DRY_RUN" == true ]]; then
    if [[ -f "$BOOTSTRAP_SCRIPT" ]]; then
        log_info "[dry-run] Running $BOOTSTRAP_SCRIPT --dry-run"
        bash "$BOOTSTRAP_SCRIPT" --dry-run
    else
        log_info "[dry-run] Would run $BOOTSTRAP_SCRIPT after cloning android-hub"
    fi
else
    if [[ ! -f "$BOOTSTRAP_SCRIPT" ]]; then
        log_error "Bootstrap script not found: $BOOTSTRAP_SCRIPT"
        exit 4
    fi
    log_info "Running android-hub/bootstrap.sh..."
    if ! bash "$BOOTSTRAP_SCRIPT"; then
        log_error "android-hub/bootstrap.sh failed"
        exit 4
    fi
fi

if [[ "$DRY_RUN" == true ]]; then
    log_success "Dry run complete (no changes were made)"
else
    log_success "Android workspace framework ready at $WORKSPACE_DIR"
    log_info "Next steps:"
    log_info "  - Clone individual app repos into $WORKSPACE_DIR/{prod,games,wip}/ as needed"
    log_info "  - Re-run 'bash $WORKSPACE_DIR/android-hub/bootstrap.sh' after cloning apps to link skills"
    log_info "  - Start local Kanban board (if linked): kanban serve --open"
fi

exit 0
