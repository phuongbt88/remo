#!/usr/bin/env python3
"""
Social Listening Dashboard - Notification System
Multi-channel notifications for alerts: Email, Telegram, Webhook.

Features:
- Email notifications via SMTP
- Telegram Bot notifications
- Generic Webhook support
- Rate limiting and retry logic
- Notification templates
- Delivery tracking
"""

from datetime import datetime, timedelta
from typing import Dict, List, Optional, Any
from dataclasses import dataclass, field
from enum import Enum
import json
import sqlite3
import smtplib
import requests
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from pathlib import Path
import logging
import time
import os

logger = logging.getLogger(__name__)

# Database path
DB_PATH = Path(__file__).parent.parent / 'data' / 'social_listening.db'


class NotificationChannel(Enum):
    EMAIL = "email"
    TELEGRAM = "telegram"
    WEBHOOK = "webhook"
    SLACK = "slack"
    ZALO = "zalo"


class NotificationStatus(Enum):
    PENDING = "pending"
    SENT = "sent"
    FAILED = "failed"
    RETRYING = "retrying"


@dataclass
class NotificationConfig:
    """Configuration for a notification channel."""
    channel: NotificationChannel
    enabled: bool = True
    
    # Email config
    smtp_host: str = "smtp.gmail.com"
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    from_email: str = ""
    
    # Telegram config
    telegram_bot_token: str = ""
    telegram_chat_ids: List[str] = field(default_factory=list)
    
    # Webhook config (also used for Slack webhook)
    webhook_url: str = ""
    webhook_headers: Dict[str, str] = field(default_factory=dict)
    
    # Zalo config
    zalo_oa_id: str = ""
    zalo_access_token: str = ""
    zalo_user_ids: List[str] = field(default_factory=list)
    
    # Generic
    recipients: List[str] = field(default_factory=list)
    retry_count: int = 3
    retry_delay: int = 5  # seconds


@dataclass
class NotificationTemplate:
    """Template for notification messages."""
    name: str
    subject_template: str
    body_template: str
    html_template: Optional[str] = None


class NotificationManager:
    """
    Manages notification dispatching across multiple channels.
    """
    
    def __init__(self, db_path: str = None):
        self.db_path = db_path or str(DB_PATH)
        self.configs: Dict[NotificationChannel, NotificationConfig] = {}
        self._init_notification_tables()
        self._load_configs()
    
    def _get_db_connection(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn
    
    def _init_notification_tables(self):
        """Initialize notification tables."""
        conn = self._get_db_connection()
        c = conn.cursor()
        
        # Notification channels config
        c.execute('''
            CREATE TABLE IF NOT EXISTS notification_channels (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                channel TEXT NOT NULL UNIQUE,
                enabled INTEGER DEFAULT 1,
                config TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        
        # Notification recipients
        c.execute('''
            CREATE TABLE IF NOT EXISTS notification_recipients (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                channel TEXT NOT NULL,
                name TEXT NOT NULL,
                address TEXT NOT NULL,
                is_active INTEGER DEFAULT 1,
                severity_filter TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        
        # Notification logs
        c.execute('''
            CREATE TABLE IF NOT EXISTS notification_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                alert_id INTEGER,
                channel TEXT NOT NULL,
                recipient TEXT,
                subject TEXT,
                message TEXT,
                status TEXT NOT NULL,
                error_message TEXT,
                retry_count INTEGER DEFAULT 0,
                sent_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (alert_id) REFERENCES alerts(id)
            )
        ''')
        
        conn.commit()
        conn.close()
    
    def _load_configs(self):
        """Load notification configurations from database."""
        conn = self._get_db_connection()
        c = conn.cursor()
        
        c.execute("SELECT * FROM notification_channels WHERE enabled = 1")
        rows = c.fetchall()
        conn.close()
        
        for row in rows:
            try:
                config_data = json.loads(row['config'])
                config = NotificationConfig(
                    channel=NotificationChannel(row['channel']),
                    enabled=True,
                    **config_data
                )
                self.configs[config.channel] = config
            except Exception as e:
                logger.error(f"Error loading config for {row['channel']}: {e}")
    
    # =====================================================================
    # CONFIGURATION MANAGEMENT
    # =====================================================================
    
    def save_config(self, config: NotificationConfig) -> bool:
        """Save notification channel configuration."""
        conn = self._get_db_connection()
        c = conn.cursor()
        
        config_dict = {
            'smtp_host': config.smtp_host,
            'smtp_port': config.smtp_port,
            'smtp_user': config.smtp_user,
            'smtp_password': config.smtp_password,
            'from_email': config.from_email,
            'telegram_bot_token': config.telegram_bot_token,
            'telegram_chat_ids': config.telegram_chat_ids,
            'webhook_url': config.webhook_url,
            'webhook_headers': config.webhook_headers,
            'recipients': config.recipients,
            'retry_count': config.retry_count,
            'retry_delay': config.retry_delay
        }
        
        c.execute('''
            INSERT INTO notification_channels (channel, enabled, config, updated_at)
            VALUES (?, ?, ?, CURRENT_TIMESTAMP)
            ON CONFLICT(channel) DO UPDATE SET
                enabled = excluded.enabled,
                config = excluded.config,
                updated_at = CURRENT_TIMESTAMP
        ''', (config.channel.value, 1 if config.enabled else 0, json.dumps(config_dict)))
        
        conn.commit()
        conn.close()
        
        self.configs[config.channel] = config
        return True
    
    def get_config(self, channel: NotificationChannel) -> Optional[NotificationConfig]:
        """Get configuration for a channel."""
        return self.configs.get(channel)
    
    def add_recipient(self, channel: str, name: str, address: str, 
                     severity_filter: List[str] = None) -> bool:
        """Add a notification recipient."""
        conn = self._get_db_connection()
        c = conn.cursor()
        
        c.execute('''
            INSERT INTO notification_recipients (channel, name, address, severity_filter)
            VALUES (?, ?, ?, ?)
        ''', (channel, name, address, json.dumps(severity_filter) if severity_filter else None))
        
        conn.commit()
        conn.close()
        
        return True
    
    def get_recipients(self, channel: str, severity: str = None) -> List[Dict]:
        """Get recipients for a channel, optionally filtered by severity."""
        conn = self._get_db_connection()
        c = conn.cursor()
        
        c.execute('''
            SELECT * FROM notification_recipients 
            WHERE channel = ? AND is_active = 1
        ''', (channel,))
        
        rows = c.fetchall()
        conn.close()
        
        recipients = []
        for row in rows:
            if severity and row['severity_filter']:
                allowed = json.loads(row['severity_filter'])
                if severity not in allowed:
                    continue
            recipients.append({
                'id': row['id'],
                'name': row['name'],
                'address': row['address']
            })
        
        return recipients
    
    # =====================================================================
    # NOTIFICATION DISPATCHING
    # =====================================================================
    
    def send_notification(self, alert: Any, channels: List[str] = None) -> Dict[str, Any]:
        """
        Send notification for an alert across specified channels.
        
        Args:
            alert: Alert object (must have to_dict() method)
            channels: List of channel names to use (default: all configured)
        
        Returns:
            Dict with results per channel
        """
        if channels is None:
            channels = [c.value for c in self.configs.keys()]
        
        results = {}
        
        for channel_name in channels:
            channel = NotificationChannel(channel_name)
            if channel not in self.configs:
                logger.warning(f"Channel {channel_name} not configured, skipping")
                continue
            
            try:
                if channel == NotificationChannel.EMAIL:
                    result = self._send_email(alert)
                elif channel == NotificationChannel.TELEGRAM:
                    result = self._send_telegram(alert)
                elif channel == NotificationChannel.WEBHOOK:
                    result = self._send_webhook(alert)
                elif channel == NotificationChannel.SLACK:
                    result = self._send_slack(alert)
                elif channel == NotificationChannel.ZALO:
                    result = self._send_zalo(alert)
                else:
                    result = {'success': False, 'error': 'Unsupported channel'}
                
                results[channel_name] = result
                
            except Exception as e:
                logger.error(f"Error sending notification via {channel_name}: {e}")
                results[channel_name] = {'success': False, 'error': str(e)}
        
        return results
    
    def _send_email(self, alert: Any) -> Dict[str, Any]:
        """Send email notification."""
        config = self.configs.get(NotificationChannel.EMAIL)
        if not config:
            return {'success': False, 'error': 'Email not configured'}
        
        # Get recipients
        recipients = self.get_recipients('email', alert.severity.value if hasattr(alert, 'severity') else None)
        if not recipients and config.recipients:
            recipients = [{'address': r, 'name': r} for r in config.recipients]
        
        if not recipients:
            return {'success': False, 'error': 'No email recipients'}
        
        # Build email
        alert_dict = alert.to_dict() if hasattr(alert, 'to_dict') else vars(alert)
        
        subject = self._build_subject(alert_dict)
        body = self._build_body(alert_dict)
        
        # Create message
        msg = MIMEMultipart('alternative')
        msg['From'] = config.from_email or config.smtp_user
        msg['To'] = ', '.join([r['address'] for r in recipients])
        msg['Subject'] = subject
        
        # Plain text body
        msg.attach(MIMEText(body, 'plain'))
        
        # HTML body (optional)
        html_body = self._build_html_body(alert_dict)
        if html_body:
            msg.attach(MIMEText(html_body, 'html'))
        
        # Send
        results = []
        for recipient in recipients:
            try:
                with smtplib.SMTP(config.smtp_host, config.smtp_port) as server:
                    server.starttls()
                    server.login(config.smtp_user, config.smtp_password)
                    server.sendmail(config.smtp_user, recipient['address'], msg.as_string())
                
                self._log_notification(alert, 'email', recipient['address'], 
                                      subject, body, 'sent')
                results.append({'recipient': recipient['address'], 'success': True})
                
            except Exception as e:
                logger.error(f"Failed to send email to {recipient['address']}: {e}")
                self._log_notification(alert, 'email', recipient['address'], 
                                      subject, body, 'failed', str(e))
                results.append({'recipient': recipient['address'], 'success': False, 'error': str(e)})
        
        success_count = sum(1 for r in results if r['success'])
        return {
            'success': success_count > 0,
            'sent': success_count,
            'total': len(recipients),
            'details': results
        }
    
    def _send_telegram(self, alert: Any) -> Dict[str, Any]:
        """Send Telegram notification."""
        config = self.configs.get(NotificationChannel.TELEGRAM)
        if not config or not config.telegram_bot_token:
            return {'success': False, 'error': 'Telegram not configured'}
        
        # Get chat IDs
        chat_ids = config.telegram_chat_ids
        if not chat_ids:
            db_recipients = self.get_recipients('telegram')
            chat_ids = [r['address'] for r in db_recipients]
        
        if not chat_ids:
            return {'success': False, 'error': 'No Telegram chat IDs'}
        
        alert_dict = alert.to_dict() if hasattr(alert, 'to_dict') else vars(alert)
        
        # Build Telegram message
        message = self._build_telegram_message(alert_dict)
        
        results = []
        for chat_id in chat_ids:
            try:
                url = f"https://api.telegram.org/bot{config.telegram_bot_token}/sendMessage"
                payload = {
                    'chat_id': chat_id,
                    'text': message,
                    'parse_mode': 'HTML',
                    'disable_web_page_preview': True
                }
                
                response = requests.post(url, json=payload, timeout=10)
                response.raise_for_status()
                
                self._log_notification(alert, 'telegram', chat_id, 
                                      f"Alert: {alert_dict.get('title', '')}", message, 'sent')
                results.append({'chat_id': chat_id, 'success': True})
                
            except Exception as e:
                logger.error(f"Failed to send Telegram to {chat_id}: {e}")
                self._log_notification(alert, 'telegram', chat_id, 
                                      f"Alert: {alert_dict.get('title', '')}", message, 'failed', str(e))
                results.append({'chat_id': chat_id, 'success': False, 'error': str(e)})
        
        success_count = sum(1 for r in results if r['success'])
        return {
            'success': success_count > 0,
            'sent': success_count,
            'total': len(chat_ids),
            'details': results
        }
    
    def _send_webhook(self, alert: Any) -> Dict[str, Any]:
        """Send webhook notification."""
        config = self.configs.get(NotificationChannel.WEBHOOK)
        if not config or not config.webhook_url:
            return {'success': False, 'error': 'Webhook not configured'}
        
        alert_dict = alert.to_dict() if hasattr(alert, 'to_dict') else vars(alert)
        
        # Build webhook payload
        payload = {
            'event': 'alert_triggered',
            'timestamp': datetime.now().isoformat(),
            'alert': alert_dict
        }
        
        try:
            headers = {
                'Content-Type': 'application/json',
                **config.webhook_headers
            }
            
            response = requests.post(
                config.webhook_url, 
                json=payload, 
                headers=headers,
                timeout=10
            )
            response.raise_for_status()
            
            self._log_notification(alert, 'webhook', config.webhook_url, 
                                  f"Alert: {alert_dict.get('title', '')}", 
                                  json.dumps(payload), 'sent')
            return {'success': True, 'status_code': response.status_code}
            
        except Exception as e:
            logger.error(f"Failed to send webhook: {e}")
            self._log_notification(alert, 'webhook', config.webhook_url, 
                                  f"Alert: {alert_dict.get('title', '')}", 
                                  json.dumps(payload), 'failed', str(e))
            return {'success': False, 'error': str(e)}
    
    def _send_slack(self, alert: Any) -> Dict[str, Any]:
        """Send Slack notification via Incoming Webhook."""
        config = self.configs.get(NotificationChannel.SLACK)
        if not config or not config.webhook_url:
            return {'success': False, 'error': 'Slack not configured'}
        
        alert_dict = alert.to_dict() if hasattr(alert, 'to_dict') else vars(alert)
        
        # Build Slack Block Kit message
        severity = alert_dict.get('severity', 'medium')
        severity_colors = {
            'critical': '#dc3545',  # Red
            'high': '#fd7e14',      # Orange
            'medium': '#ffc107',    # Yellow
            'low': '#17a2b8'        # Cyan
        }
        color = severity_colors.get(severity, '#6c757d')
        
        # Build Slack Block Kit payload
        blocks = [
            {
                "type": "header",
                "text": {
                    "type": "plain_text",
                    "text": f"🚨 {alert_dict.get('title', 'Alert')}",
                    "emoji": True
                }
            },
            {
                "type": "section",
                "fields": [
                    {"type": "mrkdwn", "text": f"*Entity:*\n{alert_dict.get('entity_name', 'N/A')}"},
                    {"type": "mrkdwn", "text": f"*Severity:*\n{severity.upper()}"},
                    {"type": "mrkdwn", "text": f"*Type:*\n{alert_dict.get('alert_type', 'N/A')}"},
                    {"type": "mrkdwn", "text": f"*Time:*\n{alert_dict.get('created_at', 'N/A')}"}
                ]
            },
            {
                "type": "section",
                "text": {
                    "type": "mrkdwn",
                    "text": f"*Message:*\n{alert_dict.get('message', 'No details available')}"
                }
            },
            {
                "type": "context",
                "elements": [
                    {"type": "mrkdwn", "text": "_Social Listening - AZVIDI_"}
                ]
            }
        ]
        
        # Add data details if available
        data = alert_dict.get('data', {})
        if data:
            data_text = "\n".join([f"• *{k}:* {v}" for k, v in list(data.items())[:5]])
            blocks.insert(3, {
                "type": "section",
                "text": {
                    "type": "mrkdwn",
                    "text": f"*Details:*\n{data_text}"
                }
            })
        
        payload = {
            "username": "Social Listening Bot",
            "icon_emoji": ":rotating_light:",
            "attachments": [
                {
                    "color": color,
                    "blocks": blocks
                }
            ]
        }
        
        # Simple fallback for legacy Slack webhooks
        if config.webhook_url and 'hooks.slack.com' in config.webhook_url:
            payload_fallback = {
                "username": "Social Listening Bot",
                "icon_emoji": ":rotating_light:",
                "text": f"🚨 *{alert_dict.get('title', 'Alert')}*\n{alert_dict.get('message', '')}",
                "attachments": [
                    {
                        "color": color,
                        "fields": [
                            {"title": "Entity", "value": alert_dict.get('entity_name', 'N/A'), "short": True},
                            {"title": "Severity", "value": severity.upper(), "short": True},
                            {"title": "Type", "value": alert_dict.get('alert_type', 'N/A'), "short": True},
                            {"title": "Time", "value": alert_dict.get('created_at', 'N/A'), "short": True}
                        ]
                    }
                ]
            }
            payload = payload_fallback
        
        try:
            headers = {'Content-Type': 'application/json'}
            if config.webhook_headers:
                headers.update(config.webhook_headers)
            
            response = requests.post(
                config.webhook_url, 
                json=payload, 
                headers=headers,
                timeout=10
            )
            response.raise_for_status()
            
            self._log_notification(alert, 'slack', config.webhook_url, 
                                  f"Alert: {alert_dict.get('title', '')}", 
                                  json.dumps(payload), 'sent')
            return {'success': True, 'status_code': response.status_code}
            
        except Exception as e:
            logger.error(f"Failed to send Slack notification: {e}")
            self._log_notification(alert, 'slack', config.webhook_url, 
                                  f"Alert: {alert_dict.get('title', '')}", 
                                  json.dumps(payload), 'failed', str(e))
            return {'success': False, 'error': str(e)}
    
    def _send_zalo(self, alert: Any) -> Dict[str, Any]:
        """Send Zalo OA notification via Zalo API."""
        config = self.configs.get(NotificationChannel.ZALO)
        if not config:
            return {'success': False, 'error': 'Zalo not configured'}
        
        # Try to load Zalo config from notification config or Zalo collector config
        zalo_config_path = Path(__file__).parent.parent / 'config' / 'zalo_config.json'
        zalo_config = {}
        
        if hasattr(config, 'zalo_oa_id') and config.zalo_oa_id:
            zalo_config['oa_id'] = config.zalo_oa_id
            zalo_config['access_token'] = getattr(config, 'zalo_access_token', '')
            zalo_config['user_ids'] = getattr(config, 'zalo_user_ids', [])
        elif zalo_config_path.exists():
            try:
                with open(zalo_config_path) as f:
                    zalo_config = json.load(f)
            except Exception as e:
                logger.error(f"Failed to load Zalo config: {e}")
                return {'success': False, 'error': 'Zalo config not found'}
        else:
            return {'success': False, 'error': 'Zalo not configured'}
        
        if not zalo_config.get('access_token'):
            return {'success': False, 'error': 'Zalo access token not configured'}
        
        user_ids = zalo_config.get('notification_user_ids', zalo_config.get('user_ids', []))
        if not user_ids:
            return {'success': False, 'error': 'No Zalo user IDs configured for notifications'}
        
        alert_dict = alert.to_dict() if hasattr(alert, 'to_dict') else vars(alert)
        
        # Build Zalo message
        message = self._build_zalo_message(alert_dict)
        
        results = []
        for user_id in user_ids:
            try:
                # Zalo OA API: Send message to user
                url = "https://openapi.zalo.me/v2.0/oa/message"
                headers = {
                    'Content-Type': 'application/json',
                    'access_token': zalo_config['access_token']
                }
                payload = {
                    'recipient': {'user_id': user_id},
                    'message': {
                        'text': message
                    }
                }
                
                response = requests.post(url, json=payload, headers=headers, timeout=10)
                
                if response.status_code == 200:
                    self._log_notification(alert, 'zalo', user_id, 
                                          f"Alert: {alert_dict.get('title', '')}", 
                                          message, 'sent')
                    results.append({'user_id': user_id, 'success': True})
                else:
                    error_msg = response.text
                    logger.error(f"Zalo API error: {error_msg}")
                    self._log_notification(alert, 'zalo', user_id, 
                                          f"Alert: {alert_dict.get('title', '')}", 
                                          message, 'failed', error_msg)
                    results.append({'user_id': user_id, 'success': False, 'error': error_msg})
                    
            except Exception as e:
                logger.error(f"Failed to send Zalo to {user_id}: {e}")
                self._log_notification(alert, 'zalo', user_id, 
                                      f"Alert: {alert_dict.get('title', '')}", 
                                      message, 'failed', str(e))
                results.append({'user_id': user_id, 'success': False, 'error': str(e)})
        
        success_count = sum(1 for r in results if r['success'])
        return {
            'success': success_count > 0,
            'sent': success_count,
            'total': len(user_ids),
            'details': results
        }
    
    def _build_zalo_message(self, alert_dict: Dict) -> str:
        """Build Zalo message (max 2000 chars)."""
        severity_emoji = {
            'critical': '🚨',
            'high': '⚠️',
            'medium': '📢',
            'low': 'ℹ️'
        }
        emoji = severity_emoji.get(alert_dict.get('severity', 'medium'), '📢')
        
        # Zalo has a 2000 char limit
        message = f"{emoji} {alert_dict.get('title', 'Alert')}\n\n"
        message += f"📌 Thương hiệu: {alert_dict.get('entity_name', 'N/A')}\n"
        message += f"⚡ Mức độ: {alert_dict.get('severity', 'medium').upper()}\n"
        message += f"⏰ Thời gian: {alert_dict.get('created_at', 'N/A')}\n\n"
        message += f"💬 {alert_dict.get('message', '')[:500]}\n\n"
        message += "---\nSocial Listening - AZVIDI"
        
        return message[:2000]  # Zalo limit
    
    # =====================================================================
    # MESSAGE TEMPLATES
    # =====================================================================
    
    def _build_subject(self, alert_dict: Dict) -> str:
        """Build email subject."""
        severity = alert_dict.get('severity', 'medium').upper()
        entity = alert_dict.get('entity_name', 'Unknown')
        title = alert_dict.get('title', 'Alert')
        
        emoji_map = {
            'CRITICAL': '🚨',
            'HIGH': '⚠️',
            'MEDIUM': '📢',
            'LOW': 'ℹ️'
        }
        
        emoji = emoji_map.get(severity, '📢')
        return f"{emoji} [{severity}] {entity}: {title}"
    
    def _build_body(self, alert_dict: Dict) -> str:
        """Build plain text body."""
        lines = [
            f"ALERT: {alert_dict.get('title', 'Unknown Alert')}",
            "=" * 50,
            "",
            f"Entity: {alert_dict.get('entity_name', 'N/A')}",
            f"Type: {alert_dict.get('alert_type', 'N/A')}",
            f"Severity: {alert_dict.get('severity', 'medium').upper()}",
            f"Time: {alert_dict.get('created_at', 'N/A')}",
            "",
            "Message:",
            alert_dict.get('message', 'No details available'),
            "",
        ]
        
        # Add data details
        data = alert_dict.get('data', {})
        if data:
            lines.append("Details:")
            for key, value in data.items():
                lines.append(f"  - {key}: {value}")
            lines.append("")
        
        lines.extend([
            "---",
            "Social Listening Dashboard - AZVIDI",
            "This is an automated alert. Please do not reply."
        ])
        
        return "\n".join(lines)
    
    def _build_html_body(self, alert_dict: Dict) -> str:
        """Build HTML body for email."""
        severity = alert_dict.get('severity', 'medium')
        severity_colors = {
            'critical': '#dc3545',
            'high': '#fd7e14',
            'medium': '#ffc107',
            'low': '#17a2b8'
        }
        color = severity_colors.get(severity, '#6c757d')
        
        html = f"""
        <html>
        <body style="font-family: Arial, sans-serif; max-width: 600px; margin: 0 auto;">
            <div style="background-color: {color}; color: white; padding: 15px; text-align: center;">
                <h2 style="margin: 0;">🚨 {alert_dict.get('title', 'Alert')}</h2>
            </div>
            <div style="padding: 20px; border: 1px solid #ddd;">
                <table style="width: 100%;">
                    <tr>
                        <td style="padding: 5px; font-weight: bold;">Entity:</td>
                        <td style="padding: 5px;">{alert_dict.get('entity_name', 'N/A')}</td>
                    </tr>
                    <tr>
                        <td style="padding: 5px; font-weight: bold;">Type:</td>
                        <td style="padding: 5px;">{alert_dict.get('alert_type', 'N/A')}</td>
                    </tr>
                    <tr>
                        <td style="padding: 5px; font-weight: bold;">Severity:</td>
                        <td style="padding: 5px;">
                            <span style="background-color: {color}; color: white; padding: 3px 8px; border-radius: 3px;">
                                {severity.upper()}
                            </span>
                        </td>
                    </tr>
                    <tr>
                        <td style="padding: 5px; font-weight: bold;">Time:</td>
                        <td style="padding: 5px;">{alert_dict.get('created_at', 'N/A')}</td>
                    </tr>
                </table>
                <hr style="border: none; border-top: 1px solid #ddd; margin: 15px 0;">
                <p><strong>Message:</strong></p>
                <p style="background-color: #f8f9fa; padding: 10px; border-radius: 5px;">
                    {alert_dict.get('message', 'No details available')}
                </p>
                <hr style="border: none; border-top: 1px solid #ddd; margin: 15px 0;">
                <p style="color: #666; font-size: 12px;">
                    Social Listening Dashboard - AZVIDI<br>
                    This is an automated alert. Please do not reply.
                </p>
            </div>
        </body>
        </html>
        """
        return html
    
    def _build_telegram_message(self, alert_dict: Dict) -> str:
        """Build Telegram message with HTML formatting."""
        severity = alert_dict.get('severity', 'medium')
        severity_emoji = {
            'critical': '🚨',
            'high': '⚠️',
            'medium': '📢',
            'low': 'ℹ️'
        }
        emoji = severity_emoji.get(severity, '📢')
        
        message = f"""
{emoji} <b>{alert_dict.get('title', 'Alert')}</b>

<b>Entity:</b> {alert_dict.get('entity_name', 'N/A')}
<b>Severity:</b> {severity.upper()}
<b>Type:</b> {alert_dict.get('alert_type', 'N/A')}

{alert_dict.get('message', 'No details available')}

<b>Time:</b> {alert_dict.get('created_at', 'N/A')}

---
<i>Social Listening - AZVIDI</i>
"""
        return message.strip()
    
    # =====================================================================
    # LOGGING
    # =====================================================================
    
    def _log_notification(self, alert: Any, channel: str, recipient: str,
                         subject: str, message: str, status: str, 
                         error: str = None) -> int:
        """Log notification to database."""
        conn = self._get_db_connection()
        c = conn.cursor()
        
        alert_id = alert.id if hasattr(alert, 'id') else None
        
        c.execute('''
            INSERT INTO notification_logs 
            (alert_id, channel, recipient, subject, message, status, error_message)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        ''', (alert_id, channel, recipient, subject, message, status, error))
        
        log_id = c.lastrowid
        conn.commit()
        conn.close()
        
        return log_id
    
    def get_notification_history(self, limit: int = 100, 
                                 channel: str = None) -> List[Dict]:
        """Get notification history."""
        conn = self._get_db_connection()
        c = conn.cursor()
        
        query = "SELECT * FROM notification_logs WHERE 1=1"
        params = []
        
        if channel:
            query += " AND channel = ?"
            params.append(channel)
        
        query += " ORDER BY sent_at DESC LIMIT ?"
        params.append(limit)
        
        c.execute(query, params)
        rows = c.fetchall()
        conn.close()
        
        return [dict(row) for row in rows]


# =====================================================================
# CONVENIENCE FUNCTIONS
# =====================================================================

def setup_email_notifications(smtp_host: str, smtp_port: int, 
                             smtp_user: str, smtp_password: str,
                             from_email: str = None,
                             recipients: List[str] = None) -> NotificationConfig:
    """Quick setup for email notifications."""
    config = NotificationConfig(
        channel=NotificationChannel.EMAIL,
        smtp_host=smtp_host,
        smtp_port=smtp_port,
        smtp_user=smtp_user,
        smtp_password=smtp_password,
        from_email=from_email or smtp_user,
        recipients=recipients or []
    )
    
    manager = NotificationManager()
    manager.save_config(config)
    
    # Add recipients
    if recipients:
        for recipient in recipients:
            manager.add_recipient('email', recipient, recipient)
    
    return config


def setup_telegram_notifications(bot_token: str, 
                                 chat_ids: List[str]) -> NotificationConfig:
    """Quick setup for Telegram notifications."""
    config = NotificationConfig(
        channel=NotificationChannel.TELEGRAM,
        telegram_bot_token=bot_token,
        telegram_chat_ids=chat_ids
    )
    
    manager = NotificationManager()
    manager.save_config(config)
    
    # Add chat IDs as recipients
    for chat_id in chat_ids:
        manager.add_recipient('telegram', chat_id, chat_id)
    
    return config


def setup_webhook_notifications(webhook_url: str, 
                               headers: Dict[str, str] = None) -> NotificationConfig:
    """Quick setup for webhook notifications."""
    config = NotificationConfig(
        channel=NotificationChannel.WEBHOOK,
        webhook_url=webhook_url,
        webhook_headers=headers or {}
    )
    
    manager = NotificationManager()
    manager.save_config(config)
    
    return config


def setup_slack_notifications(webhook_url: str) -> NotificationConfig:
    """Quick setup for Slack notifications via Incoming Webhook.
    
    1. Go to https://api.slack.com/apps
    2. Create new app or select existing
    3. Enable Incoming Webhooks
    4. Create webhook URL for target channel
    5. Pass webhook URL to this function
    """
    config = NotificationConfig(
        channel=NotificationChannel.SLACK,
        webhook_url=webhook_url
    )
    
    manager = NotificationManager()
    manager.save_config(config)
    
    return config


def setup_zalo_notifications(oa_access_token: str, user_ids: List[str]) -> NotificationConfig:
    """Quick setup for Zalo OA notifications.
    
    1. Create Zalo Official Account at https://oa.zalo.me
    2. Get OA Access Token from Settings > API
    3. Get user_ids from users who follow your OA
    4. Pass token and user_ids to this function
    """
    config = NotificationConfig(
        channel=NotificationChannel.ZALO
    )
    # Store Zalo-specific config
    config.zalo_access_token = oa_access_token
    config.zalo_user_ids = user_ids
    
    manager = NotificationManager()
    manager.save_config(config)
    
    # Add user IDs as recipients
    for user_id in user_ids:
        manager.add_recipient('zalo', user_id, user_id)
    
    return config