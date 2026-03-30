#!/bin/bash
#
# Social Listening Error Checker
# Analyzes logs for errors and API failures in the last hour
#
# Exit codes:
#   0 - No errors found
#   1 - Minor errors (warnings)
#   2 - Critical errors found
#

LOG_DIR="/var/log/social-listening"
LOG_FILE="$LOG_DIR/app.log"
ERROR_LOG="$LOG_DIR/errors.log"
TIME_WINDOW="1 hour ago"

# Colors for output
RED='\033[0;31m'
YELLOW='\033[1;33m'
GREEN='\033[0;32m'
NC='\033[0m' # No Color

# Ensure log directory exists
mkdir -p "$LOG_DIR"

echo "================================"
echo "Social Listening Error Check"
echo "Time: $(date '+%Y-%m-%d %H:%M:%S')"
echo "================================"

# Check if log file exists
if [ ! -f "$LOG_FILE" ]; then
    echo -e "${YELLOW}WARNING: Log file not found at $LOG_FILE${NC}"
    echo "Status: No logs available yet"
    exit 0
fi

# Calculate threshold timestamp (1 hour ago)
THRESHOLD=$(date -d '1 hour ago' '+%Y-%m-%d %H:%M:%S')

# Count errors in the last hour
ERROR_COUNT=$(grep -c "\[ERROR\]" "$LOG_FILE" 2>/dev/null || echo "0")
WARNING_COUNT=$(grep -c "\[WARNING\]" "$LOG_FILE" 2>/dev/null || echo "0")

# Filter for last hour using awk with timestamp
RECENT_ERRORS=$(awk -v threshold="$THRESHOLD" '$1 " " $2 >= threshold' "$LOG_FILE" 2>/dev/null | grep -c "\[ERROR\]" || echo "0")
RECENT_WARNINGS=$(awk -v threshold="$THRESHOLD" '$1 " " $2 >= threshold' "$LOG_FILE" 2>/dev/null | grep -c "\[WARNING\]" || echo "0")

echo ""
echo "--- Error Summary (Last Hour) ---"
echo "Recent Errors:   $RECENT_ERRORS"
echo "Recent Warnings: $RECENT_WARNINGS"
echo ""

# Count API failures
API_FAILURES=$(grep -c "API.*failed\|API.*error\|request.*failed\|HTTP 5\|connection.*refused" "$LOG_FILE" 2>/dev/null || echo "0")
RECENT_API_FAILURES=$(awk -v threshold="$THRESHOLD" '$1 " " $2 >= threshold' "$LOG_FILE" 2>/dev/null | grep -c "API.*failed\|API.*error\|request.*failed\|HTTP 5\|connection.*refused" || echo "0")

echo "--- API Status ---"
echo "Recent API Failures: $RECENT_API_FAILURES"
echo ""

# Check for critical errors
CRITICAL_ERRORS=()

# Database connection failures
DB_ERRORS=$(awk -v threshold="$THRESHOLD" '$1 " " $2 >= threshold' "$LOG_FILE" 2>/dev/null | grep -c "database.*connection\|sqlite.*error\|db.*failed" || echo "0")
if [ "$DB_ERRORS" -gt 0 ]; then
    CRITICAL_ERRORS+=("Database connection failures: $DB_ERRORS")
fi

# Authentication failures
AUTH_ERRORS=$(awk -v threshold="$THRESHOLD" '$1 " " $2 >= threshold' "$LOG_FILE" 2>/dev/null | grep -c "authentication.*failed\|unauthorized\|invalid.*token\|401\|403" || echo "0")
if [ "$AUTH_ERRORS" -gt 0 ]; then
    CRITICAL_ERRORS+=("Authentication failures: $AUTH_ERRORS")
fi

# Rate limit errors
RATE_LIMITS=$(awk -v threshold="$THRESHOLD" '$1 " " $2 >= threshold' "$LOG_FILE" 2>/dev/null | grep -c "rate limit\|429\|quota.*exceeded" || echo "0")
if [ "$RATE_LIMITS" -gt 0 ]; then
    CRITICAL_ERRORS+=("Rate limit hits: $RATE_LIMITS")
fi

# Collection failures
COLLECTION_ERRORS=$(awk -v threshold="$THRESHOLD" '$1 " " $2 >= threshold' "$LOG_FILE" 2>/dev/null | grep -c "collection.*failed\|failed.*collect\|failed.*fetch" || echo "0")
if [ "$COLLECTION_ERRORS" -gt 0 ]; then
    CRITICAL_ERRORS+=("Collection failures: $COLLECTION_ERRORS")
fi

echo "--- Critical Errors ---"
if [ ${#CRITICAL_ERRORS[@]} -gt 0 ]; then
    for err in "${CRITICAL_ERRORS[@]}"; do
        echo -e "${RED}$err${NC}"
    done
else
    echo -e "${GREEN}No critical errors detected${NC}"
fi
echo ""

# Extract recent error samples (last 5)
echo "--- Recent Error Samples ---"
awk -v threshold="$THRESHOLD" '$1 " " $2 >= threshold' "$LOG_FILE" 2>/dev/null | grep "\[ERROR\]" | tail -5
echo ""

# Determine exit code based on findings
EXIT_CODE=0
if [ "$RECENT_ERRORS" -gt 5 ] || [ ${#CRITICAL_ERRORS[@]} -gt 0 ]; then
    echo -e "${RED}STATUS: CRITICAL - Errors detected${NC}"
    EXIT_CODE=2
elif [ "$RECENT_ERRORS" -gt 0 ] || [ "$RECENT_WARNINGS" -gt 3 ]; then
    echo -e "${YELLOW}STATUS: WARNING - Minor issues found${NC}"
    EXIT_CODE=1
else
    echo -e "${GREEN}STATUS: OK - No significant errors${NC}"
    EXIT_CODE=0
fi

# Write to error log if critical
if [ $EXIT_CODE -eq 2 ]; then
    echo "[$(date '+%Y-%m-%d %H:%M:%S')] Critical errors detected: ${CRITICAL_ERRORS[*]}" >> "$ERROR_LOG"
fi

exit $EXIT_CODE