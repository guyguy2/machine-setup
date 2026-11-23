#!/usr/bin/env zsh

# keep-awake.zsh
# Temporarily keeps the Mac awake with the lid closed (works on battery, no display)
# using `pmset disablesleep`, then restores normal sleep behavior automatically.

set -euo pipefail

DEFAULT_MINUTES=60
DEFAULT_MIN_BATTERY=15
POLL_SECONDS=30
SCRIPT_NAME=$(basename "$0")

# Logging functions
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

# Show help message
show_help() {
    cat << EOF
Usage: $SCRIPT_NAME [OPTIONS]

Temporarily prevents this Mac from sleeping when the lid is closed, even on
battery with no external display. Uses 'pmset disablesleep', then turns it
back off when the time is up, on Ctrl-C, or when the terminal closes.

The script runs in the foreground and must stay running. It re-runs itself
with sudo once at the start so the revert later does not need a password
prompt (nobody is there to type it with the lid closed).

Options:
  -m, --minutes N       Minutes to stay awake (default: $DEFAULT_MINUTES)
  -b, --min-battery N   On battery power, turn prevention off if charge drops
                        below N percent (default: $DEFAULT_MIN_BATTERY, 0 disables)
  -f, --force           Start even if lid-closed sleep prevention is already on
      --off             Turn lid-closed sleep prevention off now and exit
      --status          Show whether sleep prevention is currently on
  -v, --verbose         Verbose output
  -h, --help            Show this help message

Examples:
  $SCRIPT_NAME                 # Stay awake for $DEFAULT_MINUTES minutes
  $SCRIPT_NAME -m 120          # Stay awake for 2 hours
  $SCRIPT_NAME -b 30           # Give up at 30% battery instead of 15%
  $SCRIPT_NAME --status        # Check current state
  $SCRIPT_NAME --off           # Recover if the script was killed (kill -9, crash)

Notes:
  - The Mac stays fully active and drains the battery quickly. Avoid putting
    it in a bag; the closed lid and covered vents can cause overheating.
  - The battery floor only applies on battery power; on AC it is ignored.
  - It refuses to start when prevention is already on (another session or a
    manual pmset), because stopping would switch it off for both. Use --force
    to take over.
  - The setting persists across reboots until turned off. If the script is
    force-killed, run '$SCRIPT_NAME --off'.

Exit codes:
  0 - Success
  1 - General error
  2 - Invalid input
EOF
}

# Parse command-line arguments
# Saved first: the loop below shifts everything away, and the sudo re-exec needs it
ORIG_ARGS=("$@")
VERBOSE=false
MINUTES=$DEFAULT_MINUTES
MIN_BATTERY=$DEFAULT_MIN_BATTERY
FORCE=false
ACTION="run"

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
        -m|--minutes)
            if [[ $# -lt 2 ]]; then
                log_error "$1 requires a value"
                exit 2
            fi
            MINUTES="$2"
            shift 2
            ;;
        -b|--min-battery)
            if [[ $# -lt 2 ]]; then
                log_error "$1 requires a value"
                exit 2
            fi
            MIN_BATTERY="$2"
            shift 2
            ;;
        -f|--force)
            FORCE=true
            shift
            ;;
        --off)
            ACTION="off"
            shift
            ;;
        --status)
            ACTION="status"
            shift
            ;;
        *)
            log_error "Unknown option: $1"
            echo "Use --help for usage information"
            exit 2
            ;;
    esac
done

# Function for verbose logging
log_verbose() {
    if [[ "$VERBOSE" == true ]]; then
        echo "[VERBOSE] $*"
    fi
}

if [[ "$(uname)" != "Darwin" ]]; then
    log_error "This script only works on macOS (requires pmset)"
    exit 1
fi

if ! [[ "$MINUTES" =~ ^[0-9]+$ ]] || (( MINUTES < 1 )); then
    log_error "Minutes must be a positive whole number, got: $MINUTES"
    exit 2
fi

if ! [[ "$MIN_BATTERY" =~ ^[0-9]+$ ]] || (( MIN_BATTERY > 100 )); then
    log_error "Minimum battery must be a whole number from 0 to 100, got: $MIN_BATTERY"
    exit 2
fi

# Prints "1" or "0"
sleep_disabled() {
    pmset -g | awk '/SleepDisabled/ {print $2}'
}

if [[ "$ACTION" == "status" ]]; then
    if [[ "$(sleep_disabled)" == "1" ]]; then
        log_info "Lid-closed sleep prevention is ON"
    else
        log_info "Lid-closed sleep prevention is OFF"
    fi
    exit 0
fi

# Returns 0 and sets BATT_PCT when running on battery power below MIN_BATTERY percent
BATT_PCT=""
battery_below_floor() {
    local out
    out=$(pmset -g batt 2>/dev/null) || return 1
    [[ "$out" == *"'Battery Power'"* ]] || return 1
    [[ "$out" =~ '([0-9]+)%' ]] || return 1
    BATT_PCT=${match[1]}
    (( BATT_PCT < MIN_BATTERY ))
}

# Pre-flight checks need no root, so a refusal happens before any password prompt
if [[ "$ACTION" == "run" ]]; then
    if [[ "$FORCE" != true && "$(sleep_disabled)" == "1" ]]; then
        log_error "Lid-closed sleep prevention is already ON (another session or a manual pmset)."
        log_error "Stopping this one would turn it off for both. Use --force to take over, or --off to clear it."
        exit 1
    fi
    if (( MIN_BATTERY > 0 )) && battery_below_floor; then
        log_error "Battery is at ${BATT_PCT}%, below the ${MIN_BATTERY}% minimum. Plug in or lower --min-battery."
        exit 1
    fi
fi

# Run as root for the whole session so the revert never needs a password
if [[ "$(id -u)" -ne 0 ]]; then
    log_verbose "Re-running with sudo"
    exec sudo -- "${0:A}" "${ORIG_ARGS[@]}"
fi

if [[ "$ACTION" == "off" ]]; then
    pmset disablesleep 0
    log_success "Lid-closed sleep prevention turned OFF"
    exit 0
fi

SLEEP_PID=""

cleanup() {
    trap - EXIT INT TERM HUP
    if [[ -n "$SLEEP_PID" ]]; then
        kill "$SLEEP_PID" 2>/dev/null || true
    fi
    pmset disablesleep 0
    log_info "Lid-closed sleep prevention turned OFF"
}

# Registered before enabling so an interrupt can never leave it on
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
trap 'exit 129' HUP

pmset disablesleep 1
END_TIME=$(date -v+"${MINUTES}"M "+%H:%M")
END_EPOCH=$(( $(date +%s) + MINUTES * 60 ))
log_success "Lid-closed sleep prevention ON for $MINUTES minute(s), until $END_TIME"
if (( MIN_BATTERY > 0 )); then
    log_info "Will turn off early if battery power drops below ${MIN_BATTERY}%"
fi
log_warning "Keep this terminal session running. Ctrl-C to stop early."

# Short background sleeps + wait so signals are handled immediately, with a
# battery check between them. The wall-clock deadline also stays correct if the
# Mac sleeps anyway, which a single long sleep would not.
while (( $(date +%s) < END_EPOCH )); do
    if (( MIN_BATTERY > 0 )) && battery_below_floor; then
        log_warning "Battery at ${BATT_PCT}%, below the ${MIN_BATTERY}% minimum. Stopping early."
        exit 0
    fi
    REMAINING=$(( END_EPOCH - $(date +%s) ))
    if (( REMAINING > POLL_SECONDS )); then
        REMAINING=$POLL_SECONDS
    fi
    sleep "$REMAINING" &
    SLEEP_PID=$!
    log_verbose "Waiting on sleep pid $SLEEP_PID for ${REMAINING}s"
    wait "$SLEEP_PID"
done
