#!/usr/bin/env python3
"""
Social Listening Dashboard - Scheduled Reports Module
Scheduled report generation with email delivery and history tracking.

Features:
- Daily/weekly automated reports
- Email delivery configuration
- Report history/archives
- Report templates
"""

from datetime import datetime, timedelta
from typing import Dict, List, Optional, Any
import sqlite3
import json
import os
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.mime.base import MIMEBase
from email import encoders
from pathlib import Path
import threading
import schedule
import time

# Database path
DB_PATH = Path(__file__).parent.parent / 'data' / 'social_listening.db'
REPORTS_DIR = Path(__file__).parent.parent / 'reports'


def get_db_connection():
    """Get database connection with row factory."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_reports_tables():
    """Initialize report-related database tables."""
    conn = get_db_connection()
    c = conn.cursor()
    
    # Scheduled reports table
    c.execute('''
        CREATE TABLE IF NOT EXISTS scheduled_reports (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            report_type TEXT NOT NULL,
            schedule_type TEXT NOT NULL,
            schedule_config TEXT,
            entities TEXT,
            days INTEGER DEFAULT 7,
            email_recipients TEXT,
            email_subject TEXT,
            is_active INTEGER DEFAULT 1,
            last_run TIMESTAMP,
            next_run TIMESTAMP,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    
    # Report history table
    c.execute('''
        CREATE TABLE IF NOT EXISTS report_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            scheduled_report_id INTEGER,
            report_type TEXT NOT NULL,
            file_path TEXT,
            file_format TEXT,
            file_size INTEGER,
            status TEXT DEFAULT 'pending',
            error_message TEXT,
            email_sent INTEGER DEFAULT 0,
            generated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (scheduled_report_id) REFERENCES scheduled_reports(id)
        )
    ''')
    
    # Email configs table
    c.execute('''
        CREATE TABLE IF NOT EXISTS email_configs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            smtp_host TEXT NOT NULL,
            smtp_port INTEGER DEFAULT 587,
            smtp_user TEXT,
            smtp_password TEXT,
            from_email TEXT NOT NULL,
            use_tls INTEGER DEFAULT 1,
            is_default INTEGER DEFAULT 0,
            is_active INTEGER DEFAULT 1,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    
    conn.commit()
    conn.close()
    
    # Ensure reports directory exists
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)


# =============================================================================
# SCHEDULED REPORTS MANAGEMENT
# =============================================================================

def create_scheduled_report(
    name: str,
    report_type: str,
    schedule_type: str,
    schedule_config: Dict = None,
    entities: List[str] = None,
    days: int = 7,
    email_recipients: List[str] = None,
    email_subject: str = None
) -> Dict:
    """
    Create a new scheduled report.
    
    Args:
        name: Report name
        report_type: Type of report ('overview', 'competitor', 'sentiment', 'health', 'full')
        schedule_type: 'daily', 'weekly', 'monthly', or 'custom'
        schedule_config: Additional schedule config (e.g., {'hour': 8, 'day_of_week': 'monday'})
        entities: List of entities to include
        days: Number of days to include in report
        email_recipients: List of email addresses
        email_subject: Custom email subject
    
    Returns:
        Created scheduled report configuration
    """
    conn = get_db_connection()
    c = conn.cursor()
    
    # Calculate next run time
    next_run = _calculate_next_run(schedule_type, schedule_config)
    
    c.execute('''
        INSERT INTO scheduled_reports 
        (name, report_type, schedule_type, schedule_config, entities, days, 
         email_recipients, email_subject, is_active, next_run)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, 1, ?)
    ''', (
        name,
        report_type,
        schedule_type,
        json.dumps(schedule_config) if schedule_config else None,
        json.dumps(entities) if entities else None,
        days,
        json.dumps(email_recipients) if email_recipients else None,
        email_subject,
        next_run.isoformat() if next_run else None
    ))
    
    report_id = c.lastrowid
    conn.commit()
    conn.close()
    
    return get_scheduled_report(report_id)


def get_scheduled_report(report_id: int) -> Optional[Dict]:
    """Get a scheduled report by ID."""
    conn = get_db_connection()
    c = conn.cursor()
    c.execute('SELECT * FROM scheduled_reports WHERE id = ?', (report_id,))
    row = c.fetchone()
    conn.close()
    
    if row:
        return _row_to_report_dict(row)
    return None


def list_scheduled_reports(active_only: bool = True) -> List[Dict]:
    """
    List all scheduled reports.
    
    Args:
        active_only: If True, only return active reports
    
    Returns:
        List of scheduled reports
    """
    conn = get_db_connection()
    c = conn.cursor()
    
    query = 'SELECT * FROM scheduled_reports'
    if active_only:
        query += ' WHERE is_active = 1'
    query += ' ORDER BY next_run ASC'
    
    c.execute(query)
    rows = c.fetchall()
    conn.close()
    
    return [_row_to_report_dict(row) for row in rows]


def update_scheduled_report(report_id: int, **kwargs) -> Optional[Dict]:
    """
    Update a scheduled report.
    
    Supports updating: name, report_type, schedule_type, schedule_config,
    entities, days, email_recipients, email_subject, is_active
    """
    conn = get_db_connection()
    c = conn.cursor()
    
    # Check if report exists
    c.execute('SELECT id FROM scheduled_reports WHERE id = ?', (report_id,))
    if not c.fetchone():
        conn.close()
        return None
    
    # Build update query
    valid_fields = [
        'name', 'report_type', 'schedule_type', 'schedule_config',
        'entities', 'days', 'email_recipients', 'email_subject', 'is_active'
    ]
    
    updates = []
    params = []
    
    for field in valid_fields:
        if field in kwargs:
            if field in ('schedule_config', 'entities', 'email_recipients'):
                updates.append(f'{field} = ?')
                params.append(json.dumps(kwargs[field]) if kwargs[field] else None)
            else:
                updates.append(f'{field} = ?')
                params.append(kwargs[field])
    
    if not updates:
        conn.close()
        return get_scheduled_report(report_id)
    
    updates.append('updated_at = CURRENT_TIMESTAMP')
    
    # Recalculate next run if schedule changed
    if 'schedule_type' in kwargs or 'schedule_config' in kwargs:
        c.execute('SELECT schedule_type, schedule_config FROM scheduled_reports WHERE id = ?', (report_id,))
        current = c.fetchone()
        schedule_type = kwargs.get('schedule_type', current['schedule_type'])
        schedule_config = kwargs.get('schedule_config', json.loads(current['schedule_config']) if current['schedule_config'] else None)
        next_run = _calculate_next_run(schedule_type, schedule_config)
        updates.append('next_run = ?')
        params.append(next_run.isoformat() if next_run else None)
    
    params.append(report_id)
    
    c.execute(f'UPDATE scheduled_reports SET {", ".join(updates)} WHERE id = ?', params)
    conn.commit()
    conn.close()
    
    return get_scheduled_report(report_id)


def delete_scheduled_report(report_id: int) -> bool:
    """Delete a scheduled report."""
    conn = get_db_connection()
    c = conn.cursor()
    c.execute('DELETE FROM scheduled_reports WHERE id = ?', (report_id,))
    affected = c.rowcount
    conn.commit()
    conn.close()
    return affected > 0


def _row_to_report_dict(row) -> Dict:
    """Convert database row to dictionary with parsed JSON fields."""
    return {
        'id': row['id'],
        'name': row['name'],
        'report_type': row['report_type'],
        'schedule_type': row['schedule_type'],
        'schedule_config': json.loads(row['schedule_config']) if row['schedule_config'] else None,
        'entities': json.loads(row['entities']) if row['entities'] else None,
        'days': row['days'],
        'email_recipients': json.loads(row['email_recipients']) if row['email_recipients'] else None,
        'email_subject': row['email_subject'],
        'is_active': bool(row['is_active']),
        'last_run': row['last_run'],
        'next_run': row['next_run'],
        'created_at': row['created_at'],
        'updated_at': row['updated_at']
    }


def _calculate_next_run(schedule_type: str, schedule_config: Dict = None) -> Optional[datetime]:
    """Calculate the next run time based on schedule type."""
    now = datetime.now()
    config = schedule_config or {}
    
    if schedule_type == 'daily':
        hour = config.get('hour', 8)
        minute = config.get('minute', 0)
        next_run = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
        if next_run <= now:
            next_run += timedelta(days=1)
        return next_run
    
    elif schedule_type == 'weekly':
        day_of_week = config.get('day_of_week', 'monday').lower()
        hour = config.get('hour', 8)
        minute = config.get('minute', 0)
        
        days_map = {'monday': 0, 'tuesday': 1, 'wednesday': 2, 'thursday': 3,
                    'friday': 4, 'saturday': 5, 'sunday': 6}
        
        target_day = days_map.get(day_of_week, 0)
        current_day = now.weekday()
        
        days_ahead = target_day - current_day
        if days_ahead <= 0:
            days_ahead += 7
        
        next_run = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
        next_run += timedelta(days=days_ahead)
        return next_run
    
    elif schedule_type == 'monthly':
        day = config.get('day', 1)
        hour = config.get('hour', 8)
        minute = config.get('minute', 0)
        
        next_run = now.replace(day=day, hour=hour, minute=minute, second=0, microsecond=0)
        if next_run <= now:
            month = now.month + 1
            year = now.year
            if month > 12:
                month = 1
                year += 1
            next_run = next_run.replace(year=year, month=month)
        return next_run
    
    return None


# =============================================================================
# REPORT GENERATION AND EXECUTION
# =============================================================================

def execute_scheduled_report(report_id: int) -> Dict:
    """
    Execute a scheduled report and generate the output file.
    
    Returns:
        Report execution result with file path and status
    """
    report = get_scheduled_report(report_id)
    if not report:
        return {'success': False, 'error': 'Report not found'}
    
    from exports import generate_pdf_report, generate_excel_export
    
    # Create history entry
    history_id = _create_history_entry(report_id, report['report_type'])
    
    try:
        # Generate the report
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        filename = f"{report['name'].replace(' ', '_')}_{timestamp}"
        
        if report['report_type'] == 'full':
            # Full report generates Excel
            file_path = generate_excel_export(
                export_type='full',
                days=report['days'],
                entities=report['entities'],
                output_path=str(REPORTS_DIR / f'{filename}.xlsx')
            )
            file_format = 'excel'
        else:
            # Other types generate PDF
            file_path = generate_pdf_report(
                report_type=report['report_type'],
                days=report['days'],
                entities=report['entities'],
                output_path=str(REPORTS_DIR / f'{filename}.pdf')
            )
            file_format = 'pdf'
        
        # Get file size
        file_size = os.path.getsize(file_path) if os.path.exists(file_path) else 0
        
        # Update history entry
        _update_history_entry(history_id, {
            'file_path': file_path,
            'file_format': file_format,
            'file_size': file_size,
            'status': 'completed'
        })
        
        # Send email if recipients configured
        email_sent = False
        if report['email_recipients']:
            email_sent = _send_report_email(
                report=report,
                file_path=file_path,
                file_format=file_format
            )
            _update_history_entry(history_id, {'email_sent': 1 if email_sent else 0})
        
        # Update last_run and next_run
        conn = get_db_connection()
        c = conn.cursor()
        next_run = _calculate_next_run(report['schedule_type'], report['schedule_config'])
        c.execute('''
            UPDATE scheduled_reports 
            SET last_run = CURRENT_TIMESTAMP, next_run = ?
            WHERE id = ?
        ''', (next_run.isoformat() if next_run else None, report_id))
        conn.commit()
        conn.close()
        
        return {
            'success': True,
            'history_id': history_id,
            'file_path': file_path,
            'file_format': file_format,
            'file_size': file_size,
            'email_sent': email_sent
        }
        
    except Exception as e:
        # Update history with error
        _update_history_entry(history_id, {
            'status': 'failed',
            'error_message': str(e)
        })
        return {
            'success': False,
            'error': str(e),
            'history_id': history_id
        }


def _create_history_entry(report_id: int, report_type: str) -> int:
    """Create a new history entry for report execution."""
    conn = get_db_connection()
    c = conn.cursor()
    c.execute('''
        INSERT INTO report_history (scheduled_report_id, report_type, status)
        VALUES (?, ?, 'running')
    ''', (report_id, report_type))
    history_id = c.lastrowid
    conn.commit()
    conn.close()
    return history_id


def _update_history_entry(history_id: int, updates: Dict):
    """Update a history entry."""
    conn = get_db_connection()
    c = conn.cursor()
    
    set_clauses = []
    params = []
    
    for key, value in updates.items():
        set_clauses.append(f'{key} = ?')
        params.append(value)
    
    params.append(history_id)
    c.execute(f'UPDATE report_history SET {", ".join(set_clauses)} WHERE id = ?', params)
    conn.commit()
    conn.close()


# =============================================================================
# EMAIL DELIVERY
# =============================================================================

def configure_email(
    name: str,
    smtp_host: str,
    smtp_port: int = 587,
    smtp_user: str = None,
    smtp_password: str = None,
    from_email: str = None,
    use_tls: bool = True,
    is_default: bool = False
) -> Dict:
    """
    Configure email settings for report delivery.
    
    Args:
        name: Configuration name
        smtp_host: SMTP server host
        smtp_port: SMTP port (default 587 for TLS)
        smtp_user: SMTP username
        smtp_password: SMTP password
        from_email: From email address
        use_tls: Whether to use TLS
        is_default: Set as default configuration
    
    Returns:
        Created email configuration
    """
    conn = get_db_connection()
    c = conn.cursor()
    
    # If setting as default, unset other defaults
    if is_default:
        c.execute('UPDATE email_configs SET is_default = 0')
    
    c.execute('''
        INSERT INTO email_configs 
        (name, smtp_host, smtp_port, smtp_user, smtp_password, from_email, use_tls, is_default)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
    ''', (name, smtp_host, smtp_port, smtp_user, smtp_password, from_email, use_tls, is_default))
    
    config_id = c.lastrowid
    conn.commit()
    conn.close()
    
    return get_email_config(config_id)


def get_email_config(config_id: int = None) -> Optional[Dict]:
    """Get email configuration by ID or default configuration."""
    conn = get_db_connection()
    c = conn.cursor()
    
    if config_id:
        c.execute('SELECT * FROM email_configs WHERE id = ?', (config_id,))
    else:
        c.execute('SELECT * FROM email_configs WHERE is_default = 1 AND is_active = 1')
    
    row = c.fetchone()
    conn.close()
    
    if row:
        return {
            'id': row['id'],
            'name': row['name'],
            'smtp_host': row['smtp_host'],
            'smtp_port': row['smtp_port'],
            'smtp_user': row['smtp_user'],
            'smtp_password': '***',  # Don't expose password
            'from_email': row['from_email'],
            'use_tls': bool(row['use_tls']),
            'is_default': bool(row['is_default'])
        }
    return None


def list_email_configs(active_only: bool = True) -> List[Dict]:
    """List all email configurations."""
    conn = get_db_connection()
    c = conn.cursor()
    
    query = 'SELECT id, name, smtp_host, smtp_port, from_email, use_tls, is_default FROM email_configs'
    if active_only:
        query += ' WHERE is_active = 1'
    
    c.execute(query)
    rows = c.fetchall()
    conn.close()
    
    return [dict(row) for row in rows]


def _send_report_email(report: Dict, file_path: str, file_format: str) -> bool:
    """
    Send report via email.
    
    Returns:
        True if email sent successfully
    """
    from exports import REPORTLAB_AVAILABLE
    
    # Get email configuration
    config = get_email_config()
    if not config:
        print("Warning: No email configuration found")
        return False
    
    try:
        # Create email
        msg = MIMEMultipart()
        msg['From'] = config['from_email']
        msg['To'] = ', '.join(report['email_recipients'])
        msg['Subject'] = report['email_subject'] or f"Social Listening Report: {report['name']}"
        
        # Email body
        body = f"""
Hello,

Please find attached your scheduled {report['report_type']} report.

Report Details:
- Name: {report['name']}
- Type: {report['report_type'].title()}
- Period: Last {report['days']} days
- Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}

This is an automated report from the AZVIDI Social Listening Dashboard.

Best regards,
AZVIDI Analytics Team
        """
        msg.attach(MIMEText(body, 'plain'))
        
        # Attach file
        with open(file_path, 'rb') as f:
            part = MIMEBase('application', 'octet-stream')
            part.set_payload(f.read())
            encoders.encode_base64(part)
            filename = os.path.basename(file_path)
            part.add_header('Content-Disposition', f'attachment; filename="{filename}"')
            msg.attach(part)
        
        # Send email
        with smtplib.SMTP(config['smtp_host'], config['smtp_port']) as server:
            if config['use_tls']:
                server.starttls()
            if config.get('smtp_user'):
                # Get actual password from DB
                conn = get_db_connection()
                c = conn.cursor()
                c.execute('SELECT smtp_password FROM email_configs WHERE id = ?', (config['id'],))
                password = c.fetchone()['smtp_password']
                conn.close()
                server.login(config['smtp_user'], password)
            
            server.send_message(msg)
        
        return True
        
    except Exception as e:
        print(f"Error sending email: {e}")
        return False


# =============================================================================
# REPORT HISTORY
# =============================================================================

def get_report_history(
    scheduled_report_id: int = None,
    limit: int = 50,
    status: str = None
) -> List[Dict]:
    """
    Get report execution history.
    
    Args:
        scheduled_report_id: Filter by specific report
        limit: Maximum number of records
        status: Filter by status ('completed', 'failed', 'running')
    
    Returns:
        List of history entries
    """
    conn = get_db_connection()
    c = conn.cursor()
    
    query = 'SELECT * FROM report_history'
    params = []
    conditions = []
    
    if scheduled_report_id:
        conditions.append('scheduled_report_id = ?')
        params.append(scheduled_report_id)
    if status:
        conditions.append('status = ?')
        params.append(status)
    
    if conditions:
        query += ' WHERE ' + ' AND '.join(conditions)
    
    query += ' ORDER BY generated_at DESC LIMIT ?'
    params.append(limit)
    
    c.execute(query, params)
    rows = c.fetchall()
    conn.close()
    
    return [dict(row) for row in rows]


def delete_report_history(history_id: int) -> bool:
    """Delete a history entry and its associated file."""
    conn = get_db_connection()
    c = conn.cursor()
    
    # Get file path before deletion
    c.execute('SELECT file_path FROM report_history WHERE id = ?', (history_id,))
    row = c.fetchone()
    
    if row and row['file_path']:
        file_path = row['file_path']
        # Delete file if exists
        if os.path.exists(file_path):
            os.remove(file_path)
    
    c.execute('DELETE FROM report_history WHERE id = ?', (history_id,))
    conn.commit()
    conn.close()
    
    return True


def clear_old_history(days: int = 30) -> int:
    """Delete history entries older than specified days."""
    conn = get_db_connection()
    c = conn.cursor()
    
    # Get files to delete
    c.execute('''
        SELECT file_path FROM report_history 
        WHERE generated_at < datetime('now', '-' || ? || ' days')
    ''', (days,))
    
    for row in c.fetchall():
        if row['file_path'] and os.path.exists(row['file_path']):
            os.remove(row['file_path'])
    
    # Delete history records
    c.execute('''
        DELETE FROM report_history 
        WHERE generated_at < datetime('now', '-' || ? || ' days')
    ''', (days,))
    
    deleted = c.rowcount
    conn.commit()
    conn.close()
    
    return deleted


# =============================================================================
# SCHEDULER BACKGROUND THREAD
# =============================================================================

_scheduler_running = False
_scheduler_thread = None


def start_scheduler():
    """Start the report scheduler in a background thread."""
    global _scheduler_running, _scheduler_thread
    
    if _scheduler_running:
        return False
    
    _scheduler_running = True
    
    def run_scheduler():
        while _scheduler_running:
            try:
                _check_and_run_reports()
            except Exception as e:
                print(f"Scheduler error: {e}")
            
            # Check every minute
            time.sleep(60)
    
    _scheduler_thread = threading.Thread(target=run_scheduler, daemon=True)
    _scheduler_thread.start()
    return True


def stop_scheduler():
    """Stop the report scheduler."""
    global _scheduler_running
    _scheduler_running = False
    return True


def _check_and_run_reports():
    """Check for reports due to run and execute them."""
    conn = get_db_connection()
    c = conn.cursor()
    
    # Find reports due to run
    c.execute('''
        SELECT id FROM scheduled_reports 
        WHERE is_active = 1 
        AND next_run <= datetime('now')
    ''')
    
    due_reports = [row['id'] for row in c.fetchall()]
    conn.close()
    
    for report_id in due_reports:
        try:
            result = execute_scheduled_report(report_id)
            if result['success']:
                print(f"Report {report_id} executed successfully")
            else:
                print(f"Report {report_id} failed: {result.get('error')}")
        except Exception as e:
            print(f"Error executing report {report_id}: {e}")


def get_scheduler_status() -> Dict:
    """Get scheduler status."""
    return {
        'running': _scheduler_running,
        'thread_alive': _scheduler_thread.is_alive() if _scheduler_thread else False,
        'pending_reports': len([
            r for r in list_scheduled_reports(active_only=True)
            if r['next_run'] and datetime.fromisoformat(r['next_run']) <= datetime.now()
        ])
    }


# =============================================================================
# UTILITY FUNCTIONS
# =============================================================================

def generate_report_now(
    report_type: str,
    days: int = 7,
    entities: List[str] = None,
    format: str = 'pdf'
) -> str:
    """
    Generate a report immediately without scheduling.
    
    Returns:
        Path to generated file
    """
    from exports import generate_pdf_report, generate_excel_export
    
    timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
    filename = f"on_demand_{report_type}_{timestamp}"
    
    if format == 'excel' or report_type == 'full':
        return generate_excel_export(
            export_type='full',
            days=days,
            entities=entities,
            output_path=str(REPORTS_DIR / f'{filename}.xlsx')
        )
    else:
        return generate_pdf_report(
            report_type=report_type,
            days=days,
            entities=entities,
            output_path=str(REPORTS_DIR / f'{filename}.pdf')
        )


def get_available_reports() -> List[Dict]:
    """Get list of available report files."""
    reports = []
    
    if not REPORTS_DIR.exists():
        return reports
    
    for file_path in REPORTS_DIR.glob('*'):
        if file_path.is_file() and file_path.suffix in ('.pdf', '.xlsx', '.csv'):
            stat = file_path.stat()
            reports.append({
                'filename': file_path.name,
                'path': str(file_path),
                'format': file_path.suffix[1:],
                'size': stat.st_size,
                'created': datetime.fromtimestamp(stat.st_ctime).isoformat()
            })
    
    # Sort by creation time, newest first
    reports.sort(key=lambda x: x['created'], reverse=True)
    
    return reports


# Initialize tables on module load
init_reports_tables()