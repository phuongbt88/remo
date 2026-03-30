#!/bin/bash
#
# Social Listening Health Check
# Checks backend health, database connectivity, and system resources
#
# Exit codes:
#   0 - All checks passed
#   1 - Some checks failed
#   2 - Critical failures
#

# Configuration
BACKEND_URL="${BACKEND_URL:-http://localhost:5000}"
DB_PATH="/root/.openclaw/workspace/social-listening/data/social_listening.db"
LOG_DIR="/var/log/social-listening"
HEALTH_LOG="$LOG_DIR/health.log"

# Thresholds
MAX_CPU_PERCENT=80
MAX_MEMORY_PERCENT=85
MIN_DISK_SPACE_GB=5

# Colors for output
RED='\033[0;31m'
YELLOW='\033[1;33m'
GREEN='\033[0;32m'
NC='\033[0m' # No Color

# Track overall status
OVERALL_STATUS=0
WARNINGS=()
FAILURES=()

# Ensure log directory exists
mkdir -p "$LOG_DIR"

echo "================================"
echo "Social Listening Health Check"
echo "Time: $(date '+%Y-%m-%d %H:%M:%S')"
echo "================================"
echo ""

# Function to log health status
log_health() {
    echo "[$(date '+%Y-%m-%d %H:%M:%S')] $1" >> "$HEALTH_LOG"
}

# ============================================
# 1. Backend Health Check
# ============================================
echo "--- Backend Health ---"

check_backend() {
    # Try to reach the health endpoint
    RESPONSE=$(curl -s -o /dev/null -w "%{http_code}" --connect-timeout 5 "$BACKEND_URL/api/health" 2>/dev/null)
    
    if [ "$RESPONSE" -eq 200 ]; then
        echo -e "${GREEN}✓ Backend is healthy (HTTP $RESPONSE)${NC}"
        return 0
    elif [ "$RESPONSE" -eq 000 ]; then
        echo -e "${RED}✗ Backend not responding${NC}"
        FAILURES+=("Backend not responding")
        return 2
    else
        echo -e "${RED}✗ Backend returned HTTP $RESPONSE${NC}"
        FAILURES+=("Backend HTTP $RESPONSE")
        return 2
    fi
}

check_backend
BACKEND_RESULT=$?
if [ $BACKEND_RESULT -gt $OVERALL_STATUS ]; then
    OVERALL_STATUS=$BACKEND_RESULT
fi
echo ""

# ============================================
# 2. Database Connectivity Check
# ============================================
echo "--- Database Connectivity ---"

check_database() {
    if [ ! -f "$DB_PATH" ]; then
        echo -e "${RED}✗ Database file not found: $DB_PATH${NC}"
        FAILURES+=("Database file missing")
        return 2
    fi
    
    # Check if database is readable
    if [ ! -r "$DB_PATH" ]; then
        echo -e "${RED}✗ Database file not readable${NC}"
        FAILURES+=("Database not readable")
        return 2
    fi
    
    # Try to query database
    DB_CHECK=$(sqlite3 "$DB_PATH" "SELECT COUNT(*) FROM mentions;" 2>&1)
    DB_EXIT=$?
    
    if [ $DB_EXIT -eq 0 ]; then
        echo -e "${GREEN}✓ Database connected (mentions: $DB_CHECK records)${NC}"
        return 0
    else
        echo -e "${RED}✗ Database query failed: $DB_CHECK${NC}"
        FAILURES+=("Database query error")
        return 2
    fi
}

check_database
DB_RESULT=$?
if [ $DB_RESULT -gt $OVERALL_STATUS ]; then
    OVERALL_STATUS=$DB_RESULT
fi
echo ""

# ============================================
# 3. Disk Space Check
# ============================================
echo "--- Disk Space ---"

check_disk_space() {
    # Get disk usage for the partition containing the project
    DISK_INFO=$(df -BG /root/.openclaw/workspace | tail -1)
    DISK_USED=$(echo "$DISK_INFO" | awk '{print $3}' | sed 's/G//')
    DISK_AVAILABLE=$(echo "$DISK_INFO" | awk '{print $4}' | sed 's/G//')
    DISK_PERCENT=$(echo "$DISK_INFO" | awk '{print $5}' | sed 's/%//')
    
    if [ "$DISK_AVAILABLE" -lt "$MIN_DISK_SPACE_GB" ]; then
        echo -e "${RED}✗ Low disk space: ${DISK_AVAILABLE}GB available (threshold: ${MIN_DISK_SPACE_GB}GB)${NC}"
        FAILURES+=("Low disk space: ${DISK_AVAILABLE}GB")
        return 2
    elif [ "$DISK_PERCENT" -gt 90 ]; then
        echo -e "${YELLOW}⚠ Disk usage high: ${DISK_PERCENT}% (${DISK_AVAILABLE}GB free)${NC}"
        WARNINGS+=("Disk usage ${DISK_PERCENT}%")
        return 1
    else
        echo -e "${GREEN}✓ Disk space OK: ${DISK_AVAILABLE}GB available (${DISK_PERCENT}% used)${NC}"
        return 0
    fi
}

check_disk_space
DISK_RESULT=$?
if [ $DISK_RESULT -gt $OVERALL_STATUS ]; then
    OVERALL_STATUS=$DISK_RESULT
fi
echo ""

# ============================================
# 4. Log File Check
# ============================================
echo "--- Log Files ---"

check_logs() {
    if [ ! -d "$LOG_DIR" ]; then
        echo -e "${YELLOW}⚠ Log directory not created${NC}"
        mkdir -p "$LOG_DIR"
        WARNINGS+=("Log directory created")
        return 1
    fi
    
    # Check for error log
    ERROR_LOG="$LOG_DIR/errors.log"
    if [ -f "$ERROR_LOG" ]; then
        ERROR_COUNT=$(wc -l < "$ERROR_LOG")
        if [ "$ERROR_COUNT" -gt 10 ]; then
            echo -e "${YELLOW}⚠ Recent errors logged: $ERROR_COUNT entries${NC}"
            WARNINGS+=("$ERROR_COUNT errors logged")
        else
            echo -e "${GREEN}✓ Error log OK ($ERROR_COUNT entries)${NC}"
        fi
    else
        echo -e "${GREEN}✓ No error log file (no errors recorded)${NC}"
    fi
    
    # Check app log size
    APP_LOG="$LOG_DIR/app.log"
    if [ -f "$APP_LOG" ]; then
        LOG_SIZE=$(du -h "$APP_LOG" | cut -f1)
        echo "   App log size: $LOG_SIZE"
    fi
    
    return 0
}

check_logs
LOG_RESULT=$?
if [ $LOG_RESULT -gt $OVERALL_STATUS ]; then
    OVERALL_STATUS=$LOG_RESULT
fi
echo ""

# ============================================
# 5. Process Check (if running as service)
# ============================================
echo "--- Process Status ---"

check_process() {
    # Check if social-listening backend is running
    PROCESS_COUNT=$(pgrep -f "social-listening/backend/app.py" | wc -l)
    
    if [ "$PROCESS_COUNT" -gt 0 ]; then
        echo -e "${GREEN}✓ Backend process running (PIDs: $(pgrep -f 'social-listening/backend/app.py' | tr '\n' ' '))${NC}"
        return 0
    else
        # Might be running under different name or in container
        FLASK_PROCESS=$(pgrep -f "flask\|gunicorn\|uvicorn" | wc -l)
        if [ "$FLASK_PROCESS" -gt 0 ]; then
            echo -e "${GREEN}✓ Flask/Python process running${NC}"
            return 0
        fi
        echo -e "${YELLOW}⚠ No backend process detected${NC}"
        WARNINGS+=("No backend process")
        return 1
    fi
}

check_process
PROCESS_RESULT=$?
if [ $PROCESS_RESULT -gt $OVERALL_STATUS ]; then
    OVERALL_STATUS=$PROCESS_RESULT
fi
echo ""

# ============================================
# 6. API Endpoints Check
# ============================================
echo "--- API Endpoints ---"

check_endpoints() {
    ENDPOINTS=(
        "/api/health"
        "/api/entities"
        "/api/analytics/overview"
    )
    
    FAILED_ENDPOINTS=()
    
    for endpoint in "${ENDPOINTS[@]}"; do
        RESP=$(curl -s -o /dev/null -w "%{http_code}" --connect-timeout 5 "$BACKEND_URL$endpoint" 2>/dev/null)
        if [ "$RESP" -eq 200 ]; then
            echo -e "${GREEN}✓ $endpoint${NC}"
        else
            FAILED_ENDPOINTS+=("$endpoint (HTTP $RESP)")
            echo -e "${RED}✗ $endpoint (HTTP $RESP)${NC}"
        fi
    done
    
    if [ ${#FAILED_ENDPOINTS[@]} -gt 0 ]; then
        FAILURES+=("Endpoint failures: ${FAILED_ENDPOINTS[*]}")
        return 2
    fi
    return 0
}

check_endpoints
ENDPOINT_RESULT=$?
if [ $ENDPOINT_RESULT -gt $OVERALL_STATUS ]; then
    OVERALL_STATUS=$ENDPOINT_RESULT
fi
echo ""

# ============================================
# Summary
# ============================================
echo "================================"
echo "Health Check Summary"
echo "================================"

if [ ${#FAILURES[@]} -gt 0 ]; then
    echo -e "${RED}FAILURES:${NC}"
    for failure in "${FAILURES[@]}"; do
        echo -e "  ${RED}- $failure${NC}"
    done
fi

if [ ${#WARNINGS[@]} -gt 0 ]; then
    echo -e "${YELLOW}WARNINGS:${NC}"
    for warning in "${WARNINGS[@]}"; do
        echo -e "  ${YELLOW}- $warning${NC}"
    done
fi

if [ $OVERALL_STATUS -eq 0 ]; then
    echo -e "${GREEN}STATUS: HEALTHY${NC}"
    log_health "Health check PASSED - All systems operational"
elif [ $OVERALL_STATUS -eq 1 ]; then
    echo -e "${YELLOW}STATUS: DEGRADED${NC}"
    log_health "Health check WARNING - ${WARNINGS[*]}"
else
    echo -e "${RED}STATUS: UNHEALTHY${NC}"
    log_health "Health check FAILED - ${FAILURES[*]}"
fi

echo "================================"
echo ""

exit $OVERALL_STATUS