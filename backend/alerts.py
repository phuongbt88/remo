#!/usr/bin/env python3
"""
Social Listening Dashboard - Alert System
Real-time alerts for brand mentions, sentiment spikes, and competitor movements.

Features:
- Threshold alerts (mentions above/below threshold)
- Sentiment spike alerts (sudden sentiment changes)
- Competitor movement alerts (competitor activity increase)
- Brand health alerts (health score drops)
- Keyword alerts (specific patterns detected)
- Configurable rules with cooldown periods
- Multi-channel notifications (Email, Telegram, Webhook)
"""

from datetime import datetime, timedelta
from typing import Dict, List, Optional, Any, Callable
from dataclasses import dataclass, field
from enum import Enum
import json
import sqlite3
from pathlib import Path
import logging
import statistics

# Import analytics functions
try:
    from analytics import (
        get_competitor_metrics,
        detect_sentiment_anomalies,
        calculate_brand_health_score,
        get_sentiment_trends
    )
    ANALYTICS_AVAILABLE = True
except ImportError:
    ANALYTICS_AVAILABLE = False

logger = logging.getLogger(__name__)

# Database path
DB_PATH = Path(__file__).parent.parent / 'data' / 'social_listening.db'


class AlertSeverity(Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class AlertType(Enum):
    THRESHOLD = "threshold"           # Mentions above/below threshold
    SENTIMENT_SPIKE = "sentiment_spike"  # Sudden sentiment change
    COMPETITOR_MOVE = "competitor_move"   # Competitor activity increase
    HEALTH_DROP = "health_drop"       # Brand health score dropped
    KEYWORD_MATCH = "keyword_match"    # Specific keywords detected
    VOLUME_SURGE = "volume_surge"     # Mention volume surge


class AlertStatus(Enum):
    PENDING = "pending"
    SENT = "sent"
    ACKNOWLEDGED = "acknowledged"
    DISMISSED = "dismissed"


@dataclass
class AlertRule:
    """Configurable alert rule."""
    id: Optional[int] = None
    name: str = ""
    description: str = ""
    alert_type: AlertType = AlertType.THRESHOLD
    entity_name: Optional[str] = None  # Brand/entity to monitor (None = all)
    conditions: Dict[str, Any] = field(default_factory=dict)  # Rule conditions
    severity: AlertSeverity = AlertSeverity.MEDIUM
    cooldown_minutes: int = 60  # Minutes before same alert can fire again
    notification_channels: List[str] = field(default_factory=lambda: ["email"])
    is_active: bool = True
    created_at: datetime = None
    updated_at: datetime = None

    def to_dict(self) -> Dict:
        return {
            'id': self.id,
            'name': self.name,
            'description': self.description,
            'alert_type': self.alert_type.value,
            'entity_name': self.entity_name,
            'conditions': self.conditions,
            'severity': self.severity.value,
            'cooldown_minutes': self.cooldown_minutes,
            'notification_channels': self.notification_channels,
            'is_active': self.is_active,
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'updated_at': self.updated_at.isoformat() if self.updated_at else None
        }


@dataclass
class Alert:
    """Generated alert instance."""
    id: Optional[int] = None
    rule_id: int = None
    alert_type: AlertType = AlertType.THRESHOLD
    entity_name: str = ""
    severity: AlertSeverity = AlertSeverity.MEDIUM
    title: str = ""
    message: str = ""
    data: Dict[str, Any] = field(default_factory=dict)  # Alert-specific data
    status: AlertStatus = AlertStatus.PENDING
    created_at: datetime = None
    sent_at: datetime = None
    acknowledged_at: datetime = None
    acknowledged_by: str = None

    def to_dict(self) -> Dict:
        return {
            'id': self.id,
            'rule_id': self.rule_id,
            'alert_type': self.alert_type.value,
            'entity_name': self.entity_name,
            'severity': self.severity.value,
            'title': self.title,
            'message': self.message,
            'data': self.data,
            'status': self.status.value,
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'sent_at': self.sent_at.isoformat() if self.sent_at else None,
            'acknowledged_at': self.acknowledged_at.isoformat() if self.acknowledged_at else None,
            'acknowledged_by': self.acknowledged_by
        }


class AlertEngine:
    """
    Core alert detection engine.
    Monitors brand metrics and triggers alerts based on rules.
    """

    def __init__(self, db_path: str = None):
        self.db_path = db_path or str(DB_PATH)
        self._init_alert_tables()

    def _get_db_connection(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_alert_tables(self):
        """Initialize alert-related database tables."""
        conn = self._get_db_connection()
        c = conn.cursor()

        # Alert rules table
        c.execute('''
            CREATE TABLE IF NOT EXISTS alert_rules (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                description TEXT,
                alert_type TEXT NOT NULL,
                entity_name TEXT,
                conditions TEXT NOT NULL,
                severity TEXT NOT NULL DEFAULT 'medium',
                cooldown_minutes INTEGER DEFAULT 60,
                notification_channels TEXT DEFAULT '["email"]',
                is_active INTEGER DEFAULT 1,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')

        # Alerts table
        c.execute('''
            CREATE TABLE IF NOT EXISTS alerts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                rule_id INTEGER,
                alert_type TEXT NOT NULL,
                entity_name TEXT,
                severity TEXT NOT NULL,
                title TEXT NOT NULL,
                message TEXT,
                data TEXT,
                status TEXT DEFAULT 'pending',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                sent_at TIMESTAMP,
                acknowledged_at TIMESTAMP,
                acknowledged_by TEXT,
                FOREIGN KEY (rule_id) REFERENCES alert_rules(id)
            )
        ''')

        # Notification logs table
        c.execute('''
            CREATE TABLE IF NOT EXISTS notification_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                alert_id INTEGER,
                channel TEXT NOT NULL,
                recipient TEXT,
                status TEXT NOT NULL,
                error_message TEXT,
                sent_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (alert_id) REFERENCES alerts(id)
            )
        ''')

        # Alert cooldowns table (track recent alerts)
        c.execute('''
            CREATE TABLE IF NOT EXISTS alert_cooldowns (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                rule_id INTEGER NOT NULL,
                entity_name TEXT,
                triggered_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (rule_id) REFERENCES alert_rules(id)
            )
        ''')

        conn.commit()
        conn.close()

    # =====================================================================
    # RULE MANAGEMENT
    # =====================================================================

    def create_rule(self, rule: AlertRule) -> AlertRule:
        """Create a new alert rule."""
        conn = self._get_db_connection()
        c = conn.cursor()

        c.execute('''
            INSERT INTO alert_rules 
            (name, description, alert_type, entity_name, conditions, severity, 
             cooldown_minutes, notification_channels, is_active)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        ''', (
            rule.name,
            rule.description,
            rule.alert_type.value,
            rule.entity_name,
            json.dumps(rule.conditions),
            rule.severity.value,
            rule.cooldown_minutes,
            json.dumps(rule.notification_channels),
            1 if rule.is_active else 0
        ))

        rule.id = c.lastrowid
        rule.created_at = datetime.now()
        rule.updated_at = datetime.now()

        conn.commit()
        conn.close()

        logger.info(f"Created alert rule: {rule.name} (ID: {rule.id})")
        return rule

    def get_rule(self, rule_id: int) -> Optional[AlertRule]:
        """Get a specific alert rule."""
        conn = self._get_db_connection()
        c = conn.cursor()

        c.execute("SELECT * FROM alert_rules WHERE id = ?", (rule_id,))
        row = c.fetchone()
        conn.close()

        if row:
            return self._row_to_rule(row)
        return None

    def list_rules(self, active_only: bool = True) -> List[AlertRule]:
        """List all alert rules."""
        conn = self._get_db_connection()
        c = conn.cursor()

        if active_only:
            c.execute("SELECT * FROM alert_rules WHERE is_active = 1 ORDER BY created_at DESC")
        else:
            c.execute("SELECT * FROM alert_rules ORDER BY created_at DESC")

        rows = c.fetchall()
        conn.close()

        return [self._row_to_rule(row) for row in rows]

    def update_rule(self, rule_id: int, updates: Dict[str, Any]) -> Optional[AlertRule]:
        """Update an existing alert rule."""
        conn = self._get_db_connection()
        c = conn.cursor()

        # Build update query
        valid_fields = ['name', 'description', 'alert_type', 'entity_name', 
                       'conditions', 'severity', 'cooldown_minutes', 
                       'notification_channels', 'is_active']
        
        set_clauses = []
        params = []

        for field, value in updates.items():
            if field in valid_fields:
                if field == 'conditions' or field == 'notification_channels':
                    value = json.dumps(value)
                elif field == 'alert_type' and isinstance(value, AlertType):
                    value = value.value
                elif field == 'severity' and isinstance(value, AlertSeverity):
                    value = value.value
                elif field == 'is_active':
                    value = 1 if value else 0
                
                set_clauses.append(f"{field} = ?")
                params.append(value)

        if not set_clauses:
            conn.close()
            return None

        set_clauses.append("updated_at = ?")
        params.append(datetime.now().isoformat())
        params.append(rule_id)

        c.execute(f'''
            UPDATE alert_rules SET {', '.join(set_clauses[:-1])}
            WHERE id = ?
        ''', params)

        conn.commit()
        conn.close()

        return self.get_rule(rule_id)

    def delete_rule(self, rule_id: int) -> bool:
        """Delete an alert rule."""
        conn = self._get_db_connection()
        c = conn.cursor()

        c.execute("DELETE FROM alert_rules WHERE id = ?", (rule_id,))
        deleted = c.rowcount > 0

        conn.commit()
        conn.close()

        return deleted

    def _row_to_rule(self, row: sqlite3.Row) -> AlertRule:
        """Convert database row to AlertRule object."""
        return AlertRule(
            id=row['id'],
            name=row['name'],
            description=row['description'] or '',
            alert_type=AlertType(row['alert_type']),
            entity_name=row['entity_name'],
            conditions=json.loads(row['conditions']),
            severity=AlertSeverity(row['severity']),
            cooldown_minutes=row['cooldown_minutes'],
            notification_channels=json.loads(row['notification_channels']),
            is_active=bool(row['is_active']),
            created_at=datetime.fromisoformat(row['created_at']) if row['created_at'] else None,
            updated_at=datetime.fromisoformat(row['updated_at']) if row['updated_at'] else None
        )

    # =====================================================================
    # ALERT DETECTION
    # =====================================================================

    def check_all_rules(self) -> List[Alert]:
        """Check all active rules and generate alerts."""
        rules = self.list_rules(active_only=True)
        all_alerts = []

        for rule in rules:
            try:
                alerts = self.check_rule(rule)
                all_alerts.extend(alerts)
            except Exception as e:
                logger.error(f"Error checking rule {rule.id}: {e}")

        return all_alerts

    def check_rule(self, rule: AlertRule) -> List[Alert]:
        """Check a single rule and generate alerts if conditions met."""
        alerts = []

        # Check cooldown
        if self._is_in_cooldown(rule):
            return alerts

        # Get entities to check
        entities = self._get_entities_for_rule(rule)

        for entity in entities:
            alert = self._evaluate_rule(rule, entity)
            if alert:
                alerts.append(alert)
                self._record_cooldown(rule, entity)

        return alerts

    def _is_in_cooldown(self, rule: AlertRule) -> bool:
        """Check if rule is in cooldown period."""
        conn = self._get_db_connection()
        c = conn.cursor()

        cutoff = datetime.now() - timedelta(minutes=rule.cooldown_minutes)

        c.execute('''
            SELECT COUNT(*) FROM alert_cooldowns
            WHERE rule_id = ? AND triggered_at > ?
        ''', (rule.id, cutoff.isoformat()))

        count = c.fetchone()[0]
        conn.close()

        return count > 0

    def _record_cooldown(self, rule: AlertRule, entity_name: str = None):
        """Record that an alert was triggered for cooldown tracking."""
        conn = self._get_db_connection()
        c = conn.cursor()

        c.execute('''
            INSERT INTO alert_cooldowns (rule_id, entity_name, triggered_at)
            VALUES (?, ?, ?)
        ''', (rule.id, entity_name, datetime.now().isoformat()))

        conn.commit()
        conn.close()

    def _get_entities_for_rule(self, rule: AlertRule) -> List[str]:
        """Get list of entities to check for this rule."""
        if rule.entity_name:
            return [rule.entity_name]

        # Get all active entities
        conn = self._get_db_connection()
        c = conn.cursor()
        c.execute("SELECT name FROM tracked_entities WHERE is_active = 1")
        entities = [row['name'] for row in c.fetchall()]
        conn.close()

        return entities

    def _evaluate_rule(self, rule: AlertRule, entity_name: str) -> Optional[Alert]:
        """Evaluate a rule for a specific entity and generate alert if triggered."""

        if rule.alert_type == AlertType.THRESHOLD:
            return self._check_threshold(rule, entity_name)
        elif rule.alert_type == AlertType.SENTIMENT_SPIKE:
            return self._check_sentiment_spike(rule, entity_name)
        elif rule.alert_type == AlertType.COMPETITOR_MOVE:
            return self._check_competitor_move(rule, entity_name)
        elif rule.alert_type == AlertType.HEALTH_DROP:
            return self._check_health_drop(rule, entity_name)
        elif rule.alert_type == AlertType.VOLUME_SURGE:
            return self._check_volume_surge(rule, entity_name)
        elif rule.alert_type == AlertType.KEYWORD_MATCH:
            return self._check_keyword_match(rule, entity_name)

        return None

    def _check_threshold(self, rule: AlertRule, entity_name: str) -> Optional[Alert]:
        """Check mention threshold rule."""
        conditions = rule.conditions
        threshold = conditions.get('threshold', 10)
        comparison = conditions.get('comparison', 'above')  # above, below
        time_window = conditions.get('time_window', 24)  # hours

        conn = self._get_db_connection()
        c = conn.cursor()

        # Get mention count in time window
        c.execute('''
            SELECT COUNT(*) as count
            FROM mentions
            WHERE brand = ?
            AND collected_at >= datetime('now', '-' || ? || ' hours')
        ''', (entity_name, time_window))

        count = c.fetchone()['count']
        conn.close()

        # Check condition
        triggered = False
        if comparison == 'above' and count > threshold:
            triggered = True
        elif comparison == 'below' and count < threshold:
            triggered = True

        if triggered:
            return Alert(
                rule_id=rule.id,
                alert_type=rule.alert_type,
                entity_name=entity_name,
                severity=rule.severity,
                title=f"{'High' if comparison == 'above' else 'Low'} Mention Alert: {entity_name}",
                message=f"{entity_name} has {count} mentions in last {time_window}h (threshold: {comparison} {threshold})",
                data={
                    'mention_count': count,
                    'threshold': threshold,
                    'comparison': comparison,
                    'time_window_hours': time_window
                }
            )

        return None

    def _check_sentiment_spike(self, rule: AlertRule, entity_name: str) -> Optional[Alert]:
        """Check for sudden sentiment changes."""
        conditions = rule.conditions
        spike_threshold = conditions.get('threshold', 2.0)  # Standard deviations
        time_window = conditions.get('time_window', 7)  # days
        direction = conditions.get('direction', 'any')  # positive, negative, any

        if not ANALYTICS_AVAILABLE:
            return None

        # Detect anomalies
        anomalies = detect_sentiment_anomalies(entity_name, time_window, spike_threshold)

        for anomaly in anomalies:
            if anomaly['severity'] in ['high', 'critical']:
                # Check direction filter
                if direction != 'any' and anomaly['direction'] != direction:
                    continue

                return Alert(
                    rule_id=rule.id,
                    alert_type=rule.alert_type,
                    entity_name=entity_name,
                    severity=AlertSeverity(anomaly['severity']),
                    title=f"Sentiment Spike: {entity_name}",
                    message=f"{entity_name} sentiment {'spiked' if anomaly['direction'] == 'positive' else 'dropped'} to {anomaly['sentiment']:.2f} (expected: {anomaly['expected_sentiment']:.2f})",
                    data={
                        'sentiment': anomaly['sentiment'],
                        'expected_sentiment': anomaly['expected_sentiment'],
                        'deviation': anomaly['deviation'],
                        'z_score': anomaly['z_score'],
                        'direction': anomaly['direction'],
                        'date': anomaly['date']
                    }
                )

        return None

    def _check_competitor_move(self, rule: AlertRule, entity_name: str) -> Optional[Alert]:
        """Check for competitor activity increase."""
        conditions = rule.conditions
        growth_threshold = conditions.get('growth_threshold', 50)  # Percentage
        time_window = conditions.get('time_window', 7)  # days

        if not ANALYTICS_AVAILABLE:
            return None

        metrics = get_competitor_metrics(entity_name, time_window)

        if metrics['mention_growth_rate'] >= growth_threshold:
            return Alert(
                rule_id=rule.id,
                alert_type=rule.alert_type,
                entity_name=entity_name,
                severity=rule.severity,
                title=f"Competitor Movement: {entity_name}",
                message=f"{entity_name} mentions increased by {metrics['mention_growth_rate']:.1f}% in last {time_window} days",
                data={
                    'mention_count': metrics['mention_count'],
                    'growth_rate': metrics['mention_growth_rate'],
                    'avg_sentiment': metrics['avg_sentiment'],
                    'time_window_days': time_window
                }
            )

        return None

    def _check_health_drop(self, rule: AlertRule, entity_name: str) -> Optional[Alert]:
        """Check for brand health score drops."""
        conditions = rule.conditions
        score_threshold = conditions.get('score_threshold', 40)  # Below this = alert
        time_window = conditions.get('time_window', 7)  # days

        if not ANALYTICS_AVAILABLE:
            return None

        health = calculate_brand_health_score(entity_name, time_window)

        if health['health_score'] < score_threshold:
            return Alert(
                rule_id=rule.id,
                alert_type=rule.alert_type,
                entity_name=entity_name,
                severity=AlertSeverity.CRITICAL if health['health_score'] < 20 else AlertSeverity.HIGH,
                title=f"Brand Health Alert: {entity_name}",
                message=f"{entity_name} health score dropped to {health['health_score']:.0f} ({health['health_category']})",
                data={
                    'health_score': health['health_score'],
                    'health_category': health['health_category'],
                    'components': health['components'],
                    'alerts': health['alerts'],
                    'time_window_days': time_window
                }
            )

        return None

    def _check_volume_surge(self, rule: AlertRule, entity_name: str) -> Optional[Alert]:
        """Check for mention volume surge."""
        conditions = rule.conditions
        surge_multiplier = conditions.get('surge_multiplier', 2.0)  # X times normal
        time_window = conditions.get('time_window', 24)  # hours
        baseline_window = conditions.get('baseline_window', 168)  # hours (1 week)

        conn = self._get_db_connection()
        c = conn.cursor()

        # Current period
        c.execute('''
            SELECT COUNT(*) as count
            FROM mentions
            WHERE brand = ?
            AND collected_at >= datetime('now', '-' || ? || ' hours')
        ''', (entity_name, time_window))
        current_count = c.fetchone()['count']

        # Baseline period (excluding current)
        c.execute('''
            SELECT COUNT(*) as count
            FROM mentions
            WHERE brand = ?
            AND collected_at >= datetime('now', '-' || ? || ' hours')
            AND collected_at < datetime('now', '-' || ? || ' hours')
        ''', (entity_name, baseline_window, time_window))

        baseline_count = c.fetchone()['count']
        conn.close()

        # Calculate expected for current window based on baseline
        if baseline_count > 0:
            baseline_rate_per_hour = baseline_count / baseline_window
            expected_current = baseline_rate_per_hour * time_window
            actual_multiplier = current_count / max(expected_current, 1)

            if actual_multiplier >= surge_multiplier:
                return Alert(
                    rule_id=rule.id,
                    alert_type=rule.alert_type,
                    entity_name=entity_name,
                    severity=rule.severity,
                    title=f"Volume Surge: {entity_name}",
                    message=f"{entity_name} mentions surged {actual_multiplier:.1f}x above normal ({current_count} vs expected {expected_current:.0f})",
                    data={
                        'current_count': current_count,
                        'expected_count': round(expected_current, 1),
                        'surge_multiplier': round(actual_multiplier, 2),
                        'time_window_hours': time_window,
                        'baseline_hours': baseline_window
                    }
                )

        return None

    def _check_keyword_match(self, rule: AlertRule, entity_name: str) -> Optional[Alert]:
        """Check for specific keyword matches."""
        conditions = rule.conditions
        keywords = conditions.get('keywords', [])
        time_window = conditions.get('time_window', 24)  # hours
        min_matches = conditions.get('min_matches', 1)

        if not keywords:
            return None

        conn = self._get_db_connection()
        c = conn.cursor()

        # Search for keywords in mentions
        keyword_conditions = ' OR '.join(['content LIKE ?' for _ in keywords])
        keyword_params = [f'%{kw}%' for kw in keywords]

        c.execute(f'''
            SELECT id, content, author, platform, sentiment, posted_at
            FROM mentions
            WHERE brand = ?
            AND collected_at >= datetime('now', '-' || ? || ' hours')
            AND ({keyword_conditions})
            ORDER BY collected_at DESC
            LIMIT 50
        ''', [entity_name, time_window] + keyword_params)

        matches = c.fetchall()
        conn.close()

        if len(matches) >= min_matches:
            matched_keywords = []
            match_details = []
            
            for row in matches:
                content = row['content']
                found_kws = [kw for kw in keywords if kw.lower() in content.lower()]
                matched_keywords.extend(found_kws)
                match_details.append({
                    'content': content[:200],  # Truncate
                    'author': row['author'],
                    'platform': row['platform'],
                    'sentiment': row['sentiment']
                })

            return Alert(
                rule_id=rule.id,
                alert_type=rule.alert_type,
                entity_name=entity_name,
                severity=rule.severity,
                title=f"Keyword Alert: {entity_name}",
                message=f"Found {len(matches)} mentions with keywords: {', '.join(set(matched_keywords))}",
                data={
                    'keywords_matched': list(set(matched_keywords)),
                    'match_count': len(matches),
                    'time_window_hours': time_window,
                    'sample_matches': match_details[:5]  # First 5
                }
            )

        return None

    # =====================================================================
    # ALERT MANAGEMENT
    # =====================================================================

    def save_alert(self, alert: Alert) -> Alert:
        """Save alert to database."""
        conn = self._get_db_connection()
        c = conn.cursor()

        c.execute('''
            INSERT INTO alerts 
            (rule_id, alert_type, entity_name, severity, title, message, data, status)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        ''', (
            alert.rule_id,
            alert.alert_type.value,
            alert.entity_name,
            alert.severity.value,
            alert.title,
            alert.message,
            json.dumps(alert.data),
            alert.status.value
        ))

        alert.id = c.lastrowid
        alert.created_at = datetime.now()

        conn.commit()
        conn.close()

        logger.info(f"Alert saved: {alert.title} (ID: {alert.id})")
        return alert

    def get_alert(self, alert_id: int) -> Optional[Alert]:
        """Get a specific alert."""
        conn = self._get_db_connection()
        c = conn.cursor()

        c.execute("SELECT * FROM alerts WHERE id = ?", (alert_id,))
        row = c.fetchone()
        conn.close()

        if row:
            return self._row_to_alert(row)
        return None

    def list_alerts(self, status: str = None, severity: str = None, 
                   entity_name: str = None, limit: int = 100) -> List[Alert]:
        """List alerts with optional filters."""
        conn = self._get_db_connection()
        c = conn.cursor()

        query = "SELECT * FROM alerts WHERE 1=1"
        params = []

        if status:
            query += " AND status = ?"
            params.append(status)
        if severity:
            query += " AND severity = ?"
            params.append(severity)
        if entity_name:
            query += " AND entity_name = ?"
            params.append(entity_name)

        query += " ORDER BY created_at DESC LIMIT ?"
        params.append(limit)

        c.execute(query, params)
        rows = c.fetchall()
        conn.close()

        return [self._row_to_alert(row) for row in rows]

    def acknowledge_alert(self, alert_id: int, acknowledged_by: str) -> Optional[Alert]:
        """Mark alert as acknowledged."""
        conn = self._get_db_connection()
        c = conn.cursor()

        c.execute('''
            UPDATE alerts 
            SET status = 'acknowledged', acknowledged_at = ?, acknowledged_by = ?
            WHERE id = ?
        ''', (datetime.now().isoformat(), acknowledged_by, alert_id))

        conn.commit()
        conn.close()

        return self.get_alert(alert_id)

    def dismiss_alert(self, alert_id: int) -> Optional[Alert]:
        """Mark alert as dismissed."""
        conn = self._get_db_connection()
        c = conn.cursor()

        c.execute('''
            UPDATE alerts SET status = 'dismissed' WHERE id = ?
        ''', (alert_id,))

        conn.commit()
        conn.close()

        return self.get_alert(alert_id)

    def _row_to_alert(self, row: sqlite3.Row) -> Alert:
        """Convert database row to Alert object."""
        return Alert(
            id=row['id'],
            rule_id=row['rule_id'],
            alert_type=AlertType(row['alert_type']),
            entity_name=row['entity_name'],
            severity=AlertSeverity(row['severity']),
            title=row['title'],
            message=row['message'],
            data=json.loads(row['data']) if row['data'] else {},
            status=AlertStatus(row['status']),
            created_at=datetime.fromisoformat(row['created_at']) if row['created_at'] else None,
            sent_at=datetime.fromisoformat(row['sent_at']) if row['sent_at'] else None,
            acknowledged_at=datetime.fromisoformat(row['acknowledged_at']) if row['acknowledged_at'] else None,
            acknowledged_by=row['acknowledged_by']
        )

    # =====================================================================
    # CLEANUP
    # =====================================================================

    def cleanup_old_cooldowns(self, days: int = 7):
        """Remove old cooldown records."""
        conn = self._get_db_connection()
        c = conn.cursor()

        c.execute('''
            DELETE FROM alert_cooldowns
            WHERE triggered_at < datetime('now', '-' || ? || ' days')
        ''', (days,))

        conn.commit()
        conn.close()

    def cleanup_old_alerts(self, days: int = 90):
        """Remove old dismissed/acknowledged alerts."""
        conn = self._get_db_connection()
        c = conn.cursor()

        c.execute('''
            DELETE FROM alerts
            WHERE status IN ('dismissed', 'acknowledged')
            AND created_at < datetime('now', '-' || ? || ' days')
        ''', (days,))

        conn.commit()
        conn.close()


def create_default_rules(engine: AlertEngine) -> List[AlertRule]:
    """Create default alert rules for AZVIDI."""
    default_rules = [
        # Threshold alerts
        AlertRule(
            name="High Mention Volume - AZVIDI",
            description="Alert when AZVIDI mentions exceed 50 in 24h",
            alert_type=AlertType.THRESHOLD,
            entity_name="AZVIDI",
            conditions={'threshold': 50, 'comparison': 'above', 'time_window': 24},
            severity=AlertSeverity.MEDIUM,
            notification_channels=['email', 'telegram']
        ),
        AlertRule(
            name="Low Mention Volume - AZVIDI",
            description="Alert when AZVIDI mentions drop below 5 in 24h",
            alert_type=AlertType.THRESHOLD,
            entity_name="AZVIDI",
            conditions={'threshold': 5, 'comparison': 'below', 'time_window': 24},
            severity=AlertSeverity.LOW,
            notification_channels=['email']
        ),
        
        # Sentiment spike alerts
        AlertRule(
            name="Negative Sentiment Spike",
            description="Alert when any brand shows sudden negative sentiment",
            alert_type=AlertType.SENTIMENT_SPIKE,
            entity_name=None,  # All brands
            conditions={'threshold': 2.0, 'direction': 'negative', 'time_window': 7},
            severity=AlertSeverity.HIGH,
            notification_channels=['email', 'telegram']
        ),
        
        # Competitor movement
        AlertRule(
            name="Competitor Surge Alert",
            description="Alert when competitor mentions increase >50%",
            alert_type=AlertType.COMPETITOR_MOVE,
            entity_name=None,  # Will check all competitors
            conditions={'growth_threshold': 50, 'time_window': 7},
            severity=AlertSeverity.MEDIUM,
            notification_channels=['email', 'telegram']
        ),
        
        # Brand health alerts
        AlertRule(
            name="Brand Health Critical",
            description="Alert when brand health score drops below 40",
            alert_type=AlertType.HEALTH_DROP,
            entity_name=None,  # All brands
            conditions={'score_threshold': 40, 'time_window': 7},
            severity=AlertSeverity.CRITICAL,
            notification_channels=['email', 'telegram']
        ),
        
        # Volume surge
        AlertRule(
            name="Mention Surge Detection",
            description="Alert when mentions spike 3x above normal",
            alert_type=AlertType.VOLUME_SURGE,
            entity_name=None,
            conditions={'surge_multiplier': 3.0, 'time_window': 24, 'baseline_window': 168},
            severity=AlertSeverity.HIGH,
            notification_channels=['email', 'telegram']
        ),
        
        # Keyword alerts for crisis/PR
        AlertRule(
            name="Crisis Keywords Alert",
            description="Alert for crisis-related keywords in mentions",
            alert_type=AlertType.KEYWORD_MATCH,
            entity_name=None,
            conditions={
                'keywords': ['scam', 'lừa đảo', 'phản đối', 'tố cáo', 'kiện', 'báo chí'],
                'time_window': 24,
                'min_matches': 1
            },
            severity=AlertSeverity.CRITICAL,
            cooldown_minutes=30,  # Shorter cooldown for crisis
            notification_channels=['email', 'telegram']
        ),
    ]

    created_rules = []
    for rule in default_rules:
        try:
            created = engine.create_rule(rule)
            created_rules.append(created)
        except Exception as e:
            logger.error(f"Error creating default rule '{rule.name}': {e}")

    return created_rules