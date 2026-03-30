#!/usr/bin/env python3
"""
Social Listening Dashboard - Crisis Alert System
Enhanced real-time crisis detection and multi-channel alerting for Vietnamese real estate.

Features:
- Vietnamese crisis keyword detection (lừa đảo, phản đối, tố cáo, etc.)
- Crisis pattern recognition (spikes, trends, viral content)
- Real-time push notifications (Zalo, Slack, Telegram, Email)
- Priority escalation for critical alerts
- Crisis incident tracking and management
"""

from datetime import datetime, timedelta
from typing import Dict, List, Optional, Any, Tuple
from dataclasses import dataclass, field
from enum import Enum
import json
import sqlite3
import re
import logging
from pathlib import Path
import math

# Import existing modules
try:
    from alerts import AlertEngine, AlertRule, Alert, AlertType, AlertSeverity
    from notifications import NotificationManager, NotificationChannel
    ALERTS_AVAILABLE = True
except ImportError:
    ALERTS_AVAILABLE = False

logger = logging.getLogger(__name__)

# Database path
DB_PATH = Path(__file__).parent.parent / 'data' / 'social_listening.db'


class CrisisLevel(Enum):
    """Crisis severity levels."""
    LOW = "low"                  # Minor issue, monitor
    MEDIUM = "medium"            # Potential issue, investigate
    HIGH = "high"                # Significant issue, act soon
    CRITICAL = "critical"        # Urgent, act immediately
    EMERGENCY = "emergency"      # Full crisis response needed


class CrisisCategory(Enum):
    """Categories of crisis situations."""
    FRAUD = "fraud"              # Lừa đảo, scam allegations
    LEGAL = "legal"              # Kiện tụng, legal disputes
    PROTEST = "protest"          # Phản đối, demonstrations
    MEDIA = "media"             # Báo chí, press coverage
    QUALITY = "quality"          # Chất lượng, construction issues
    FINANCIAL = "financial"      # Tài chính, payment issues
    SAFETY = "safety"           # An toàn, safety concerns
    REPUTATION = "reputation"   # Uy tín, reputation damage
    VIRAL = "viral"             # Viral negative content


@dataclass
class CrisisKeyword:
    """Vietnamese crisis keyword with metadata."""
    keyword: str
    category: CrisisCategory
    severity_weight: float = 1.0  # How much this keyword contributes to crisis score
    variations: List[str] = field(default_factory=list)  # Common variations
    context_required: bool = False  # Some keywords need context


# Vietnamese Crisis Keywords Database
CRISIS_KEYWORDS = [
    # Fraud/Scam keywords
    CrisisKeyword("lừa đảo", CrisisCategory.FRAUD, 5.0, ["lừa", "lừa người", "bịp", "bịp bợm"]),
    CrisisKeyword("scam", CrisisCategory.FRAUD, 5.0, ["scam đất", "scam dự án"]),
    CrisisKeyword("tố cáo", CrisisCategory.FRAUD, 4.5, ["tố", "đen báo"]),
    CrisisKeyword("bóc phốt", CrisisCategory.FRAUD, 4.0, ["boc phot", "vạch trần"]),
    CrisisKeyword("chiêu trò", CrisisCategory.FRAUD, 3.5, ["chiêu", "mánh khóe"]),
    CrisisKeyword("tiền mất", CrisisCategory.FRAUD, 4.0, ["mất tiền", "tiền đi", "bùng tiền"]),
    
    # Legal issues
    CrisisKeyword("kiện", CrisisCategory.LEGAL, 4.5, ["kiện tụng", "ra tòa", "ra tòa"]),
    CrisisKeyword("tranh chấp", CrisisCategory.LEGAL, 4.0, ["tranh chấp đất", "đất tranh chấp"]),
    CrisisKeyword("pháp lý", CrisisCategory.LEGAL, 3.5, ["sổ hồng", "pháp lý không rõ"]),
    CrisisKeyword("sai phạm", CrisisCategory.LEGAL, 4.0, ["vi phạm", "sai"]),
    CrisisKeyword("hủy bỏ", CrisisCategory.LEGAL, 3.5, ["hủy hợp đồng", "hủy giao dịch"]),
    
    # Protest/Opposition
    CrisisKeyword("phản đối", CrisisCategory.PROTEST, 4.5, ["chống", "không đồng ý"]),
    CrisisKeyword("biểu tình", CrisisCategory.PROTEST, 5.0, ["đi biểu tình", "đứng lên"]),
    CrisisKeyword("tập trung", CrisisCategory.PROTEST, 3.5, ["tập trung khiếu nại"]),
    CrisisKeyword("khiếu nại", CrisisCategory.PROTEST, 3.5, ["làm đơn", "lên cơ quan"]),
    
    # Media coverage
    CrisisKeyword("báo chí", CrisisCategory.MEDIA, 4.0, ["trên báo", "báo viết", "đài"]),
    CrisisKeyword("truyền hình", CrisisCategory.MEDIA, 4.5, ["vnews", "vtv"]),
    CrisisKeyword("đăng bài", CrisisCategory.MEDIA, 3.0, ["lan truyền", "viral"]),
    CrisisKeyword("hot", CrisisCategory.MEDIA, 2.5, ["nóng", "trending"]),
    
    # Quality issues
    CrisisKeyword("nứt", CrisisCategory.QUALITY, 4.0, ["nứt tường", "nứt sàn"]),
    CrisisKeyword("dột", CrisisCategory.QUALITY, 3.5, ["dột nước", "thấm"]),
    CrisisKeyword("sai thiết kế", CrisisCategory.QUALITY, 3.5, ["khác thiết kế"]),
    CrisisKeyword("chậm tiến độ", CrisisCategory.QUALITY, 3.0, ["trễ", "chậm giao nhà"]),
    CrisisKeyword("chất lượng kém", CrisisCategory.QUALITY, 4.0, ["kém", "bại"]),
    
    # Financial issues
    CrisisKeyword("nợ", CrisisCategory.FINANCIAL, 3.5, ["nợ xấu", "không trả nợ"]),
    CrisisKeyword("bùng vốn", CrisisCategory.FINANCIAL, 4.5, ["bùng tiền", "ôm tiền"]),
    CrisisKeyword("phạt", CrisisCategory.FINANCIAL, 3.0, ["phạt tiền", "phạt hành chính"]),
    
    # Safety concerns
    CrisisKeyword("sập", CrisisCategory.SAFETY, 5.0, ["sập nhà", "sập công trường"]),
    CrisisKeyword("cháy", CrisisCategory.SAFETY, 5.0, ["hỏa hoạn", "bốc cháy"]),
    CrisisKeyword("nguy hiểm", CrisisCategory.SAFETY, 4.5, ["không an toàn", "rủi ro"]),
    CrisisKeyword("tai nạn", CrisisCategory.SAFETY, 4.5, ["tai nạn lao động"]),
    
    # Reputation damage
    CrisisKeyword("bóc phốt", CrisisCategory.REPUTATION, 4.0, ["vạch trần", "lật mặt"]),
    CrisisKeyword("cảnh báo", CrisisCategory.REPUTATION, 3.5, ["báo động", "nhắc nhở"]),
    CrisisKeyword("tránh", CrisisCategory.REPUTATION, 3.5, ["nên tránh", "đừng mua"]),
    CrisisKeyword("đừng đầu tư", CrisisCategory.REPUTATION, 4.0, ["đừng mua", "không nên mua"]),
    
    # Viral content
    CrisisKeyword("viral", CrisisCategory.VIRAL, 3.5, ["lan truyền", "hot"]),
    CrisisKeyword("share nhiều", CrisisCategory.VIRAL, 3.0, ["nhiều người xem"]),
    CrisisKeyword("tiktok video", CrisisCategory.VIRAL, 3.0, ["video", "clip"]),
]


class CrisisAlertSystem:
    """
    Enhanced crisis alert system with Vietnamese real estate context.
    """
    
    def __init__(self, db_path: str = None):
        self.db_path = db_path or str(DB_PATH)
        self.alert_engine = AlertEngine(self.db_path) if ALERTS_AVAILABLE else None
        self.notification_manager = NotificationManager(self.db_path) if ALERTS_AVAILABLE else None
        self._init_crisis_tables()
    
    def _get_db_connection(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn
    
    def _init_crisis_tables(self):
        """Initialize crisis-specific database tables."""
        conn = self._get_db_connection()
        c = conn.cursor()
        
        # Crisis incidents table
        c.execute('''
            CREATE TABLE IF NOT EXISTS crisis_incidents (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                incident_type TEXT NOT NULL,
                brand TEXT NOT NULL,
                severity TEXT NOT NULL DEFAULT 'medium',
                title TEXT NOT NULL,
                description TEXT,
                keywords_detected TEXT,
                mention_count INTEGER DEFAULT 0,
                sentiment_score REAL DEFAULT 0.0,
                first_seen TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                last_seen TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                status TEXT DEFAULT 'active',
                assigned_to TEXT,
                resolution_notes TEXT,
                resolved_at TIMESTAMP,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        
        # Crisis keywords tracking
        c.execute('''
            CREATE TABLE IF NOT EXISTS crisis_keyword_hits (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                incident_id INTEGER,
                keyword TEXT NOT NULL,
                category TEXT NOT NULL,
                severity_weight REAL DEFAULT 1.0,
                mention_id INTEGER,
                content_snippet TEXT,
                platform TEXT,
                author TEXT,
                posted_at TIMESTAMP,
                detected_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (incident_id) REFERENCES crisis_incidents(id)
            )
        ''')
        
        # Crisis response actions
        c.execute('''
            CREATE TABLE IF NOT EXISTS crisis_actions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                incident_id INTEGER NOT NULL,
                action_type TEXT NOT NULL,
                action_description TEXT,
                action_by TEXT,
                action_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                result TEXT,
                FOREIGN KEY (incident_id) REFERENCES crisis_incidents(id)
            )
        ''')
        
        # Crisis notification log
        c.execute('''
            CREATE TABLE IF NOT EXISTS crisis_notifications (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                incident_id INTEGER NOT NULL,
                channel TEXT NOT NULL,
                recipient TEXT,
                status TEXT DEFAULT 'pending',
                sent_at TIMESTAMP,
                error TEXT,
                FOREIGN KEY (incident_id) REFERENCES crisis_incidents(id)
            )
        ''')
        
        conn.commit()
        conn.close()
    
    # =====================================================================
    # CRISIS DETECTION
    # =====================================================================
    
    def detect_crisis_keywords(self, text: str) -> List[Dict]:
        """Detect crisis keywords in text and return matches with scores."""
        text_lower = text.lower()
        matches = []
        
        for kw in CRISIS_KEYWORDS:
            # Check main keyword
            if kw.keyword.lower() in text_lower:
                matches.append({
                    'keyword': kw.keyword,
                    'category': kw.category.value,
                    'weight': kw.severity_weight,
                    'matched_variations': [kw.keyword]
                })
            # Check variations
            else:
                for var in kw.variations:
                    if var.lower() in text_lower:
                        matches.append({
                            'keyword': kw.keyword,
                            'category': kw.category.value,
                            'weight': kw.severity_weight * 0.8,  # Slightly less weight for variations
                            'matched_variations': [var]
                        })
                        break
        
        return matches
    
    def calculate_crisis_score(self, matches: List[Dict], 
                               mention_count: int = 1,
                               engagement: float = 0.0,
                               recency_hours: float = 24.0) -> float:
        """
        Calculate crisis severity score (0-100).
        
        Factors:
        - Keyword severity weights
        - Mention count (exponential)
        - Engagement score
        - Recency (more recent = more urgent)
        """
        if not matches:
            return 0.0
        
        # Base score from keywords
        keyword_score = sum(m['weight'] for m in matches)
        
        # Cap keyword score to prevent inflation
        keyword_score = min(keyword_score, 50)
        
        # Mention multiplier (logarithmic scale)
        mention_multiplier = 1 + min(math.log10(max(mention_count, 1)) * 2, 5)
        
        # Engagement multiplier
        engagement_multiplier = 1 + min(engagement / 1000, 2)
        
        # Recency factor (more recent = higher urgency)
        recency_factor = max(1.0, 24.0 / max(recency_hours, 1.0))
        
        # Combined score
        raw_score = keyword_score * mention_multiplier * engagement_multiplier * recency_factor
        
        # Normalize to 0-100
        crisis_score = min(raw_score, 100)
        
        return round(crisis_score, 2)
    
    def determine_crisis_level(self, score: float) -> CrisisLevel:
        """Determine crisis level from score."""
        if score >= 80:
            return CrisisLevel.EMERGENCY
        elif score >= 60:
            return CrisisLevel.CRITICAL
        elif score >= 40:
            return CrisisLevel.HIGH
        elif score >= 20:
            return CrisisLevel.MEDIUM
        else:
            return CrisisLevel.LOW
    
    def categorize_crisis(self, matches: List[Dict]) -> Tuple[CrisisCategory, Dict]:
        """Categorize crisis and return primary category with breakdown."""
        category_scores = {}
        
        for m in matches:
            cat = m['category']
            if cat not in category_scores:
                category_scores[cat] = 0
            category_scores[cat] += m['weight']
        
        if not category_scores:
            return CrisisCategory.REPUTATION, {}
        
        # Find primary category
        primary = max(category_scores.items(), key=lambda x: x[1])
        primary_category = CrisisCategory(primary[0])
        
        # Normalize scores
        total = sum(category_scores.values())
        breakdown = {k: round(v/total*100, 1) for k, v in category_scores.items()}
        
        return primary_category, breakdown
    
    def scan_mentions_for_crisis(self, hours: int = 24, limit: int = 1000) -> List[Dict]:
        """Scan recent mentions for potential crisis situations."""
        conn = self._get_db_connection()
        c = conn.cursor()
        
        c.execute('''
            SELECT id, brand, content, author, platform, sentiment, 
                   engagement, posted_at, collected_at
            FROM mentions
            WHERE collected_at >= datetime('now', '-' || ? || ' hours')
            ORDER BY collected_at DESC
            LIMIT ?
        ''', (hours, limit))
        
        mentions = c.fetchall()
        conn.close()
        
        crisis_mentions = []
        for mention in mentions:
            matches = self.detect_crisis_keywords(mention['content'])
            if matches:
                score = self.calculate_crisis_score(
                    matches, 
                    mention_count=1,
                    engagement=mention['engagement'] or 0
                )
                
                crisis_mentions.append({
                    'mention_id': mention['id'],
                    'brand': mention['brand'],
                    'content': mention['content'][:500],
                    'author': mention['author'],
                    'platform': mention['platform'],
                    'sentiment': mention['sentiment'],
                    'engagement': mention['engagement'],
                    'posted_at': mention['posted_at'],
                    'keywords': matches,
                    'crisis_score': score,
                    'crisis_level': self.determine_crisis_level(score).value
                })
        
        return crisis_mentions
    
    def get_crisis_incidents(self, status: str = 'active', brand: str = None,
                            severity: str = None, limit: int = 50) -> List[Dict]:
        """Get crisis incidents by filters."""
        conn = self._get_db_connection()
        c = conn.cursor()
        
        query = "SELECT * FROM crisis_incidents WHERE 1=1"
        params = []
        
        if status:
            query += " AND status = ?"
            params.append(status)
        if brand:
            query += " AND brand = ?"
            params.append(brand)
        if severity:
            query += " AND severity = ?"
            params.append(severity)
        
        query += " ORDER BY last_seen DESC LIMIT ?"
        params.append(limit)
        
        c.execute(query, params)
        rows = c.fetchall()
        conn.close()
        
        return [dict(row) for row in rows]
    
    # =====================================================================
    # CRISIS MANAGEMENT
    # =====================================================================
    
    def create_crisis_incident(self, brand: str, title: str, 
                               description: str = None,
                               keywords_detected: List[str] = None,
                               severity: str = 'medium',
                               mention_count: int = 1,
                               sentiment_score: float = 0.0) -> Dict:
        """Create a new crisis incident."""
        conn = self._get_db_connection()
        c = conn.cursor()
        
        c.execute('''
            INSERT INTO crisis_incidents 
            (incident_type, brand, severity, title, description, keywords_detected, 
             mention_count, sentiment_score, first_seen, last_seen, status)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, datetime('now'), datetime('now'), 'active')
        ''', (
            'crisis',
            brand,
            severity,
            title,
            description,
            json.dumps(keywords_detected or []),
            mention_count,
            sentiment_score
        ))
        
        incident_id = c.lastrowid
        conn.commit()
        conn.close()
        
        logger.info(f"Created crisis incident: {title} (ID: {incident_id})")
        
        return self.get_incident(incident_id)
    
    def get_incident(self, incident_id: int) -> Optional[Dict]:
        """Get a specific crisis incident."""
        conn = self._get_db_connection()
        c = conn.cursor()
        
        c.execute("SELECT * FROM crisis_incidents WHERE id = ?", (incident_id,))
        row = c.fetchone()
        conn.close()
        
        return dict(row) if row else None
    
    def update_incident(self, incident_id: int, updates: Dict) -> Optional[Dict]:
        """Update a crisis incident."""
        conn = self._get_db_connection()
        c = conn.cursor()
        
        valid_fields = ['severity', 'status', 'assigned_to', 'resolution_notes', 
                        'mention_count', 'sentiment_score', 'description', 'title']
        
        set_clauses = []
        params = []
        
        for field, value in updates.items():
            if field in valid_fields:
                if field == 'keywords_detected' and isinstance(value, list):
                    value = json.dumps(value)
                set_clauses.append(f"{field} = ?")
                params.append(value)
        
        if not set_clauses:
            conn.close()
            return None
        
        set_clauses.append("last_seen = datetime('now')")
        set_clauses.append("updated_at = datetime('now')")
        params.append(incident_id)
        
        c.execute(f'''
            UPDATE crisis_incidents SET {', '.join(set_clauses)} WHERE id = ?
        ''', params)
        
        conn.commit()
        conn.close()
        
        return self.get_incident(incident_id)
    
    def resolve_incident(self, incident_id: int, resolution_notes: str = None,
                        resolved_by: str = None) -> Optional[Dict]:
        """Mark incident as resolved."""
        conn = self._get_db_connection()
        c = conn.cursor()
        
        c.execute('''
            UPDATE crisis_incidents 
            SET status = 'resolved', 
                resolution_notes = ?,
                resolved_at = datetime('now'),
                updated_at = datetime('now')
            WHERE id = ?
        ''', (resolution_notes, incident_id))
        
        conn.commit()
        conn.close()
        
        incident = self.get_incident(incident_id)
        
        # Log action
        if incident:
            self._add_incident_action(incident_id, 'resolve', 
                                     resolution_notes, resolved_by)
        
        return incident
    
    def _add_incident_action(self, incident_id: int, action_type: str,
                            description: str, action_by: str = None) -> int:
        """Log an action on a crisis incident."""
        conn = self._get_db_connection()
        c = conn.cursor()
        
        c.execute('''
            INSERT INTO crisis_actions 
            (incident_id, action_type, action_description, action_by)
            VALUES (?, ?, ?, ?)
        ''', (incident_id, action_type, description, action_by))
        
        action_id = c.lastrowid
        conn.commit()
        conn.close()
        
        return action_id
    
    # =====================================================================
    # REAL-TIME ALERTING
    # =====================================================================
    
    def trigger_crisis_alert(self, incident: Dict, 
                            channels: List[str] = None) -> Dict[str, Any]:
        """Trigger crisis alert across multiple channels."""
        if not self.notification_manager:
            return {'success': False, 'error': 'Notification manager not available'}
        
        # Determine channels based on severity
        if channels is None:
            severity = incident.get('severity', 'medium')
            if severity in ['critical', 'emergency']:
                channels = ['email', 'telegram', 'slack', 'zalo']
            elif severity == 'high':
                channels = ['email', 'telegram', 'slack']
            else:
                channels = ['email', 'telegram']
        
        # Create alert object
        class CrisisAlert:
            def __init__(self, incident_dict):
                self.id = incident_dict.get('id')
                self.severity = type('Severity', (), {'value': incident_dict.get('severity', 'medium')})()
                
            def to_dict(self):
                return incident
        
        alert = CrisisAlert(incident)
        
        # Send notifications
        results = self.notification_manager.send_notification(alert, channels)
        
        # Log notifications
        incident_id = incident.get('id')
        conn = self._get_db_connection()
        c = conn.cursor()
        
        for channel, result in results.items():
            status = 'sent' if result.get('success') else 'failed'
            c.execute('''
                INSERT INTO crisis_notifications 
                (incident_id, channel, recipient, status, error)
                VALUES (?, ?, ?, ?, ?)
            ''', (incident_id, channel, str(result.get('details', '')), 
                  status, result.get('error')))
        
        conn.commit()
        conn.close()
        
        return {
            'incident_id': incident_id,
            'channels_used': channels,
            'results': results
        }
    
    def run_crisis_scan(self, hours: int = 24) -> Dict:
        """Run full crisis scan and return findings."""
        mentions = self.scan_mentions_for_crisis(hours=hours)
        
        # Group by brand
        brand_incidents = {}
        for m in mentions:
            brand = m['brand']
            if brand not in brand_incidents:
                brand_incidents[brand] = {
                    'mentions': [],
                    'total_score': 0,
                    'max_score': 0,
                    'keywords': set(),
                    'categories': {}
                }
            
            brand_incidents[brand]['mentions'].append(m)
            brand_incidents[brand]['total_score'] += m['crisis_score']
            brand_incidents[brand]['max_score'] = max(brand_incidents[brand]['max_score'], m['crisis_score'])
            
            for kw in m['keywords']:
                brand_incidents[brand]['keywords'].add(kw['keyword'])
                
                cat = kw['category']
                if cat not in brand_incidents[brand]['categories']:
                    brand_incidents[brand]['categories'][cat] = 0
                brand_incidents[brand]['categories'][cat] += kw['weight']
        
        # Convert sets to lists for JSON
        for brand in brand_incidents:
            brand_incidents[brand]['keywords'] = list(brand_incidents[brand]['keywords'])
            brand_incidents[brand]['avg_score'] = (
                brand_incidents[brand]['total_score'] / len(brand_incidents[brand]['mentions'])
                if brand_incidents[brand]['mentions'] else 0
            )
        
        # Create incidents for high-scoring brands
        new_incidents = []
        for brand, data in brand_incidents.items():
            if data['max_score'] >= 40:  # HIGH or above
                # Check if active incident already exists
                existing = self.get_crisis_incidents(status='active', brand=brand, limit=1)
                
                if existing:
                    # Update existing
                    incident = self.update_incident(
                        existing[0]['id'],
                        {
                            'mention_count': len(data['mentions']),
                            'sentiment_score': data['avg_score']
                        }
                    )
                else:
                    # Create new
                    top_category = max(data['categories'].items(), key=lambda x: x[1])[0]
                    incident = self.create_crisis_incident(
                        brand=brand,
                        title=f"Crisis detected for {brand}",
                        description=f"Detected {data['max_score']:.0f}% crisis score with keywords: {', '.join(data['keywords'][:5])}",
                        keywords_detected=data['keywords'],
                        severity=self.determine_crisis_level(data['max_score']).value,
                        mention_count=len(data['mentions']),
                        sentiment_score=data['avg_score']
                    )
                    new_incidents.append(incident)
        
        return {
            'total_mentions_scanned': len(mentions),
            'brands_with_issues': len(brand_incidents),
            'brand_summaries': brand_incidents,
            'new_incidents_created': len(new_incidents),
            'incidents': new_incidents
        }


# =====================================================================
# CONVENIENCE FUNCTIONS
# =====================================================================

def setup_crisis_notification_channels(email_config: Dict = None,
                                       telegram_config: Dict = None,
                                       slack_config: Dict = None,
                                       zalo_config: Dict = None) -> Dict:
    """Setup notification channels for crisis alerts."""
    from notifications import setup_email_notifications, setup_telegram_notifications
    from notifications import setup_slack_notifications, setup_zalo_notifications
    
    results = {}
    
    if email_config:
        try:
            results['email'] = setup_email_notifications(**email_config)
        except Exception as e:
            results['email'] = {'error': str(e)}
    
    if telegram_config:
        try:
            results['telegram'] = setup_telegram_notifications(**telegram_config)
        except Exception as e:
            results['telegram'] = {'error': str(e)}
    
    if slack_config:
        try:
            results['slack'] = setup_slack_notifications(**slack_config)
        except Exception as e:
            results['slack'] = {'error': str(e)}
    
    if zalo_config:
        try:
            results['zalo'] = setup_zalo_notifications(**zalo_config)
        except Exception as e:
            results['zalo'] = {'error': str(e)}
    
    return results


def create_default_crisis_rules(engine: 'AlertEngine' = None) -> List[Dict]:
    """Create default crisis alert rules."""
    if not ALERTS_AVAILABLE:
        return []
    
    if engine is None:
        engine = AlertEngine()
    
    crisis_rules = [
        # Crisis keyword detection
        AlertRule(
            name="Crisis Keyword Detection - Critical",
            description="Alert immediately when crisis keywords detected",
            alert_type=AlertType.KEYWORD_MATCH,
            entity_name=None,  # All brands
            conditions={
                'keywords': ['lừa đảo', 'scam', 'tố cáo', 'bóc phốt', 'kiện', 'sập', 'cháy'],
                'time_window': 1,  # 1 hour - real-time
                'min_matches': 1
            },
            severity=AlertSeverity.CRITICAL,
            cooldown_minutes=15,  # Short cooldown for crisis
            notification_channels=['email', 'telegram', 'slack', 'zalo']
        ),
        # Sentiment crash
        AlertRule(
            name="Sentiment Crash",
            description="Alert when sentiment drops below -0.5 in 24h",
            alert_type=AlertType.SENTIMENT_SPIKE,
            entity_name=None,
            conditions={'threshold': 2.5, 'direction': 'negative', 'time_window': 24},
            severity=AlertSeverity.HIGH,
            notification_channels=['email', 'telegram', 'slack']
        ),
        # Volume surge (viral)
        AlertRule(
            name="Viral Content Alert",
            description="Alert when mentions surge 5x above normal",
            alert_type=AlertType.VOLUME_SURGE,
            entity_name=None,
            conditions={'surge_multiplier': 5.0, 'time_window': 6, 'baseline_window': 168},
            severity=AlertSeverity.HIGH,
            notification_channels=['email', 'telegram', 'slack']
        ),
    ]
    
    created = []
    for rule in crisis_rules:
        try:
            created_rule = engine.create_rule(rule)
            created.append(created_rule.to_dict())
        except Exception as e:
            logger.error(f"Failed to create crisis rule '{rule.name}': {e}")
    
    return created


if __name__ == "__main__":
    # Test crisis detection
    system = CrisisAlertSystem()
    
    test_text = "Dự án này lừa đảo, bóc phốt khách hàng, tố cáo đi mọi người ơi!"
    matches = system.detect_crisis_keywords(test_text)
    
    print(f"Test text: {test_text}")
    print(f"Matches found: {len(matches)}")
    for m in matches:
        print(f"  - {m['keyword']} ({m['category']}): {m['weight']}")
    
    score = system.calculate_crisis_score(matches)
    level = system.determine_crisis_level(score)
    print(f"Crisis score: {score}")
    print(f"Crisis level: {level.value}")