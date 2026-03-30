#!/bin/bash
#
# Social Listening Scheduler Runner
# Runs scheduled collection for all configured platforms
#
# Usage:
#   ./scheduler-runner.sh [--hours N]
#
# Options:
#   --hours N    Collection interval in hours (default: 1)
#

set -e

# Configuration
PROJECT_DIR="/root/.openclaw/workspace/social-listening"
BACKEND_DIR="$PROJECT_DIR/backend"
LOG_FILE="/var/log/social-listening-scheduler.log"
PID_FILE="/var/run/social-listening-scheduler.pid"
DEFAULT_INTERVAL=1  # hours

# Parse arguments
INTERVAL_HOURS=$DEFAULT_INTERVAL
while [[ $# -gt 0 ]]; do
    case $1 in
        --hours)
            INTERVAL_HOURS="$2"
            shift 2
            ;;
        --help|-h)
            echo "Social Listening Scheduler Runner"
            echo "Usage: $0 [--hours N]"
            echo ""
            echo "Options:"
            echo "  --hours N    Collection interval in hours (default: $DEFAULT_INTERVAL)"
            exit 0
            ;;
        *)
            echo "Unknown option: $1"
            exit 1
            ;;
    esac
done

# Ensure log directory exists
mkdir -p "$(dirname "$LOG_FILE")"
touch "$LOG_FILE"

# Logging function
log() {
    echo "[$(date '+%Y-%m-%d %H:%M:%S')] $1" | tee -a "$LOG_FILE"
}

log "========================================"
log "Social Listening Scheduler Starting"
log "========================================"
log "Project dir: $PROJECT_DIR"
log "Interval: $INTERVAL_HOURS hours"
log "Log file: $LOG_FILE"

# Change to backend directory
cd "$BACKEND_DIR" || {
    log "ERROR: Cannot change to backend directory: $BACKEND_DIR"
    exit 1
}

# Check if Python is available
if ! command -v python3 &> /dev/null; then
    log "ERROR: python3 not found"
    exit 1
fi

# Check if scheduled_collector.py exists
if [[ ! -f "scheduled_collector.py" ]]; then
    log "ERROR: scheduled_collector.py not found in $BACKEND_DIR"
    exit 1
fi

# Write PID file
echo $$ > "$PID_FILE"
log "PID: $$"

# Cleanup function
cleanup() {
    log "Received shutdown signal, cleaning up..."
    rm -f "$PID_FILE"
    exit 0
}

trap cleanup SIGTERM SIGINT SIGQUIT

# Run the scheduler
log "Starting scheduled_collector.py with --start --hours $INTERVAL_HOURS"
log "Subsequent output will be captured by systemd..."

# Run in foreground (systemd captures stdout/stderr to log file)
exec python3 scheduled_collector.py --start --hours "$INTERVAL_HOURS"