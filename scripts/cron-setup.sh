#!/bin/bash
#
# Social Listening Monitoring Crontab Setup
# Run this script to set up monitoring cron jobs
#

SCRIPTS_DIR="/root/.openclaw/workspace/social-listening/scripts"
LOG_DIR="/var/log/social-listening"

# Create log directory if not exists
mkdir -p "$LOG_DIR"

echo "Setting up Social Listening monitoring cron jobs..."
echo ""

# Create temporary crontab file with existing jobs (if any)
crontab -l > /tmp/social-listening-cron.tmp 2>/dev/null || true

# Remove any existing social-listening monitoring jobs
grep -v "social-listening" /tmp/social-listening-cron.tmp > /tmp/social-listening-cron-clean.tmp 2>/dev/null || true

# Add monitoring jobs
cat >> /tmp/social-listening-cron-clean.tmp << 'EOF'

# Social Listening Monitoring Jobs
# Health check every 5 minutes
*/5 * * * * /root/.openclaw/workspace/social-listening/scripts/health-check.sh >> /var/log/social-listening/health-check.log 2>&1

# Error check every hour
0 * * * * /root/.openclaw/workspace/social-listening/scripts/error-check.sh >> /var/log/social-listening/error-check.log 2>&1

# Weekly log cleanup (Sunday at 2 AM)
0 2 * * 0 /usr/bin/find /var/log/social-listening -name "*.log" -mtime +30 -delete 2>/dev/null
EOF

# Install new crontab
crontab /tmp/social-listening-cron-clean.tmp

# Cleanup temp files
rm -f /tmp/social-listening-cron.tmp /tmp/social-listening-cron-clean.tmp

echo "Cron jobs installed successfully!"
echo ""
echo "Installed jobs:"
crontab -l | grep -v "^#" | grep -v "^$"
echo ""
echo "Log directory: $LOG_DIR"
echo "Health check runs: Every 5 minutes"
echo "Error check runs: Every hour"
echo "Log cleanup runs: Weekly (Sunday 2 AM)"