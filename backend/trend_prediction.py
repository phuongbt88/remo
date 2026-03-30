#!/usr/bin/env python3
"""
Market Trend Prediction Module for Social Listening Dashboard
(AZV-65: Develop Market Trend Prediction Model)

Identifies emerging topics and buyer concerns before they become mainstream.

Features:
- Topic frequency tracking with velocity detection
- Early trend detection (spike detection algorithm)
- Buyer concern analysis from social mentions
- Topic emergence prediction using historical patterns
- Sentiment-weighted topic analysis
- Competitor topic tracking
- Alert generation for emerging trends
"""

import sqlite3
import json
import re
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, List, Optional, Tuple
from collections import defaultdict, Counter
import math
import logging

# Database path
DB_PATH = Path(__file__).parent.parent / 'data' / 'social_listening.db'

# Logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# =============================================================================
# VIETNAMESE REAL ESTATE KEYWORD PATTERNS
# =============================================================================

# Real estate topic categories
TOPIC_CATEGORIES = {
    'legal': {
        'keywords': ['sổ hồng', 'pháp lý', 'quy hoạch', 'thủ tục', 'chuyển nhượng', 'hợp đồng', 'đất nền', 'sh', 'ccq', 'quyền sử dụng đất', 'lô', 'thửa', 'bản đồ'],
        'vi': 'Pháp lý & Sổ hồng'
    },
    'pricing': {
        'keywords': ['giá', 'giá bán', 'giá rẻ', 'giá tốt', 'rẻ', 'đắt', 'khuyến mãi', 'chiết khấu', 'trả góp', 'vay', 'bank', 'ngân hàng', 'lãi suất', 'thanh toán', 'đơn giá', 'triệu/m2', 'tỷ'],
        'vi': 'Giá cả & Thanh toán'
    },
    'location': {
        'keywords': ['vị trí', 'địa điểm', 'khu vực', 'quận', 'huyện', 'thành phố', 'đường', 'phố', 'khu đô thị', 'trung tâm', 'ven', 'gần', 'xa', 'ngay', 'metro', 'bến xe', 'trường học', 'bệnh viện', 'chợ', 'aeon', 'vincom'],
        'vi': 'Vị trí & Tiện ích'
    },
    'quality': {
        'keywords': ['chất lượng', 'xây dựng', 'thi công', 'hoàn thiện', 'nội thất', 'design', 'thiết kế', 'mặt tiền', 'hướng', 'căn', 'lầu', 'tầng', 'studio', 'duplex', 'penthouse', 'view', 'ban công'],
        'vi': 'Chất lượng & Thiết kế'
    },
    'developer': {
        'keywords': ['chủ đầu tư', 'developer', 'uy tín', 'độ uy tín', 'lịch sử', 'dự án', 'đã bàn giao', 'tiến độ', 'xây thô', 'hoàn thiện', 'handover', 'bàn giao'],
        'vi': 'Chủ đầu tư & Uy tín'
    },
    'amenities': {
        'keywords': ['tiện ích', 'hồ bơi', 'gym', 'club', 'sh', 'sky bar', 'garden', 'công viên', ' BBQ', 'nhà trẻ', 'tầng hầm', 'sendo', 'parking', 'xe', 'an ninh', '24/7'],
        'vi': 'Tiện ích nội khu'
    },
    'investment': {
        'keywords': ['đầu tư', 'lãi', 'sinh lời', 'bán lại', 'thương vọn', 'góp vốn', 'đất nền', 'bất động sản', 'bds', 'nhà phố', 'căn hộ', 'condotel', 'condo', 'apartment', 'rental', 'cho thuê'],
        'vi': 'Đầu tư & Lợi nhuận'
    },
    'progress': {
        'keywords': ['tiến độ', 'thi công', 'xây dựng', 'hoàn thành', 'bàn giao', 'deadline', 'deadline bàn giao', 'sl', 'skyline', 'foundation', 'thô', 'tầng', '%', 'phần trăm'],
        'vi': 'Tiến độ xây dựng'
    },
    'competition': {
        'keywords': ['so sánh', 'vs', 'versus', 'đối thủ', 'cạnh tranh', 'nhất', 'tốt hơn', 'hơn', 'nhất khu vực', 'khác', 'thay vì', 'thay thế'],
        'vi': 'So sánh & Cạnh tranh'
    },
    'service': {
        'keywords': ['dịch vụ', 'bảo trì', 'quản lý', '物业', 'management', 'cskh', 'chăm sóc khách hàng', 'hỗ trợ', 'tư vấn', 'sell', 'sales', 'sale', 'agent'],
        'vi': 'Dịch vụ & Quản lý'
    }
}

# Buyer concern patterns
BUYER_CONCERN_PATTERNS = {
    'trust': {
        'patterns': ['có uy tín không', 'lừa đảo', 'scam', 'tin được không', 'đáng tin', 'review', 'đánh giá', 'phản hồi', 'khiếu nại', 'tranh chấp'],
        'vi': 'Lo ngại về uy tín'
    },
    'authenticity': {
        'patterns': ['thật không', 'sổ thật sao', 'có đúng không', 'chứng minh', 'minh bạch', 'rõ ràng', 'checked', 'đã xác minh'],
        'vi': 'Xác thực thông tin'
    },
    'timeline': {
        'patterns': ['bao giờ bàn giao', 'khi nào xong', 'tiến độ thế nào', 'chậm tiến độ', 'deadline', 'trì hoãn', 'hoãn', 'lệch lịch'],
        'vi': 'Lo ngại về tiến độ'
    },
    'value': {
        'patterns': ['có đáng không', 'vô lý không', 'đắt quá', 'giá đúng không', 'mất giá', 'tăng giá', 'giảm giá', 'đầu tư có lời không'],
        'vi': 'Lo ngại về giá trị'
    },
    'risk': {
        'patterns': ['rủi ro', 'mất tiền', 'pháp lý không rõ', 'tranh chấp', 'khiếu nại', 'quy hoạch', 'đền bù', 'giải tỏa', 'thu hồi'],
        'vi': 'Lo ngại về rủi ro'
    },
    'comparison': {
        'patterns': ['nào tốt hơn', 'chọn cái nào', 'so với', 'khác gì', 'có nên mua', 'đâu tốt hơn', 'between'],
        'vi': 'So sánh lựa chọn'
    }
}

# High-intent buyer signals (from intent_detector.py)
HIGH_INTENT_PATTERNS = {
    'purchase_intent': ['mua', 'đặt cọc', 'bảng giá', 'chi tiết', 'liên hệ', 'xem nhà', 'đặt lịch', 'book', 'đăng ký'],
    'information_seeking': ['giá bao nhiêu', 'diện tích', 'mấy phòng', 'hướng nào', 'còn không', 'available'],
    'decision_making': ['đáng mua không', 'có nên', 'review', 'đánh giá', 'uy tín không']
}


# =============================================================================
# DATABASE FUNCTIONS
# =============================================================================

def get_db_connection():
    """Get database connection with row factory."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_prediction_tables():
    """Initialize tables for trend prediction."""
    conn = get_db_connection()
    c = conn.cursor()
    
    # Topic frequency tracking
    c.execute('''
        CREATE TABLE IF NOT EXISTS topic_frequency (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            topic TEXT NOT NULL,
            category TEXT,
            mention_count INTEGER DEFAULT 0,
            period_date DATE NOT NULL,
            period_type TEXT DEFAULT 'daily',
            avg_sentiment REAL,
            velocity REAL DEFAULT 0,
            acceleration REAL DEFAULT 0,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(topic, period_date, period_type)
        )
    ''')
    
    # Trend predictions
    c.execute('''
        CREATE TABLE IF NOT EXISTS trend_predictions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            topic TEXT NOT NULL,
            category TEXT,
            prediction_type TEXT NOT NULL,
            predicted_growth REAL,
            confidence REAL,
            current_frequency REAL,
            predicted_frequency REAL,
            time_to_mainstream INTEGER,
            base_date DATE,
            prediction_date DATE,
            factors JSON,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    
    # Emerging topics
    c.execute('''
        CREATE TABLE IF NOT EXISTS emerging_topics (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            topic TEXT NOT NULL,
            category TEXT,
            status TEXT DEFAULT 'emerging',
            emergence_score REAL,
            velocity REAL,
            acceleration REAL,
            first_detected TIMESTAMP,
            peak_date TIMESTAMP,
            mention_count INTEGER,
            related_entities JSON,
            sample_mentions JSON,
            last_updated TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(topic)
        )
    ''')
    
    # Buyer concerns tracking
    c.execute('''
        CREATE TABLE IF NOT EXISTS buyer_concerns (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            concern_type TEXT NOT NULL,
            topic TEXT,
            mention_count INTEGER DEFAULT 0,
            avg_sentiment REAL,
            severity TEXT,
            period_date DATE NOT NULL,
            sample_texts JSON,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(concern_type, topic, period_date)
        )
    ''')
    
    # Trend alerts
    c.execute('''
        CREATE TABLE IF NOT EXISTS trend_alerts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            alert_type TEXT NOT NULL,
            topic TEXT,
            category TEXT,
            severity TEXT,
            title TEXT NOT NULL,
            message TEXT,
            data JSON,
            status TEXT DEFAULT 'new',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            acknowledged_at TIMESTAMP,
            acknowledged_by TEXT
        )
    ''')
    
    # Create indexes
    c.execute('CREATE INDEX IF NOT EXISTS idx_topic_freq_date ON topic_frequency(period_date)')
    c.execute('CREATE INDEX IF NOT EXISTS idx_topic_freq_topic ON topic_frequency(topic)')
    c.execute('CREATE INDEX IF NOT EXISTS idx_emerging_status ON emerging_topics(status)')
    c.execute('CREATE INDEX IF NOT EXISTS idx_emerging_score ON emerging_topics(emergence_score)')
    
    conn.commit()
    conn.close()


# =============================================================================
# TOPIC EXTRACTION
# =============================================================================

def extract_topics_from_text(text: str) -> List[Tuple[str, str]]:
    """
    Extract topics from Vietnamese text with category mapping.
    
    Returns list of (topic, category) tuples.
    """
    if not text:
        return []
    
    text_lower = text.lower()
    topics = []
    
    for category, config in TOPIC_CATEGORIES.items():
        for keyword in config['keywords']:
            if keyword.lower() in text_lower:
                topics.append((keyword, category))
    
    return topics


def extract_buyer_concerns_from_text(text: str) -> List[Tuple[str, str]]:
    """
    Extract buyer concern patterns from text.
    
    Returns list of (concern_type, matched_pattern) tuples.
    """
    if not text:
        return []
    
    text_lower = text.lower()
    concerns = []
    
    for concern_type, config in BUYER_CONCERN_PATTERNS.items():
        for pattern in config['patterns']:
            if pattern.lower() in text_lower:
                concerns.append((concern_type, pattern))
    
    return concerns


def extract_high_intent_signals(text: str) -> List[Tuple[str, str]]:
    """
    Extract high-intent buyer signals.
    
    Returns list of (signal_type, matched_pattern) tuples.
    """
    if not text:
        return []
    
    text_lower = text.lower()
    signals = []
    
    for signal_type, patterns in HIGH_INTENT_PATTERNS.items():
        for pattern in patterns:
            if pattern.lower() in text_lower:
                signals.append((signal_type, pattern))
    
    return signals


# =============================================================================
# TOPIC FREQUENCY TRACKING
# =============================================================================

def track_topic_frequency(days: int = 30) -> Dict:
    """
    Track topic frequency from mentions database.
    
    Analyzes all mentions in the specified period and records
    topic frequency by period.
    """
    conn = get_db_connection()
    c = conn.cursor()
    
    # Get all mentions in period
    c.execute('''
        SELECT content, sentiment, brand, author, platform, collected_at
        FROM mentions 
        WHERE collected_at >= datetime('now', '-' || ? || ' days')
        ORDER BY collected_at
    ''', (days,))
    
    mentions = c.fetchall()
    
    # Group by date and topic
    daily_topics = defaultdict(lambda: defaultdict(lambda: {'count': 0, 'sentiment_sum': 0, 'mentions': []}))
    
    for mention in mentions:
        collected_date = mention['collected_at'][:10]  # YYYY-MM-DD
        topics = extract_topics_from_text(mention['content'])
        sentiment = mention['sentiment'] or 0
        
        for topic, category in topics:
            daily_topics[collected_date][(topic, category)]['count'] += 1
            daily_topics[collected_date][(topic, category)]['sentiment_sum'] += sentiment
            daily_topics[collected_date][(topic, category)]['mentions'].append({
                'content': mention['content'][:200] if mention['content'] else '',
                'brand': mention['brand'],
                'sentiment': sentiment
            })
    
    # Calculate and store topic frequency
    results = {
        'dates_processed': len(daily_topics),
        'topics_recorded': 0,
        'topics': []
    }
    
    for date, topic_data in daily_topics.items():
        for (topic, category), data in topic_data.items():
            avg_sentiment = data['sentiment_sum'] / data['count'] if data['count'] > 0 else 0
            
            # Insert into database
            c.execute('''
                INSERT OR REPLACE INTO topic_frequency 
                (topic, category, mention_count, period_date, period_type, avg_sentiment)
                VALUES (?, ?, ?, ?, 'daily', ?)
            ''', (topic, category, data['count'], date, avg_sentiment))
            
            results['topics'].append({
                'topic': topic,
                'category': category,
                'date': date,
                'count': data['count'],
                'sentiment': avg_sentiment
            })
            results['topics_recorded'] += 1
    
    conn.commit()
    conn.close()
    
    # After recording daily data, calculate velocity and acceleration
    calculate_topic_velocity()
    
    return results


def calculate_topic_velocity():
    """
    Calculate velocity (rate of change) and acceleration for topics.
    
    Uses 7-day rolling window to detect momentum.
    """
    conn = get_db_connection()
    c = conn.cursor()
    
    # Get all unique topics
    c.execute('SELECT DISTINCT topic, category FROM topic_frequency')
    topics = c.fetchall()
    
    for topic_row in topics:
        topic = topic_row['topic']
        category = topic_row['category']
        
        # Get frequency history for last 14 days
        c.execute('''
            SELECT period_date, mention_count
            FROM topic_frequency
            WHERE topic = ? AND period_type = 'daily'
            AND period_date >= date('now', '-14 days')
            ORDER BY period_date
        ''', (topic,))
        
        history = c.fetchall()
        
        if len(history) >= 2:
            # Calculate velocity (rate of change between consecutive days)
            for i in range(1, len(history)):
                prev_count = history[i-1]['mention_count']
                curr_count = history[i]['mention_count']
                prev_date = history[i-1]['period_date']
                
                velocity = (curr_count - prev_count) / max(prev_count, 1)
                
                # Calculate acceleration (change in velocity)
                if i >= 2:
                    prev_prev_count = history[i-2]['mention_count']
                    prev_velocity = (prev_count - prev_prev_count) / max(prev_prev_count, 1)
                    acceleration = velocity - prev_velocity
                else:
                    acceleration = 0
                
                # Update record
                c.execute('''
                    UPDATE topic_frequency
                    SET velocity = ?, acceleration = ?
                    WHERE topic = ? AND period_date = ? AND period_type = 'daily'
                ''', (velocity, acceleration, topic, prev_date))
    
    conn.commit()
    conn.close()


def get_topic_momentum(topic: str, days: int = 7) -> Dict:
    """
    Get momentum metrics for a specific topic.
    
    Returns velocity, acceleration, and momentum score.
    """
    conn = get_db_connection()
    c = conn.cursor()
    
    c.execute('''
        SELECT period_date, mention_count, velocity, acceleration, avg_sentiment
        FROM topic_frequency
        WHERE topic = ? AND period_type = 'daily'
        AND period_date >= date('now', '-' || ? || ' days')
        ORDER BY period_date
    ''', (topic, days))
    
    history = c.fetchall()
    conn.close()
    
    if not history:
        return {'topic': topic, 'momentum': None, 'trend': 'no_data'}
    
    # Calculate momentum score (combination of velocity and acceleration)
    latest = history[-1]
    avg_velocity = sum(h['velocity'] or 0 for h in history) / len(history)
    avg_acceleration = sum(h['acceleration'] or 0 for h in history) / len(history)
    
    # Momentum score: positive velocity + positive acceleration = high momentum
    momentum_score = (avg_velocity * 0.6 + avg_acceleration * 0.4)
    
    # Determine trend direction
    if avg_velocity > 0.1 and avg_acceleration > 0:
        trend = 'accelerating_up'
    elif avg_velocity > 0.1:
        trend = 'rising'
    elif avg_velocity < -0.1 and avg_acceleration < 0:
        trend = 'accelerating_down'
    elif avg_velocity < -0.1:
        trend = 'declining'
    else:
        trend = 'stable'
    
    return {
        'topic': topic,
        'current_count': latest['mention_count'],
        'avg_velocity': round(avg_velocity, 4),
        'avg_acceleration': round(avg_acceleration, 4),
        'momentum_score': round(momentum_score, 4),
        'trend': trend,
        'days_analyzed': len(history)
    }


# =============================================================================
# EMERGING TOPIC DETECTION
# =============================================================================

def detect_emerging_topics(min_velocity: float = 0.2, min_mentions: int = 5, days: int = 14) -> List[Dict]:
    """
    Detect topics that are emerging (rising but not yet mainstream).
    
    Criteria for emerging:
    1. Velocity > threshold (rising)
    2. Mention count below mainstream threshold
    3. Acceleration positive (momentum)
    """
    conn = get_db_connection()
    c = conn.cursor()
    
    # Get topics with high velocity in recent period
    c.execute('''
        SELECT 
            topic,
            category,
            SUM(mention_count) as total_mentions,
            AVG(velocity) as avg_velocity,
            AVG(acceleration) as avg_acceleration,
            AVG(avg_sentiment) as avg_sentiment,
            MAX(period_date) as last_seen
        FROM topic_frequency
        WHERE period_date >= date('now', '-' || ? || ' days')
        AND period_type = 'daily'
        GROUP BY topic, category
        HAVING AVG(velocity) > ? AND SUM(mention_count) >= ?
        ORDER BY avg_velocity DESC
    ''', (days, min_velocity, min_mentions))
    
    candidates = c.fetchall()
    
    emerging = []
    for candidate in candidates:
        # Check if this topic is not yet in the mainstream
        # (hasn't been mentioned heavily in previous periods)
        c.execute('''
            SELECT SUM(mention_count) as prev_mentions
            FROM topic_frequency
            WHERE topic = ?
            AND period_date >= date('now', '-60 days')
            AND period_date < date('now', '-14 days')
        ''', (candidate['topic'],))
        
        prev_result = c.fetchone()
        prev_mentions = prev_result['prev_mentions'] or 0
        
        # Calculate emergence score
        # High velocity + low previous mentions = stronger emergence signal
        emergence_score = candidate['avg_velocity'] * (1 + (14 / (prev_mentions + 14)))
        
        if emergence_score > 0.15:  # Threshold for "emerging"
            # Get sample mentions
            c.execute('''
                SELECT content, brand, sentiment
                FROM mentions
                WHERE content LIKE ?
                AND collected_at >= date('now', '-7 days')
                ORDER BY collected_at DESC
                LIMIT 5
            ''', (f'%{candidate["topic"]}%',))
            
            samples = [{'content': m['content'][:150], 'brand': m['brand'], 'sentiment': m['sentiment']} 
                      for m in c.fetchall()]
            
            emerging.append({
                'topic': candidate['topic'],
                'category': candidate['category'],
                'total_mentions': candidate['total_mentions'],
                'avg_velocity': round(candidate['avg_velocity'], 4),
                'avg_acceleration': round(candidate['avg_acceleration'], 4),
                'emergence_score': round(emergence_score, 4),
                'avg_sentiment': round(candidate['avg_sentiment'] or 0, 3),
                'last_seen': candidate['last_seen'],
                'sample_mentions': samples,
                'trend': 'emerging'
            })
    
    conn.close()
    
    # Store emerging topics
    for topic in emerging:
        store_emerging_topic(topic)
    
    return emerging


def store_emerging_topic(topic_data: Dict):
    """Store or update an emerging topic in the database."""
    conn = get_db_connection()
    c = conn.cursor()
    
    try:
        # Check if topic already exists
        c.execute('SELECT id, mention_count FROM emerging_topics WHERE topic = ?', (topic_data['topic'],))
        existing = c.fetchone()
        
        if existing:
            # Update
            c.execute('''
                UPDATE emerging_topics
                SET 
                    status = 'emerging',
                    emergence_score = ?,
                    velocity = ?,
                    acceleration = ?,
                    mention_count = ?,
                    last_updated = CURRENT_TIMESTAMP
                WHERE topic = ?
            ''', (
                topic_data['emergence_score'],
                topic_data['avg_velocity'],
                topic_data['avg_acceleration'],
                topic_data['total_mentions'],
                topic_data['topic']
            ))
        else:
            # Insert new
            c.execute('''
                INSERT INTO emerging_topics
                (topic, category, status, emergence_score, velocity, acceleration, 
                 first_detected, mention_count, sample_mentions)
                VALUES (?, ?, 'emerging', ?, ?, ?, CURRENT_TIMESTAMP, ?, ?)
            ''', (
                topic_data['topic'],
                topic_data.get('category'),
                topic_data['emergence_score'],
                topic_data['avg_velocity'],
                topic_data['avg_acceleration'],
                topic_data['total_mentions'],
                json.dumps(topic_data.get('sample_mentions', []))
            ))
        
        conn.commit()
    except Exception as e:
        logger.error(f"Error storing emerging topic: {e}")
    finally:
        conn.close()


def get_emerging_topics(status: str = None, limit: int = 20) -> List[Dict]:
    """
    Get all emerging topics from database.
    
    Args:
        status: Filter by status ('emerging', 'peaked', 'declining')
        limit: Maximum number of results
    """
    conn = get_db_connection()
    c = conn.cursor()
    
    if status:
        c.execute('''
            SELECT * FROM emerging_topics
            WHERE status = ?
            ORDER BY emergence_score DESC
            LIMIT ?
        ''', (status, limit))
    else:
        c.execute('''
            SELECT * FROM emerging_topics
            ORDER BY emergence_score DESC
            LIMIT ?
        ''', (limit,))
    
    results = []
    for row in c.fetchall():
        result = dict(row)
        if result.get('sample_mentions'):
            result['sample_mentions'] = json.loads(result['sample_mentions'])
        if result.get('related_entities'):
            result['related_entities'] = json.loads(result['related_entities'])
        results.append(result)
    
    conn.close()
    return results


# =============================================================================
# BUYER CONCERN ANALYSIS
# =============================================================================

def analyze_buyer_concerns(days: int = 30) -> Dict:
    """
    Analyze buyer concerns from mentions.
    
    Groups concerns by type and topic, with sentiment analysis.
    """
    conn = get_db_connection()
    c = conn.cursor()
    
    # Get mentions in period
    c.execute('''
        SELECT content, sentiment, brand, platform, collected_at
        FROM mentions 
        WHERE collected_at >= datetime('now', '-' || ? || ' days')
    ''', (days,))
    
    mentions = c.fetchall()
    
    # Group concerns
    concerns_by_type = defaultdict(lambda: defaultdict(lambda: {
        'count': 0, 'sentiment_sum': 0, 'samples': []
    }))
    
    for mention in mentions:
        concerns = extract_buyer_concerns_from_text(mention['content'])
        related_topics = extract_topics_from_text(mention['content'])
        sentiment = mention['sentiment'] or 0
        
        for concern_type, pattern in concerns:
            topic_key = related_topics[0][0] if related_topics else 'general'
            concerns_by_type[concern_type][topic_key]['count'] += 1
            concerns_by_type[concern_type][topic_key]['sentiment_sum'] += sentiment
            
            if len(concerns_by_type[concern_type][topic_key]['samples']) < 3:
                concerns_by_type[concern_type][topic_key]['samples'].append({
                    'content': mention['content'][:150],
                    'brand': mention['brand'],
                    'pattern': pattern
                })
    
    # Calculate severity and store
    results = {
        'total_mentions_analyzed': len(mentions),
        'concerns_detected': sum(len(v) for v in concerns_by_type.values()),
        'by_type': {}
    }
    
    for concern_type, topics in concerns_by_type.items():
        concern_name = BUYER_CONCERN_PATTERNS.get(concern_type, {}).get('vi', concern_type)
        
        type_data = {
            'name': concern_name,
            'type': concern_type,
            'total_mentions': sum(t['count'] for t in topics.values()),
            'topics': []
        }
        
        for topic, data in topics.items():
            avg_sentiment = data['sentiment_sum'] / data['count'] if data['count'] > 0 else 0
            
            # Determine severity based on count and negative sentiment
            if data['count'] > 10 and avg_sentiment < -0.3:
                severity = 'high'
            elif data['count'] > 5 or avg_sentiment < -0.2:
                severity = 'medium'
            else:
                severity = 'low'
            
            # Store in database
            today = datetime.now().strftime('%Y-%m-%d')
            c.execute('''
                INSERT OR REPLACE INTO buyer_concerns
                (concern_type, topic, mention_count, avg_sentiment, severity, period_date, sample_texts)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            ''', (
                concern_type,
                topic,
                data['count'],
                avg_sentiment,
                severity,
                today,
                json.dumps(data['samples'])
            ))
            
            type_data['topics'].append({
                'topic': topic,
                'count': data['count'],
                'avg_sentiment': round(avg_sentiment, 3),
                'severity': severity,
                'samples': data['samples'][:3]
            })
        
        results['by_type'][concern_type] = type_data
    
    conn.commit()
    conn.close()
    
    return results


def get_buyer_concerns_summary(days: int = 30, severity: str = None) -> Dict:
    """
    Get summary of buyer concerns from database.
    """
    conn = get_db_connection()
    c = conn.cursor()
    
    query = '''
        SELECT 
            concern_type,
            topic,
            SUM(mention_count) as total_mentions,
            AVG(avg_sentiment) as avg_sentiment,
            MAX(severity) as severity
        FROM buyer_concerns
        WHERE period_date >= date('now', '-' || ? || ' days')
        GROUP BY concern_type, topic
    '''
    
    params = [days]
    
    if severity:
        query += ' HAVING MAX(severity) = ?'
        params.append(severity)
    
    query += ' ORDER BY total_mentions DESC'
    
    c.execute(query, params)
    
    results = {
        'period_days': days,
        'concerns': []
    }
    
    for row in c.fetchall():
        concern_name = BUYER_CONCERN_PATTERNS.get(row['concern_type'], {}).get('vi', row['concern_type'])
        
        results['concerns'].append({
            'concern_type': row['concern_type'],
            'concern_name': concern_name,
            'topic': row['topic'],
            'total_mentions': row['total_mentions'],
            'avg_sentiment': round(row['avg_sentiment'], 3) if row['avg_sentiment'] else 0,
            'severity': row['severity']
        })
    
    conn.close()
    return results


# =============================================================================
# TREND PREDICTION
# =============================================================================

def predict_topic_growth(topic: str, horizon_days: int = 30) -> Dict:
    """
    Predict future topic frequency using historical velocity.
    
    Uses exponential smoothing based on velocity trends.
    """
    conn = get_db_connection()
    c = conn.cursor()
    
    # Get historical data
    c.execute('''
        SELECT period_date, mention_count, velocity, acceleration
        FROM topic_frequency
        WHERE topic = ? AND period_type = 'daily'
        AND period_date >= date('now', '-30 days')
        ORDER BY period_date
    ''', (topic,))
    
    history = c.fetchall()
    conn.close()
    
    if len(history) < 7:
        return {
            'topic': topic,
            'prediction_available': False,
            'reason': 'Insufficient historical data (need at least 7 days)'
        }
    
    # Calculate exponential weighted average of recent mentions
    counts = [h['mention_count'] for h in history]
    velocities = [h['velocity'] or 0 for h in history]
    
    # Current baseline
    current_frequency = sum(counts[-7:]) / 7  # Last 7 days average
    
    # Calculate trend components
    avg_velocity = sum(velocities[-7:]) / 7
    avg_acceleration = sum(v['acceleration'] or 0 for v in history[-7:]) / 7
    
    # Prediction model: growth = current * (1 + velocity * horizon)^acceleration_factor
    # Simplified linear projection with momentum
    growth_factor = 1 + (avg_velocity * horizon_days / 7)
    
    # Apply acceleration dampening (trends can't grow forever)
    if avg_acceleration > 0:
        growth_factor = growth_factor ** min(1 + avg_acceleration, 1.5)
    else:
        growth_factor = growth_factor ** max(1 + avg_acceleration, 0.5)
    
    predicted_frequency = current_frequency * growth_factor
    
    # Confidence based on data consistency
    velocity_variance = sum((v - avg_velocity) ** 2 for v in velocities[-7:]) / 7
    confidence = max(0.3, 1 - velocity_variance)  # Lower variance = higher confidence
    
    # Estimate time to mainstream (if it will reach mainstream levels)
    mainstream_threshold = current_frequency * 3
    time_to_mainstream = None
    
    if avg_velocity > 0.05 and predicted_frequency < mainstream_threshold:
        # Calculate how many periods to reach mainstream
        periods_to_mainstream = math.log(mainstream_threshold / current_frequency) / math.log(1 + avg_velocity)
        time_to_mainstream = max(1, int(periods_to_mainstream * 7))  # Convert to days
    
    prediction = {
        'topic': topic,
        'prediction_available': True,
        'current_frequency': round(current_frequency, 2),
        'predicted_frequency': round(predicted_frequency, 2),
        'predicted_growth': round((predicted_frequency / current_frequency - 1) * 100, 1),
        'confidence': round(confidence, 2),
        'avg_velocity': round(avg_velocity, 4),
        'avg_acceleration': round(avg_acceleration, 4),
        'horizon_days': horizon_days,
        'time_to_mainstream_days': time_to_mainstream,
        'trend_direction': 'up' if avg_velocity > 0.05 else 'down' if avg_velocity < -0.05 else 'stable'
    }
    
    # Store prediction
    store_prediction(topic, prediction)
    
    return prediction


def store_prediction(topic: str, prediction: Dict):
    """Store a trend prediction in the database."""
    conn = get_db_connection()
    c = conn.cursor()
    
    today = datetime.now().strftime('%Y-%m-%d')
    
    c.execute('''
        INSERT INTO trend_predictions
        (topic, prediction_type, predicted_growth, confidence, current_frequency,
         predicted_frequency, time_to_mainstream, base_date, prediction_date, factors)
        VALUES (?, 'growth', ?, ?, ?, ?, ?, ?, ?, ?)
    ''', (
        topic,
        prediction['predicted_growth'],
        prediction['confidence'],
        prediction['current_frequency'],
        prediction['predicted_frequency'],
        prediction.get('time_to_mainstream_days'),
        today,
        prediction.get('horizon_days', 30),
        json.dumps({
            'velocity': prediction['avg_velocity'],
            'acceleration': prediction['avg_acceleration'],
            'trend_direction': prediction['trend_direction']
        })
    ))
    
    conn.commit()
    conn.close()


def get_trend_predictions(limit: int = 20) -> List[Dict]:
    """Get recent trend predictions."""
    conn = get_db_connection()
    c = conn.cursor()
    
    c.execute('''
        SELECT * FROM trend_predictions
        ORDER BY created_at DESC
        LIMIT ?
    ''', (limit,))
    
    predictions = []
    for row in c.fetchall():
        pred = dict(row)
        if pred.get('factors'):
            pred['factors'] = json.loads(pred['factors'])
        predictions.append(pred)
    
    conn.close()
    return predictions


# =============================================================================
# COMPREHENSIVE TREND REPORT
# =============================================================================

def generate_trend_report(days: int = 30) -> Dict:
    """
    Generate comprehensive market trend prediction report.
    
    Combines:
    - Emerging topics
    - Buyer concerns
    - Topic predictions
    - High-intent signals
    """
    # Track topic frequency
    track_result = track_topic_frequency(days)
    
    # Detect emerging topics
    emerging = detect_emerging_topics(min_velocity=0.15, min_mentions=3, days=days)
    
    # Analyze buyer concerns
    concerns = analyze_buyer_concerns(days)
    
    # Get top topics by volatility
    conn = get_db_connection()
    c = conn.cursor()
    
    c.execute('''
        SELECT topic, category, SUM(mention_count) as total,
               AVG(velocity) as avg_vel, AVG(acceleration) as avg_acc,
               AVG(avg_sentiment) as avg_sent
        FROM topic_frequency
        WHERE period_date >= date('now', '-7 days')
        GROUP BY topic
        ORDER BY AVG(ABS(velocity)) DESC
        LIMIT 10
    ''')
    
    volatile_topics = []
    for row in c.fetchall():
        volatile_topics.append({
            'topic': row['topic'],
            'category': row['category'],
            'total_mentions': row['total'],
            'velocity': round(row['avg_vel'] or 0, 4),
            'acceleration': round(row['avg_acc'] or 0, 4),
            'sentiment': round(row['avg_sent'] or 0, 3)
        })
    
    conn.close()
    
    # Generate predictions for top volatile topics
    predictions = []
    for topic_data in volatile_topics[:5]:
        pred = predict_topic_growth(topic_data['topic'], horizon_days=14)
        predictions.append(pred)
    
    # Calculate market trend score (composite)
    # Based on: velocity trends, emerging topics count, concern severity
    emerging_count = len([e for e in emerging if e.get('emergence_score', 0) > 0.5])
    concern_severity = sum(1 for c in concerns.get('by_type', {}).values() 
                          if c.get('total_mentions', 0) > 5)
    
    market_trend_score = min(100,
        50 +  # Base
        emerging_count * 5 +  # Emerging topics add momentum
        (10 - concern_severity) * 2  # Fewer concerns = higher confidence
    )
    
    return {
        'generated_at': datetime.now().isoformat(),
        'period_days': days,
        'market_trend_score': market_trend_score,
        'market_direction': 'bullish' if market_trend_score > 60 else 'bearish' if market_trend_score < 40 else 'neutral',
        'emerging_topics_count': len(emerging),
        'concerns_count': concerns.get('concerns_detected', 0),
        'topics_tracked': track_result.get('topics_recorded', 0),
        'emerging_topics': emerging[:10],
        'buyer_concerns': concerns.get('by_type', {}),
        'volatile_topics': volatile_topics,
        'predictions': predictions,
        'alerts': generate_trend_alerts(emerging, concerns)
    }


def generate_trend_alerts(emerging: List[Dict], concerns: Dict) -> List[Dict]:
    """
    Generate alerts for significant market trends.
    """
    alerts = []
    
    # Alert for high-emergence topics
    for topic in emerging:
        if topic.get('emergence_score', 0) > 0.5:
            alerts.append({
                'type': 'emerging_topic',
                'severity': 'high' if topic['emergence_score'] > 0.8 else 'medium',
                'topic': topic['topic'],
                'category': topic.get('category'),
                'message': f"Emerging topic '{topic['topic']}' with high momentum (score: {topic['emergence_score']:.2f})",
                'data': topic
            })
    
    # Alert for high-concern topics
    for concern_type, type_data in concerns.get('by_type', {}).items():
        if type_data.get('total_mentions', 0) > 10:
            severity = 'high' if type_data['total_mentions'] > 20 else 'medium'
            alerts.append({
                'type': 'buyer_concern',
                'severity': severity,
                'concern_type': concern_type,
                'concern_name': type_data.get('name', concern_type),
                'message': f"Significant buyer concern: {type_data.get('name', concern_type)} ({type_data['total_mentions']} mentions)",
                'data': type_data
            })
    
    return alerts


def save_trend_alerts(alerts: List[Dict]):
    """Save trend alerts to database."""
    if not alerts:
        return
    
    conn = get_db_connection()
    c = conn.cursor()
    
    for alert in alerts:
        c.execute('''
            INSERT INTO trend_alerts
            (alert_type, topic, category, severity, title, message, data)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        ''', (
            alert['type'],
            alert.get('topic'),
            alert.get('category'),
            alert['severity'],
            alert.get('concern_type', alert['type']),
            alert['message'],
            json.dumps(alert.get('data', {}))
        ))
    
    conn.commit()
    conn.close()


def get_trend_alerts(status: str = 'new', limit: int = 50) -> List[Dict]:
    """Get trend alerts from database."""
    conn = get_db_connection()
    c = conn.cursor()
    
    c.execute('''
        SELECT * FROM trend_alerts
        WHERE status = ?
        ORDER BY created_at DESC
        LIMIT ?
    ''', (status, limit))
    
    alerts = []
    for row in c.fetchall():
        alert = dict(row)
        if alert.get('data'):
            alert['data'] = json.loads(alert['data'])
        alerts.append(alert)
    
    conn.close()
    return alerts


def acknowledge_trend_alert(alert_id: int, acknowledged_by: str = 'system') -> Dict:
    """Acknowledge a trend alert."""
    conn = get_db_connection()
    c = conn.cursor()
    
    c.execute('''
        UPDATE trend_alerts
        SET status = 'acknowledged',
            acknowledged_at = CURRENT_TIMESTAMP,
            acknowledged_by = ?
        WHERE id = ?
    ''', (acknowledged_by, alert_id))
    
    conn.commit()
    conn.close()
    
    return {'success': True, 'alert_id': alert_id, 'acknowledged_by': acknowledged_by}


# =============================================================================
# MAIN EXECUTION
# =============================================================================

if __name__ == '__main__':
    # Initialize tables
    init_prediction_tables()
    
    # Run trend tracking
    print("Running trend prediction analysis...")
    report = generate_trend_report(days=30)
    
    print(f"\n=== Market Trend Prediction Report ===")
    print(f"Generated: {report['generated_at']}")
    print(f"Market Trend Score: {report['market_trend_score']}")
    print(f"Market Direction: {report['market_direction']}")
    
    print(f"\n--- Emerging Topics ({len(report['emerging_topics'])}) ---")
    for topic in report['emerging_topics'][:5]:
        print(f"  - {topic['topic']}: emergence_score={topic['emergence_score']:.3f}, velocity={topic['avg_velocity']:.4f}")
    
    print(f"\n--- Buyer Concerns ---")
    for concern_type, data in list(report['buyer_concerns'].items())[:3]:
        print(f"  - {data.get('name', concern_type)}: {data.get('total_mentions', 0)} mentions")
    
    if report['alerts']:
        print(f"\n--- Alerts ({len(report['alerts'])}) ---")
        for alert in report['alerts']:
            print(f"  [{alert['severity'].upper()}] {alert['message']}")
    
    # Save alerts
    save_trend_alerts(report['alerts'])
    print(f"\nSaved {len(report['alerts'])} alerts to database.")