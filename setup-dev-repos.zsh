#!/usr/bin/env zsh

# setup-dev-repos.zsh
# Clones the git repos under ~/dev that other tooling depends on (listed in
# dev-repos.txt) and wires editable `uv tool` installs for entries marked uv-tool.
# Safe to re-run.

set -euo pipefail

log_info() {
    echo "[INFO] $*"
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

SCRIPT_NAME="$(basename "$0")"
LIST_FILE="${DEV_REPOS_LIST:-${0:A:h}/dev-repos.txt}"
VERBOSE=false
DRY_RUN=false
PULL_EXISTING=false
SKIP_TOOLS=false

log_verbose() {
    if [[ "$VERBOSE" == true ]]; then
        echo "[VERBOSE] $*"
    fi
}

show_help() {
    cat << HELP
Usage: ${SCRIPT_NAME} [OPTIONS]

Clones the git repos under ~/dev that other tooling depends on, as listed in
dev-repos.txt, and runs \`uv tool install --editable\` for entries marked uv-tool.
Safe to re-run: existing clones and installed tools are left as is.

Sign in first:  gh auth login

List file format (one repo per line, # comments allowed):
  owner/repo  ~/dev/relative/path  [uv-tool]

Options:
  --list FILE    Read repos from FILE (default: dev-repos.txt next to this script,
                 or \$DEV_REPOS_LIST)
  --pull         Fast-forward existing clean clones (dirty or untracked-branch clones are skipped)
  --skip-tools   Do not run uv tool installs
  --dry-run      Preview actions without cloning or installing
  -v, --verbose  Verbose output
  -h, --help     Show this help message

Exit codes:
  0 - Success
  1 - Invalid argument, bad list file, or a path that exists but is not a clone
  2 - Missing dependency (git, gh) or gh not signed in
  3 - Clone or pull failed
  4 - uv tool install failed
HELP
}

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
        --skip-tools)
            SKIP_TOOLS=true
            shift
            ;;
        --list)
            if [[ $# -lt 2 || -z "${2:-}" ]]; then
                log_error "--list requires a file path"
                exit 1
            fi
            LIST_FILE="$2"
            shift 2
            ;;
        *)
            log_error "Unknown option: $1"
            echo "Use --help for usage information"
            exit 1
            ;;
    esac
done

LIST_FILE="${LIST_FILE/#\~/$HOME}"

if [[ ! -f "$LIST_FILE" ]]; then
    log_error "List file not found: $LIST_FILE"
    exit 1
fi

if ! command -v git >/dev/null 2>&1; then
    log_error "git is required but not installed"
    exit 2
fi

if ! command -v gh >/dev/null 2>&1; then
    log_error "gh is required but not installed (brew install gh), then run: gh auth login"
    exit 2
fi

if ! gh auth status >/dev/null 2>&1; then
    log_error "gh is not signed in. Run: gh auth login"
    exit 2
fi

HAVE_UV=true
if ! command -v uv >/dev/null 2>&1; then
    HAVE_UV=false
fi

CONFLICTS=0
CLONE_FAILURES=0
TOOL_FAILURES=0
UV_WARNED=false

# Clone one repo, or pull it when --pull is given. Sets nothing; bumps the counters.
sync_repo() {
    local slug="$1" dest="$2"

    if [[ -d "$dest/.git" ]]; then
        if [[ "$PULL_EXISTING" != true ]]; then
            log_info "$dest already cloned (skipping; pass --pull to update)"
            return 0
        fi
        # Untracked files do not block a fast-forward pull, so only tracked changes count
        if [[ -n "$(git -C "$dest" status --porcelain --untracked-files=no 2>/dev/null || true)" ]]; then
            log_warning "$dest has uncommitted changes; skipping pull"
            return 0
        fi
        if ! git -C "$dest" rev-parse --abbrev-ref '@{upstream}' >/dev/null 2>&1; then
            log_warning "$dest: current branch has no upstream; skipping pull"
            return 0
        fi
        if [[ "$DRY_RUN" == true ]]; then
            log_info "[dry-run] git -C $dest pull --ff-only"
        else
            log_info "Updating $dest (git pull --ff-only)..."
            if ! git -C "$dest" pull --ff-only; then
                log_error "Failed to update $dest"
                CLONE_FAILURES=$((CLONE_FAILURES + 1))
            fi
        fi
        return 0
    fi

    if [[ -e "$dest" ]]; then
        log_error "$dest exists and is not a git repository; move or remove it first"
        CONFLICTS=$((CONFLICTS + 1))
        return 1
    fi

    if [[ "$DRY_RUN" == true ]]; then
        log_info "[dry-run] gh repo clone $slug $dest"
        return 0
    fi

    log_info "Cloning $slug into $dest..."
    mkdir -p "${dest:h}"
    if ! gh repo clone "$slug" "$dest"; then
        log_error "Failed to clone $slug into $dest (check access with: gh auth status)"
        CLONE_FAILURES=$((CLONE_FAILURES + 1))
        return 1
    fi
}

# Install the clone as an editable uv tool unless a tool with that name already exists.
# The tool name is assumed to equal the last component of the clone path.
install_tool() {
    local dest="$1"
    local name="${dest:t}"

    if [[ "$SKIP_TOOLS" == true ]]; then
        log_verbose "Skipping uv tool install for $name (--skip-tools)"
        return 0
    fi
    if [[ "$HAVE_UV" != true ]]; then
        if [[ "$UV_WARNED" != true ]]; then
            log_warning "uv is not installed; skipping uv tool installs (install uv, then re-run)"
            UV_WARNED=true
        fi
        return 0
    fi
    if uv tool list 2>/dev/null | grep -q "^${name} "; then
        log_info "uv tool $name already installed (skipping)"
        return 0
    fi
    if [[ "$DRY_RUN" == true ]]; then
        log_info "[dry-run] uv tool install --editable $dest"
        return 0
    fi
    log_info "Installing uv tool $name (editable from $dest)..."
    if ! uv tool install --editable "$dest"; then
        log_error "uv tool install failed for $dest"
        TOOL_FAILURES=$((TOOL_FAILURES + 1))
    fi
}

log_verbose "List file: $LIST_FILE"

line=""
lineno=0
BAD_LIST=0
ENTRIES=()
while IFS= read -r line || [[ -n "$line" ]]; do
    lineno=$((lineno + 1))
    line="${line%%#*}"
    fields=(${=line})
    [[ ${#fields[@]} -eq 0 ]] && continue
    if [[ ${#fields[@]} -lt 2 || ${#fields[@]} -gt 3 || "${fields[1]}" != */* ]]; then
        log_error "$LIST_FILE:$lineno: expected 'owner/repo  ~/dev/path  [uv-tool]'"
        BAD_LIST=1
        continue
    fi
    if [[ ${#fields[@]} -eq 3 && "${fields[3]}" != "uv-tool" ]]; then
        log_error "$LIST_FILE:$lineno: unknown flag '${fields[3]}' (only uv-tool is supported)"
        BAD_LIST=1
        continue
    fi
    ENTRIES+=("${fields[*]}")
done < "$LIST_FILE"

if [[ "$BAD_LIST" -ne 0 ]]; then
    exit 1
fi

for entry in "${ENTRIES[@]}"; do
    fields=(${=entry})
    slug="${fields[1]}"
    dest="${fields[2]/#\~/$HOME}"
    flag="${fields[3]:-}"
    log_verbose "Entry: $slug -> $dest ${flag}"

    if sync_repo "$slug" "$dest" && [[ "$flag" == "uv-tool" ]]; then
        install_tool "$dest"
    fi
done

if [[ "$CONFLICTS" -gt 0 ]]; then
    log_error "$CONFLICTS path(s) exist but are not git clones"
    exit 1
fi
if [[ "$CLONE_FAILURES" -gt 0 ]]; then
    log_error "$CLONE_FAILURES clone or pull operation(s) failed"
    exit 3
fi
if [[ "$TOOL_FAILURES" -gt 0 ]]; then
    log_error "$TOOL_FAILURES uv tool install(s) failed"
    exit 4
fi

if [[ "$DRY_RUN" == true ]]; then
    log_success "Dry run complete (no changes were made)"
else
    log_success "Dev repos are in place"
fi
