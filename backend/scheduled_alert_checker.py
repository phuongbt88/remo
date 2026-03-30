#!/usr/bin/env python3
"""
Social Listening Dashboard - Scheduled Alert Checker

Runs periodic alert checks and sends notifications.

Features:
- Periodic alert rule evaluation
- Multi-channel notification dispatch
- Configurable check intervals
- Background thread execution
- Graceful shutdown

Usage:
    python scheduled_alert_checker.py --start --interval 15
    python scheduled_alert_checker.py --run
"""

import argparse
import logging
import threading
import time
from datetime import datetime
from pathlib import Path
import sys

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent))

try:
    from alerts import AlertEngine, create_default_rules
    from notifications import NotificationManager
except ImportError:
    print("Error: Could not import alert modules. Make sure alerts.py and notifications.py exist.")
    sys.exit(1)

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


class AlertScheduler:
    """
    Manages scheduled alert checking and notification.
    """
    
    def __init__(self, check_interval_minutes: int = 15):
        self.check_interval = check_interval_minutes * 60  # Convert to seconds
        self.running = False
        self._thread = None
        self.alert_engine = AlertEngine()
        self.notification_manager = NotificationManager()
        self.last_check = None
        self.stats = {
            'total_checks': 0,
            'alerts_generated': 0,
            'notifications_sent': 0,
            'errors': 0
        }
    
    def start(self):
        """Start the background scheduler."""
        if self.running:
            logger.warning("Scheduler already running")
            return
        
        self.running = True
        self._thread = threading.Thread(target=self._run_loop, daemon=True)
        self._thread.start()
        logger.info(f"Alert scheduler started (interval: {self.check_interval // 60} minutes)")
    
    def stop(self):
        """Stop the scheduler gracefully."""
        self.running = False
        if self._thread:
            self._thread.join(timeout=5)
        logger.info("Alert scheduler stopped")
    
    def _run_loop(self):
        """Main loop for periodic checking."""
        while self.running:
            try:
                self.run_check()
            except Exception as e:
                logger.error(f"Error in alert check: {e}")
                self.stats['errors'] += 1
            
            # Sleep until next check
            time.sleep(self.check_interval)
    
    def run_check(self) -> dict:
        """
        Run a single alert check cycle.
        
        Returns:
            Dict with check results
        """
        check_start = datetime.now()
        logger.info("Starting alert check...")
        
        self.stats['total_checks'] += 1
        
        # 1. Check all rules and generate alerts
        alerts = self.alert_engine.check_all_rules()
        logger.info(f"Found {len(alerts)} triggered alerts")
        
        saved_alerts = []
        for alert in alerts:
            try:
                saved = self.alert_engine.save_alert(alert)
                saved_alerts.append(saved)
                logger.info(f"Saved alert: {saved.title} (ID: {saved.id})")
            except Exception as e:
                logger.error(f"Error saving alert: {e}")
        
        self.stats['alerts_generated'] += len(saved_alerts)
        
        # 2. Send notifications for each alert
        notification_results = []
        for alert in saved_alerts:
            try:
                # Get notification channels from the associated rule
                rule = self.alert_engine.get_rule(alert.rule_id) if alert.rule_id else None
                channels = rule.notification_channels if rule else ['email']
                
                # Send notifications
                results = self.notification_manager.send_notification(alert, channels)
                notification_results.append({
                    'alert_id': alert.id,
                    'title': alert.title,
                    'channels': results
                })
                
                # Mark as sent if any channel succeeded
                if any(r.get('success', False) for r in results.values()):
                    self.stats['notifications_sent'] += 1
                    logger.info(f"Sent notification for alert {alert.id}")
                else:
                    logger.warning(f"Failed to send notification for alert {alert.id}")
                    
            except Exception as e:
                logger.error(f"Error sending notification for alert {alert.id}: {e}")
                notification_results.append({
                    'alert_id': alert.id,
                    'error': str(e)
                })
        
        # 3. Cleanup old records
        try:
            self.alert_engine.cleanup_old_cooldowns(days=7)
            self.alert_engine.cleanup_old_alerts(days=90)
        except Exception as e:
            logger.warning(f"Cleanup error: {e}")
        
        # 4. Update stats
        self.last_check = datetime.now()
        check_duration = (self.last_check - check_start).total_seconds()
        
        logger.info(f"Alert check completed in {check_duration:.2f}s")
        
        return {
            'check_time': check_start.isoformat(),
            'duration_seconds': check_duration,
            'alerts_found': len(alerts),
            'alerts_saved': len(saved_alerts),
            'notifications': notification_results,
            'total_stats': self.stats.copy()
        }
    
    def get_status(self) -> dict:
        """Get scheduler status."""
        return {
            'running': self.running,
            'check_interval_minutes': self.check_interval // 60,
            'last_check': self.last_check.isoformat() if self.last_check else None,
            'stats': self.stats.copy()
        }


# Global scheduler instance
_scheduler: AlertScheduler = None


def get_scheduler() -> AlertScheduler:
    """Get the global scheduler instance."""
    global _scheduler
    if _scheduler is None:
        _scheduler = AlertScheduler()
    return _scheduler


def start_background(interval_minutes: int = 15):
    """Start the scheduler in background thread."""
    global _scheduler
    if _scheduler is None:
        _scheduler = AlertScheduler(check_interval_minutes=interval_minutes)
    _scheduler.start()
    return _scheduler


def stop_background():
    """Stop the background scheduler."""
    global _scheduler
    if _scheduler:
        _scheduler.stop()


def run_once():
    """Run a single alert check."""
    scheduler = get_scheduler()
    result = scheduler.run_check()
    print(json.dumps(result, indent=2, default=str))
    return result


def init_default_alerts():
    """Initialize default alert rules if not exists."""
    engine = AlertEngine()
    existing_rules = engine.list_rules(active_only=False)
    
    if existing_rules:
        print(f"Found {len(existing_rules)} existing rules")
        return existing_rules
    
    print("Creating default alert rules...")
    rules = create_default_rules(engine)
    print(f"Created {len(rules)} default rules")
    return rules


if __name__ == '__main__':
    import json
    
    parser = argparse.ArgumentParser(description='Scheduled Alert Checker')
    parser.add_argument('--start', action='store_true', help='Start background scheduler')
    parser.add_argument('--stop', action='store_true', help='Stop background scheduler')
    parser.add_argument('--run', action='store_true', help='Run a single check')
    parser.add_argument('--status', action='store_true', help='Get scheduler status')
    parser.add_argument('--init', action='store_true', help='Initialize default rules')
    parser.add_argument('--interval', type=int, default=15, help='Check interval in minutes')
    parser.add_argument('--port', type=int, default=5002, help='Status API port (if running daemon)')
    
    args = parser.parse_args()
    
    if args.init:
        rules = init_default_alerts()
        for rule in rules:
            print(f"  - {rule.name} ({rule.alert_type.value})")
    
    elif args.start:
        print(f"Starting alert scheduler (interval: {args.interval} minutes)...")
        scheduler = start_background(interval_minutes=args.interval)
        print("Scheduler started. Press Ctrl+C to stop.")
        try:
            while True:
                time.sleep(1)
        except KeyboardInterrupt:
            print("\nStopping scheduler...")
            stop_background()
            print("Scheduler stopped.")
    
    elif args.stop:
        stop_background()
        print("Scheduler stopped.")
    
    elif args.run:
        result = run_once()
        print(f"\nAlert check completed:")
        print(f"  - Alerts found: {result['alerts_found']}")
        print(f"  - Alerts saved: {result['alerts_saved']}")
        print(f"  - Notifications sent: {result['notifications']}")
    
    elif args.status:
        scheduler = get_scheduler()
        status = scheduler.get_status()
        print(json.dumps(status, indent=2))
    
    else:
        parser.print_help()