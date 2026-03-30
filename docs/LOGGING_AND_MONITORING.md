# Logging & Monitoring Setup

## Overview

This document describes the logging and monitoring infrastructure for the Social Listening backend.

## Log Directory

All logs are stored in `/var/log/social-listening/`:

```
/var/log/social-listening/
├── app.log              # Main application log
├── errors.log           # Error-only log
├── health-check.log     # Health check script output
├── error-check.log      # Error check script output
└── health.log           # Health status history
```

## Log Rotation

Configured via `/etc/logrotate.d/social-listening`:

- **Frequency**: Daily
- **Retention**: 7 days
- **Compression**: Enabled (delayed)
- **Rotation**: Automatically creates `app.log-20260328.gz`

To manually trigger rotation:
```bash
/usr/sbin/logrotate -fv /etc/logrotate.d/social-listening
```

## Structured Logging

The backend uses structured logging via `logging_config.py`:

```python
from logging_config import init_app_logging, get_logger

# Initialize at app startup
logger = init_app_logging('social-listening')

# In modules
logger = get_logger(__name__)
logger.info("Message", extra={'user_id': 123})
```

### Log Levels

- **DEBUG**: Detailed debugging info
- **INFO**: General operational messages
- **WARNING**: Non-critical issues
- **ERROR**: Serious problems (logged to both app.log and errors.log)
- **CRITICAL**: System-breaking errors

### Log Format

```
2026-03-28 16:58:06 - INFO - [module_name] - Message content
```

## Monitoring Scripts

### 1. Health Check (`scripts/health-check.sh`)

Checks:
- Backend API health endpoint
- Database connectivity
- Disk space
- Log files status
- Backend process status
- API endpoints availability

Exit codes:
- `0`: All checks passed (HEALTHY)
- `1`: Some warnings (DEGRADED)
- `2`: Critical failures (UNHEALTHY)

Usage:
```bash
./scripts/health-check.sh
# or
./scripts/health-check.sh && echo "OK" || echo "PROBLEM"
```

### 2. Error Check (`scripts/error-check.sh`)

Analyzes logs for:
- Errors in the last hour
- Warnings in the last hour
- API failures
- Critical errors (database, auth, rate limits, collection failures)

Exit codes:
- `0`: No significant errors
- `1`: Minor errors/warnings
- `2`: Critical errors

Usage:
```bash
./scripts/error-check.sh
```

### 3. Cron Setup (`scripts/cron-setup.sh`)

Sets up monitoring cron jobs:
- Health check: Every 5 minutes
- Error check: Every hour
- Log cleanup: Weekly (Sunday 2 AM)

To install:
```bash
./scripts/cron-setup.sh
```

To view installed jobs:
```bash
crontab -l
```

## Cron Jobs

Current active jobs:

```
# Health check every 5 minutes
*/5 * * * * /root/.openclaw/workspace/social-listening/scripts/health-check.sh >> /var/log/social-listening/health-check.log 2>&1

# Error check every hour
0 * * * * /root/.openclaw/workspace/social-listening/scripts/error-check.sh >> /var/log/social-listening/error-check.log 2>&1

# Weekly log cleanup (Sunday at 2 AM)
0 2 * * 0 /usr/bin/find /var/log/social-listening -name "*.log" -mtime +30 -delete 2>/dev/null
```

## Integration with Backend

To use structured logging in `app.py`:

```python
# At the top of app.py
from logging_config import init_app_logging, get_logger

# Initialize logging
logger = init_app_logging('social-listening')

# Use throughout code
logger.info(f"Processing request from {request.remote_addr}")
logger.error(f"Failed to process: {error}", exc_info=True)
logger.warning(f"Rate limit approaching for API: {api_name}")
```

## Monitoring Workflow

1. **Health Check Cron** (every 5 min)
   - Runs health-check.sh
   - Writes to `health-check.log`
   - Exit code indicates status

2. **Error Check Cron** (hourly)
   - Runs error-check.sh
   - Analyzes recent errors
   - Alerts on critical issues

3. **Log Rotation** (daily via logrotate)
   - Compresses old logs
   - Removes logs older than 7 days

4. **Log Cleanup Cron** (weekly)
   - Removes logs older than 30 days
   - Cleanup for emergency situations

## Troubleshooting

### Check if logging is working:
```bash
tail -f /var/log/social-listening/app.log
```

### Check recent errors:
```bash
grep ERROR /var/log/social-listening/app.log | tail -20
```

### Test health check manually:
```bash
/root/.openclaw/workspace/social-listening/scripts/health-check.sh
echo "Exit code: $?"
```

### Test log rotation:
```bash
/usr/sbin/logrotate -d /etc/logrotate.d/social-listening
```

### Reinstall cron jobs:
```bash
/root/.openclaw/workspace/social-listening/scripts/cron-setup.sh
```

## Files Created

| File | Purpose |
|------|---------|
| `/var/log/social-listening/` | Log directory |
| `/etc/logrotate.d/social-listening` | Log rotation config |
| `scripts/health-check.sh` | Health monitoring script |
| `scripts/error-check.sh` | Error analysis script |
| `scripts/cron-setup.sh` | Cron job installer |
| `backend/logging_config.py` | Python logging configuration |

## Status After Setup

- ✅ Log directory created (`/var/log/social-listening/`)
- ✅ Log rotation configured (daily, 7-day retention)
- ✅ Health check script (checks backend, DB, disk space)
- ✅ Error monitoring script (analyzes logs hourly)
- ✅ Cron jobs installed (5-min health, hourly errors, weekly cleanup)
- ✅ Structured logging module created (`logging_config.py`)