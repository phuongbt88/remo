#!/usr/bin/env python3
"""
Social Listening Dashboard - Backend API
AZVIDI Real Estate Social Listening MVP

Features:
- Sentiment analysis for Vietnamese real estate mentions
- Brand mention tracking (AZVIDI and partners)
- Competitor monitoring
- REST API for dashboard frontend
"""

from flask import Flask, jsonify, request, Response
from flask_cors import CORS
from datetime import datetime, timedelta
import json
import os
import re
from collections import Counter
import sqlite3
from pathlib import Path
import logging

# Import AI-powered sentiment analyzer
from sentiment_ai import analyze_sentiment, analyze_sentiment_full, get_analyzer, TRANSFORMERS_AVAILABLE

# Setup logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = Flask(__name__)
CORS(app)

# Database setup
DB_PATH = Path(__file__).parent.parent / 'data' / 'social_listening.db'

def init_db():
    """Initialize SQLite database for social listening data."""
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    
    # Mentions table
    c.execute('''
        CREATE TABLE IF NOT EXISTS mentions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            platform TEXT NOT NULL,
            author TEXT,
            content TEXT NOT NULL,
            sentiment REAL,
            brand TEXT,
            post_type TEXT,
            engagement INTEGER DEFAULT 0,
            url TEXT,
            posted_at TIMESTAMP,
            collected_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            metadata TEXT
        )
    ''')
    
    # Brands/Competitors tracking
    c.execute('''
        CREATE TABLE IF NOT EXISTS tracked_entities (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL UNIQUE,
            type TEXT NOT NULL,
            keywords TEXT,
            is_active INTEGER DEFAULT 1,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    
    # Analytics snapshots
    c.execute('''
        CREATE TABLE IF NOT EXISTS analytics_snapshots (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            entity_name TEXT NOT NULL,
            metric_type TEXT NOT NULL,
            value REAL,
            snapshot_date DATE,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    
    # Roles table
    c.execute('''
        CREATE TABLE IF NOT EXISTS roles (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL UNIQUE,
            description TEXT,
            permissions TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    
    # Users table
    c.execute('''
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT NOT NULL UNIQUE,
            email TEXT NOT NULL UNIQUE,
            role TEXT NOT NULL DEFAULT 'viewer',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            last_login TIMESTAMP,
            is_active INTEGER DEFAULT 1
        )
    ''')
    
    conn.commit()
    conn.close()

# Sentiment analysis now uses PhoBERT/ViBERT via sentiment_ai module
# analyze_sentiment() and analyze_sentiment_full() are imported from sentiment_ai

def detect_brand(text, tracked_entities):
    """Detect which brand/entity is mentioned in text."""
    text_lower = text.lower()
    for entity in tracked_entities:
        keywords = json.loads(entity['keywords']) if entity['keywords'] else [entity['name'].lower()]
        for kw in keywords:
            if kw.lower() in text_lower:
                return entity['name']
    return None

def get_tracked_entities():
    """Get all active tracked entities from database."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    c = conn.cursor()
    c.execute("SELECT * FROM tracked_entities WHERE is_active = 1")
    rows = c.fetchall()
    conn.close()
    return [dict(row) for row in rows]

# Initialize default entities
def init_default_entities():
    """Initialize default tracked entities for AZVIDI real estate."""
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    
    default_entities = [
        # AZVIDI brands
        ('AZVIDI', 'brand', json.dumps(['azvidi', 'azvdi', 'azvidi.com']), 1),
        ('COKA CRM', 'brand', json.dumps(['coka', 'coka crm', 'cokacrm']), 1),
        
        # Partner brands
        ('Phú Long', 'partner', json.dumps(['phú long', 'phu long', 'phulong']), 1),
        ('Vạn Xuân Group', 'partner', json.dumps(['vạn xuân', 'van xuan', 'vanxuan']), 1),
        ('Nam Group', 'partner', json.dumps(['nam group', 'namgroup']), 1),
        ('Wyndham', 'partner', json.dumps(['wyndham', 'wyndham hotels']), 1),
        ('Đất Xanh', 'partner', json.dumps(['đất xanh', 'dat xanh', 'datxanh']), 1),
        
        # Competitors (real estate agencies)
        ('CEN', 'competitor', json.dumps(['cen group', 'cengroup', 'cen.land']), 1),
        ('EcoPark', 'competitor', json.dumps(['ecopark', 'eco park']), 1),
        ('Vinhomes', 'competitor', json.dumps(['vinhomes', 'vin pearl']), 1),
        ('Novaland', 'competitor', json.dumps(['novaland', 'nova land']), 1),
        ('Hung Thinh', 'competitor', json.dumps(['hưng thịnh', 'hung thinh', 'hungthinh']), 1),
    ]
    
    for entity in default_entities:
        try:
            c.execute('''
                INSERT OR IGNORE INTO tracked_entities (name, type, keywords, is_active)
                VALUES (?, ?, ?, ?)
            ''', entity)
        except:
            pass
    
    conn.commit()
    conn.close()


# Initialize default roles
def init_default_roles():
    """Initialize default roles with permissions."""
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    
    default_roles = [
        ('admin', 'Full system access', json.dumps(['read', 'write', 'delete', 'manage_users', 'manage_settings', 'manage_alerts'])),
        ('manager', 'Can manage alerts and view reports', json.dumps(['read', 'write', 'manage_alerts'])),
        ('viewer', 'Read-only access', json.dumps(['read']))
    ]
    
    for role in default_roles:
        try:
            c.execute('''
                INSERT OR IGNORE INTO roles (name, description, permissions)
                VALUES (?, ?, ?)
            ''', role)
        except:
            pass
    
    conn.commit()
    conn.close()

# API Routes

@app.route('/api/health', methods=['GET'])
def health():
    """Health check endpoint."""
    return jsonify({'status': 'healthy', 'timestamp': datetime.now().isoformat()})

@app.route('/api/entities', methods=['GET'])
def get_entities():
    """Get all tracked entities."""
    entities = get_tracked_entities()
    return jsonify(entities)

@app.route('/api/entities', methods=['POST'])
def add_entity():
    """Add a new tracked entity."""
    data = request.json
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    try:
        c.execute('''
            INSERT INTO tracked_entities (name, type, keywords, is_active)
            VALUES (?, ?, ?, 1)
        ''', (data['name'], data['type'], json.dumps(data.get('keywords', []))))
        conn.commit()
        return jsonify({'success': True, 'name': data['name']}), 201
    except sqlite3.IntegrityError:
        return jsonify({'error': 'Entity already exists'}), 400
    finally:
        conn.close()

@app.route('/api/entities/<int:entity_id>', methods=['PATCH'])
def update_entity(entity_id):
    """Update an existing tracked entity."""
    data = request.json
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    
    # Build update query dynamically
    updates = []
    params = []
    
    if 'name' in data:
        updates.append('name = ?')
        params.append(data['name'])
    if 'type' in data:
        updates.append('type = ?')
        params.append(data['type'])
    if 'keywords' in data:
        updates.append('keywords = ?')
        params.append(json.dumps(data['keywords']))
    if 'is_active' in data:
        updates.append('is_active = ?')
        params.append(1 if data['is_active'] else 0)
    
    if not updates:
        return jsonify({'error': 'No fields to update'}), 400
    
    params.append(entity_id)
    query = f"UPDATE tracked_entities SET {', '.join(updates)} WHERE id = ?"
    
    c.execute(query, params)
    conn.commit()
    
    if c.rowcount == 0:
        conn.close()
        return jsonify({'error': 'Entity not found'}), 404
    
    conn.close()
    return jsonify({'success': True, 'id': entity_id})

@app.route('/api/mentions', methods=['GET'])
def get_mentions():
    """Get mentions with optional filters."""
    platform = request.args.get('platform')
    brand = request.args.get('brand')
    sentiment = request.args.get('sentiment')  # 'positive', 'negative', 'neutral'
    days = int(request.args.get('days', 7))
    limit = int(request.args.get('limit', 100))
    
    query = '''
        SELECT * FROM mentions 
        WHERE collected_at >= datetime('now', '-' || ? || ' days')
    '''
    params = [days]
    
    if platform:
        query += ' AND platform = ?'
        params.append(platform)
    if brand:
        query += ' AND brand = ?'
        params.append(brand)
    if sentiment == 'positive':
        query += ' AND sentiment > 0.3'
    elif sentiment == 'negative':
        query += ' AND sentiment < -0.3'
    elif sentiment == 'neutral':
        query += ' AND sentiment BETWEEN -0.3 AND 0.3'
    
    query += ' ORDER BY collected_at DESC LIMIT ?'
    params.append(limit)
    
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    c = conn.cursor()
    c.execute(query, params)
    rows = c.fetchall()
    conn.close()
    
    return jsonify([dict(row) for row in rows])

@app.route('/api/mentions', methods=['POST'])
def add_mention():
    """Add a new mention (for data collection agents)."""
    data = request.json
    entities = get_tracked_entities()
    
    # Auto-detect brand
    brand = detect_brand(data['content'], entities)
    
    # Auto-analyze sentiment
    sentiment = analyze_sentiment(data['content'])
    
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute('''
        INSERT INTO mentions 
        (platform, author, content, sentiment, brand, post_type, engagement, url, posted_at, metadata)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    ''', (
        data['platform'],
        data.get('author'),
        data['content'],
        sentiment,
        brand or data.get('brand'),
        data.get('post_type', 'post'),
        data.get('engagement', 0),
        data.get('url'),
        data.get('posted_at'),
        json.dumps(data.get('metadata', {}))
    ))
    conn.commit()
    mention_id = c.lastrowid
    conn.close()
    
    return jsonify({'success': True, 'id': mention_id, 'sentiment': sentiment, 'brand': brand}), 201

@app.route('/api/analytics/overview', methods=['GET'])
def get_overview():
    """Get overall analytics summary."""
    days = int(request.args.get('days', 7))
    
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    
    # Total mentions
    c.execute('''
        SELECT COUNT(*) FROM mentions 
        WHERE collected_at >= datetime('now', '-' || ? || ' days')
    ''', (days,))
    total_mentions = c.fetchone()[0]
    
    # Mentions by platform
    c.execute('''
        SELECT platform, COUNT(*) as count 
        FROM mentions 
        WHERE collected_at >= datetime('now', '-' || ? || ' days')
        GROUP BY platform
        ORDER BY count DESC
    ''', (days,))
    by_platform = [{'platform': row[0], 'count': row[1]} for row in c.fetchall()]
    
    # Average sentiment
    c.execute('''
        SELECT AVG(sentiment) FROM mentions 
        WHERE collected_at >= datetime('now', '-' || ? || ' days')
    ''', (days,))
    avg_sentiment = c.fetchone()[0] or 0
    
    # Sentiment distribution
    c.execute('''
        SELECT 
            CASE 
                WHEN sentiment > 0.3 THEN 'positive'
                WHEN sentiment < -0.3 THEN 'negative'
                ELSE 'neutral'
            END as sentiment_type,
            COUNT(*) as count
        FROM mentions 
        WHERE collected_at >= datetime('now', '-' || ? || ' days')
        GROUP BY sentiment_type
    ''', (days,))
    sentiment_dist = {row[0]: row[1] for row in c.fetchall()}
    
    # Top brands by mention count
    c.execute('''
        SELECT brand, COUNT(*) as count, AVG(sentiment) as avg_sentiment
        FROM mentions 
        WHERE collected_at >= datetime('now', '-' || ? || ' days')
        AND brand IS NOT NULL
        GROUP BY brand
        ORDER BY count DESC
        LIMIT 10
    ''', (days,))
    top_brands = [{'brand': row[0], 'mentions': row[1], 'sentiment': round(row[2], 2)} for row in c.fetchall()]
    
    conn.close()
    
    return jsonify({
        'period_days': days,
        'total_mentions': total_mentions,
        'by_platform': by_platform,
        'average_sentiment': round(avg_sentiment, 2),
        'sentiment_distribution': sentiment_dist,
        'top_brands': top_brands
    })

@app.route('/api/analytics/trends', methods=['GET'])
def get_trends():
    """Get mention trends over time."""
    days = int(request.args.get('days', 7))
    brand = request.args.get('brand')
    
    query = '''
        SELECT 
            DATE(collected_at) as date,
            COUNT(*) as mention_count,
            AVG(sentiment) as avg_sentiment
        FROM mentions
        WHERE collected_at >= datetime('now', '-' || ? || ' days')
    '''
    params = [days]
    
    if brand:
        query += ' AND brand = ?'
        params.append(brand)
    
    query += ' GROUP BY DATE(collected_at) ORDER BY date'
    
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute(query, params)
    trends = [{'date': row[0], 'mentions': row[1], 'sentiment': round(row[2], 2)} for row in c.fetchall()]
    conn.close()
    
    return jsonify(trends)

@app.route('/api/analytics/competitors', methods=['GET'])
def get_competitor_analysis():
    """Get competitor comparison."""
    days = int(request.args.get('days', 7))
    
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    
    # Get competitors from tracked_entities
    c.execute("SELECT name FROM tracked_entities WHERE type = 'competitor'")
    competitors = [row[0] for row in c.fetchall()]
    
    if not competitors:
        # Default competitors if none defined
        competitors = ['CEN', 'Vinhomes', 'Novaland', 'Hung Thinh']
    
    # Get metrics for each competitor
    results = []
    for comp in competitors:
        c.execute('''
            SELECT 
                COUNT(*) as mentions,
                AVG(sentiment) as avg_sentiment
            FROM mentions 
            WHERE brand = ? 
            AND collected_at >= datetime('now', '-' || ? || ' days')
        ''', (comp, days))
        row = c.fetchone()
        results.append({
            'competitor': comp,
            'mentions': row[0],
            'avg_sentiment': round(row[1], 2) if row[1] else 0
        })
    
    conn.close()
    return jsonify(results)

@app.route('/api/analytics/sentiment', methods=['GET'])
def get_sentiment_breakdown():
    """Detailed sentiment analysis."""
    days = int(request.args.get('days', 7))
    
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    c = conn.cursor()
    
    # Get positive mentions
    c.execute('''
        SELECT content, author, platform, sentiment, brand
        FROM mentions 
        WHERE sentiment > 0.5 
        AND collected_at >= datetime('now', '-' || ? || ' days')
        ORDER BY sentiment DESC
        LIMIT 10
    ''', (days,))
    positive = [dict(row) for row in c.fetchall()]
    
    # Get negative mentions
    c.execute('''
        SELECT content, author, platform, sentiment, brand
        FROM mentions 
        WHERE sentiment < -0.5 
        AND collected_at >= datetime('now', '-' || ? || ' days')
        ORDER BY sentiment ASC
        LIMIT 10
    ''', (days,))
    negative = [dict(row) for row in c.fetchall()]
    
    conn.close()
    
    return jsonify({
        'positive_samples': positive,
        'negative_samples': negative
    })

@app.route('/api/analytics/sentiment/full', methods=['POST'])
def analyze_sentiment_endpoint():
    """
    Full sentiment analysis with AI model.
    
    Request body: {"text": "Vietnamese text to analyze"}
    Returns: Full sentiment result including sarcasm detection and aspects.
    """
    data = request.json
    if not data or 'text' not in data:
        return jsonify({'error': 'Missing text field'}), 400
    
    try:
        result = analyze_sentiment_full(data['text'])
        return jsonify({
            'success': True,
            'result': result
        })
    except Exception as e:
        logger.error(f"Sentiment analysis error: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/analytics/sentiment/batch', methods=['POST'])
def analyze_batch_sentiment():
    """
    Batch sentiment analysis for multiple texts.
    
    Request body: {"texts": ["text1", "text2", ...]}
    Returns: Array of sentiment results.
    """
    data = request.json
    if not data or 'texts' not in data:
        return jsonify({'error': 'Missing texts field'}), 400
    
    try:
        analyzer = get_analyzer()
        results = []
        for text in data['texts']:
            result = analyzer.analyze(text)
            results.append({
                'text': text,
                'score': result.score,
                'confidence': result.confidence,
                'label': result.label,
                'sarcasm_detected': result.sarcasm_detected,
                'sarcasm_confidence': result.sarcasm_confidence,
                'aspects': result.aspects
            })
        
        return jsonify({
            'success': True,
            'count': len(results),
            'results': results
        })
    except Exception as e:
        logger.error(f"Batch sentiment analysis error: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/analytics/intent', methods=['POST'])
def detect_high_intent():
    """
    Detect high-intent buyer signals from Vietnamese real estate text.
    
    Uses keywords from AZV-55 Real Estate Context Pack:
    - Transactional: Direct purchase intent (mua, đặt cọc, bảng giá)
    - Commercial: Evaluation/comparison intent (so sánh, đánh giá)
    - Local/Niche: Property type interest (nhà phố, đất nền)
    - Progress/Trust: Project verification (tiến độ, uy tín không)
    
    Request body: {"text": "Vietnamese text to analyze"}
    Returns: Intent analysis with detected signals and score.
    """
    data = request.json
    if not data or 'text' not in data:
        return jsonify({'error': 'Missing text field'}), 400
    
    try:
        # Import intent detector
        from intent_detector import detect_intent as detect_intent_signal
        
        result = detect_intent_signal(data['text'])
        
        return jsonify({
            'success': True,
            'result': result
        })
    except Exception as e:
        logger.error(f"Intent detection error: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/analytics/intent/batch', methods=['POST'])
def detect_high_intent_batch():
    """
    Batch high-intent detection for multiple texts.
    
    Request body: {"texts": ["text1", "text2", ...]}
    Returns: Array of intent detection results.
    """
    data = request.json
    if not data or 'texts' not in data:
        return jsonify({'error': 'Missing texts field'}), 400
    
    try:
        from intent_detector import detect_intent as detect_intent_signal
        
        results = []
        for text in data['texts']:
            result = detect_intent_signal(text)
            results.append({
                'text': text,
                **result
            })
        
        # Filter high-intent results
        high_intent_count = sum(1 for r in results if r['is_high_intent'])
        
        return jsonify({
            'success': True,
            'total': len(results),
            'high_intent_count': high_intent_count,
            'results': results
        })
    except Exception as e:
        logger.error(f"Batch intent detection error: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/analytics/intent/leads', methods=['GET'])
def get_high_intent_leads():
    """
    Get high-intent mentions from collected data (potential leads).
    
    Query params:
    - days: Time range in days (default: 7)
    - min_score: Minimum intent score threshold (default: 0.5)
    - limit: Maximum results (default: 50)
    
    Returns mentions sorted by intent score (descending).
    """
    days = int(request.args.get('days', 7))
    min_score = float(request.args.get('min_score', 0.5))
    limit = int(request.args.get('limit', 50))
    
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    c = conn.cursor()
    
    # Get mentions within time range
    c.execute('''
        SELECT id, content, author, platform, sentiment, brand, posted_at, metadata
        FROM mentions 
        WHERE collected_at >= datetime('now', '-' || ? || ' days')
        ORDER BY collected_at DESC
    ''', (days,))
    rows = c.fetchall()
    conn.close()
    
    # Analyze for intent
    from intent_detector import detect_intent as detect_intent_signal
    
    high_intent_mentions = []
    
    for row in rows:
        result = detect_intent_signal(row['content'])
        
        if result['is_high_intent'] and result['intent_score'] >= min_score:
            high_intent_mentions.append({
                'id': row['id'],
                'content': row['content'],
                'author': row['author'],
                'platform': row['platform'],
                'sentiment': row['sentiment'],
                'brand': row['brand'],
                'posted_at': row['posted_at'],
                'intent_score': result['intent_score'],
                'intent_signals': {
                    'transactional': result['transactional'],
                    'commercial': result['commercial'],
                    'local_niche': result['local_niche'],
                    'progress_trust': result['progress_trust']
                },
                'entities': result['entities']
            })
            
            if len(high_intent_mentions) >= limit:
                break
    
    # Sort by intent score descending
    high_intent_mentions.sort(key=lambda x: x['intent_score'], reverse=True)
    
    return jsonify({
        'success': True,
        'total': len(high_intent_mentions),
        'min_score': min_score,
        'days': days,
        'leads': high_intent_mentions
    })


@app.route('/api/analytics/sarcasm', methods=['GET'])
def get_sarcasm_mentions():
    """
    Get mentions detected as potentially sarcastic.
    """
    days = int(request.args.get('days', 7))
    limit = int(request.args.get('limit', 50))
    
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    c = conn.cursor()
    
    # Get all mentions within time range
    c.execute('''
        SELECT id, content, author, platform, sentiment, brand, posted_at
        FROM mentions 
        WHERE collected_at >= datetime('now', '-' || ? || ' days')
        ORDER BY collected_at DESC
    ''', (days,))
    rows = c.fetchall()
    conn.close()
    
    # Analyze for sarcasm
    analyzer = get_analyzer()
    sarcastic_mentions = []
    
    for row in rows:
        result = analyzer.analyze(row['content'])
        if result.sarcasm_detected and result.sarcasm_confidence >= 0.5:
            sarcastic_mentions.append({
                'id': row['id'],
                'content': row['content'],
                'author': row['author'],
                'platform': row['platform'],
                'sentiment': row['sentiment'],
                'brand': row['brand'],
                'posted_at': row['posted_at'],
                'sarcasm_confidence': result.sarcasm_confidence
            })
            
            if len(sarcastic_mentions) >= limit:
                break
    
    return jsonify({
        'count': len(sarcastic_mentions),
        'mentions': sarcastic_mentions
    })


# ============================================================
# COKA CRM Lead Injection Endpoints (AZV-60)
# ============================================================

try:
    from lead_injection import LeadInjector, get_injector, run_injection
    LEAD_INJECTION_AVAILABLE = True
except ImportError:
    LEAD_INJECTION_AVAILABLE = False
    logger.warning("Lead injection module not available")


@app.route('/api/crm/inject', methods=['POST'])
def inject_leads():
    """
    Inject high-intent leads from social mentions into COKA CRM.
    
    AZV-60: Automated Lead Injection
    
    Request body (optional):
    - days: Days to look back (default: 7)
    - min_score: Minimum intent score (default: 0.5)
    - limit: Max leads to process (default: 50)
    
    Returns injection results.
    """
    if not LEAD_INJECTION_AVAILABLE:
        return jsonify({
            'success': False,
            'error': 'Lead injection module not available'
        }), 503
    
    data = request.get_json() or {}
    
    days = data.get('days', 7)
    min_score = data.get('min_score', 0.5)
    limit = data.get('limit', 50)
    dry_run = data.get('dry_run', False)
    
    try:
        result = run_injection(
            days=days,
            min_score=min_score,
            limit=limit,
            dry_run=dry_run
        )
        return jsonify(result)
    except Exception as e:
        logger.error(f"Lead injection failed: {e}")
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500


@app.route('/api/crm/inject/stats', methods=['GET'])
def get_injection_stats():
    """
    Get lead injection statistics.
    
    Returns:
    - total_synced: Total leads synced
    - by_platform: Breakdown by platform
    - by_brand: Breakdown by brand
    - recent_syncs: Recent injection records
    """
    if not LEAD_INJECTION_AVAILABLE:
        return jsonify({
            'success': False,
            'error': 'Lead injection module not available'
        }), 503
    
    try:
        injector = get_injector()
        stats = injector.get_injection_stats()
        return jsonify({
            'success': True,
            'stats': stats
        })
    except Exception as e:
        logger.error(f"Failed to get injection stats: {e}")
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500


@app.route('/api/crm/inject/preview', methods=['POST'])
def preview_leads():
    """
    Preview high-intent leads without injecting.
    
    Returns the leads that would be injected.
    """
    if not LEAD_INJECTION_AVAILABLE:
        return jsonify({
            'success': False,
            'error': 'Lead injection module not available'
        }), 503
    
    data = request.get_json() or {}
    
    days = data.get('days', 7)
    min_score = data.get('min_score', 0.5)
    limit = data.get('limit', 20)
    
    try:
        result = run_injection(
            days=days,
            min_score=min_score,
            limit=limit,
            dry_run=True
        )
        return jsonify(result)
    except Exception as e:
        logger.error(f"Lead preview failed: {e}")
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500


@app.route('/api/analytics/aspects', methods=['GET'])
def get_aspect_analysis():
    """
    Get aspect-based sentiment breakdown (price, location, quality, etc.)
    """
    days = int(request.args.get('days', 7))
    
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    c = conn.cursor()
    
    # Get all mentions
    c.execute('''
        SELECT content, sentiment, brand
        FROM mentions 
        WHERE collected_at >= datetime('now', '-' || ? || ' days')
    ''', (days,))
    rows = c.fetchall()
    conn.close()
    
    # Aggregate aspect sentiments
    analyzer = get_analyzer()
    aspect_totals = {}
    aspect_counts = {}
    
    for row in rows:
        result = analyzer.analyze(row['content'])
        for aspect, score in result.aspects.items():
            if aspect not in aspect_totals:
                aspect_totals[aspect] = 0.0
                aspect_counts[aspect] = 0
            aspect_totals[aspect] += score
            aspect_counts[aspect] += 1
    
    # Calculate averages
    aspects = []
    for aspect in aspect_totals:
        count = aspect_counts[aspect]
        if count > 0:
            aspects.append({
                'aspect': aspect,
                'avg_sentiment': round(aspect_totals[aspect] / count, 3),
                'mention_count': count
            })
    
    # Sort by mention count
    aspects.sort(key=lambda x: x['mention_count'], reverse=True)
    
    return jsonify({
        'period_days': days,
        'aspects': aspects
    })


@app.route('/api/model/info', methods=['GET'])
def get_model_info():
    """
    Get information about the current sentiment model.
    """
    try:
        analyzer = get_analyzer()
        return jsonify({
            'success': True,
            'model': {
                'type': 'PhoBERT + Domain Classifier' if TRANSFORMERS_AVAILABLE else 'Enhanced Keyword-Fallback',
                'transformers_available': TRANSFORMERS_AVAILABLE,
                'device': analyzer.device if TRANSFORMERS_AVAILABLE else 'cpu',
                'features': [
                    'Real estate domain vocabulary',
                    'Sarcasm detection',
                    'Aspect-based sentiment',
                    'Negation handling',
                    'Vietnamese intensifiers'
                ],
                'supported_aspects': list(analyzer.aspect_keywords.keys()) if TRANSFORMERS_AVAILABLE else [
                    'price', 'location', 'quality', 'legal', 'service', 'investment', 'amenities'
                ]
            }
        })
    except Exception as e:
        return jsonify({'error': str(e)}), 500


# === Facebook Graph API Collection Endpoints ===

try:
    from scheduled_collector import get_scheduler, run_once, start_background, stop_background
    from facebook_collector import FacebookConfig, FacebookAuth, FacebookCollector
    FACEBOOK_AVAILABLE = True
except ImportError:
    FACEBOOK_AVAILABLE = False
    logger.warning("Facebook collector not available - missing dependencies")

@app.route('/api/collection/facebook/status', methods=['GET'])
def get_facebook_status():
    """
    Get Facebook Graph API integration status.
    
    Returns:
        - available: Whether Facebook module is available
        - configured: Whether credentials are set
        - has_app_id: Has App ID
        - has_app_secret: Has App Secret  
        - has_access_token: Has access token
        - pages_count: Number of tracked pages
        - keywords_count: Number of tracked keywords
        - ready: True if all required fields are set
    """
    if not FACEBOOK_AVAILABLE:
        return jsonify({
            'available': False,
            'error': 'Facebook dependencies not installed',
            'hint': 'Run: pip install requests'
        })
    
    try:
        status = FacebookConfig.get_status()
        
        # Get last collection info from scheduler if available
        last_run = None
        try:
            conn = sqlite3.connect(DB_PATH)
            c = conn.cursor()
            c.execute('''
                SELECT created_at FROM mentions 
                WHERE platform = 'facebook' 
                ORDER BY collected_at DESC LIMIT 1
            ''')
            row = c.fetchone()
            if row:
                last_run = row[0]
            conn.close()
        except:
            pass
        
        status['last_collection'] = last_run
        
        return jsonify({
            'available': True,
            **status
        })
    except Exception as e:
        logger.error(f"Facebook status error: {e}")
        return jsonify({
            'available': True,
            'error': str(e)
        })

@app.route('/api/collection/facebook/config', methods=['GET'])
def get_facebook_config():
    """
    Get current Facebook configuration (without sensitive tokens).
    
    Returns configuration status and non-sensitive settings.
    """
    if not FACEBOOK_AVAILABLE:
        return jsonify({'error': 'Facebook dependencies not installed'}), 400
    
    try:
        config = FacebookConfig.load()
        if not config:
            return jsonify({
                'configured': False,
                'message': 'No configuration found. Create config/facebook_config.json',
                'instructions': {
                    'step_1': 'Go to https://developers.facebook.com/apps/',
                    'step_2': 'Create a new app or select existing one',
                    'step_3': 'In App Settings, find App ID and App Secret',
                    'step_4': 'Generate Page Access Token with pages_read_engagement permission',
                    'step_5': 'Save configuration via POST /api/collection/facebook/config'
                }
            })
        
        # Return safe config (no secrets)
        return jsonify({
            'configured': True,
            'api_version': config.get('api_version', 'v19.0'),
            'pages_to_monitor': config.get('pages_to_monitor', []),
            'page_ids': config.get('page_ids', []),
            'brand_keywords': config.get('brand_keywords', []),
            'has_app_id': bool(config.get('app_id')),
            'has_app_secret': bool(config.get('app_secret')),
            'has_access_token': bool(config.get('access_token') or config.get('page_access_token')),
            'rate_limit': config.get('rate_limit', {
                'requests_per_hour': 200,
                'retry_attempts': 3
            }),
            'collection': config.get('collection', {
                'days_back': 7,
                'max_posts_per_page': 50,
                'max_comments_per_post': 100,
                'schedule_hours': 6
            }),
            'filters': config.get('filters', {}),
            'ready': bool(config.get('app_id') and config.get('app_secret') and 
                        (config.get('access_token') or config.get('page_access_token')))
        })
    except Exception as e:
        logger.error(f"Facebook config error: {e}")
        return jsonify({'error': str(e)}), 500

@app.route('/api/collection/facebook/config', methods=['POST'])
def update_facebook_config():
    """
    Update Facebook configuration.
    
    Request body:
    {
        "app_id": "YOUR_APP_ID",           // Optional
        "app_secret": "YOUR_APP_SECRET",    // Optional
        "access_token": "YOUR_TOKEN",       // Optional
        "pages_to_monitor": [               // Optional
            {"id": "PAGE_ID", "name": "Page Name"}
        ],
        "brand_keywords": ["AZVIDI", "..."], // Optional
        "collection": {                      // Optional
            "days_back": 7,
            "max_posts_per_page": 50
        },
        "rate_limit": {                      // Optional
            "requests_per_hour": 200
        }
    }
    """
    if not FACEBOOK_AVAILABLE:
        return jsonify({'error': 'Facebook dependencies not installed'}), 400
    
    data = request.json
    if not data:
        return jsonify({'error': 'Request body required'}), 400
    
    try:
        # Load existing config
        config = FacebookConfig.load()
        
        # Update only provided fields
        if 'app_id' in data:
            config['app_id'] = data['app_id']
        if 'app_secret' in data:
            config['app_secret'] = data['app_secret']
        if 'access_token' in data:
            config['access_token'] = data['access_token']
        if 'page_ids' in data:
            config['page_ids'] = data['page_ids']
        if 'pages_to_monitor' in data:
            config['pages_to_monitor'] = data['pages_to_monitor']
        if 'brand_keywords' in data:
            config['brand_keywords'] = data['brand_keywords']
        if 'collection' in data:
            config['collection'] = {**config.get('collection', {}), **data['collection']}
        if 'rate_limit' in data:
            config['rate_limit'] = {**config.get('rate_limit', {}), **data['rate_limit']}
        if 'filters' in data:
            config['filters'] = {**config.get('filters', {}), **data['filters']}
        
        # Save updated config
        FacebookConfig.save(config)
        
        logger.info(f"Facebook config updated: {list(data.keys())}")
        
        return jsonify({
            'success': True,
            'message': 'Configuration updated',
            'updated_fields': list(data.keys())
        })
    except Exception as e:
        logger.error(f"Error updating Facebook config: {e}")
        return jsonify({'error': str(e)}), 500

@app.route('/api/collection/facebook/pages', methods=['GET'])
def get_facebook_pages():
    """
    Get list of tracked Facebook pages.
    
    Returns:
        List of page objects with id, name, active status
    """
    if not FACEBOOK_AVAILABLE:
        return jsonify({'error': 'Facebook dependencies not installed'}), 400
    
    try:
        pages = FacebookConfig.get_pages()
        
        return jsonify({
            'success': True,
            'count': len(pages),
            'pages': pages
        })
    except Exception as e:
        logger.error(f"Error getting Facebook pages: {e}")
        return jsonify({'error': str(e)}), 500

@app.route('/api/collection/facebook/pages', methods=['POST'])
def add_facebook_page():
    """
    Add a Facebook page to tracking list.
    
    Request body:
    {
        "page_id": "PAGE_ID",
        "page_name": "Optional Page Name",
        "active": true
    }
    """
    if not FACEBOOK_AVAILABLE:
        return jsonify({'error': 'Facebook dependencies not installed'}), 400
    
    data = request.json
    if not data or 'page_id' not in data:
        return jsonify({'error': 'page_id is required'}), 400
    
    try:
        page_id = data['page_id']
        page_name = data.get('page_name', '')
        active = data.get('active', True)
        
        success = FacebookConfig.add_page(page_id, page_name, active)
        
        if success:
            logger.info(f"Added Facebook page to tracking: {page_id}")
            return jsonify({
                'success': True,
                'message': f'Page {page_id} added to tracking',
                'page_id': page_id
            }), 201
        else:
            return jsonify({
                'success': False,
                'error': 'Page already exists in tracking list'
            }), 400
    except Exception as e:
        logger.error(f"Error adding Facebook page: {e}")
        return jsonify({'error': str(e)}), 500

@app.route('/api/collection/facebook/pages/<page_id>', methods=['DELETE'])
def remove_facebook_page(page_id):
    """
    Remove a Facebook page from tracking list.
    
    Args:
        page_id: Facebook Page ID to remove
    """
    if not FACEBOOK_AVAILABLE:
        return jsonify({'error': 'Facebook dependencies not installed'}), 400
    
    try:
        success = FacebookConfig.remove_page(page_id)
        
        if success:
            logger.info(f"Removed Facebook page from tracking: {page_id}")
            return jsonify({
                'success': True,
                'message': f'Page {page_id} removed from tracking'
            })
        else:
            return jsonify({
                'success': False,
                'error': 'Page not found in tracking list'
            }), 404
    except Exception as e:
        logger.error(f"Error removing Facebook page: {e}")
        return jsonify({'error': str(e)}), 500

@app.route('/api/collection/facebook/keywords', methods=['GET'])
def get_facebook_keywords():
    """Get list of tracked brand keywords."""
    if not FACEBOOK_AVAILABLE:
        return jsonify({'error': 'Facebook dependencies not installed'}), 400
    
    try:
        keywords = FacebookConfig.get_keywords()
        return jsonify({
            'success': True,
            'count': len(keywords),
            'keywords': keywords
        })
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/collection/facebook/keywords', methods=['POST'])
def set_facebook_keywords():
    """
    Set brand keywords for tracking.
    
    Request body:
    {
        "keywords": ["AZVIDI", "Phú Long", "Vạn Xuân"]
    }
    """
    if not FACEBOOK_AVAILABLE:
        return jsonify({'error': 'Facebook dependencies not installed'}), 400
    
    data = request.json
    if not data or 'keywords' not in data:
        return jsonify({'error': 'keywords array is required'}), 400
    
    try:
        keywords = data['keywords']
        FacebookConfig.set_keywords(keywords)
        
        return jsonify({
            'success': True,
            'message': f'{len(keywords)} keywords set for tracking',
            'keywords': keywords
        })
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/collection/facebook/test', methods=['POST'])
def test_facebook_connection():
    """
    Test Facebook API connection without collecting data.
    
    Attempts to validate credentials by making a lightweight API call.
    """
    if not FACEBOOK_AVAILABLE:
        return jsonify({
            'success': False,
            'error': 'Facebook dependencies not installed',
            'hint': 'Run: pip install requests'
        }), 400
    
    try:
        config = FacebookConfig.load()
        
        if not config:
            return jsonify({
                'success': False,
                'error': 'No configuration found',
                'hint': 'Create config/facebook_config.json or use POST /api/collection/facebook/config'
            }), 400
        
        if not config.get('app_id') or not config.get('app_secret'):
            return jsonify({
                'success': False,
                'error': 'Missing App ID or App Secret',
                'hint': 'Add app_id and app_secret to configuration'
            }), 400
        
        if not (config.get('access_token') or config.get('page_access_token')):
            return jsonify({
                'success': False,
                'error': 'No access token configured',
                'hint': 'Generate a Page Access Token from Facebook Developer Portal'
            }), 400
        
        # Create auth and try a simple API call
        auth = FacebookAuth(
            app_id=config.get('app_id'),
            app_secret=config.get('app_secret'),
            page_access_token=config.get('access_token') or config.get('page_access_token')
        )
        
        # Test token by getting app info
        try:
            token, proof = auth.get_valid_token('page')
            
            return jsonify({
                'success': True,
                'message': 'Facebook configuration valid',
                'config': {
                    'has_app_id': bool(config.get('app_id')),
                    'has_app_secret': bool(config.get('app_secret')),
                    'has_access_token': bool(config.get('access_token') or config.get('page_access_token')),
                    'api_version': config.get('api_version', 'v19.0'),
                    'pages_count': len(config.get('pages_to_monitor', [])),
                    'keywords_count': len(config.get('brand_keywords', []))
                }
            })
        except Exception as auth_error:
            return jsonify({
                'success': False,
                'error': f'Token validation failed: {str(auth_error)}',
                'hint': 'Check if access token is expired or has insufficient permissions'
            }), 400
            
    except Exception as e:
        logger.error(f"Facebook test error: {e}")
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500

@app.route('/api/collection/facebook/run', methods=['POST'])
def run_facebook_collection():
    """
    Trigger a one-time Facebook collection run.
    
    Request body (optional):
    {
        "pages": ["PAGE_ID_1", "PAGE_ID_2"],
        "keywords": ["AZVIDI", "Phú Long"],
        "days_back": 7,
        "max_posts": 50
    }
    """
    if not FACEBOOK_AVAILABLE:
        return jsonify({'error': 'Facebook dependencies not installed'}), 400
    
    data = request.json or {}
    
    try:
        config = FacebookConfig.load()
        
        # Get parameters from request or config
        # Support both old format (list of IDs) and new format (list of objects)
        pages_param = data.get('pages', config.get('pages_to_monitor', []))
        
        # Extract page IDs if pages are objects
        if pages_param and isinstance(pages_param[0], dict):
            page_ids = [p['id'] for p in pages_param if p.get('active', True)]
        else:
            page_ids = pages_param
        
        keywords = data.get('keywords', config.get('brand_keywords', []))
        days_back = data.get('days_back', config.get('collection', {}).get('days_back', 7))
        max_posts = data.get('max_posts', config.get('collection', {}).get('max_posts_per_page', 50))
        
        if not page_ids:
            return jsonify({'error': 'No pages configured. Add pages via POST /api/collection/facebook/pages'}), 400
        
        access_token = config.get('access_token') or config.get('page_access_token')
        if not access_token:
            return jsonify({'error': 'No access token configured'}), 400
        
        # Create auth
        auth = FacebookAuth(
            app_id=config.get('app_id'),
            app_secret=config.get('app_secret'),
            page_access_token=access_token
        )
        
        # Create collector
        collector = FacebookCollector(auth)
        
        # Run collection
        mentions_collected = collector.collect_and_submit(
            page_ids=page_ids,
            brand_keywords=keywords,
            days_back=days_back,
            max_posts_per_page=max_posts
        )
        
        logger.info(f"Facebook collection completed: {mentions_collected} mentions from {len(page_ids)} pages")
        
        return jsonify({
            'success': True,
            'mentions_collected': mentions_collected,
            'pages_scanned': len(page_ids),
            'page_ids': page_ids,
            'keywords': keywords,
            'days_back': days_back,
            'max_posts': max_posts
        })
        
    except Exception as e:
        logger.error(f"Facebook collection error: {e}")
        return jsonify({'error': str(e)}), 500

@app.route('/api/collection/schedule/start', methods=['POST'])
def start_scheduled_collection():
    """
    Start scheduled collection for all configured platforms.
    
    Request body:
    {
        "interval_hours": 6
    }
    """
    if not FACEBOOK_AVAILABLE:
        return jsonify({'error': 'Facebook dependencies not installed'}), 400
    
    data = request.json or {}
    interval_hours = data.get('interval_hours', 6)
    
    try:
        scheduler = get_scheduler()
        scheduler.start_schedule(interval_hours=interval_hours)
        
        return jsonify({
            'success': True,
            'message': f'Scheduled collection started (every {interval_hours} hours)',
            'interval_hours': interval_hours
        })
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/collection/schedule/stop', methods=['POST'])
def stop_scheduled_collection():
    """
    Stop scheduled collection.
    """
    try:
        stop_background()
        return jsonify({
            'success': True,
            'message': 'Scheduled collection stopped'
        })
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/collection/schedule/status', methods=['GET'])
def get_schedule_status():
    """
    Get scheduled collection status and last results.
    """
    try:
        scheduler = get_scheduler()
        return jsonify({
            'running': scheduler.running,
            'last_run': scheduler.last_run,
            'recent_results': scheduler.get_last_results(10)
        })
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/collection/samples/generate', methods=['POST'])
def generate_sample_mentions():
    """
    Generate sample mentions for testing.
    
    Request body:
    {
        "count": 50
    }
    """
    data = request.json or {}
    count = data.get('count', 50)
    
    try:
        from collector import load_sample_data
        loaded = load_sample_data(count)
        
        return jsonify({
            'success': True,
            'mentions_loaded': loaded,
            'count': count
        })
    except Exception as e:
        return jsonify({'error': str(e)}), 500


# === Alert System Endpoints ===

try:
    from alerts import AlertEngine, AlertRule, Alert, AlertType, AlertSeverity, create_default_rules
    from notifications import NotificationManager, NotificationChannel, NotificationConfig
    ALERTS_AVAILABLE = True
except ImportError as e:
    ALERTS_AVAILABLE = False
    logger.warning(f"Alert system not available: {e}")


@app.route('/api/alerts/rules', methods=['GET'])
def list_alert_rules():
    """
    List all alert rules.
    
    Query params:
    - active_only: bool (default: true)
    """
    if not ALERTS_AVAILABLE:
        return jsonify({'error': 'Alert system not available'}), 400
    
    engine = AlertEngine()
    active_only = request.args.get('active_only', 'true').lower() == 'true'
    
    rules = engine.list_rules(active_only=active_only)
    return jsonify({
        'success': True,
        'count': len(rules),
        'rules': [r.to_dict() for r in rules]
    })


@app.route('/api/alerts/rules', methods=['POST'])
def create_alert_rule():
    """
    Create a new alert rule.
    
    Request body:
    {
        "name": "High Mention Alert",
        "description": "Alert when mentions exceed threshold",
        "alert_type": "threshold",
        "entity_name": "AZVIDI",  // null for all entities
        "conditions": {"threshold": 50, "comparison": "above", "time_window": 24},
        "severity": "medium",  // low, medium, high, critical
        "cooldown_minutes": 60,
        "notification_channels": ["email", "telegram"],
        "is_active": true
    }
    """
    if not ALERTS_AVAILABLE:
        return jsonify({'error': 'Alert system not available'}), 400
    
    data = request.json
    if not data or 'name' not in data or 'alert_type' not in data:
        return jsonify({'error': 'Missing required fields: name, alert_type'}), 400
    
    try:
        engine = AlertEngine()
        rule = AlertRule(
            name=data['name'],
            description=data.get('description', ''),
            alert_type=AlertType(data['alert_type']),
            entity_name=data.get('entity_name'),
            conditions=data.get('conditions', {}),
            severity=AlertSeverity(data.get('severity', 'medium')),
            cooldown_minutes=data.get('cooldown_minutes', 60),
            notification_channels=data.get('notification_channels', ['email']),
            is_active=data.get('is_active', True)
        )
        
        created = engine.create_rule(rule)
        return jsonify({
            'success': True,
            'rule': created.to_dict()
        }), 201
        
    except ValueError as e:
        return jsonify({'error': f'Invalid value: {e}'}), 400
    except Exception as e:
        logger.error(f"Error creating alert rule: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/alerts/rules/<int:rule_id>', methods=['GET'])
def get_alert_rule(rule_id):
    """Get a specific alert rule."""
    if not ALERTS_AVAILABLE:
        return jsonify({'error': 'Alert system not available'}), 400
    
    engine = AlertEngine()
    rule = engine.get_rule(rule_id)
    
    if not rule:
        return jsonify({'error': 'Rule not found'}), 404
    
    return jsonify({
        'success': True,
        'rule': rule.to_dict()
    })


@app.route('/api/alerts/rules/<int:rule_id>', methods=['PATCH'])
def update_alert_rule(rule_id):
    """
    Update an alert rule.
    
    Request body: Fields to update
    """
    if not ALERTS_AVAILABLE:
        return jsonify({'error': 'Alert system not available'}), 400
    
    data = request.json
    if not data:
        return jsonify({'error': 'No update data provided'}), 400
    
    engine = AlertEngine()
    updated = engine.update_rule(rule_id, data)
    
    if not updated:
        return jsonify({'error': 'Rule not found or no valid updates'}), 404
    
    return jsonify({
        'success': True,
        'rule': updated.to_dict()
    })


@app.route('/api/alerts/rules/<int:rule_id>', methods=['DELETE'])
def delete_alert_rule(rule_id):
    """Delete an alert rule."""
    if not ALERTS_AVAILABLE:
        return jsonify({'error': 'Alert system not available'}), 400
    
    engine = AlertEngine()
    deleted = engine.delete_rule(rule_id)
    
    if not deleted:
        return jsonify({'error': 'Rule not found'}), 404
    
    return jsonify({
        'success': True,
        'message': f'Rule {rule_id} deleted'
    })


@app.route('/api/alerts/rules/default', methods=['POST'])
def create_default_alert_rules():
    """Create default alert rules for AZVIDI monitoring."""
    if not ALERTS_AVAILABLE:
        return jsonify({'error': 'Alert system not available'}), 400
    
    engine = AlertEngine()
    created = create_default_rules(engine)
    
    return jsonify({
        'success': True,
        'count': len(created),
        'rules': [r.to_dict() for r in created]
    })


@app.route('/api/alerts/check', methods=['POST'])
def check_alerts():
    """
    Check all active rules and generate alerts.
    
    Returns: List of generated alerts
    """
    if not ALERTS_AVAILABLE:
        return jsonify({'error': 'Alert system not available'}), 400
    
    engine = AlertEngine()
    alerts = engine.check_all_rules()
    
    # Save generated alerts
    saved_alerts = []
    for alert in alerts:
        saved = engine.save_alert(alert)
        saved_alerts.append(saved.to_dict())
    
    return jsonify({
        'success': True,
        'alerts_generated': len(saved_alerts),
        'alerts': saved_alerts
    })


@app.route('/api/alerts', methods=['GET'])
def list_alerts():
    """
    List alerts with optional filters.
    
    Query params:
    - status: pending, sent, acknowledged, dismissed
    - severity: low, medium, high, critical
    - entity_name: Brand name
    - limit: int (default: 100)
    """
    if not ALERTS_AVAILABLE:
        return jsonify({'error': 'Alert system not available'}), 400
    
    engine = AlertEngine()
    status = request.args.get('status')
    severity = request.args.get('severity')
    entity_name = request.args.get('entity_name')
    limit = int(request.args.get('limit', 100))
    
    alerts = engine.list_alerts(status=status, severity=severity, entity_name=entity_name, limit=limit)
    
    return jsonify({
        'success': True,
        'count': len(alerts),
        'alerts': [a.to_dict() for a in alerts]
    })


@app.route('/api/alerts/<int:alert_id>', methods=['GET'])
def get_alert(alert_id):
    """Get a specific alert."""
    if not ALERTS_AVAILABLE:
        return jsonify({'error': 'Alert system not available'}), 400
    
    engine = AlertEngine()
    alert = engine.get_alert(alert_id)
    
    if not alert:
        return jsonify({'error': 'Alert not found'}), 404
    
    return jsonify({
        'success': True,
        'alert': alert.to_dict()
    })


@app.route('/api/alerts/<int:alert_id>/acknowledge', methods=['POST'])
def acknowledge_alert_endpoint(alert_id):
    """Mark an alert as acknowledged."""
    if not ALERTS_AVAILABLE:
        return jsonify({'error': 'Alert system not available'}), 400
    
    data = request.json or {}
    acknowledged_by = data.get('acknowledged_by', 'system')
    
    engine = AlertEngine()
    alert = engine.acknowledge_alert(alert_id, acknowledged_by)
    
    if not alert:
        return jsonify({'error': 'Alert not found'}), 404
    
    return jsonify({
        'success': True,
        'alert': alert.to_dict()
    })


@app.route('/api/alerts/<int:alert_id>/dismiss', methods=['POST'])
def dismiss_alert_endpoint(alert_id):
    """Dismiss an alert."""
    if not ALERTS_AVAILABLE:
        return jsonify({'error': 'Alert system not available'}), 400
    
    engine = AlertEngine()
    alert = engine.dismiss_alert(alert_id)
    
    if not alert:
        return jsonify({'error': 'Alert not found'}), 404
    
    return jsonify({
        'success': True,
        'alert': alert.to_dict()
    })


@app.route('/api/alerts/<int:alert_id>/send', methods=['POST'])
def send_alert_notification(alert_id):
    """
    Send notification for a specific alert.
    
    Request body (optional):
    {
        "channels": ["email", "telegram"]
    }
    """
    if not ALERTS_AVAILABLE:
        return jsonify({'error': 'Alert system not available'}), 400
    
    engine = AlertEngine()
    alert = engine.get_alert(alert_id)
    
    if not alert:
        return jsonify({'error': 'Alert not found'}), 404
    
    data = request.json or {}
    channels = data.get('channels')
    
    # Get notification manager
    nm = NotificationManager()
    
    # Send notification
    results = nm.send_notification(alert, channels)
    
    return jsonify({
        'success': any(r.get('success', False) for r in results.values()),
        'alert_id': alert_id,
        'results': results
    })


# === Notification Configuration Endpoints ===

@app.route('/api/notifications/config/<channel>', methods=['GET'])
def get_notification_config(channel):
    """Get configuration for a notification channel."""
    if not ALERTS_AVAILABLE:
        return jsonify({'error': 'Notification system not available'}), 400
    
    nm = NotificationManager()
    config = nm.get_config(NotificationChannel(channel))
    
    if not config:
        return jsonify({
            'configured': False,
            'channel': channel
        })
    
    # Return config without sensitive data
    config_dict = {
        'channel': config.channel.value,
        'enabled': config.enabled,
        'has_recipients': len(config.recipients) > 0 or len(nm.get_recipients(channel)) > 0
    }
    
    if config.channel == NotificationChannel.EMAIL:
        config_dict['smtp_host'] = config.smtp_host
        config_dict['smtp_port'] = config.smtp_port
        config_dict['from_email'] = config.from_email
        config_dict['has_smtp_user'] = bool(config.smtp_user)
    
    elif config.channel == NotificationChannel.TELEGRAM:
        config_dict['has_bot_token'] = bool(config.telegram_bot_token)
        config_dict['chat_ids'] = config.telegram_chat_ids
    
    elif config.channel == NotificationChannel.WEBHOOK:
        config_dict['webhook_url'] = config.webhook_url
    
    return jsonify({
        'configured': True,
        'config': config_dict
    })


@app.route('/api/notifications/config/<channel>', methods=['POST'])
def configure_notification_channel(channel):
    """
    Configure a notification channel.
    
    For email:
    {
        "smtp_host": "smtp.gmail.com",
        "smtp_port": 587,
        "smtp_user": "user@gmail.com",
        "smtp_password": "app_password",
        "from_email": "alerts@azvidi.com",
        "recipients": ["team@azvidi.com"]
    }
    
    For telegram:
    {
        "bot_token": "YOUR_BOT_TOKEN",
        "chat_ids": ["CHAT_ID_1", "CHAT_ID_2"]
    }
    
    For webhook:
    {
        "webhook_url": "https://your-webhook.com/alerts",
        "headers": {"Authorization": "Bearer token"}
    }
    """
    if not ALERTS_AVAILABLE:
        return jsonify({'error': 'Notification system not available'}), 400
    
    data = request.json
    if not data:
        return jsonify({'error': 'No configuration provided'}), 400
    
    try:
        nm = NotificationManager()
        
        if channel == 'email':
            config = NotificationConfig(
                channel=NotificationChannel.EMAIL,
                smtp_host=data.get('smtp_host', 'smtp.gmail.com'),
                smtp_port=data.get('smtp_port', 587),
                smtp_user=data.get('smtp_user', ''),
                smtp_password=data.get('smtp_password', ''),
                from_email=data.get('from_email', data.get('smtp_user', '')),
                recipients=data.get('recipients', []),
                enabled=data.get('enabled', True)
            )
            
            # Add recipients to DB
            for recipient in data.get('recipients', []):
                nm.add_recipient('email', recipient, recipient)
        
        elif channel == 'telegram':
            config = NotificationConfig(
                channel=NotificationChannel.TELEGRAM,
                telegram_bot_token=data.get('bot_token', ''),
                telegram_chat_ids=data.get('chat_ids', []),
                enabled=data.get('enabled', True)
            )
            
            # Add chat IDs as recipients
            for chat_id in data.get('chat_ids', []):
                nm.add_recipient('telegram', chat_id, chat_id)
        
        elif channel == 'webhook':
            config = NotificationConfig(
                channel=NotificationChannel.WEBHOOK,
                webhook_url=data.get('webhook_url', ''),
                webhook_headers=data.get('headers', {}),
                enabled=data.get('enabled', True)
            )
        
        else:
            return jsonify({'error': f'Unknown channel: {channel}'}), 400
        
        nm.save_config(config)
        
        return jsonify({
            'success': True,
            'message': f'{channel.capitalize()} notification configured',
            'channel': channel
        })
        
    except Exception as e:
        logger.error(f"Error configuring notifications: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/notifications/recipients', methods=['GET'])
def list_notification_recipients():
    """
    List notification recipients.
    
    Query params:
    - channel: email, telegram, webhook
    """
    if not ALERTS_AVAILABLE:
        return jsonify({'error': 'Notification system not available'}), 400
    
    nm = NotificationManager()
    channel = request.args.get('channel')
    
    recipients = nm.get_recipients(channel) if channel else nm.get_notification_history(limit=100)
    
    return jsonify({
        'success': True,
        'count': len(recipients),
        'recipients': recipients
    })


@app.route('/api/notifications/history', methods=['GET'])
def get_notification_history():
    """
    Get notification history.
    
    Query params:
    - channel: email, telegram, webhook
    - limit: int (default: 100)
    """
    if not ALERTS_AVAILABLE:
        return jsonify({'error': 'Notification system not available'}), 400
    
    nm = NotificationManager()
    channel = request.args.get('channel')
    limit = int(request.args.get('limit', 100))
    
    history = nm.get_notification_history(limit=limit, channel=channel)
    
    return jsonify({
        'success': True,
        'count': len(history),
        'history': history
    })


@app.route('/api/notifications/test', methods=['POST'])
def test_notification():
    """
    Send a test notification.
    
    Request body:
    {
        "channel": "email",  // or telegram, webhook
        "recipient": "test@example.com",  // optional
        "subject": "Test Alert",
        "message": "This is a test notification"
    }
    """
    if not ALERTS_AVAILABLE:
        return jsonify({'error': 'Notification system not available'}), 400
    
    from alerts import Alert, AlertType, AlertSeverity
    
    data = request.json
    if not data or 'channel' not in data:
        return jsonify({'error': 'Missing channel'}), 400
    
    # Create a test alert
    test_alert = Alert(
        id=0,  # Temporary ID
        alert_type=AlertType.THRESHOLD,
        entity_name='TEST',
        severity=AlertSeverity.LOW,
        title=data.get('subject', 'Test Notification'),
        message=data.get('message', 'This is a test notification from Social Listening Dashboard'),
        status='pending'
    )
    
    nm = NotificationManager()
    results = nm.send_notification(test_alert, [data['channel']])
    
    return jsonify({
        'success': any(r.get('success', False) for r in results.values()),
        'results': results
    })


# === TikTok API Collection Endpoints ===

try:
    from tiktok_collector import TikTokConfig, TikTokAuth, TikTokCollector
    TIKTOK_AVAILABLE = True
except ImportError:
    TIKTOK_AVAILABLE = False
    logger.warning("TikTok collector not available - missing dependencies")


# === YouTube Data API Collection Endpoints ===

try:
    from youtube_collector import YouTubeConfig, YouTubeAuth, YouTubeDataCollector, QuotaManager
    YOUTUBE_AVAILABLE = True
except ImportError:
    YOUTUBE_AVAILABLE = False
    logger.warning("YouTube collector not available - missing dependencies")


# === RSS News Feed Collection Endpoints ===

try:
    from rss_collector import RSSCollector, RSSConfig, FEEDPARSER_AVAILABLE
    RSS_AVAILABLE = True
except ImportError as e:
    RSS_AVAILABLE = False
    FEEDPARSER_AVAILABLE = False
    logger.warning(f"RSS collector not available: {e}")


@app.route('/api/collection/tiktok/status', methods=['GET'])
def get_tiktok_status():
    """
    Get TikTok API integration status.
    """
    if not TIKTOK_AVAILABLE:
        return jsonify({
            'available': False,
            'error': 'TikTok dependencies not installed'
        })
    
    try:
        config = TikTokConfig.load()
        has_config = bool(config)
        has_token = bool(config.get('access_token'))
        has_hashtags = len(config.get('hashtags', [])) > 0
        has_keywords = len(config.get('brand_keywords', [])) > 0
        
        return jsonify({
            'available': True,
            'configured': has_config,
            'has_token': has_token,
            'has_hashtags': has_hashtags,
            'has_keywords': has_keywords,
            'ready': has_token and has_keywords,
            'hashtags_configured': config.get('hashtags', []),
            'keywords_configured': config.get('brand_keywords', []),
            'videos_per_hashtag': config.get('collection', {}).get('videos_per_hashtag', 50)
        })
    except Exception as e:
        return jsonify({
            'available': True,
            'error': str(e)
        })


@app.route('/api/collection/tiktok/config', methods=['GET'])
def get_tiktok_config():
    """
    Get current TikTok configuration (without sensitive tokens).
    """
    if not TIKTOK_AVAILABLE:
        return jsonify({'error': 'TikTok dependencies not installed'}), 400
    
    config = TikTokConfig.load()
    if not config:
        return jsonify({
            'configured': False,
            'message': 'No configuration found. Create config/tiktok_config.json'
        })
    
    # Return safe config (no secrets)
    return jsonify({
        'configured': True,
        'hashtags': config.get('hashtags', []),
        'usernames': config.get('usernames', []),
        'brand_keywords': config.get('brand_keywords', []),
        'has_client_key': bool(config.get('client_key')),
        'has_client_secret': bool(config.get('client_secret')),
        'has_access_token': bool(config.get('access_token')),
        'has_refresh_token': bool(config.get('refresh_token')),
        'collection': config.get('collection', {
            'videos_per_hashtag': 50,
            'comments_per_video': 100,
            'schedule_hours': 6
        })
    })


@app.route('/api/collection/tiktok/hashtag/search', methods=['POST'])
def search_tiktok_hashtag():
    """
    Search for TikTok videos by hashtag.
    
    Request body:
    {
        "hashtag": "BatDongSan",
        "limit": 50
    }
    """
    if not TIKTOK_AVAILABLE:
        return jsonify({'error': 'TikTok dependencies not installed'}), 400
    
    data = request.json or {}
    hashtag = data.get('hashtag')
    limit = data.get('limit', 50)
    
    if not hashtag:
        return jsonify({'error': 'hashtag is required'}), 400
    
    try:
        auth = TikTokConfig.create_auth()
        if not auth:
            return jsonify({'error': 'TikTok not configured'}), 400
        
        collector = TikTokCollector(auth)
        videos = collector.search_hashtag(hashtag, limit=limit)
        
        return jsonify({
            'success': True,
            'hashtag': hashtag,
            'videos_found': len(videos),
            'videos': videos
        })
        
    except Exception as e:
        logger.error(f"TikTok hashtag search error: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/collection/tiktok/video/comments', methods=['POST'])
def get_tiktok_video_comments():
    """
    Get comments from a TikTok video.
    
    Request body:
    {
        "video_id": "VIDEO_ID",
        "limit": 100
    }
    """
    if not TIKTOK_AVAILABLE:
        return jsonify({'error': 'TikTok dependencies not installed'}), 400
    
    data = request.json or {}
    video_id = data.get('video_id')
    limit = data.get('limit', 100)
    
    if not video_id:
        return jsonify({'error': 'video_id is required'}), 400
    
    try:
        auth = TikTokConfig.create_auth()
        if not auth:
            return jsonify({'error': 'TikTok not configured'}), 400
        
        collector = TikTokCollector(auth)
        comments = collector.get_video_comments(video_id, limit=limit)
        
        return jsonify({
            'success': True,
            'video_id': video_id,
            'comments_found': len(comments),
            'comments': comments
        })
        
    except Exception as e:
        logger.error(f"TikTok video comments error: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/collection/tiktok/user/videos', methods=['POST'])
def get_tiktok_user_videos():
    """
    Get recent videos from a TikTok user.
    
    Request body:
    {
        "username": "azvidi_official",
        "limit": 50
    }
    """
    if not TIKTOK_AVAILABLE:
        return jsonify({'error': 'TikTok dependencies not installed'}), 400
    
    data = request.json or {}
    username = data.get('username')
    limit = data.get('limit', 50)
    
    if not username:
        return jsonify({'error': 'username is required'}), 400
    
    try:
        auth = TikTokConfig.create_auth()
        if not auth:
            return jsonify({'error': 'TikTok not configured'}), 400
        
        collector = TikTokCollector(auth)
        videos = collector.get_user_videos(username, limit=limit)
        
        return jsonify({
            'success': True,
            'username': username,
            'videos_found': len(videos),
            'videos': videos
        })
        
    except Exception as e:
        logger.error(f"TikTok user videos error: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/collection/tiktok/run', methods=['POST'])
def run_tiktok_collection():
    """
    Trigger a one-time TikTok collection run.
    
    Request body (optional):
    {
        "hashtags": ["AZVIDI", "PhuLong"],
        "usernames": ["azvidi_official"],
        "keywords": ["AZVIDI", "Phú Long"],
        "videos_per_hashtag": 50
    }
    """
    if not TIKTOK_AVAILABLE:
        return jsonify({'error': 'TikTok dependencies not installed'}), 400
    
    data = request.json or {}
    
    try:
        config = TikTokConfig.load()
        auth = TikTokConfig.create_auth()
        
        if not auth:
            return jsonify({'error': 'TikTok not configured'}), 400
        
        # Get parameters from request or config
        hashtags = data.get('hashtags', config.get('hashtags', []))
        usernames = data.get('usernames', config.get('usernames', []))
        keywords = data.get('keywords', config.get('brand_keywords', []))
        videos_per_hashtag = data.get('videos_per_hashtag', 
                                       config.get('collection', {}).get('videos_per_hashtag', 50))
        
        if not hashtags and not usernames:
            return jsonify({'error': 'No hashtags or usernames configured'}), 400
        
        if not keywords:
            return jsonify({'error': 'No brand keywords configured'}), 400
        
        # Create collector
        collector = TikTokCollector(auth)
        
        # Run collection
        mentions_collected = collector.collect_and_submit(
            hashtags=hashtags,
            usernames=usernames,
            brand_keywords=keywords,
            videos_per_hashtag=videos_per_hashtag
        )
        
        return jsonify({
            'success': True,
            'mentions_collected': mentions_collected,
            'hashtags_scanned': len(hashtags),
            'users_scanned': len(usernames),
            'keywords': keywords
        })
        
    except Exception as e:
        logger.error(f"TikTok collection error: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/collection/tiktok/test', methods=['POST'])
def test_tiktok_connection():
    """
    Test TikTok API connection without collecting data.
    
    Request body (optional):
    {
        "hashtag": "Test"
    }
    """
    if not TIKTOK_AVAILABLE:
        return jsonify({
            'success': False,
            'error': 'TikTok dependencies not installed',
            'hint': 'Run: pip install requests'
        }), 400
    
    try:
        config = TikTokConfig.load()
        auth = TikTokConfig.create_auth()
        
        if not auth:
            return jsonify({
                'success': False,
                'error': 'TikTok not configured',
                'hint': f'Create config file at config/tiktok_config.json'
            }), 400
        
        if not auth.access_token:
            return jsonify({
                'success': False,
                'error': 'No access token configured',
                'hint': 'Add access_token to config/tiktok_config.json'
            }), 400
        
        # Test connection (would make a lightweight API call)
        # For now, just validate config
        return jsonify({
            'success': True,
            'message': 'TikTok configuration valid',
            'config': {
                'has_client_key': bool(config.get('client_key')),
                'has_client_secret': bool(config.get('client_secret')),
                'has_access_token': bool(config.get('access_token')),
                'has_refresh_token': bool(config.get('refresh_token')),
                'hashtags': config.get('hashtags', []),
                'keywords': config.get('brand_keywords', [])
            }
        })
        
    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500


# === Google Search Collection Endpoints ===

try:
    from google_collector import GoogleSearchCollector, GoogleConfig
    GOOGLE_AVAILABLE = True
except ImportError:
    GOOGLE_AVAILABLE = False
    logger.warning("Google collector not available - missing dependencies")


@app.route('/api/collection/google/status', methods=['GET'])
def get_google_status():
    """
    Get Google Search collection status.
    
    Returns:
        - available: Whether Google module is available
        - configured: Whether configuration exists
        - enabled: Whether collection is enabled
        - brand_keywords: Configured brand keywords
        - competitor_keywords: Configured competitor keywords
    """
    if not GOOGLE_AVAILABLE:
        return jsonify({
            'available': False,
            'error': 'Google collector dependencies not installed',
            'hint': 'Run: pip install requests beautifulsoup4'
        })
    
    try:
        config = GoogleConfig.load()
        
        # Get last collection info from database
        last_run = None
        mentions_count = 0
        
        try:
            conn = sqlite3.connect(DB_PATH)
            c = conn.cursor()
            c.execute('''
                SELECT collected_at FROM mentions 
                WHERE platform = 'google_search' 
                ORDER BY collected_at DESC LIMIT 1
            ''')
            row = c.fetchone()
            if row:
                last_run = row[0]
            
            c.execute('''
                SELECT COUNT(*) FROM mentions 
                WHERE platform = 'google_search'
            ''')
            mentions_count = c.fetchone()[0]
            conn.close()
        except:
            pass
        
        return jsonify({
            'available': True,
            'configured': True,
            'enabled': config.get('enabled', True),
            'brand_keywords': config.get('brand_keywords', []),
            'competitor_keywords': config.get('competitor_keywords', []),
            'search_queries': list(config.get('search_queries', {}).get('brand_queries', [])[:5]),
            'max_results_per_query': config.get('search_settings', {}).get('max_results_per_query', 50),
            'rate_limit': {
                'requests_per_minute': config.get('rate_limit', {}).get('requests_per_minute', 10),
                'min_delay_seconds': config.get('rate_limit', {}).get('min_delay_seconds', 3)
            },
            'last_collection': last_run,
            'total_mentions': mentions_count
        })
    except Exception as e:
        logger.error(f"Google status error: {e}")
        return jsonify({
            'available': True,
            'error': str(e)
        })


@app.route('/api/collection/google/config', methods=['GET'])
def get_google_config():
    """Get current Google Search configuration."""
    if not GOOGLE_AVAILABLE:
        return jsonify({'error': 'Google dependencies not installed'}), 400
    
    try:
        config = GoogleConfig.load()
        
        # Return safe config (no secrets)
        return jsonify({
            'configured': True,
            'enabled': config.get('enabled', True),
            'brand_keywords': config.get('brand_keywords', []),
            'competitor_keywords': config.get('competitor_keywords', []),
            'search_queries': config.get('search_queries', {}),
            'search_settings': config.get('search_settings', {
                'max_results_per_query': 50,
                'max_results_total': 500,
                'default_days_back': 30,
                'language': 'vi',
                'country': 'vn'
            }),
            'rate_limit': config.get('rate_limit', {
                'requests_per_minute': 10,
                'min_delay_seconds': 3,
                'max_delay_seconds': 10
            }),
            'collection': config.get('collection', {
                'schedule_hours': 12,
                'deduplicate_by_url': True
            }),
            'filters': config.get('filters', {})
        })
    except Exception as e:
        logger.error(f"Google config error: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/collection/google/config', methods=['POST'])
def update_google_config():
    """
    Update Google Search configuration.
    
    Request body:
    {
        "enabled": true,
        "brand_keywords": ["AZVIDI", "Phú Long"],
        "competitor_keywords": ["Vinhomes", "Novaland"],
        "search_settings": {
            "max_results_per_query": 50,
            "language": "vi"
        },
        "rate_limit": {
            "requests_per_minute": 10
        }
    }
    """
    if not GOOGLE_AVAILABLE:
        return jsonify({'error': 'Google dependencies not installed'}), 400
    
    data = request.json
    if not data:
        return jsonify({'error': 'Request body required'}), 400
    
    try:
        config = GoogleConfig.load()
        
        # Update config fields
        if 'enabled' in data:
            config['enabled'] = data['enabled']
        if 'brand_keywords' in data:
            config['brand_keywords'] = data['brand_keywords']
        if 'competitor_keywords' in data:
            config['competitor_keywords'] = data['competitor_keywords']
        if 'search_queries' in data:
            config['search_queries'] = data['search_queries']
        if 'search_settings' in data:
            config['search_settings'] = {**config.get('search_settings', {}), **data['search_settings']}
        if 'rate_limit' in data:
            config['rate_limit'] = {**config.get('rate_limit', {}), **data['rate_limit']}
        if 'collection' in data:
            config['collection'] = {**config.get('collection', {}), **data['collection']}
        if 'filters' in data:
            config['filters'] = {**config.get('filters', {}), **data['filters']}
        
        # Save config
        GoogleConfig.save(config)
        
        logger.info(f"Google config updated: {list(data.keys())}")
        
        return jsonify({
            'success': True,
            'message': 'Configuration updated',
            'updated_fields': list(data.keys())
        })
    except Exception as e:
        logger.error(f"Error updating Google config: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/collection/google/run', methods=['POST'])
def run_google_collection():
    """
    Trigger a one-time Google Search collection run.
    
    Request body (optional):
    {
        "entity": "AZVIDI",
        "keywords": ["AZVIDI", "Phú Long"],
        "queries": ["AZVIDI đánh giá", "AZVIDI review"],
        "max_results": 100
    }
    """
    if not GOOGLE_AVAILABLE:
        return jsonify({'error': 'Google dependencies not installed'}), 400
    
    data = request.json or {}
    
    try:
        config = GoogleConfig.load()
        collector = GoogleSearchCollector(config)
        
        entity = data.get('entity')
        keywords = data.get('keywords', config.get('brand_keywords', []))
        queries = data.get('queries')
        max_results = data.get('max_results', config.get('search_settings', {}).get('max_results_total', 500))
        
        # Run collection
        result = collector.collect_and_submit(
            entity=entity,
            keywords=keywords,
            max_results=max_results,
            queries=queries
        )
        
        logger.info(f"Google collection completed: {result['mentions_submitted']} mentions from {result['query_count']} queries")
        
        return jsonify({
            'success': result['success'],
            'mentions_collected': result['mentions_submitted'],
            'queries_processed': result['query_count'],
            'results_found': result['results_found'],
            'duplicates_skipped': result['duplicates_skipped'],
            'errors': result['errors'][:10] if result['errors'] else [],
            'stats': result['stats']
        })
        
    except Exception as e:
        logger.error(f"Google collection error: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/collection/google/search', methods=['POST'])
def search_google():
    """
    Search Google for specific query and return results.
    
    Request body:
    {
        "query": "AZVIDI đánh giá",
        "max_results": 50
    }
    """
    if not GOOGLE_AVAILABLE:
        return jsonify({'error': 'Google dependencies not installed'}), 400
    
    data = request.json
    if not data or 'query' not in data:
        return jsonify({'error': 'Query is required'}), 400
    
    query = data.get('query')
    max_results = data.get('max_results', 50)
    
    try:
        config = GoogleConfig.load()
        collector = GoogleSearchCollector(config)
        
        results = collector.search_mentions(query, max_results=max_results)
        
        return jsonify({
            'success': True,
            'query': query,
            'results_count': len(results),
            'results': results
        })
        
    except Exception as e:
        logger.error(f"Google search error: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/collection/google/keywords', methods=['GET'])
def get_google_keywords():
    """Get configured keywords for Google Search."""
    if not GOOGLE_AVAILABLE:
        return jsonify({'error': 'Google dependencies not installed'}), 400
    
    try:
        config = GoogleConfig.load()
        
        all_keywords = []
        all_keywords.extend(config.get('brand_keywords', []))
        all_keywords.extend(config.get('competitor_keywords', []))
        
        return jsonify({
            'success': True,
            'brand_keywords': config.get('brand_keywords', []),
            'competitor_keywords': config.get('competitor_keywords', []),
            'all_keywords': all_keywords
        })
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/api/collection/google/keywords', methods=['POST'])
def set_google_keywords():
    """
    Set keywords for Google Search collection.
    
    Request body:
    {
        "brand_keywords": ["AZVIDI", "Phú Long", "Vạn Xuân"],
        "competitor_keywords": ["Vinhomes", "Novaland"]
    }
    """
    if not GOOGLE_AVAILABLE:
        return jsonify({'error': 'Google dependencies not installed'}), 400
    
    data = request.json
    if not data:
        return jsonify({'error': 'Request body required'}), 400
    
    try:
        config = GoogleConfig.load()
        
        if 'brand_keywords' in data:
            config['brand_keywords'] = data['brand_keywords']
        if 'competitor_keywords' in data:
            config['competitor_keywords'] = data['competitor_keywords']
        
        GoogleConfig.save(config)
        
        return jsonify({
            'success': True,
            'message': 'Keywords updated',
            'brand_keywords': config.get('brand_keywords', []),
            'competitor_keywords': config.get('competitor_keywords', [])
        })
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/api/collection/google/test', methods=['POST'])
def test_google_search():
    """
    Test Google Search functionality with a simple query.
    
    Returns status without collecting data.
    """
    if not GOOGLE_AVAILABLE:
        return jsonify({
            'success': False,
            'error': 'Google dependencies not installed',
            'hint': 'Run: pip install requests beautifulsoup4'
        }), 400
    
    try:
        config = GoogleConfig.load()
        
        # Validate config
        if not config:
            return jsonify({
                'success': False,
                'error': 'No configuration found',
                'hint': 'Configuration will be created automatically on first run'
            }), 400
        
        # Check keywords
        brand_keywords = config.get('brand_keywords', [])
        competitor_keywords = config.get('competitor_keywords', [])
        
        if not brand_keywords and not competitor_keywords:
            return jsonify({
                'success': False,
                'error': 'No keywords configured',
                'hint': 'Add brand_keywords or competitor_keywords to config'
            }), 400
        
        return jsonify({
            'success': True,
            'message': 'Google Search configuration valid',
            'config': {
                'enabled': config.get('enabled', True),
                'brand_keywords_count': len(brand_keywords),
                'competitor_keywords_count': len(competitor_keywords),
                'rate_limit': config.get('rate_limit', {}),
                'search_settings': config.get('search_settings', {})
            }
        })
        
    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500


# === YouTube Data API Collection Endpoints ===

@app.route('/api/collection/youtube/status', methods=['GET'])
def get_youtube_status():
    """
    Get YouTube Data API integration status.
    """
    if not YOUTUBE_AVAILABLE:
        return jsonify({
            'available': False,
            'error': 'YouTube dependencies not installed'
        })
    
    try:
        config = YouTubeConfig.load()
        has_config = bool(config)
        has_api_key = bool(config.get('api_key')) and config.get('api_key') != 'PLACEHOLDER_API_KEY'
        enabled = config.get('enabled', True) if config else False
        has_queries = len(config.get('search_queries', [])) > 0 if config else False
        has_keywords = len(config.get('brand_keywords', [])) > 0 if config else False
        
        return jsonify({
            'available': True,
            'configured': has_config,
            'has_api_key': has_api_key,
            'enabled': enabled,
            'ready': has_api_key and has_keywords,
            'has_queries': has_queries,
            'has_keywords': has_keywords,
            'queries_configured': config.get('search_queries', []) if config else [],
            'keywords_configured': config.get('brand_keywords', []) if config else [],
            'quota_limit': config.get('quota_limit', 10000) if config else 10000
        })
    except Exception as e:
        return jsonify({
            'available': True,
            'error': str(e)
        })


@app.route('/api/collection/youtube/config', methods=['GET'])
def get_youtube_config():
    """
    Get current YouTube configuration (without sensitive data).
    """
    if not YOUTUBE_AVAILABLE:
        return jsonify({'error': 'YouTube dependencies not installed'}), 400
    
    config = YouTubeConfig.load()
    if not config:
        return jsonify({
            'configured': False,
            'message': 'No configuration found. Create config/youtube_config.json',
            'setup_instructions': {
                'step1': 'Go to https://console.cloud.google.com',
                'step2': 'Create a new project or select existing',
                'step3': 'Enable YouTube Data API v3',
                'step4': 'Create credentials > API Key',
                'step5': 'Add API key to config file'
            }
        })
    
    # Return safe config (no secrets shown fully)
    return jsonify({
        'configured': True,
        'enabled': config.get('enabled', True),
        'has_api_key': bool(config.get('api_key')) and config.get('api_key') != 'PLACEHOLDER_API_KEY',
        'api_key_preview': config.get('api_key', '')[:8] + '...' if config.get('api_key') else None,
        'quota_limit': config.get('quota_limit', 10000),
        'rate_limit_delay': config.get('rate_limit_delay', 1),
        'search_queries': config.get('search_queries', []),
        'channel_ids': config.get('channel_ids', []),
        'brand_keywords': config.get('brand_keywords', []),
        'collection': config.get('collection', {
            'max_results_per_search': 50,
            'max_comments_per_video': 100,
            'videos_per_channel': 25
        })
    })


@app.route('/api/collection/youtube/config', methods=['POST'])
def update_youtube_config():
    """
    Update YouTube configuration.
    
    Request body:
    {
        "api_key": "YOUR_API_KEY",
        "enabled": true,
        "quota_limit": 10000,
        "rate_limit_delay": 1,
        "search_queries": ["AZVIDI", "Phú Long"],
        "brand_keywords": ["AZVIDI", "COKA"],
        "channel_ids": []
    }
    """
    if not YOUTUBE_AVAILABLE:
        return jsonify({'error': 'YouTube dependencies not installed'}), 400
    
    data = request.json
    if not data:
        return jsonify({'error': 'Request body required'}), 400
    
    try:
        # Load existing config
        config = YouTubeConfig.load()
        
        # Update config with new values
        if 'api_key' in data:
            config['api_key'] = data['api_key']
        if 'enabled' in data:
            config['enabled'] = data['enabled']
        if 'quota_limit' in data:
            config['quota_limit'] = data['quota_limit']
        if 'rate_limit_delay' in data:
            config['rate_limit_delay'] = data['rate_limit_delay']
        if 'search_queries' in data:
            config['search_queries'] = data['search_queries']
        if 'brand_keywords' in data:
            config['brand_keywords'] = data['brand_keywords']
        if 'channel_ids' in data:
            config['channel_ids'] = data['channel_ids']
        if 'collection' in data:
            config['collection'] = data['collection']
        
        # Save config
        YouTubeConfig.save(config)
        
        return jsonify({
            'success': True,
            'message': 'YouTube configuration updated',
            'config': {
                'enabled': config.get('enabled', True),
                'has_api_key': bool(config.get('api_key')) and config.get('api_key') != 'PLACEHOLDER_API_KEY',
                'quota_limit': config.get('quota_limit', 10000),
                'search_queries': config.get('search_queries', []),
                'brand_keywords': config.get('brand_keywords', [])
            }
        })
    except Exception as e:
        logger.error(f"Error updating YouTube config: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/collection/youtube/run', methods=['POST'])
def run_youtube_collection():
    """
    Trigger a one-time YouTube collection run.
    
    Request body (optional):
    {
        "queries": ["AZVIDI", "Phu Long"],
        "keywords": ["AZVIDI", "Phú Long"],
        "channel_ids": [],
        "max_results_per_query": 50,
        "max_comments_per_video": 100
    }
    """
    if not YOUTUBE_AVAILABLE:
        return jsonify({'error': 'YouTube dependencies not installed'}), 400
    
    data = request.json or {}
    
    try:
        config = YouTubeConfig.load()
        auth = YouTubeConfig.create_auth()
        
        if not auth:
            return jsonify({
                'success': False,
                'error': 'YouTube not configured',
                'hint': 'Add API key to config/youtube_config.json'
            }), 400
        
        # Get parameters from request or config
        queries = data.get('queries', config.get('search_queries', []))
        keywords = data.get('keywords', config.get('brand_keywords', []))
        channel_ids = data.get('channel_ids', config.get('channel_ids', []))
        max_results = data.get('max_results_per_query', 
                               config.get('collection', {}).get('max_results_per_search', 50))
        max_comments = data.get('max_comments_per_video',
                                config.get('collection', {}).get('max_comments_per_video', 100))
        
        if not queries:
            return jsonify({'error': 'No search queries configured'}), 400
        
        if not keywords:
            return jsonify({'error': 'No brand keywords configured'}), 400
        
        # Create collector
        collector = YouTubeDataCollector(auth)
        
        # Run collection
        mentions_collected = collector.collect_and_submit(
            search_queries=queries,
            brand_keywords=keywords,
            channel_ids=channel_ids,
            max_results_per_query=max_results,
            max_comments_per_video=max_comments
        )
        
        # Get quota usage
        quota_stats = collector.get_quota_usage()
        
        return jsonify({
            'success': True,
            'mentions_collected': mentions_collected,
            'queries_searched': len(queries),
            'channels_scanned': len(channel_ids),
            'keywords': keywords,
            'quota_used': quota_stats['used_quota'],
            'quota_remaining': quota_stats['remaining_quota']
        })
        
    except Exception as e:
        logger.error(f"YouTube collection error: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/collection/youtube/search', methods=['POST'])
def search_youtube_videos():
    """
    Search for YouTube videos.
    
    Request body:
    {
        "query": "AZVIDI real estate",
        "max_results": 50,
        "order": "relevance"
    }
    """
    if not YOUTUBE_AVAILABLE:
        return jsonify({'error': 'YouTube dependencies not installed'}), 400
    
    data = request.json or {}
    query = data.get('query')
    max_results = data.get('max_results', 50)
    order = data.get('order', 'relevance')
    
    if not query:
        return jsonify({'error': 'query is required'}), 400
    
    try:
        auth = YouTubeConfig.create_auth()
        if not auth:
            return jsonify({'error': 'YouTube not configured'}), 400
        
        collector = YouTubeDataCollector(auth)
        videos = collector.search_videos(query, max_results=max_results, order=order)
        
        return jsonify({
            'success': True,
            'query': query,
            'videos_found': len(videos),
            'videos': videos
        })
        
    except Exception as e:
        logger.error(f"YouTube search error: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/collection/youtube/video/<video_id>', methods=['GET'])
def get_youtube_video_details(video_id):
    """
    Get details for a specific YouTube video.
    
    Path params:
    - video_id: YouTube video ID
    """
    if not YOUTUBE_AVAILABLE:
        return jsonify({'error': 'YouTube dependencies not installed'}), 400
    
    try:
        auth = YouTubeConfig.create_auth()
        if not auth:
            return jsonify({'error': 'YouTube not configured'}), 400
        
        collector = YouTubeDataCollector(auth)
        video = collector.get_video_details(video_id)
        
        if not video:
            return jsonify({'error': 'Video not found'}), 404
        
        return jsonify({
            'success': True,
            'video': video
        })
        
    except Exception as e:
        logger.error(f"YouTube video details error: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/collection/youtube/video/<video_id>/comments', methods=['GET'])
def get_youtube_video_comments_endpoint(video_id):
    """
    Get comments from a YouTube video.
    
    Path params:
    - video_id: YouTube video ID
    
    Query params:
    - max_comments: Maximum comments to retrieve (default: 100)
    - order: 'relevance' or 'time'
    """
    if not YOUTUBE_AVAILABLE:
        return jsonify({'error': 'YouTube dependencies not installed'}), 400
    
    max_comments = request.args.get('max_comments', 100, type=int)
    order = request.args.get('order', 'relevance')
    
    try:
        auth = YouTubeConfig.create_auth()
        if not auth:
            return jsonify({'error': 'YouTube not configured'}), 400
        
        collector = YouTubeDataCollector(auth)
        comments = collector.get_video_comments(video_id, max_comments=max_comments, order=order)
        
        return jsonify({
            'success': True,
            'video_id': video_id,
            'comments_found': len(comments),
            'comments': comments
        })
        
    except Exception as e:
        logger.error(f"YouTube comments error: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/collection/youtube/channel/<channel_id>', methods=['GET'])
def get_youtube_channel_info_endpoint(channel_id):
    """
    Get information about a YouTube channel.
    
    Path params:
    - channel_id: YouTube channel ID
    """
    if not YOUTUBE_AVAILABLE:
        return jsonify({'error': 'YouTube dependencies not installed'}), 400
    
    try:
        auth = YouTubeConfig.create_auth()
        if not auth:
            return jsonify({'error': 'YouTube not configured'}), 400
        
        collector = YouTubeDataCollector(auth)
        channel = collector.get_channel_info(channel_id=channel_id)
        
        if not channel:
            return jsonify({'error': 'Channel not found'}), 404
        
        return jsonify({
            'success': True,
            'channel': channel
        })
        
    except Exception as e:
        logger.error(f"YouTube channel info error: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/collection/youtube/quota', methods=['GET'])
def get_youtube_quota():
    """
    Get YouTube API quota usage information.
    """
    if not YOUTUBE_AVAILABLE:
        return jsonify({'error': 'YouTube dependencies not installed'}), 400
    
    try:
        auth = YouTubeConfig.create_auth()
        if not auth:
            return jsonify({'error': 'YouTube not configured'}), 400
        
        config = YouTubeConfig.load()
        quota_manager = QuotaManager(daily_limit=config.get('quota_limit', 10000))
        
        return jsonify({
            'success': True,
            'quota': quota_manager.get_usage_stats(),
            'quota_costs': {
                'search': 100,
                'videos': 1,
                'channels': 1,
                'comments': 1,
                'comment_replies': 1,
                'playlists': 1,
                'playlist_items': 1
            }
        })
        
    except Exception as e:
        logger.error(f"YouTube quota error: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/collection/youtube/test', methods=['POST'])
def test_youtube_connection():
    """
    Test YouTube API connection without collecting data.
    """
    if not YOUTUBE_AVAILABLE:
        return jsonify({
            'success': False,
            'error': 'YouTube dependencies not installed',
            'hint': 'Run: pip install requests'
        }), 400
    
    try:
        config = YouTubeConfig.load()
        auth = YouTubeConfig.create_auth()
        
        if not auth:
            return jsonify({
                'success': False,
                'error': 'YouTube not configured',
                'hint': 'Add API key to config/youtube_config.json',
                'setup_instructions': {
                    'step1': 'Go to https://console.cloud.google.com',
                    'step2': 'Create/select a project',
                    'step3': 'Enable YouTube Data API v3',
                    'step4': 'Create credentials > API Key',
                    'step5': 'Add key to config file'
                }
            }), 400
        
        if not auth.api_key or auth.api_key == 'PLACEHOLDER_API_KEY':
            return jsonify({
                'success': False,
                'error': 'No API key configured',
                'hint': 'Add api_key to config/youtube_config.json'
            }), 400
        
        return jsonify({
            'success': True,
            'message': 'YouTube configuration valid',
            'config': {
                'has_api_key': bool(config.get('api_key')) and config.get('api_key') != 'PLACEHOLDER_API_KEY',
                'enabled': config.get('enabled', True),
                'quota_limit': config.get('quota_limit', 10000),
                'search_queries': config.get('search_queries', []),
                'brand_keywords': config.get('brand_keywords', []),
                'channel_ids': config.get('channel_ids', [])
            }
        })
        
    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500


@app.route('/api/collection/youtube/test', methods=['POST'])
def test_youtube_connection_duplicate():
    """Test YouTube API connection - duplicate endpoint for compatibility."""
    return test_youtube_connection()


# === RSS News Feed Collection Endpoints ===

@app.route('/api/collection/rss/status', methods=['GET'])
def get_rss_status():
    """
    Get RSS collection status.
    
    Returns:
        - available: Whether RSS module is available
        - total_feeds: Number of configured feeds
        - active_feeds: Number of active feeds
        - brand_keywords: List of tracked keywords
        - last_collection: Last collection timestamp
    """
    if not RSS_AVAILABLE:
        return jsonify({
            'available': False,
            'error': 'RSS collector not available',
            'hint': 'Run: pip install feedparser'
        })
    
    try:
        collector = RSSCollector()
        status = collector.get_status()
        
        return jsonify({
            'available': True,
            **status
        })
    except Exception as e:
        logger.error(f"RSS status error: {e}")
        return jsonify({
            'available': True,
            'error': str(e)
        })


@app.route('/api/collection/rss/feeds', methods=['GET'])
def get_rss_feeds():
    """
    Get list of configured RSS feeds.
    
    Query params:
    - active_only: bool (default: false)
    
    Returns:
        List of feed objects with id, name, url, category, active status
    """
    if not RSS_AVAILABLE:
        return jsonify({'error': 'RSS dependencies not installed'}), 400
    
    try:
        active_only = request.args.get('active_only', 'false').lower() == 'true'
        
        if active_only:
            feeds = RSSConfig.get_active_feeds()
        else:
            feeds = RSSConfig.get_feeds()
        
        return jsonify({
            'success': True,
            'count': len(feeds),
            'feeds': feeds
        })
    except Exception as e:
        logger.error(f"Error getting RSS feeds: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/collection/rss/feeds', methods=['POST'])
def add_rss_feed():
    """
    Add a new RSS feed.
    
    Request body:
    {
        "id": "feed_id",
        "name": "Feed Display Name",
        "url": "https://example.com/feed.rss",
        "category": "news"
    }
    """
    if not RSS_AVAILABLE:
        return jsonify({'error': 'RSS dependencies not installed'}), 400
    
    data = request.json
    if not data:
        return jsonify({'error': 'Request body required'}), 400
    
    required = ['id', 'name', 'url']
    for field in required:
        if field not in data:
            return jsonify({'error': f'Missing required field: {field}'}), 400
    
    try:
        feed_id = data['id']
        name = data['name']
        url = data['url']
        category = data.get('category', 'news')
        
        # Validate URL
        if not url.startswith(('http://', 'https://')):
            return jsonify({'error': 'URL must start with http:// or https://'}), 400
        
        # Check for duplicate
        existing_feeds = RSSConfig.get_feeds()
        if any(f['id'] == feed_id for f in existing_feeds):
            return jsonify({'error': f'Feed with ID {feed_id} already exists'}), 400
        
        success = RSSConfig.add_feed(feed_id, name, url, category)
        
        if success:
            logger.info(f"Added RSS feed: {feed_id} - {url}")
            return jsonify({
                'success': True,
                'message': f'Feed {feed_id} added successfully',
                'feed': {
                    'id': feed_id,
                    'name': name,
                    'url': url,
                    'category': category,
                    'active': True
                }
            }), 201
        else:
            return jsonify({'error': 'Failed to add feed'}), 500
            
    except Exception as e:
        logger.error(f"Error adding RSS feed: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/collection/rss/feeds/<feed_id>', methods=['GET'])
def get_rss_feed(feed_id: str):
    """Get a specific RSS feed by ID."""
    if not RSS_AVAILABLE:
        return jsonify({'error': 'RSS dependencies not installed'}), 400
    
    try:
        feeds = RSSConfig.get_feeds()
        feed = next((f for f in feeds if f['id'] == feed_id), None)
        
        if not feed:
            return jsonify({'error': 'Feed not found'}), 404
        
        return jsonify({
            'success': True,
            'feed': feed
        })
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/api/collection/rss/feeds/<feed_id>', methods=['PATCH'])
def update_rss_feed(feed_id: str):
    """
    Update an RSS feed configuration.
    
    Request body:
    {
        "name": "New Name",
        "url": "https://new-url.com/feed.rss",
        "category": "real_estate",
        "active": true
    }
    """
    if not RSS_AVAILABLE:
        return jsonify({'error': 'RSS dependencies not installed'}), 400
    
    data = request.json
    if not data:
        return jsonify({'error': 'Request body required'}), 400
    
    try:
        config = RSSConfig.load()
        feeds = config.get('feeds', [])
        
        # Find and update feed
        feed_found = False
        for feed in feeds:
            if feed['id'] == feed_id:
                feed_found = True
                if 'name' in data:
                    feed['name'] = data['name']
                if 'url' in data:
                    feed['url'] = data['url']
                if 'category' in data:
                    feed['category'] = data['category']
                if 'active' in data:
                    feed['active'] = data['active']
                break
        
        if not feed_found:
            return jsonify({'error': 'Feed not found'}), 404
        
        config['feeds'] = feeds
        RSSConfig.save(config)
        
        logger.info(f"Updated RSS feed: {feed_id}")
        
        return jsonify({
            'success': True,
            'message': f'Feed {feed_id} updated'
        })
    except Exception as e:
        logger.error(f"Error updating RSS feed: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/collection/rss/feeds/<feed_id>', methods=['DELETE'])
def delete_rss_feed(feed_id: str):
    """Delete an RSS feed."""
    if not RSS_AVAILABLE:
        return jsonify({'error': 'RSS dependencies not installed'}), 400
    
    try:
        success = RSSConfig.remove_feed(feed_id)
        
        if success:
            logger.info(f"Deleted RSS feed: {feed_id}")
            return jsonify({
                'success': True,
                'message': f'Feed {feed_id} deleted'
            })
        else:
            return jsonify({'error': 'Feed not found'}), 404
            
    except Exception as e:
        logger.error(f"Error deleting RSS feed: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/collection/rss/run', methods=['POST'])
def run_rss_collection():
    """
    Run RSS news collection.
    
    Request body (optional):
    {
        "feeds": ["feed_id1", "feed_id2"],
        "keywords": ["AZVIDI", "Phú Long"]
    }
    """
    if not RSS_AVAILABLE:
        return jsonify({
            'success': False,
            'error': 'RSS dependencies not installed',
            'hint': 'Run: pip install feedparser'
        }), 400
    
    if not FEEDPARSER_AVAILABLE:
        return jsonify({
            'success': False,
            'error': 'feedparser not installed',
            'hint': 'Run: pip install feedparser'
        }), 400
    
    data = request.json or {}
    
    try:
        # Create collector
        collector = RSSCollector()
        
        # Optionally filter feeds
        if data.get('feeds'):
            collector.feeds = [f for f in collector.feeds if f['id'] in data['feeds']]
        
        # Optionally override keywords
        if data.get('keywords'):
            collector.brand_keywords = data['keywords']
        
        # Run collection
        results = collector.collect_all()
        
        return jsonify({
            'success': results['success'],
            'total_feeds': results['total_feeds'],
            'successful_feeds': results['successful_feeds'],
            'failed_feeds': results['failed_feeds'],
            'total_articles': results['total_articles'],
            'total_mentions': results['total_mentions'],
            'mentions_inserted': results['mentions_inserted'],
            'timestamp': results['timestamp'],
            'feed_results': [{
                'feed_id': r['feed_id'],
                'feed_name': r['feed_name'],
                'status': r['status'],
                'entries_total': r['entries_total'],
                'entries_processed': r['entries_processed'],
                'mentions_found': r['mentions_found'],
                'error': r.get('error')
            } for r in results['feed_results']]
        })
        
    except Exception as e:
        logger.error(f"RSS collection error: {e}")
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500


@app.route('/api/collection/rss/test', methods=['POST'])
def test_rss_feed():
    """
    Test an RSS feed without collecting data.
    
    Request body:
    {
        "url": "https://example.com/feed.rss"
    }
    """
    if not RSS_AVAILABLE:
        return jsonify({
            'success': False,
            'error': 'RSS dependencies not installed'
        }), 400
    
    if not FEEDPARSER_AVAILABLE:
        return jsonify({
            'success': False,
            'error': 'feedparser not installed',
            'hint': 'Run: pip install feedparser'
        }), 400
    
    data = request.json
    if not data or 'url' not in data:
        return jsonify({'error': 'URL is required'}), 400
    
    try:
        feed_url = data['url']
        collector = RSSCollector()
        
        # Fetch and parse feed
        feed_data = collector.fetch_feed(feed_url)
        
        if not feed_data:
            return jsonify({
                'success': False,
                'error': 'Could not fetch or parse feed'
            }), 400
        
        # Get feed info
        feed_info = {
            'title': feed_data.feed.get('title', 'Unknown'),
            'link': feed_data.feed.get('link', ''),
            'description': feed_data.feed.get('description', ''),
            'language': feed_data.feed.get('language', ''),
            'entries_count': len(feed_data.entries)
        }
        
        # Parse a few entries
        entries = collector.parse_feed(feed_data)[:5]
        
        # Check for parse errors
        has_errors = hasattr(feed_data, 'bozo') and feed_data.bozo
        
        return jsonify({
            'success': True,
            'feed': feed_info,
            'sample_entries': [{
                'title': e.get('title'),
                'link': e.get('link'),
                'published': str(e.get('published_date', ''))
            } for e in entries],
            'parse_errors': has_errors,
            'error_details': str(feed_data.bozo_exception) if has_errors else None
        })
        
    except Exception as e:
        logger.error(f"RSS feed test error: {e}")
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500


@app.route('/api/collection/rss/keywords', methods=['GET'])
def get_rss_keywords():
    """Get configured brand keywords for RSS matching."""
    if not RSS_AVAILABLE:
        return jsonify({'error': 'RSS dependencies not installed'}), 400
    
    try:
        keywords = RSSConfig.get_keywords()
        return jsonify({
            'success': True,
            'count': len(keywords),
            'keywords': keywords
        })
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/api/collection/rss/keywords', methods=['POST'])
def set_rss_keywords():
    """
    Set brand keywords for RSS matching.
    
    Request body:
    {
        "keywords": ["AZVIDI", "Phú Long", "COKA"]
    }
    """
    if not RSS_AVAILABLE:
        return jsonify({'error': 'RSS dependencies not installed'}), 400
    
    data = request.json
    if not data or 'keywords' not in data:
        return jsonify({'error': 'keywords array is required'}), 400
    
    try:
        keywords = data['keywords']
        if not isinstance(keywords, list):
            return jsonify({'error': 'keywords must be an array'}), 400
        
        success = RSSConfig.set_keywords(keywords)
        
        if success:
            return jsonify({
                'success': True,
                'message': f'{len(keywords)} keywords configured',
                'keywords': keywords
            })
        else:
            return jsonify({'error': 'Failed to save keywords'}), 500
            
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/api/collection/rss/samples', methods=['POST'])
def create_rss_samples():
    """
    Create sample RSS mentions for testing.
    
    Request body:
    {
        "count": 20
    }
    """
    if not RSS_AVAILABLE:
        return jsonify({'error': 'RSS dependencies not installed'}), 400
    
    data = request.json or {}
    count = data.get('count', 10)
    
    try:
        from rss_collector import create_sample_data
        inserted = create_sample_data(count)
        
        return jsonify({
            'success': True,
            'count': inserted,
            'message': f'Created {inserted} sample RSS mentions'
        })
    except Exception as e:
        logger.error(f"Error creating sample data: {e}")
        return jsonify({'error': str(e)}), 500


# === Enhanced Analytics & Reports API Endpoints ===

# Import analytics, exports, and reports modules
try:
    from analytics import (
        compare_competitors, head_to_head_comparison,
        get_sentiment_trends, detect_sentiment_anomalies,
        calculate_brand_health_score, get_all_brands_health,
        get_brand_health_history, compare_periods, calculate_share_of_voice
    )
    ANALYTICS_AVAILABLE = True
except ImportError as e:
    logger.warning(f"Analytics module not available: {e}")
    ANALYTICS_AVAILABLE = False

try:
    from exports import (
        generate_pdf_report, generate_excel_export, generate_csv_export,
        generate_custom_report, REPORTLAB_AVAILABLE, OPENPYXL_AVAILABLE
    )
    EXPORTS_AVAILABLE = True
except ImportError as e:
    logger.warning(f"Exports module not available: {e}")
    EXPORTS_AVAILABLE = False

try:
    from reports import (
        create_scheduled_report, get_scheduled_report, list_scheduled_reports,
        update_scheduled_report, delete_scheduled_report, execute_scheduled_report,
        get_report_history, configure_email, get_email_config, list_email_configs,
        start_scheduler, stop_scheduler, get_scheduler_status, generate_report_now,
        get_available_reports
    )
    REPORTS_AVAILABLE = True
except ImportError as e:
    logger.warning(f"Reports module not available: {e}")
    REPORTS_AVAILABLE = False


# === Competitor Comparison Analytics ===

@app.route('/api/analytics/competitors/compare', methods=['GET'])
def api_competitor_comparison():
    """
    Enhanced competitor comparison across multiple metrics.
    
    Query params:
    - entities: Comma-separated list of entities (optional)
    - days: Time period in days (default: 7)
    
    Returns comparison data including rankings and head-to-head analysis.
    """
    if not ANALYTICS_AVAILABLE:
        return jsonify({'error': 'Analytics module not available'}), 500
    
    try:
        entities = request.args.get('entities')
        if entities:
            entities = [e.strip() for e in entities.split(',')]
        days = int(request.args.get('days', 7))
        
        result = compare_competitors(entities=entities, days=days)
        return jsonify({
            'success': True,
            'data': result
        })
    except Exception as e:
        logger.error(f"Competitor comparison error: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/analytics/competitors/head-to-head', methods=['GET'])
def api_head_to_head():
    """
    Head-to-head comparison between two entities.
    
    Query params:
    - entity1: First entity name
    - entity2: Second entity name
    - days: Time period in days (default: 7)
    """
    if not ANALYTICS_AVAILABLE:
        return jsonify({'error': 'Analytics module not available'}), 500
    
    entity1 = request.args.get('entity1')
    entity2 = request.args.get('entity2')
    
    if not entity1 or not entity2:
        return jsonify({'error': 'Both entity1 and entity2 are required'}), 400
    
    try:
        days = int(request.args.get('days', 7))
        result = head_to_head_comparison(entity1, entity2, days)
        return jsonify({
            'success': True,
            'data': result
        })
    except Exception as e:
        logger.error(f"Head-to-head comparison error: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/analytics/share-of-voice', methods=['GET'])
def api_share_of_voice():
    """
    Calculate share of voice for brands.
    
    Query params:
    - entities: Comma-separated list of entities (optional)
    - days: Time period in days (default: 7)
    """
    if not ANALYTICS_AVAILABLE:
        return jsonify({'error': 'Analytics module not available'}), 500
    
    try:
        entities = request.args.get('entities')
        if entities:
            entities = [e.strip() for e in entities.split(',')]
        days = int(request.args.get('days', 7))
        
        result = calculate_share_of_voice(entities=entities, days=days)
        return jsonify({
            'success': True,
            'data': result
        })
    except Exception as e:
        logger.error(f"Share of voice error: {e}")
        return jsonify({'error': str(e)}), 500


# === Sentiment Trend Analysis ===

@app.route('/api/analytics/sentiment/trends', methods=['GET'])
def api_sentiment_trends():
    """
    Get sentiment trends over time with daily/weekly granularity.
    
    Query params:
    - entity: Entity name filter (optional)
    - days: Time period in days (default: 7)
    - granularity: 'daily' or 'weekly' (default: 'daily')
    """
    if not ANALYTICS_AVAILABLE:
        return jsonify({'error': 'Analytics module not available'}), 500
    
    try:
        entity = request.args.get('entity')
        days = int(request.args.get('days', 7))
        granularity = request.args.get('granularity', 'daily')
        
        result = get_sentiment_trends(
            entity_name=entity,
            days=days,
            granularity=granularity
        )
        return jsonify({
            'success': True,
            'period_days': days,
            'granularity': granularity,
            'data': result
        })
    except Exception as e:
        logger.error(f"Sentiment trends error: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/analytics/sentiment/anomalies', methods=['GET'])
def api_sentiment_anomalies():
    """
    Detect sentiment anomalies (sudden shifts) in the data.
    
    Query params:
    - entity: Entity name filter (optional)
    - days: Time period in days (default: 30)
    - threshold: Standard deviation threshold (default: 2.0)
    """
    if not ANALYTICS_AVAILABLE:
        return jsonify({'error': 'Analytics module not available'}), 500
    
    try:
        entity = request.args.get('entity')
        days = int(request.args.get('days', 30))
        threshold = float(request.args.get('threshold', 2.0))
        
        result = detect_sentiment_anomalies(
            entity_name=entity,
            days=days,
            threshold=threshold
        )
        return jsonify({
            'success': True,
            'period_days': days,
            'threshold': threshold,
            'anomalies_count': len(result),
            'data': result
        })
    except Exception as e:
        logger.error(f"Sentiment anomalies error: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/analytics/period-comparison', methods=['GET'])
def api_period_comparison():
    """
    Compare metrics between two time periods.
    
    Query params:
    - entity: Entity name
    - period1: First period in days (default: 7)
    - period2: Second period in days (default: 14)
    """
    if not ANALYTICS_AVAILABLE:
        return jsonify({'error': 'Analytics module not available'}), 500
    
    entity = request.args.get('entity')
    if not entity:
        return jsonify({'error': 'Entity parameter is required'}), 400
    
    try:
        period1 = int(request.args.get('period1', 7))
        period2 = int(request.args.get('period2', 14))
        
        result = compare_periods(entity, period1, period2)
        return jsonify({
            'success': True,
            'data': result
        })
    except Exception as e:
        logger.error(f"Period comparison error: {e}")
        return jsonify({'error': str(e)}), 500


# === Brand Health Score ===

@app.route('/api/analytics/brand-health', methods=['GET'])
def api_brand_health():
    """
    Get brand health score (0-100 composite).
    
    Query params:
    - entity: Entity name filter (optional, returns all if not provided)
    - days: Time period in days (default: 7)
    """
    if not ANALYTICS_AVAILABLE:
        return jsonify({'error': 'Analytics module not available'}), 500
    
    try:
        entity = request.args.get('entity')
        days = int(request.args.get('days', 7))
        
        if entity:
            result = calculate_brand_health_score(entity, days)
        else:
            result = get_all_brands_health(days)
        
        return jsonify({
            'success': True,
            'period_days': days,
            'data': result
        })
    except Exception as e:
        logger.error(f"Brand health error: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/analytics/brand-health/history', methods=['GET'])
def api_brand_health_history():
    """
    Get brand health score history for trend analysis.
    
    Query params:
    - entity: Entity name (required)
    - days: Time period in days (default: 30)
    """
    if not ANALYTICS_AVAILABLE:
        return jsonify({'error': 'Analytics module not available'}), 500
    
    entity = request.args.get('entity')
    if not entity:
        return jsonify({'error': 'Entity parameter is required'}), 400
    
    try:
        days = int(request.args.get('days', 30))
        result = get_brand_health_history(entity, days)
        return jsonify({
            'success': True,
            'entity': entity,
            'period_days': days,
            'data': result
        })
    except Exception as e:
        logger.error(f"Brand health history error: {e}")
        return jsonify({'error': str(e)}), 500


# === PDF/Excel Export ===

@app.route('/api/reports/export/pdf', methods=['GET'])
def api_export_pdf():
    """
    Generate PDF report.
    
    Query params:
    - type: Report type ('overview', 'competitor', 'sentiment', 'health')
    - days: Time period in days (default: 7)
    - entities: Comma-separated list of entities (optional)
    - brand: Brand name for header (default: 'AZVIDI')
    """
    if not EXPORTS_AVAILABLE:
        return jsonify({'error': 'Exports module not available'}), 500
    
    if not REPORTLAB_AVAILABLE:
        return jsonify({'error': 'reportlab not installed. Run: pip install reportlab'}), 500
    
    try:
        report_type = request.args.get('type', 'overview')
        days = int(request.args.get('days', 7))
        entities = request.args.get('entities')
        if entities:
            entities = [e.strip() for e in entities.split(',')]
        brand_name = request.args.get('brand', 'AZVIDI')
        
        file_path = generate_pdf_report(
            report_type=report_type,
            days=days,
            entities=entities,
            brand_name=brand_name
        )
        
        return jsonify({
            'success': True,
            'file_path': file_path,
            'report_type': report_type,
            'period_days': days
        })
    except Exception as e:
        logger.error(f"PDF export error: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/reports/export/excel', methods=['GET'])
def api_export_excel():
    """
    Generate Excel export.
    
    Query params:
    - type: Export type ('full', 'mentions', 'analytics', 'health')
    - days: Time period in days (default: 7)
    - entities: Comma-separated list of entities (optional)
    """
    if not EXPORTS_AVAILABLE:
        return jsonify({'error': 'Exports module not available'}), 500
    
    if not OPENPYXL_AVAILABLE:
        return jsonify({'error': 'openpyxl not installed. Run: pip install openpyxl'}), 500
    
    try:
        export_type = request.args.get('type', 'full')
        days = int(request.args.get('days', 7))
        entities = request.args.get('entities')
        if entities:
            entities = [e.strip() for e in entities.split(',')]
        
        file_path = generate_excel_export(
            export_type=export_type,
            days=days,
            entities=entities
        )
        
        return jsonify({
            'success': True,
            'file_path': file_path,
            'export_type': export_type,
            'period_days': days
        })
    except Exception as e:
        logger.error(f"Excel export error: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/reports/export/csv', methods=['GET'])
def api_export_csv():
    """
    Generate CSV export.
    
    Query params:
    - type: Export type (default: 'mentions')
    - days: Time period in days (default: 7)
    - entities: Comma-separated list of entities (optional)
    """
    if not EXPORTS_AVAILABLE:
        return jsonify({'error': 'Exports module not available'}), 500
    
    try:
        export_type = request.args.get('type', 'mentions')
        days = int(request.args.get('days', 7))
        entities = request.args.get('entities')
        if entities:
            entities = [e.strip() for e in entities.split(',')]
        
        csv_content = generate_csv_export(
            export_type=export_type,
            days=days,
            entities=entities
        )
        
        return csv_content, 200, {
            'Content-Type': 'text/csv; charset=utf-8',
            'Content-Disposition': f'attachment; filename="export_{datetime.now().strftime("%Y%m%d")}.csv"'
        }
    except Exception as e:
        logger.error(f"CSV export error: {e}")
        return jsonify({'error': str(e)}), 500


# === Scheduled Reports ===

@app.route('/api/reports', methods=['GET'])
def api_list_scheduled_reports():
    """
    List all scheduled reports.
    
    Query params:
    - active_only: Filter to active reports only (default: true)
    """
    if not REPORTS_AVAILABLE:
        return jsonify({'error': 'Reports module not available'}), 500
    
    try:
        active_only = request.args.get('active_only', 'true').lower() == 'true'
        result = list_scheduled_reports(active_only=active_only)
        return jsonify({
            'success': True,
            'count': len(result),
            'data': result
        })
    except Exception as e:
        logger.error(f"List reports error: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/reports', methods=['POST'])
def api_create_scheduled_report():
    """
    Create a new scheduled report.
    
    Request body:
    {
        "name": "Weekly Competitor Report",
        "report_type": "competitor",
        "schedule_type": "weekly",
        "schedule_config": {"day_of_week": "monday", "hour": 8, "minute": 0},
        "entities": ["AZVIDI", "Vinhomes"],
        "days": 7,
        "email_recipients": ["admin@example.com"],
        "email_subject": "Weekly Competitor Analysis"
    }
    """
    if not REPORTS_AVAILABLE:
        return jsonify({'error': 'Reports module not available'}), 500
    
    data = request.json
    if not data:
        return jsonify({'error': 'Request body required'}), 400
    
    required_fields = ['name', 'report_type', 'schedule_type']
    for field in required_fields:
        if field not in data:
            return jsonify({'error': f'Missing required field: {field}'}), 400
    
    try:
        result = create_scheduled_report(
            name=data['name'],
            report_type=data['report_type'],
            schedule_type=data['schedule_type'],
            schedule_config=data.get('schedule_config'),
            entities=data.get('entities'),
            days=data.get('days', 7),
            email_recipients=data.get('email_recipients'),
            email_subject=data.get('email_subject')
        )
        return jsonify({
            'success': True,
            'data': result
        }), 201
    except Exception as e:
        logger.error(f"Create report error: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/reports/<int:report_id>', methods=['GET'])
def api_get_scheduled_report(report_id):
    """Get a specific scheduled report."""
    if not REPORTS_AVAILABLE:
        return jsonify({'error': 'Reports module not available'}), 500
    
    try:
        result = get_scheduled_report(report_id)
        if not result:
            return jsonify({'error': 'Report not found'}), 404
        return jsonify({
            'success': True,
            'data': result
        })
    except Exception as e:
        logger.error(f"Get report error: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/reports/<int:report_id>', methods=['PATCH'])
def api_update_scheduled_report(report_id):
    """Update a scheduled report."""
    if not REPORTS_AVAILABLE:
        return jsonify({'error': 'Reports module not available'}), 500
    
    data = request.json
    if not data:
        return jsonify({'error': 'Request body required'}), 400
    
    try:
        result = update_scheduled_report(report_id, **data)
        if not result:
            return jsonify({'error': 'Report not found'}), 404
        return jsonify({
            'success': True,
            'data': result
        })
    except Exception as e:
        logger.error(f"Update report error: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/reports/<int:report_id>', methods=['DELETE'])
def api_delete_scheduled_report(report_id):
    """Delete a scheduled report."""
    if not REPORTS_AVAILABLE:
        return jsonify({'error': 'Reports module not available'}), 500
    
    try:
        success = delete_scheduled_report(report_id)
        if not success:
            return jsonify({'error': 'Report not found'}), 404
        return jsonify({
            'success': True,
            'message': f'Report {report_id} deleted'
        })
    except Exception as e:
        logger.error(f"Delete report error: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/reports/<int:report_id>/execute', methods=['POST'])
def api_execute_report(report_id):
    """Execute a scheduled report immediately."""
    if not REPORTS_AVAILABLE:
        return jsonify({'error': 'Reports module not available'}), 500
    
    try:
        result = execute_scheduled_report(report_id)
        return jsonify({
            'success': result['success'],
            'data': result
        })
    except Exception as e:
        logger.error(f"Execute report error: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/reports/history', methods=['GET'])
def api_report_history():
    """
    Get report execution history.
    
    Query params:
    - report_id: Filter by specific report (optional)
    - status: Filter by status ('completed', 'failed', 'running')
    - limit: Maximum records (default: 50)
    """
    if not REPORTS_AVAILABLE:
        return jsonify({'error': 'Reports module not available'}), 500
    
    try:
        report_id = request.args.get('report_id', type=int)
        status = request.args.get('status')
        limit = request.args.get('limit', 50, type=int)
        
        result = get_report_history(
            scheduled_report_id=report_id,
            limit=limit,
            status=status
        )
        return jsonify({
            'success': True,
            'count': len(result),
            'data': result
        })
    except Exception as e:
        logger.error(f"Report history error: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/reports/scheduler/start', methods=['POST'])
def api_start_scheduler():
    """Start the report scheduler."""
    if not REPORTS_AVAILABLE:
        return jsonify({'error': 'Reports module not available'}), 500
    
    try:
        success = start_scheduler()
        return jsonify({
            'success': success,
            'message': 'Scheduler started' if success else 'Scheduler already running'
        })
    except Exception as e:
        logger.error(f"Start scheduler error: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/reports/scheduler/stop', methods=['POST'])
def api_stop_scheduler():
    """Stop the report scheduler."""
    if not REPORTS_AVAILABLE:
        return jsonify({'error': 'Reports module not available'}), 500
    
    try:
        success = stop_scheduler()
        return jsonify({
            'success': success,
            'message': 'Scheduler stopped' if success else 'Failed to stop scheduler'
        })
    except Exception as e:
        logger.error(f"Stop scheduler error: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/reports/scheduler/status', methods=['GET'])
def api_scheduler_status():
    """Get scheduler status."""
    if not REPORTS_AVAILABLE:
        return jsonify({'error': 'Reports module not available'}), 500
    
    try:
        result = get_scheduler_status()
        return jsonify({
            'success': True,
            'data': result
        })
    except Exception as e:
        logger.error(f"Scheduler status error: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/reports/files', methods=['GET'])
def api_list_report_files():
    """List available report files."""
    if not REPORTS_AVAILABLE:
        return jsonify({'error': 'Reports module not available'}), 500
    
    try:
        result = get_available_reports()
        return jsonify({
            'success': True,
            'count': len(result),
            'data': result
        })
    except Exception as e:
        logger.error(f"List report files error: {e}")
        return jsonify({'error': str(e)}), 500


# === Email Configuration ===

@app.route('/api/email/config', methods=['GET'])
def api_get_email_config():
    """Get default email configuration."""
    if not REPORTS_AVAILABLE:
        return jsonify({'error': 'Reports module not available'}), 500
    
    try:
        result = get_email_config()
        return jsonify({
            'success': True,
            'configured': result is not None,
            'data': result
        })
    except Exception as e:
        logger.error(f"Get email config error: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/email/config', methods=['POST'])
def api_configure_email():
    """
    Configure email settings.
    
    Request body:
    {
        "name": "Production SMTP",
        "smtp_host": "smtp.gmail.com",
        "smtp_port": 587,
        "smtp_user": "user@gmail.com",
        "smtp_password": "app_password",
        "from_email": "reports@example.com",
        "use_tls": true,
        "is_default": true
    }
    """
    if not REPORTS_AVAILABLE:
        return jsonify({'error': 'Reports module not available'}), 500
    
    data = request.json
    if not data:
        return jsonify({'error': 'Request body required'}), 400
    
    required = ['name', 'smtp_host', 'from_email']
    for field in required:
        if field not in data:
            return jsonify({'error': f'Missing required field: {field}'}), 400
    
    try:
        result = configure_email(
            name=data['name'],
            smtp_host=data['smtp_host'],
            smtp_port=data.get('smtp_port', 587),
            smtp_user=data.get('smtp_user'),
            smtp_password=data.get('smtp_password'),
            from_email=data['from_email'],
            use_tls=data.get('use_tls', True),
            is_default=data.get('is_default', False)
        )
        return jsonify({
            'success': True,
            'data': result
        }), 201
    except Exception as e:
        logger.error(f"Configure email error: {e}")
        return jsonify({'error': str(e)}), 500



    # Initialize database and default entities before starting
    init_db()
    init_default_entities()
    init_default_roles()
    print("🚀 Social Listening API running at http://localhost:5001")
    print("📊 Dashboard: Open frontend/index.html in browser")
    print("📘 Facebook API: Configure config/facebook_config.json for real data")
    app.run(host='0.0.0.0', port=5001, debug=True)
from flask import send_from_directory
from pathlib import Path

FRONTEND_PATH = Path(__file__).parent.parent / 'frontend'

@app.route('/')
def serve_index():
    return send_from_directory(FRONTEND_PATH, 'index.html')

@app.route('/dashboard')
def serve_dashboard():
    return send_from_directory(FRONTEND_PATH, 'index.html')

@app.route('/analytics')
def serve_analytics():
    return send_from_directory(FRONTEND_PATH, 'analytics.html')

@app.route('/competitors')
def serve_competitors():
    return send_from_directory(FRONTEND_PATH, 'competitor-dashboard.html')

@app.route('/static/<path:filename>')


# === Admin Panel API Routes ===

# Settings table
@app.route('/api/admin/settings', methods=['GET'])
def api_get_admin_settings():
    """Get all admin settings."""
    try:
        conn = sqlite3.connect(DB_PATH)
        conn.row_factory = sqlite3.Row
        # Ensure settings table exists
        conn.execute('''
            CREATE TABLE IF NOT EXISTS admin_settings (
                key TEXT PRIMARY KEY,
                value TEXT,
                category TEXT DEFAULT 'general',
                description TEXT,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        
        settings = conn.execute('SELECT * FROM admin_settings').fetchall()
        conn.close()
        
        return jsonify({
            'success': True,
            'data': [dict(s) for s in settings]
        })
    except Exception as e:
        logger.error(f"Get admin settings error: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/admin/settings', methods=['POST'])
def api_update_admin_settings():
    """Update admin settings."""
    data = request.json
    if not data or 'settings' not in data:
        return jsonify({'error': 'Settings array required'}), 400
    
    try:
        conn = sqlite3.connect(DB_PATH)
        conn.row_factory = sqlite3.Row
        conn.execute('''
            CREATE TABLE IF NOT EXISTS admin_settings (
                key TEXT PRIMARY KEY,
                value TEXT,
                category TEXT DEFAULT 'general',
                description TEXT,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        
        for setting in data['settings']:
            conn.execute('''
                INSERT INTO admin_settings (key, value, category, description, updated_at)
                VALUES (?, ?, ?, ?, CURRENT_TIMESTAMP)
                ON CONFLICT(key) DO UPDATE SET
                    value = excluded.value,
                    category = excluded.category,
                    description = excluded.description,
                    updated_at = CURRENT_TIMESTAMP
            ''', (setting['key'], setting.get('value', ''), setting.get('category', 'general'), setting.get('description', '')))
        
        conn.commit()
        conn.close()
        
        return jsonify({'success': True, 'message': 'Settings updated'})
    except Exception as e:
        logger.error(f"Update admin settings error: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/admin/settings/<category>', methods=['GET'])
def api_get_settings_by_category(category):
    """Get settings by category."""
    try:
        conn = sqlite3.connect(DB_PATH)
        conn.row_factory = sqlite3.Row
        settings = conn.execute(
            'SELECT * FROM admin_settings WHERE category = ?', (category,)
        ).fetchall()
        conn.close()
        
        return jsonify({
            'success': True,
            'data': [dict(s) for s in settings]
        })
    except Exception as e:
        logger.error(f"Get settings by category error: {e}")
        return jsonify({'error': str(e)}), 500


# === Enhanced Collection Scheduler System ===

def init_scheduler_tables():
    """Initialize scheduler database tables."""
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    
    # Enhanced scheduler_jobs table
    c.execute('''
        CREATE TABLE IF NOT EXISTS scheduler_jobs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            source TEXT NOT NULL,
            schedule_type TEXT DEFAULT 'interval',
            interval_minutes INTEGER DEFAULT 60,
            cron_expression TEXT,
            is_active INTEGER DEFAULT 1,
            last_run TIMESTAMP,
            next_run TIMESTAMP,
            last_error TEXT,
            success_count INTEGER DEFAULT 0,
            failure_count INTEGER DEFAULT 0,
            config TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    
    # Scheduler run history
    c.execute('''
        CREATE TABLE IF NOT EXISTS scheduler_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            job_id INTEGER NOT NULL,
            job_name TEXT,
            source TEXT,
            started_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            completed_at TIMESTAMP,
            status TEXT DEFAULT 'running',
            items_collected INTEGER DEFAULT 0,
            error_message TEXT,
            execution_time_seconds REAL,
            FOREIGN KEY (job_id) REFERENCES scheduler_jobs(id)
        )
    ''')
    
    conn.commit()
    conn.close()


@app.route('/api/admin/scheduler', methods=['GET'])
def api_get_scheduler_jobs():
    """
    Get all scheduler jobs.
    
    Query params:
    - source: Filter by source (facebook, tiktok, youtube, instagram, news)
    - active_only: boolean (default: false)
    """
    try:
        init_scheduler_tables()
        conn = sqlite3.connect(DB_PATH)
        conn.row_factory = sqlite3.Row
        
        source = request.args.get('source')
        active_only = request.args.get('active_only', 'false').lower() == 'true'
        
        query = 'SELECT * FROM scheduler_jobs WHERE 1=1'
        params = []
        
        if source:
            query += ' AND source = ?'
            params.append(source)
        if active_only:
            query += ' AND is_active = 1'
        
        query += ' ORDER BY created_at DESC'
        
        jobs = conn.execute(query, params).fetchall()
        conn.close()
        
        # Parse next_run for each job
        result = []
        for job in jobs:
            job_dict = dict(job)
            job_dict['is_active'] = bool(job_dict.get('is_active', 0))
            
            # Calculate next_run if active
            if job_dict['is_active'] and job_dict.get('last_run') and job_dict.get('schedule_type') == 'interval':
                try:
                    last_run = datetime.fromisoformat(job_dict['last_run'].replace('Z', '+00:00'))
                    interval = job_dict.get('interval_minutes', 60)
                    next_run = last_run + timedelta(minutes=interval)
                    job_dict['next_run'] = next_run.isoformat()
                except:
                    pass
            
            result.append(job_dict)
        
        return jsonify({
            'success': True,
            'count': len(result),
            'data': result
        })
    except Exception as e:
        logger.error(f"Get scheduler jobs error: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/admin/scheduler', methods=['POST'])
def api_create_scheduler_job():
    """
    Create a new scheduler job.
    
    Request body:
    {
        "name": "Facebook Collection",
        "source": "facebook",
        "schedule_type": "interval",
        "interval_minutes": 60,
        "cron_expression": null,
        "is_active": true,
        "config": {"pages": ["page1", "page2"], "keywords": ["brand"]}
    }
    """
    data = request.json
    if not data:
        return jsonify({'error': 'Request body required'}), 400
    
    required = ['name', 'source']
    for field in required:
        if field not in data:
            return jsonify({'error': f'Missing required field: {field}'}), 400
    
    # Validate source
    valid_sources = ['facebook', 'tiktok', 'youtube', 'instagram', 'news', 'twitter', 'google_search', 'rss']
    if data['source'] not in valid_sources:
        return jsonify({'error': f'Invalid source. Must be one of: {valid_sources}'}), 400
    
    # Validate schedule_type
    schedule_type = data.get('schedule_type', 'interval')
    if schedule_type not in ['interval', 'cron']:
        return jsonify({'error': 'schedule_type must be "interval" or "cron"'}), 400
    
    # Validate interval if schedule_type is interval
    if schedule_type == 'interval':
        if not data.get('interval_minutes'):
            return jsonify({'error': 'interval_minutes required for interval schedule_type'}), 400
        if data['interval_minutes'] < 5:
            return jsonify({'error': 'interval_minutes must be at least 5'}), 400
    
    # Validate cron_expression if schedule_type is cron
    if schedule_type == 'cron' and not data.get('cron_expression'):
        return jsonify({'error': 'cron_expression required for cron schedule_type'}), 400
    
    try:
        init_scheduler_tables()
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        
        # Check for duplicate name
        existing = c.execute('SELECT id FROM scheduler_jobs WHERE name = ?', (data['name'],)).fetchone()
        if existing:
            conn.close()
            return jsonify({'error': f'Job with name "{data["name"]}" already exists'}), 400
        
        c.execute('''
            INSERT INTO scheduler_jobs 
            (name, source, schedule_type, interval_minutes, cron_expression, is_active, config)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        ''', (
            data['name'],
            data['source'],
            schedule_type,
            data.get('interval_minutes', 60),
            data.get('cron_expression'),
            1 if data.get('is_active', True) else 0,
            json.dumps(data.get('config', {}))
        ))
        
        job_id = c.lastrowid
        conn.commit()
        conn.close()
        
        return jsonify({
            'success': True,
            'data': {'id': job_id, 'name': data['name']},
            'message': 'Scheduler job created successfully'
        }), 201
    except Exception as e:
        logger.error(f"Create scheduler job error: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/admin/scheduler/<int:job_id>', methods=['GET'])
def api_get_scheduler_job(job_id):
    """Get a specific scheduler job."""
    try:
        init_scheduler_tables()
        conn = sqlite3.connect(DB_PATH)
        conn.row_factory = sqlite3.Row
        
        job = conn.execute('SELECT * FROM scheduler_jobs WHERE id = ?', (job_id,)).fetchone()
        conn.close()
        
        if not job:
            return jsonify({'error': 'Job not found'}), 404
        
        job_dict = dict(job)
        job_dict['is_active'] = bool(job_dict.get('is_active', 0))
        
        return jsonify({
            'success': True,
            'data': job_dict
        })
    except Exception as e:
        logger.error(f"Get scheduler job error: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/admin/scheduler/<int:job_id>', methods=['PATCH'])
def api_update_scheduler_job(job_id):
    """
    Update a scheduler job.
    
    Request body: Fields to update (name, source, schedule_type, interval_minutes, 
                                  cron_expression, is_active, config)
    """
    data = request.json
    if not data:
        return jsonify({'error': 'Request body required'}), 400
    
    try:
        init_scheduler_tables()
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        
        # Check job exists
        existing = c.execute('SELECT id FROM scheduler_jobs WHERE id = ?', (job_id,)).fetchone()
        if not existing:
            conn.close()
            return jsonify({'error': 'Job not found'}), 404
        
        # Build update query dynamically
        fields = []
        values = []
        allowed_fields = ['name', 'source', 'schedule_type', 'interval_minutes', 'cron_expression', 'is_active', 'config']
        
        for field in allowed_fields:
            if field in data:
                if field == 'config':
                    fields.append(f'{field} = ?')
                    values.append(json.dumps(data[field]))
                elif field == 'is_active':
                    fields.append(f'{field} = ?')
                    values.append(1 if data[field] else 0)
                else:
                    fields.append(f'{field} = ?')
                    values.append(data[field])
        
        if not fields:
            return jsonify({'error': 'No valid fields to update'}), 400
        
        values.append(job_id)
        
        c.execute(
            f'UPDATE scheduler_jobs SET {", ".join(fields)}, updated_at = CURRENT_TIMESTAMP WHERE id = ?',
            values
        )
        conn.commit()
        conn.close()
        
        return jsonify({
            'success': True,
            'message': 'Scheduler job updated successfully'
        })
    except Exception as e:
        logger.error(f"Update scheduler job error: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/admin/scheduler/<int:job_id>', methods=['DELETE'])
def api_delete_scheduler_job(job_id):
    """Delete a scheduler job."""
    try:
        init_scheduler_tables()
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        
        # Check job exists
        existing = c.execute('SELECT id FROM scheduler_jobs WHERE id = ?', (job_id,)).fetchone()
        if not existing:
            conn.close()
            return jsonify({'error': 'Job not found'}), 404
        
        # Delete job (history will be cascade deleted if FK enabled, or kept for records)
        c.execute('DELETE FROM scheduler_jobs WHERE id = ?', (job_id,))
        
        # Optionally delete history as well
        c.execute('DELETE FROM scheduler_history WHERE job_id = ?', (job_id,))
        
        conn.commit()
        conn.close()
        
        return jsonify({
            'success': True,
            'message': 'Scheduler job deleted successfully'
        })
    except Exception as e:
        logger.error(f"Delete scheduler job error: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/admin/scheduler/<int:job_id>/run', methods=['POST'])
def api_run_scheduler_job(job_id):
    """
    Manually run a scheduler job.
    
    This triggers the collection immediately and records the run in history.
    """
    try:
        init_scheduler_tables()
        conn = sqlite3.connect(DB_PATH)
        conn.row_factory = sqlite3.Row
        c = conn.cursor()
        
        # Get job details
        job = c.execute('SELECT * FROM scheduler_jobs WHERE id = ?', (job_id,)).fetchone()
        if not job:
            conn.close()
            return jsonify({'error': 'Job not found'}), 404
        
        job_dict = dict(job)
        source = job_dict['source']
        config = json.loads(job_dict.get('config', '{}'))
        
        # Create history entry
        start_time = datetime.now()
        c.execute('''
            INSERT INTO scheduler_history (job_id, job_name, source, started_at, status)
            VALUES (?, ?, ?, ?, 'running')
        ''', (job_id, job_dict['name'], source, start_time))
        history_id = c.lastrowid
        
        # Run collection based on source
        items_collected = 0
        error_message = None
        status = 'completed'
        
        try:
            if source == 'facebook':
                # Run Facebook collection
                if FACEBOOK_AVAILABLE:
                    from facebook_collector import FacebookConfig, FacebookAuth, FacebookCollector
                    fb_config = FacebookConfig.load()
                    if fb_config:
                        auth = FacebookAuth(
                            app_id=fb_config.get('app_id'),
                            app_secret=fb_config.get('app_secret'),
                            page_access_token=fb_config.get('page_access_token')
                        )
                        collector = FacebookCollector(auth)
                        items_collected = collector.collect_and_submit(
                            page_ids=config.get('pages', fb_config.get('pages_to_monitor', [])),
                            brand_keywords=config.get('keywords', fb_config.get('brand_keywords', [])),
                            days_back=config.get('days_back', 7),
                            max_posts_per_page=config.get('max_posts', 50)
                        )
                else:
                    error_message = 'Facebook collector not available'
                    status = 'failed'
            
            elif source == 'tiktok':
                if TIKTOK_AVAILABLE:
                    from tiktok_collector import TikTokConfig, TikTokCollector
                    tt_config = TikTokConfig.load()
                    if tt_config:
                        auth = TikTokConfig.create_auth()
                        if auth:
                            collector = TikTokCollector(auth)
                            items_collected = collector.collect_and_submit(
                                hashtags=config.get('hashtags', tt_config.get('hashtags', [])),
                                usernames=config.get('usernames', tt_config.get('usernames', [])),
                                brand_keywords=config.get('keywords', tt_config.get('brand_keywords', [])),
                                videos_per_hashtag=config.get('videos_per_hashtag', 50)
                            )
                else:
                    error_message = 'TikTok collector not available'
                    status = 'failed'
            
            elif source == 'youtube':
                # TODO: Implement YouTube collection
                items_collected = 0
                error_message = 'YouTube collection not implemented yet'
                status = 'failed'
            
            elif source == 'instagram':
                # TODO: Implement Instagram collection
                items_collected = 0
                error_message = 'Instagram collection not implemented yet'
                status = 'failed'
            
            elif source == 'news':
                # TODO: Implement news collection
                items_collected = 0
                error_message = 'News collection not implemented yet'
                status = 'failed'
            
            else:
                error_message = f'Unknown source: {source}'
                status = 'failed'
                
        except Exception as e:
            error_message = str(e)
            status = 'failed'
            logger.error(f"Job execution error: {e}")
        
        # Update history
        end_time = datetime.now()
        execution_time = (end_time - start_time).total_seconds()
        
        c.execute('''
            UPDATE scheduler_history SET
                completed_at = ?,
                status = ?,
                items_collected = ?,
                error_message = ?,
                execution_time_seconds = ?
            WHERE id = ?
        ''', (end_time, status, items_collected, error_message, execution_time, history_id))
        
        # Update job stats
        if status == 'completed':
            c.execute('''
                UPDATE scheduler_jobs SET
                    last_run = ?,
                    success_count = success_count + 1,
                    last_error = NULL
                WHERE id = ?
            ''', (end_time, job_id))
        else:
            c.execute('''
                UPDATE scheduler_jobs SET
                    last_run = ?,
                    failure_count = failure_count + 1,
                    last_error = ?
                WHERE id = ?
            ''', (end_time, error_message, job_id))
        
        conn.commit()
        conn.close()
        
        return jsonify({
            'success': status == 'completed',
            'job_id': job_id,
            'job_name': job_dict['name'],
            'source': source,
            'status': status,
            'items_collected': items_collected,
            'execution_time_seconds': round(execution_time, 2),
            'error_message': error_message,
            'completed_at': end_time.isoformat()
        })
        
    except Exception as e:
        logger.error(f"Run scheduler job error: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/admin/scheduler/history', methods=['GET'])
def api_get_scheduler_history():
    """
    Get scheduler run history.
    
    Query params:
    - job_id: Filter by specific job (optional)
    - source: Filter by source (optional)
    - status: Filter by status (running, completed, failed)
    - limit: Max results (default: 100)
    - offset: Pagination offset (default: 0)
    """
    try:
        init_scheduler_tables()
        conn = sqlite3.connect(DB_PATH)
        conn.row_factory = sqlite3.Row
        c = conn.cursor()
        
        job_id = request.args.get('job_id', type=int)
        source = request.args.get('source')
        status = request.args.get('status')
        limit = request.args.get('limit', 100, type=int)
        offset = request.args.get('offset', 0, type=int)
        
        query = 'SELECT * FROM scheduler_history WHERE 1=1'
        params = []
        
        if job_id:
            query += ' AND job_id = ?'
            params.append(job_id)
        if source:
            query += ' AND source = ?'
            params.append(source)
        if status:
            query += ' AND status = ?'
            params.append(status)
        
        query += ' ORDER BY started_at DESC LIMIT ? OFFSET ?'
        params.extend([limit, offset])
        
        history = c.execute(query, params).fetchall()
        
        # Get total count
        count_query = 'SELECT COUNT(*) FROM scheduler_history WHERE 1=1'
        count_params = []
        if job_id:
            count_query += ' AND job_id = ?'
            count_params.append(job_id)
        if source:
            count_query += ' AND source = ?'
            count_params.append(source)
        if status:
            count_query += ' AND status = ?'
            count_params.append(status)
        
        total = c.execute(count_query, count_params).fetchone()[0]
        conn.close()
        
        return jsonify({
            'success': True,
            'total': total,
            'limit': limit,
            'offset': offset,
            'data': [dict(h) for h in history]
        })
    except Exception as e:
        logger.error(f"Get scheduler history error: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/admin/scheduler/<int:job_id>/toggle', methods=['POST'])
def api_toggle_scheduler_job(job_id):
    """Toggle a scheduler job active status."""
    try:
        init_scheduler_tables()
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        
        # Get current status
        job = c.execute('SELECT is_active FROM scheduler_jobs WHERE id = ?', (job_id,)).fetchone()
        if not job:
            conn.close()
            return jsonify({'error': 'Job not found'}), 404
        
        new_status = 0 if job[0] else 1
        c.execute('UPDATE scheduler_jobs SET is_active = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?', 
                  (new_status, job_id))
        conn.commit()
        conn.close()
        
        return jsonify({
            'success': True,
            'job_id': job_id,
            'is_active': bool(new_status),
            'message': f"Job {'activated' if new_status else 'deactivated'}"
        })
    except Exception as e:
        logger.error(f"Toggle scheduler job error: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/admin/scheduler/sources', methods=['GET'])
def api_get_scheduler_sources():
    """Get available collection sources with their capabilities."""
    sources = [
        {
            'id': 'facebook',
            'name': 'Facebook',
            'icon': '📘',
            'available': FACEBOOK_AVAILABLE,
            'capabilities': ['posts', 'comments', 'reactions'],
            'config_fields': ['pages', 'keywords', 'days_back', 'max_posts']
        },
        {
            'id': 'tiktok',
            'name': 'TikTok',
            'icon': '🎵',
            'available': TIKTOK_AVAILABLE,
            'capabilities': ['videos', 'comments', 'hashtags'],
            'config_fields': ['hashtags', 'usernames', 'keywords', 'videos_per_hashtag']
        },
        {
            'id': 'youtube',
            'name': 'YouTube',
            'icon': '📺',
            'available': False,  # TODO: Implement
            'capabilities': ['videos', 'comments'],
            'config_fields': ['channels', 'keywords', 'max_videos']
        },
        {
            'id': 'instagram',
            'name': 'Instagram',
            'icon': '📷',
            'available': False,  # TODO: Implement
            'capabilities': ['posts', 'stories', 'comments'],
            'config_fields': ['accounts', 'hashtags', 'keywords']
        },
        {
            'id': 'news',
            'name': 'News',
            'icon': '📰',
            'available': False,  # TODO: Implement
            'capabilities': ['articles'],
            'config_fields': ['sources', 'keywords']
        },
        {
            'id': 'google_search',
            'name': 'Google Search',
            'icon': '🔍',
            'available': True,
            'capabilities': ['search', 'mentions'],
            'config_fields': ['keywords', 'max_results', 'rate_limit']
        },
        {
            'id': 'google_reviews',
            'name': 'Google Reviews',
            'icon': '⭐',
            'available': True,
            'capabilities': ['project_reviews', 'ratings', 'sentiment'],
            'config_fields': ['projects', 'max_reviews', 'api_key']
        },
        {
            'id': 'rss',
            'name': 'RSS News',
            'icon': '📡',
            'available': True,
            'capabilities': ['feeds', 'articles'],
            'config_fields': ['feeds', 'keywords']
        }
    ]
    
    return jsonify({
        'success': True,
        'data': sources
    })


# Data Management Endpoints
@app.route('/api/admin/data/stats', methods=['GET'])
def api_get_data_stats():
    """Get data statistics for admin panel."""
    try:
        conn = sqlite3.connect(DB_PATH)
        conn.row_factory = sqlite3.Row
        
        stats = {
            'mentions': conn.execute('SELECT COUNT(*) FROM mentions').fetchone()[0],
            'entities': conn.execute('SELECT COUNT(*) FROM tracked_entities').fetchone()[0],
            'alerts': conn.execute('SELECT COUNT(*) FROM alert_rules').fetchone()[0],
            'sentiment_history': conn.execute('SELECT COUNT(*) FROM sentiment_history').fetchone()[0] if conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='sentiment_history'").fetchone() else 0,
            'aspects': conn.execute('SELECT COUNT(*) FROM aspects').fetchone()[0] if conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='aspects'").fetchone() else 0,
        }
        
        # Get data by source
        sources = conn.execute('''
            SELECT platform, COUNT(*) as count 
            FROM mentions 
            GROUP BY platform
        ''').fetchall()
        stats['by_source'] = [dict(s) for s in sources]
        
        # Get data by entity
        entities = conn.execute('''
            SELECT name, COUNT(*) as count 
            FROM tracked_entities 
            GROUP BY name
        ''').fetchall()
        stats['by_entity'] = []
        
        conn.close()
        
        return jsonify({
            'success': True,
            'data': stats
        })
    except Exception as e:
        logger.error(f"Get data stats error: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/admin/data/cleanup', methods=['POST'])
def api_cleanup_data():
    """Clean up old data."""
    data = request.json or {}
    days = data.get('days', 30)
    
    try:
        conn = sqlite3.connect(DB_PATH)
        conn.row_factory = sqlite3.Row
        
        # Delete mentions older than specified days
        result = conn.execute('''
            DELETE FROM mentions 
            WHERE created_at < datetime('now', '-' || ? || ' days')
        ''', (days,))
        
        deleted_count = result.rowcount
        conn.commit()
        conn.close()
        
        return jsonify({
            'success': True,
            'message': f'Deleted {deleted_count} old records',
            'deleted': deleted_count
        })
    except Exception as e:
        logger.error(f"Cleanup data error: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/admin/data/export', methods=['GET'])
def api_export_data():
    """
    Export mentions data in various formats with filtering support.
    
    Query params:
    - format: 'csv', 'json', 'excel' (default: 'json')
    - brand: Filter by brand/project name
    - platform: Filter by platform (facebook, google, tiktok, youtube, rss)
    - date_from: Start date (YYYY-MM-DD)
    - date_to: End date (YYYY-MM-DD)
    - sentiment: Filter by sentiment ('positive', 'neutral', 'negative')
    - limit: Maximum records (default: 10000)
    """
    try:
        # Get query parameters
        export_format = request.args.get('format', 'json').lower()
        brand = request.args.get('brand')
        platform = request.args.get('platform')
        date_from = request.args.get('date_from')
        date_to = request.args.get('date_to')
        sentiment = request.args.get('sentiment')
        limit = int(request.args.get('limit', 10000))
        
        # Build query with filters
        conn = sqlite3.connect(DB_PATH)
        conn.row_factory = sqlite3.Row
        
        query = '''
            SELECT 
                id, brand, platform, content, author, url,
                posted_at as posted_date, collected_at,
                sentiment, engagement, post_type, metadata
            FROM mentions 
            WHERE 1=1
        '''
        params = []
        
        if brand and brand != 'all':
            query += ' AND brand = ?'
            params.append(brand)
        
        if platform and platform != 'all':
            query += ' AND platform = ?'
            params.append(platform)
        
        if date_from:
            query += " AND DATE(collected_at) >= ?"
            params.append(date_from)
        
        if date_to:
            query += " AND DATE(collected_at) <= ?"
            params.append(date_to)
        
        if sentiment:
            if sentiment == 'positive':
                query += ' AND sentiment > 0.3'
            elif sentiment == 'negative':
                query += ' AND sentiment < -0.3'
            elif sentiment == 'neutral':
                query += ' AND sentiment BETWEEN -0.3 AND 0.3'
        
        query += ' ORDER BY collected_at DESC LIMIT ?'
        params.append(limit)
        
        mentions = conn.execute(query, params).fetchall()
        conn.close()
        
        if export_format == 'csv':
            return export_as_csv(mentions)
        elif export_format == 'excel':
            return export_as_excel(mentions)
        else:
            return export_as_json(mentions)
            
    except Exception as e:
        logger.error(f"Export data error: {e}")
        return jsonify({'error': str(e)}), 500


def export_as_csv(mentions):
    """Export mentions as CSV."""
    import csv
    from io import StringIO
    
    output = StringIO()
    writer = csv.writer(output)
    
    # Write header
    headers = ['ID', 'Brand', 'Platform', 'Content', 'Author', 'URL', 
               'Posted Date', 'Collected Date', 'Sentiment', 'Engagement', 
               'Post Type', 'Source']
    writer.writerow(headers)
    
    # Write data
    for row in mentions:
        sentiment_label = 'neutral'
        if row['sentiment']:
            if row['sentiment'] > 0.3:
                sentiment_label = 'positive'
            elif row['sentiment'] < -0.3:
                sentiment_label = 'negative'
        
        # Truncate content for CSV
        content = row['content'][:500] if row['content'] else ''
        content = content.replace('\n', ' ').replace('\r', '')
        
        writer.writerow([
            row['id'],
            row['brand'] or '',
            row['platform'] or '',
            content,
            row['author'] or '',
            row['url'] or '',
            row['posted_date'] or '',
            row['collected_at'] or '',
            f"{row['sentiment']:.3f}" if row['sentiment'] else '0.000',
            row['engagement'] or 0,
            row['post_type'] or 'post',
            'Social Listening'
        ])
    
    output.seek(0)
    return Response(
        output.getvalue(),
        mimetype='text/csv',
        headers={
            'Content-Disposition': f'attachment; filename="mentions_export_{datetime.now().strftime("%Y%m%d_%H%M%S")}.csv"'
        }
    )


def export_as_json(mentions):
    """Export mentions as JSON."""
    data = []
    for row in mentions:
        sentiment_label = 'neutral'
        if row['sentiment']:
            if row['sentiment'] > 0.3:
                sentiment_label = 'positive'
            elif row['sentiment'] < -0.3:
                sentiment_label = 'negative'
        
        data.append({
            'id': row['id'],
            'brand': row['brand'],
            'platform': row['platform'],
            'content': row['content'],
            'author': row['author'],
            'url': row['url'],
            'posted_date': row['posted_date'],
            'collected_at': row['collected_at'],
            'sentiment': round(row['sentiment'], 3) if row['sentiment'] else 0,
            'sentiment_label': sentiment_label,
            'engagement': row['engagement'] or 0,
            'post_type': row['post_type'] or 'post',
            'source': 'Social Listening',
            'metadata': row['metadata']
        })
    
    return Response(
        json.dumps(data, indent=2, ensure_ascii=False),
        mimetype='application/json',
        headers={
            'Content-Disposition': f'attachment; filename="mentions_export_{datetime.now().strftime("%Y%m%d_%H%M%S")}.json"'
        }
    )


def export_as_excel(mentions):
    """Export mentions as Excel (XLSX)."""
    try:
        from openpyxl import Workbook
        from openpyxl.styles import Font, Alignment, Border, Side, PatternFill
        from io import BytesIO
        
        wb = Workbook()
        ws = wb.active
        ws.title = 'Mentions'
        
        # Styles
        header_font = Font(bold=True, color='FFFFFF')
        header_fill = PatternFill(start_color='1e40af', end_color='1e40af', fill_type='solid')
        border = Border(
            left=Side(style='thin'),
            right=Side(style='thin'),
            top=Side(style='thin'),
            bottom=Side(style='thin')
        )
        
        # Headers
        headers = ['ID', 'Brand', 'Platform', 'Content', 'Author', 'URL', 
                   'Posted Date', 'Collected Date', 'Sentiment', 'Sentiment Label',
                   'Engagement', 'Post Type', 'Source']
        
        for col, header in enumerate(headers, 1):
            cell = ws.cell(row=1, column=col, value=header)
            cell.font = header_font
            cell.fill = header_fill
            cell.border = border
            cell.alignment = Alignment(horizontal='center')
        
        # Data
        for row_idx, row in enumerate(mentions, 2):
            sentiment_label = 'neutral'
            if row['sentiment']:
                if row['sentiment'] > 0.3:
                    sentiment_label = 'positive'
                elif row['sentiment'] < -0.3:
                    sentiment_label = 'negative'
            
            ws.cell(row=row_idx, column=1, value=row['id']).border = border
            ws.cell(row=row_idx, column=2, value=row['brand'] or '').border = border
            ws.cell(row=row_idx, column=3, value=row['platform'] or '').border = border
            ws.cell(row=row_idx, column=4, value=row['content'][:1000] if row['content'] else '').border = border
            ws.cell(row=row_idx, column=5, value=row['author'] or '').border = border
            ws.cell(row=row_idx, column=6, value=row['url'] or '').border = border
            ws.cell(row=row_idx, column=7, value=row['posted_date'] or '').border = border
            ws.cell(row=row_idx, column=8, value=row['collected_at'] or '').border = border
            ws.cell(row=row_idx, column=9, value=round(row['sentiment'], 3) if row['sentiment'] else 0).border = border
            ws.cell(row=row_idx, column=10, value=sentiment_label).border = border
            ws.cell(row=row_idx, column=11, value=row['engagement'] or 0).border = border
            ws.cell(row=row_idx, column=12, value=row['post_type'] or 'post').border = border
            ws.cell(row=row_idx, column=13, value='Social Listening').border = border
        
        # Adjust column widths
        ws.column_dimensions['A'].width = 8
        ws.column_dimensions['B'].width = 15
        ws.column_dimensions['C'].width = 12
        ws.column_dimensions['D'].width = 50
        ws.column_dimensions['E'].width = 15
        ws.column_dimensions['F'].width = 30
        ws.column_dimensions['G'].width = 15
        ws.column_dimensions['H'].width = 18
        ws.column_dimensions['I'].width = 10
        ws.column_dimensions['J'].width = 12
        ws.column_dimensions['K'].width = 12
        ws.column_dimensions['L'].width = 10
        ws.column_dimensions['M'].width = 15
        
        # Save to BytesIO
        output = BytesIO()
        wb.save(output)
        output.seek(0)
        
        return Response(
            output.getvalue(),
            mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
            headers={
                'Content-Disposition': f'attachment; filename="mentions_export_{datetime.now().strftime("%Y%m%d_%H%M%S")}.xlsx"'
            }
        )
    except ImportError:
        # Fallback to CSV if openpyxl not available
        logger.warning("openpyxl not installed, falling back to CSV export")
        return export_as_csv(mentions)


# === User Management API Endpoints ===

@app.route('/api/admin/users', methods=['GET'])
def api_get_users():
    """Get all users."""
    try:
        conn = sqlite3.connect(DB_PATH)
        conn.row_factory = sqlite3.Row
        
        users = conn.execute('''
            SELECT id, username, email, role, created_at, last_login, is_active
            FROM users
            ORDER BY created_at DESC
        ''').fetchall()
        conn.close()
        
        return jsonify({
            'success': True,
            'count': len(users),
            'data': [dict(u) for u in users]
        })
    except Exception as e:
        logger.error(f"Get users error: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/admin/users', methods=['POST'])
def api_create_user():
    """Create a new user."""
    data = request.json
    if not data:
        return jsonify({'error': 'Request body required'}), 400
    
    required = ['username', 'email', 'role']
    for field in required:
        if field not in data:
            return jsonify({'error': f'Missing required field: {field}'}), 400
    
    # Validate role
    valid_roles = ['admin', 'manager', 'viewer']
    if data['role'] not in valid_roles:
        return jsonify({'error': f'Invalid role. Must be one of: {", ".join(valid_roles)}'}), 400
    
    try:
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        
        # Check if username or email already exists
        existing = c.execute(
            'SELECT id FROM users WHERE username = ? OR email = ?',
            (data['username'], data['email'])
        ).fetchone()
        
        if existing:
            conn.close()
            return jsonify({'error': 'Username or email already exists'}), 400
        
        c.execute('''
            INSERT INTO users (username, email, role, is_active)
            VALUES (?, ?, ?, ?)
        ''', (
            data['username'],
            data['email'],
            data['role'],
            data.get('is_active', 1)
        ))
        
        user_id = c.lastrowid
        conn.commit()
        conn.close()
        
        return jsonify({
            'success': True,
            'data': {
                'id': user_id,
                'username': data['username'],
                'email': data['email'],
                'role': data['role']
            }
        }), 201
    except Exception as e:
        logger.error(f"Create user error: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/admin/users/<int:user_id>', methods=['PATCH'])
def api_update_user(user_id):
    """Update a user."""
    data = request.json
    if not data:
        return jsonify({'error': 'Request body required'}), 400
    
    try:
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        
        # Check if user exists
        existing = c.execute('SELECT id FROM users WHERE id = ?', (user_id,)).fetchone()
        if not existing:
            conn.close()
            return jsonify({'error': 'User not found'}), 404
        
        # Build update query dynamically
        fields = []
        values = []
        
        if 'username' in data:
            # Check username uniqueness
            duplicate = c.execute(
                'SELECT id FROM users WHERE username = ? AND id != ?',
                (data['username'], user_id)
            ).fetchone()
            if duplicate:
                conn.close()
                return jsonify({'error': 'Username already exists'}), 400
            fields.append('username = ?')
            values.append(data['username'])
        
        if 'email' in data:
            # Check email uniqueness
            duplicate = c.execute(
                'SELECT id FROM users WHERE email = ? AND id != ?',
                (data['email'], user_id)
            ).fetchone()
            if duplicate:
                conn.close()
                return jsonify({'error': 'Email already exists'}), 400
            fields.append('email = ?')
            values.append(data['email'])
        
        if 'role' in data:
            valid_roles = ['admin', 'manager', 'viewer']
            if data['role'] not in valid_roles:
                conn.close()
                return jsonify({'error': f'Invalid role. Must be one of: {", ".join(valid_roles)}'}), 400
            fields.append('role = ?')
            values.append(data['role'])
        
        if 'is_active' in data:
            fields.append('is_active = ?')
            values.append(1 if data['is_active'] else 0)
        
        if 'last_login' in data:
            fields.append('last_login = ?')
            values.append(data['last_login'])
        
        if not fields:
            conn.close()
            return jsonify({'error': 'No fields to update'}), 400
        
        values.append(user_id)
        
        c.execute(
            f'UPDATE users SET {", ".join(fields)} WHERE id = ?',
            values
        )
        conn.commit()
        
        # Get updated user
        conn.row_factory = sqlite3.Row
        user = conn.execute(
            'SELECT id, username, email, role, created_at, last_login, is_active FROM users WHERE id = ?',
            (user_id,)
        ).fetchone()
        conn.close()
        
        return jsonify({
            'success': True,
            'data': dict(user)
        })
    except Exception as e:
        logger.error(f"Update user error: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/admin/users/<int:user_id>', methods=['DELETE'])
def api_delete_user(user_id):
    """Delete a user."""
    try:
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        
        # Check if user exists
        existing = c.execute('SELECT id FROM users WHERE id = ?', (user_id,)).fetchone()
        if not existing:
            conn.close()
            return jsonify({'error': 'User not found'}), 404
        
        # Check if this is the last admin
        user = c.execute('SELECT role FROM users WHERE id = ?', (user_id,)).fetchone()
        if user[0] == 'admin':
            admin_count = c.execute('SELECT COUNT(*) FROM users WHERE role = "admin" AND is_active = 1').fetchone()[0]
            if admin_count <= 1:
                conn.close()
                return jsonify({'error': 'Cannot delete the last admin user'}), 400
        
        c.execute('DELETE FROM users WHERE id = ?', (user_id,))
        conn.commit()
        conn.close()
        
        return jsonify({
            'success': True,
            'message': f'User {user_id} deleted'
        })
    except Exception as e:
        logger.error(f"Delete user error: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/admin/roles', methods=['GET'])
def api_get_roles():
    """Get all available roles."""
    try:
        conn = sqlite3.connect(DB_PATH)
        conn.row_factory = sqlite3.Row
        
        roles = conn.execute('''
            SELECT id, name, description, permissions, created_at
            FROM roles
            ORDER BY name
        ''').fetchall()
        conn.close()
        
        # Parse permissions JSON
        result = []
        for role in roles:
            role_dict = dict(role)
            if role_dict['permissions']:
                role_dict['permissions'] = json.loads(role_dict['permissions'])
            result.append(role_dict)
        
        return jsonify({
            'success': True,
            'count': len(result),
            'data': result
        })
    except Exception as e:
        logger.error(f"Get roles error: {e}")
        return jsonify({'error': str(e)}), 500


def serve_static(filename):
    return send_from_directory(FRONTEND_PATH / 'static', filename)

@app.route("/admin-setup.html")
def serve_admin_setup():
    return send_from_directory(FRONTEND_PATH, "admin-setup.html")

@app.route("/docs/<path:filename>")
def serve_docs(filename):
    return send_from_directory(FRONTEND_PATH / "docs", filename)

@app.route("/admin")
def serve_admin():
    return send_from_directory(FRONTEND_PATH / "admin", "index.html")


# ==================== Google Reviews API Endpoints ====================

@app.route('/api/google-reviews/projects', methods=['GET'])
def api_get_google_reviews_projects():
    """Get all configured Google Reviews projects."""
    try:
        from google_reviews_collector import GoogleReviewsConfig
        
        config = GoogleReviewsConfig.load()
        projects = config.get('projects', {})
        
        result = []
        for name, proj_config in projects.items():
            result.append({
                'name': name,
                'developer': proj_config.get('developer', 'Unknown'),
                'search_query': proj_config.get('search_query', ''),
                'keywords': proj_config.get('keywords', []),
                'has_place_id': bool(proj_config.get('google_place_id'))
            })
        
        return jsonify({
            'success': True,
            'count': len(result),
            'data': result
        })
    except Exception as e:
        logger.error(f"Get Google Reviews projects error: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/google-reviews/collect', methods=['POST'])
def api_collect_google_reviews():
    """Collect Google Reviews for a specific project or all projects."""
    data = request.json or {}
    project_name = data.get('project')
    max_reviews = data.get('max_reviews', 50)
    all_projects = data.get('all', False)
    
    try:
        from google_reviews_collector import get_collector
        
        collector = get_collector()
        
        if all_projects:
            result = collector.collect_all_projects(max_per_project=max_reviews)
            return jsonify({
                'success': result['success'],
                'message': f"Collected {result['total_reviews']} reviews",
                'data': result
            })
        elif project_name:
            reviews = collector.collect_project_reviews(project_name, max_reviews=max_reviews)
            stored = collector._store_reviews(reviews)
            return jsonify({
                'success': True,
                'message': f"Collected {len(reviews)} reviews for {project_name}",
                'data': {
                    'project': project_name,
                    'reviews_collected': len(reviews),
                    'reviews_stored': stored,
                    'reviews': reviews[:10]  # Return first 10 for preview
                }
            })
        else:
            return jsonify({'error': 'Specify project name or use all=true'}), 400
    except Exception as e:
        logger.error(f"Collect Google Reviews error: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/google-reviews/stats', methods=['GET'])
def api_get_google_reviews_stats():
    """Get statistics for Google Reviews."""
    project_name = request.args.get('project')
    
    try:
        from google_reviews_collector import get_collector
        
        collector = get_collector()
        stats = collector.get_project_stats(project_name=project_name)
        
        return jsonify({
            'success': True,
            'data': stats
        })
    except Exception as e:
        logger.error(f"Get Google Reviews stats error: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/google-reviews/reviews', methods=['GET'])
def api_get_google_reviews():
    """Get Google Reviews with filters."""
    project_name = request.args.get('project')
    sentiment = request.args.get('sentiment')
    limit = int(request.args.get('limit', 50))
    
    try:
        from google_reviews_collector import get_collector
        
        collector = get_collector()
        reviews = collector.get_recent_reviews(
            project_name=project_name,
            limit=limit,
            sentiment=sentiment
        )
        
        return jsonify({
            'success': True,
            'count': len(reviews),
            'data': reviews
        })
    except Exception as e:
        logger.error(f"Get Google Reviews error: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/google-reviews/projects', methods=['POST'])
def api_add_google_reviews_project():
    """Add a new project to Google Reviews config."""
    data = request.json
    if not data:
        return jsonify({'error': 'Request body required'}), 400
    
    required = ['name', 'search_query', 'developer']
    for field in required:
        if field not in data:
            return jsonify({'error': f'Missing required field: {field}'}), 400
    
    try:
        from google_reviews_collector import GoogleReviewsConfig
        
        config = GoogleReviewsConfig.load()
        name = data['name']
        
        if name in config.get('projects', {}):
            return jsonify({'error': f'Project {name} already exists'}), 400
        
        config.setdefault('projects', {})[name] = {
            'google_place_id': data.get('google_place_id'),
            'search_query': data['search_query'],
            'keywords': data.get('keywords', [name]),
            'developer': data['developer']
        }
        
        GoogleReviewsConfig.save(config)
        
        return jsonify({
            'success': True,
            'message': f'Project {name} added',
            'data': config['projects'][name]
        }), 201
    except Exception as e:
        logger.error(f"Add Google Reviews project error: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/google-reviews/projects/<project_name>', methods=['DELETE'])
def api_delete_google_reviews_project(project_name):
    """Delete a project from Google Reviews config."""
    try:
        from google_reviews_collector import GoogleReviewsConfig
        
        config = GoogleReviewsConfig.load()
        
        if project_name not in config.get('projects', {}):
            return jsonify({'error': f'Project {project_name} not found'}), 404
        
        del config['projects'][project_name]
        GoogleReviewsConfig.save(config)
        
        return jsonify({
            'success': True,
            'message': f'Project {project_name} deleted'
        })
    except Exception as e:
        logger.error(f"Delete Google Reviews project error: {e}")
        return jsonify({'error': str(e)}), 500


# =====================================================
# CRM Profile Enrichment Endpoints
# =====================================================

# Import enrichment module
try:
    from profile_enrichment import ProfileEnrichment
    profile_enrichment = ProfileEnrichment()
except ImportError:
    logger.warning("Profile enrichment module not available")
    profile_enrichment = None


@app.route('/api/enrichment/match', methods=['POST'])
def api_match_mentions():
    """Match unlinked mentions to CRM leads."""
    if not profile_enrichment:
        return jsonify({'error': 'Profile enrichment not available'}), 503
    try:
        result = profile_enrichment.scan_and_match_all()
        return jsonify(result)
    except Exception as e:
        logger.error(f"Match mentions error: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/enrichment/auto', methods=['POST'])
def api_auto_enrich():
    """Auto-enrich all lead profiles."""
    if not profile_enrichment:
        return jsonify({'error': 'Profile enrichment not available'}), 503
    try:
        result = profile_enrichment.auto_enrich()
        return jsonify(result)
    except Exception as e:
        logger.error(f"Auto enrich error: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/enrichment/lead/<lead_id>', methods=['GET'])
def api_get_lead_enrichment(lead_id):
    """Get enrichment data for a specific lead."""
    if not profile_enrichment:
        return jsonify({'error': 'Profile enrichment not available'}), 503
    try:
        result = profile_enrichment.enrich_lead_profile(lead_id)
        return jsonify(result)
    except Exception as e:
        logger.error(f"Get lead enrichment error: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/enrichment/360/<lead_id>', methods=['GET'])
def api_get_customer_360(lead_id):
    """Get 360-degree customer view (CRM + Social)."""
    if not profile_enrichment:
        return jsonify({'error': 'Profile enrichment not available'}), 503
    try:
        result = profile_enrichment.get_customer_360(lead_id)
        return jsonify(result)
    except Exception as e:
        logger.error(f"Get customer 360 error: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/enrichment/mentions/<lead_id>', methods=['GET'])
def api_get_lead_mentions(lead_id):
    """Get all social mentions for a lead."""
    if not profile_enrichment:
        return jsonify({'error': 'Profile enrichment not available'}), 503
    try:
        result = profile_enrichment.get_lead_mentions(lead_id)
        return jsonify(result)
    except Exception as e:
        logger.error(f"Get lead mentions error: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/enrichment/status', methods=['GET'])
def api_enrichment_status():
    """Get enrichment system status."""
    if not profile_enrichment:
        return jsonify({'available': False, 'message': 'Profile enrichment not initialized'})
    
    try:
        # Check database connections
        social_conn = profile_enrichment.get_social_db()
        social_conn.execute('SELECT COUNT(*) FROM mentions').fetchone()
        social_conn.close()
        
        crm_conn = profile_enrichment.get_crm_db()
        crm_conn.execute('SELECT COUNT(*) FROM leads').fetchone()
        crm_conn.close()
        
        return jsonify({
            'available': True,
            'social_db': 'connected',
            'crm_db': 'connected',
            'endpoints': [
                '/api/enrichment/match',
                '/api/enrichment/auto',
                '/api/enrichment/lead/<lead_id>',
                '/api/enrichment/360/<lead_id>',
                '/api/enrichment/mentions/<lead_id>',
                '/api/enrichment/status'
            ]
        })
    except Exception as e:
        return jsonify({'available': False, 'error': str(e)}), 500


# === Zalo OA Collection Endpoints ===

try:
    from zalo_collector import ZaloOACollector, ZaloAuth, ZaloConfig
    ZALO_AVAILABLE = True
except ImportError as e:
    ZALO_AVAILABLE = False
    logger.warning(f"Zalo OA collector not available: {e}")


@app.route('/api/collection/zalo/status', methods=['GET'])
def get_zalo_status():
    """
    Get Zalo OA integration status.
    
    Returns:
        - available: Whether Zalo module is available
        - configured: Whether configuration exists
        - has oa_id: Has OA ID
        - has_access_token: Has access token
        - has_refresh_token: Has refresh token
        - keywords_configured: Number of brand keywords
        - auto_response_enabled: Whether auto-response is enabled
    """
    if not ZALO_AVAILABLE:
        return jsonify({
            'available': False,
            'error': 'Zalo dependencies not installed',
            'hint': 'The zalo_collector module is required'
        })
    
    try:
        status = ZaloConfig.get_status()
        
        # Get last collection info
        last_run = None
        mentions_count = 0
        
        try:
            conn = sqlite3.connect(DB_PATH)
            c = conn.cursor()
            c.execute('''
                SELECT collected_at FROM mentions 
                WHERE platform = 'zalo' 
                ORDER BY collected_at DESC LIMIT 1
            ''')
            row = c.fetchone()
            if row:
                last_run = row[0]
            
            c.execute('''
                SELECT COUNT(*) FROM mentions 
                WHERE platform = 'zalo'
            ''')
            mentions_count = c.fetchone()[0]
            conn.close()
        except:
            pass
        
        status['last_collection'] = last_run
        status['total_mentions'] = mentions_count
        
        return jsonify({
            'available': True,
            **status
        })
    except Exception as e:
        logger.error(f"Zalo status error: {e}")
        return jsonify({
            'available': True,
            'error': str(e)
        })


@app.route('/api/collection/zalo/config', methods=['GET'])
def get_zalo_config():
    """Get current Zalo OA configuration (without sensitive data)."""
    if not ZALO_AVAILABLE:
        return jsonify({'error': 'Zalo dependencies not installed'}), 400
    
    try:
        config = ZaloConfig.load()
        
        if not config:
            return jsonify({
                'configured': False,
                'message': 'No configuration found. Create config/zalo_config.json',
                'setup_instructions': {
                    'step1': 'Create Zalo Official Account at https://oa.zalo.me',
                    'step2': 'Complete OA verification (business documents required)',
                    'step3': 'Go to Settings > API & Webhooks',
                    'step4': 'Generate OA Access Token',
                    'step5': 'Save configuration via POST /api/collection/zalo/config'
                }
            })
        
        # Return safe config (no secrets)
        return jsonify({
            'configured': True,
            'has_oa_id': bool(config.get('oa_id')),
            'has_access_token': bool(config.get('oa_access_token')),
            'has_refresh_token': bool(config.get('refresh_token')),
            'oa_id': config.get('oa_id'),
            'group_ids': config.get('group_ids', []),
            'brand_keywords': config.get('brand_keywords', []),
            'collection': config.get('collection', {
                'message_limit': 100,
                'include_articles': True,
                'include_messages': True,
                'schedule_hours': 6
            }),
            'auto_response': config.get('auto_response', {
                'enabled': False
            }),
            'ready': bool(config.get('oa_id') and config.get('oa_access_token'))
        })
    except Exception as e:
        logger.error(f"Zalo config error: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/collection/zalo/config', methods=['POST'])
def update_zalo_config():
    """
    Update Zalo OA configuration.
    
    Request body:
    {
        "oa_id": "YOUR_OA_ID",
        "oa_access_token": "YOUR_ACCESS_TOKEN",
        "refresh_token": "OPTIONAL_REFRESH_TOKEN",
        "brand_keywords": ["AZVIDI", "Phú Long"],
        "group_ids": [],
        "collection": {
            "message_limit": 100,
            "include_articles": true
        },
        "auto_response": {
            "enabled": false,
            "welcome_message": "Cảm ơn bạn đã liên hệ!"
        }
    }
    """
    if not ZALO_AVAILABLE:
        return jsonify({'error': 'Zalo dependencies not installed'}), 400
    
    data = request.json
    if not data:
        return jsonify({'error': 'Request body required'}), 400
    
    try:
        config = ZaloConfig.load()
        
        # Update fields
        if 'oa_id' in data:
            config['oa_id'] = data['oa_id']
        if 'oa_access_token' in data:
            config['oa_access_token'] = data['oa_access_token']
        if 'refresh_token' in data:
            config['refresh_token'] = data['refresh_token']
        if 'group_ids' in data:
            config['group_ids'] = data['group_ids']
        if 'brand_keywords' in data:
            config['brand_keywords'] = data['brand_keywords']
        if 'collection' in data:
            config['collection'] = {**config.get('collection', {}), **data['collection']}
        if 'auto_response' in data:
            config['auto_response'] = {**config.get('auto_response', {}), **data['auto_response']}
        
        ZaloConfig.save(config)
        
        logger.info(f"Zalo config updated: {list(data.keys())}")
        
        return jsonify({
            'success': True,
            'message': 'Configuration updated',
            'updated_fields': list(data.keys())
        })
    except Exception as e:
        logger.error(f"Error updating Zalo config: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/collection/zalo/keywords', methods=['GET'])
def get_zalo_keywords():
    """Get configured keywords for Zalo OA."""
    if not ZALO_AVAILABLE:
        return jsonify({'error': 'Zalo dependencies not installed'}), 400
    
    try:
        config = ZaloConfig.load()
        return jsonify({
            'success': True,
            'keywords': config.get('brand_keywords', [])
        })
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/api/collection/zalo/keywords', methods=['POST'])
def set_zalo_keywords():
    """
    Set keywords for Zalo OA collection.
    
    Request body:
    {
        "keywords": ["AZVIDI", "Phú Long", "Vạn Xuân"]
    }
    """
    if not ZALO_AVAILABLE:
        return jsonify({'error': 'Zalo dependencies not installed'}), 400
    
    data = request.json
    if not data or 'keywords' not in data:
        return jsonify({'error': 'keywords array is required'}), 400
    
    try:
        config = ZaloConfig.load()
        config['brand_keywords'] = data['keywords']
        ZaloConfig.save(config)
        
        return jsonify({
            'success': True,
            'message': f'{len(data["keywords"])} keywords set for Zalo collection',
            'keywords': data['keywords']
        })
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/api/collection/zalo/run', methods=['POST'])
def run_zalo_collection():
    """
    Trigger a one-time Zalo OA collection run.
    
    Request body (optional):
    {
        "keywords": ["AZVIDI", "Phú Long"],
        "message_limit": 100,
        "include_articles": true,
        "include_messages": true
    }
    """
    if not ZALO_AVAILABLE:
        return jsonify({'error': 'Zalo dependencies not installed'}), 400
    
    data = request.json or {}
    
    try:
        auth = ZaloConfig.create_auth()
        
        if not auth:
            return jsonify({
                'success': False,
                'error': 'Zalo OA not configured',
                'hint': 'Add oa_id and oa_access_token to config/zalo_config.json'
            }), 400
        
        if not auth.oa_access_token:
            return jsonify({
                'success': False,
                'error': 'No access token configured',
                'hint': 'Add oa_access_token to config file'
            }), 400
        
        # Get parameters from request or config
        collection_config = ZaloConfig.get_collection_config()
        
        keywords = data.get('keywords', collection_config['brand_keywords'])
        message_limit = data.get('message_limit', 
                                 collection_config['collection'].get('message_limit', 100))
        include_articles = data.get('include_articles',
                                    collection_config['collection'].get('include_articles', True))
        include_messages = data.get('include_messages',
                                    collection_config['collection'].get('include_messages', True))
        
        if not keywords:
            return jsonify({'error': 'No keywords configured'}), 400
        
        # Create collector and run
        collector = ZaloOACollector(auth)
        
        stats = collector.collect_and_submit(
            brand_keywords=keywords,
            message_limit=message_limit,
            include_articles=include_articles,
            include_messages=include_messages
        )
        
        logger.info(f"Zalo OA collection completed: {stats['total_collected']} mentions")
        
        return jsonify({
            'success': True,
            'total_collected': stats['total_collected'],
            'messages_processed': stats['messages_processed'],
            'articles_processed': stats['articles_processed'],
            'comments_processed': stats['comments_processed'],
            'errors': stats['errors'][:10] if stats['errors'] else []
        })
        
    except Exception as e:
        logger.error(f"Zalo collection error: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/collection/zalo/test', methods=['POST'])
def test_zalo_connection():
    """
    Test Zalo OA API connection without collecting data.
    """
    if not ZALO_AVAILABLE:
        return jsonify({
            'success': False,
            'error': 'Zalo dependencies not installed',
            'hint': 'Ensure zalo_collector.py is in the backend directory'
        }), 400
    
    try:
        auth = ZaloConfig.create_auth()
        
        if not auth:
            return jsonify({
                'success': False,
                'error': 'Zalo OA not configured',
                'hint': 'Create config file at config/zalo_config.json'
            }), 400
        
        if not auth.oa_access_token:
            return jsonify({
                'success': False,
                'error': 'No access token configured',
                'hint': 'Add oa_access_token to config file'
            }), 400
        
        # Validate config
        config = ZaloConfig.load()
        
        return jsonify({
            'success': True,
            'message': 'Zalo OA configuration valid',
            'config': {
                'has_oa_id': bool(config.get('oa_id')),
                'has_access_token': bool(config.get('oa_access_token')),
                'has_refresh_token': bool(config.get('refresh_token')),
                'oa_id': config.get('oa_id'),
                'keywords_count': len(config.get('brand_keywords', [])),
                'groups_count': len(config.get('group_ids', [])),
                'collection': config.get('collection', {}),
                'auto_response_enabled': config.get('auto_response', {}).get('enabled', False)
            }
        })
        
    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500


@app.route('/api/collection/zalo/messages', methods=['GET'])
def get_zalo_messages():
    """
    Get recent messages from Zalo OA.
    
    Query params:
    - limit: Maximum messages (default: 50)
    """
    if not ZALO_AVAILABLE:
        return jsonify({'error': 'Zalo dependencies not installed'}), 400
    
    limit = int(request.args.get('limit', 50))
    
    try:
        auth = ZaloConfig.create_auth()
        
        if not auth or not auth.oa_access_token:
            return jsonify({'error': 'Zalo OA not configured'}), 400
        
        collector = ZaloOACollector(auth)
        messages = collector.get_recent_messages(count=limit)
        
        return jsonify({
            'success': True,
            'count': len(messages),
            'messages': messages
        })
        
    except Exception as e:
        logger.error(f"Zalo messages error: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/collection/zalo/articles', methods=['GET'])
def get_zalo_articles():
    """
    Get articles from Zalo OA.
    
    Query params:
    - limit: Maximum articles (default: 20)
    """
    if not ZALO_AVAILABLE:
        return jsonify({'error': 'Zalo dependencies not installed'}), 400
    
    limit = int(request.args.get('limit', 20))
    
    try:
        auth = ZaloConfig.create_auth()
        
        if not auth or not auth.oa_access_token:
            return jsonify({'error': 'Zalo OA not configured'}), 400
        
        collector = ZaloOACollector(auth)
        articles = collector.get_articles(count=limit)
        
        return jsonify({
            'success': True,
            'count': len(articles),
            'articles': articles
        })
        
    except Exception as e:
        logger.error(f"Zalo articles error: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/collection/zalo/user/<user_id>', methods=['GET'])
def get_zalo_user_info(user_id):
    """
    Get Zalo user profile information.
    
    Path params:
    - user_id: Zalo user ID
    """
    if not ZALO_AVAILABLE:
        return jsonify({'error': 'Zalo dependencies not installed'}), 400
    
    try:
        auth = ZaloConfig.create_auth()
        
        if not auth or not auth.oa_access_token:
            return jsonify({'error': 'Zalo OA not configured'}), 400
        
        collector = ZaloOACollector(auth)
        user_info = collector.get_user_info(user_id)
        
        if user_info:
            return jsonify({
                'success': True,
                'user': user_info
            })
        else:
            return jsonify({'error': 'User not found'}), 404
        
    except Exception as e:
        logger.error(f"Zalo user info error: {e}")
        return jsonify({'error': str(e)}), 500


# ============================================
# AI-Assisted Response Management Endpoints
# Phase 2 Feature: AZV-62
# ============================================

# Import response generator
try:
    from response_generator import (
        generate_responses, 
        analyze_mention_context, 
        get_response_generator,
        ResponseTone,
        ResponseCategory
    )
    RESPONSE_GENERATOR_AVAILABLE = True
    logger.info("Response generator module loaded successfully")
except ImportError as e:
    logger.warning(f"Response generator not available: {e}")
    RESPONSE_GENERATOR_AVAILABLE = False


@app.route('/api/responses/generate', methods=['POST'])
def generate_ai_responses():
    """
    Generate AI-assisted response suggestions for a mention.
    
    Request body:
    {
        "text": "Mention text to analyze",
        "platform": "facebook|zalo|tiktok|youtube", (optional, default: facebook)
        "tone": "professional|friendly|empathetic|enthusiastic|neutral", (optional)
        "category": "inquiry|complaint|praise|comparison|progress|commercial|general" (optional)
    }
    
    Returns:
    {
        "suggestions": [...],
        "context": {...},
        "follow_up": "...",
        "tone_options": [...],
        "category_options": [...]
    }
    """
    if not RESPONSE_GENERATOR_AVAILABLE:
        return jsonify({
            'error': 'Response generator not available',
            'hint': 'Ensure response_generator.py is in the backend directory'
        }), 400
    
    data = request.get_json()
    
    if not data:
        return jsonify({'error': 'No data provided'}), 400
    
    text = data.get('text', '')
    platform = data.get('platform', 'facebook')
    tone = data.get('tone')
    category = data.get('category')
    
    if not text:
        return jsonify({'error': 'Text is required'}), 400
    
    # Validate platform
    valid_platforms = ['facebook', 'zalo', 'tiktok', 'youtube', 'google']
    if platform not in valid_platforms:
        platform = 'facebook'
    
    try:
        result = generate_responses(text, platform, tone, category)
        
        logger.info(f"Generated {len(result['suggestions'])} responses for mention (platform: {platform})")
        
        return jsonify({
            'success': True,
            **result
        })
        
    except Exception as e:
        logger.error(f"Response generation error: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/responses/analyze', methods=['POST'])
def analyze_mention():
    """
    Analyze mention context without generating responses.
    
    Request body:
    {
        "text": "Mention text to analyze",
        "platform": "facebook|zalo|tiktok|youtube" (optional)
    }
    
    Returns sentiment, intent, entities, and suggested response tone/category.
    """
    if not RESPONSE_GENERATOR_AVAILABLE:
        return jsonify({
            'error': 'Response generator not available'
        }), 400
    
    data = request.get_json()
    
    if not data:
        return jsonify({'error': 'No data provided'}), 400
    
    text = data.get('text', '')
    platform = data.get('platform', 'facebook')
    
    if not text:
        return jsonify({'error': 'Text is required'}), 400
    
    try:
        result = analyze_mention_context(text, platform)
        
        return jsonify({
            'success': True,
            **result
        })
        
    except Exception as e:
        logger.error(f"Context analysis error: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/responses/drafts', methods=['GET'])
def get_response_drafts():
    """
    Get saved response drafts.
    
    Query params:
    - mention_id: Filter by mention ID (optional)
    - status: Filter by status (optional)
    - limit: Maximum drafts to return (default: 50)
    """
    mention_id = request.args.get('mention_id')
    status = request.args.get('status')
    limit = int(request.args.get('limit', 50))
    
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    c = conn.cursor()
    
    query = '''
        SELECT rd.*, m.content as mention_content, m.platform, m.author
        FROM response_drafts rd
        LEFT JOIN mentions m ON rd.mention_id = m.id
        WHERE 1=1
    '''
    params = []
    
    if mention_id:
        query += ' AND rd.mention_id = ?'
        params.append(mention_id)
    
    if status:
        query += ' AND rd.status = ?'
        params.append(status)
    
    query += ' ORDER BY rd.created_at DESC LIMIT ?'
    params.append(limit)
    
    c.execute(query, params)
    rows = c.fetchall()
    conn.close()
    
    drafts = [dict(row) for row in rows]
    
    return jsonify({
        'success': True,
        'count': len(drafts),
        'drafts': drafts
    })


@app.route('/api/responses/drafts', methods=['POST'])
def save_response_draft():
    """
    Save a response draft.
    
    Request body:
    {
        "mention_id": "Mention ID (optional)",
        "response_text": "Response text content",
        "tone": "Response tone",
        "category": "Response category",
        "generated_by_ai": true/false,
        "metadata": {...} (optional)
    }
    """
    data = request.get_json()
    
    if not data:
        return jsonify({'error': 'No data provided'}), 400
    
    response_text = data.get('response_text')
    
    if not response_text:
        return jsonify({'error': 'Response text is required'}), 400
    
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    
    # Ensure table exists
    c.execute('''
        CREATE TABLE IF NOT EXISTS response_drafts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            mention_id INTEGER,
            response_text TEXT NOT NULL,
            tone TEXT,
            category TEXT,
            status TEXT DEFAULT 'draft',
            generated_by_ai INTEGER DEFAULT 0,
            edited_by TEXT,
            metadata TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            sent_at TIMESTAMP,
            FOREIGN KEY (mention_id) REFERENCES mentions(id)
        )
    ''')
    conn.commit()
    
    c.execute('''
        INSERT INTO response_drafts 
        (mention_id, response_text, tone, category, generated_by_ai, metadata)
        VALUES (?, ?, ?, ?, ?, ?)
    ''', (
        data.get('mention_id'),
        response_text,
        data.get('tone'),
        data.get('category'),
        1 if data.get('generated_by_ai') else 0,
        json.dumps(data.get('metadata')) if data.get('metadata') else None
    ))
    
    draft_id = c.lastrowid
    conn.commit()
    conn.close()
    
    return jsonify({
        'success': True,
        'draft_id': draft_id,
        'message': 'Draft saved successfully'
    })


@app.route('/api/responses/drafts/<int:draft_id>', methods=['PATCH'])
def update_response_draft(draft_id):
    """
    Update a response draft.
    
    Request body:
    {
        "response_text": "Updated text",
        "status": "draft|approved|sent|rejected",
        "edited_by": "User name"
    }
    """
    data = request.get_json()
    
    if not data:
        return jsonify({'error': 'No data provided'}), 400
    
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    
    # Check if draft exists
    c.execute('SELECT id FROM response_drafts WHERE id = ?', (draft_id,))
    if not c.fetchone():
        conn.close()
        return jsonify({'error': 'Draft not found'}), 404
    
    # Build update query
    updates = []
    params = []
    
    if 'response_text' in data:
        updates.append('response_text = ?')
        params.append(data['response_text'])
    
    if 'status' in data:
        updates.append('status = ?')
        params.append(data['status'])
        
        if data['status'] == 'sent':
            updates.append('sent_at = CURRENT_TIMESTAMP')
    
    if 'edited_by' in data:
        updates.append('edited_by = ?')
        params.append(data['edited_by'])
    
    if updates:
        updates.append('updated_at = CURRENT_TIMESTAMP')
        params.append(draft_id)
        
        c.execute(f'''
            UPDATE response_drafts
            SET {', '.join(updates)}
            WHERE id = ?
        ''', params)
        conn.commit()
    
    conn.close()
    
    return jsonify({
        'success': True,
        'message': 'Draft updated successfully'
    })


@app.route('/api/responses/drafts/<int:draft_id>', methods=['DELETE'])
def delete_response_draft(draft_id):
    """Delete a response draft."""
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    
    c.execute('DELETE FROM response_drafts WHERE id = ?', (draft_id,))
    
    if c.rowcount == 0:
        conn.close()
        return jsonify({'error': 'Draft not found'}), 404
    
    conn.commit()
    conn.close()
    
    return jsonify({
        'success': True,
        'message': 'Draft deleted successfully'
    })


@app.route('/api/responses/templates', methods=['GET'])
def get_response_templates():
    """
    Get predefined response templates for each category.
    
    Returns templates organized by category and tone.
    """
    if not RESPONSE_GENERATOR_AVAILABLE:
        return jsonify({'error': 'Response generator not available'}), 400
    
    from response_generator import ResponseTemplateLibrary, ResponseTone, ResponseCategory
    
    template_lib = ResponseTemplateLibrary()
    
    # Get template counts by category and tone
    templates_summary = {}
    for category in ResponseCategory:
        cat_templates = template_lib.templates.get(category, {})
        templates_summary[category.value] = {
            'tones_available': [t.value for t in cat_templates.keys()],
            'template_count': sum(len(t) for t in cat_templates.values())
        }
    
    return jsonify({
        'success': True,
        'categories': [c.value for c in ResponseCategory],
        'tones': [t.value for t in ResponseTone],
        'templates_summary': templates_summary,
        'brand_info': {
            'name': template_lib.brand_name,
            'hotline': template_lib.default_brand['hotline'],
            'email': template_lib.default_brand['email']
        },
        'projects': list(template_lib.project_info.keys())
    })


@app.route('/api/responses/history', methods=['GET'])
def get_response_history():
    """
    Get response history with analytics.
    
    Query params:
    - days: Number of days to look back (default: 30)
    - group_by: Group by 'day', 'category', or 'tone' (default: day)
    """
    days = int(request.args.get('days', 30))
    group_by = request.args.get('group_by', 'day')
    
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    
    # Check if response_drafts table exists
    c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='response_drafts'")
    if not c.fetchone():
        conn.close()
        return jsonify({
            'success': True,
            'history': [],
            'message': 'No response history yet'
        })
    
    if group_by == 'day':
        c.execute('''
            SELECT DATE(created_at) as date, 
                   COUNT(*) as total,
                   SUM(CASE WHEN status = 'sent' THEN 1 ELSE 0 END) as sent_count,
                   SUM(CASE WHEN generated_by_ai = 1 THEN 1 ELSE 0 END) as ai_count
            FROM response_drafts
            WHERE created_at >= DATE('now', ?)
            GROUP BY DATE(created_at)
            ORDER BY date DESC
        ''', (f'-{days} days',))
        
        history = [dict(row) for row in c.fetchall()]
        
    elif group_by == 'category':
        c.execute('''
            SELECT category,
                   COUNT(*) as total,
                   SUM(CASE WHEN status = 'sent' THEN 1 ELSE 0 END) as sent_count
            FROM response_drafts
            WHERE created_at >= DATE('now', ?)
            GROUP BY category
            ORDER BY total DESC
        ''', (f'-{days} days',))
        
        history = [dict(row) for row in c.fetchall()]
        
    elif group_by == 'tone':
        c.execute('''
            SELECT tone,
                   COUNT(*) as total,
                   SUM(CASE WHEN status = 'sent' THEN 1 ELSE 0 END) as sent_count
            FROM response_drafts
            WHERE created_at >= DATE('now', ?)
            GROUP BY tone
            ORDER BY total DESC
        ''', (f'-{days} days',))
        
        history = [dict(row) for row in c.fetchall()]
    
    else:
        history = []
    
    # Get overall stats
    c.execute('''
        SELECT COUNT(*) as total_drafts,
               SUM(CASE WHEN status = 'sent' THEN 1 ELSE 0 END) as total_sent,
               SUM(CASE WHEN generated_by_ai = 1 THEN 1 ELSE 0 END) as total_ai_generated
        FROM response_drafts
        WHERE created_at >= DATE('now', ?)
    ''', (f'-{days} days',))
    
    stats = dict(c.fetchone())
    conn.close()
    
    return jsonify({
        'success': True,
        'period_days': days,
        'group_by': group_by,
        'history': history,
        'stats': stats
    })


# =============================================================================
# COMPETITOR BENCHMARKING API
# =============================================================================

@app.route('/api/benchmark/sov', methods=['GET'])
def get_benchmark_sov():
    """
    Get Share of Voice (SoV) data for brands.
    
    Query params:
    - days: Time period in days (default: 30)
    - entities: Comma-separated list of entities to include (optional)
    - group_by_type: Whether to group by entity type (default: true)
    """
    try:
        from competitor_benchmark import calculate_share_of_voice
        
        days = request.args.get('days', 30, type=int)
        entities = request.args.get('entities', '')
        group_by_type = request.args.get('group_by_type', 'true').lower() == 'true'
        
        entity_list = [e.strip() for e in entities.split(',')] if entities else None
        
        sov_data = calculate_share_of_voice(
            entities=entity_list,
            days=days,
            group_by_type=group_by_type
        )
        
        return jsonify(sov_data)
    except Exception as e:
        logger.error(f"SoV API error: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/benchmark/sentiment', methods=['GET'])
def get_benchmark_sentiment():
    """
    Get sentiment comparison across brands.
    
    Query params:
    - days: Time period in days (default: 30)
    - entities: Comma-separated list of entities (optional)
    - include_trends: Include daily sentiment trends (default: true)
    """
    try:
        from competitor_benchmark import compare_sentiment
        
        days = request.args.get('days', 30, type=int)
        entities = request.args.get('entities', '')
        include_trends = request.args.get('include_trends', 'true').lower() == 'true'
        
        entity_list = [e.strip() for e in entities.split(',')] if entities else None
        
        sentiment_data = compare_sentiment(
            entities=entity_list,
            days=days,
            include_trends=include_trends
        )
        
        return jsonify(sentiment_data)
    except Exception as e:
        logger.error(f"Sentiment benchmark API error: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/benchmark/health', methods=['GET'])
def get_benchmark_health():
    """
    Get brand health benchmark scores.
    
    Query params:
    - days: Time period in days (default: 7)
    - entity: Single entity name (optional)
    """
    try:
        from analytics import calculate_brand_health_score, get_all_brands_health
        from competitor_benchmark import get_sentiment_benchmark
        
        days = request.args.get('days', 7, type=int)
        entity = request.args.get('entity', '')
        
        if entity:
            # Get single entity health
            health = calculate_brand_health_score(entity, days)
            benchmark = get_sentiment_benchmark(entity, None, days)
            
            return jsonify({
                'entity': entity,
                'health': health,
                'benchmark': benchmark
            })
        else:
            # Get all brands health
            health_scores = get_all_brands_health(days)
            
            return jsonify({
                'period_days': days,
                'brands': health_scores,
                'generated_at': datetime.now().isoformat()
            })
    except Exception as e:
        logger.error(f"Health benchmark API error: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/benchmark/report', methods=['GET', 'POST'])
def generate_benchmark_report():
    """
    Generate monthly benchmark report.
    
    GET params:
    - month: Month to report (default: last month)
    - year: Year to report (default: current year)
    - format: 'json', 'pdf', or 'excel' (default: json)
    
    POST body:
    {
        "month": 3,
        "year": 2026,
        "entities": ["Entity1", "Entity2"],
        "include_history": true
    }
    """
    try:
        from competitor_benchmark import generate_monthly_benchmark_report, export_benchmark_report
        
        if request.method == 'POST':
            data = request.json
            month = data.get('month')
            year = data.get('year')
            entities = data.get('entities')
            include_history = data.get('include_history', True)
            format_type = data.get('format', 'json')
            
            if format_type != 'json':
                # Export to file
                file_path = export_benchmark_report(
                    report_type='custom',
                    month=month,
                    year=year,
                    format=format_type
                )
                return jsonify({
                    'success': True,
                    'file_path': file_path,
                    'format': format_type
                })
            
            # Generate JSON report
            report = generate_monthly_benchmark_report(
                month=month,
                year=year,
                entities=entities,
                include_history=include_history
            )
            
            return jsonify(report)
        
        # GET request
        month = request.args.get('month', type=int)
        year = request.args.get('year', type=int)
        format_type = request.args.get('format', 'json')
        
        if format_type != 'json':
            file_path = export_benchmark_report(
                report_type='monthly',
                month=month,
                year=year,
                format=format_type
            )
            return jsonify({
                'success': True,
                'file_path': file_path,
                'format': format_type
            })
        
        report = generate_monthly_benchmark_report(month=month, year=year)
        
        return jsonify(report)
    except Exception as e:
        logger.error(f"Benchmark report API error: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/benchmark/history', methods=['GET'])
def get_benchmark_history():
    """
    Get historical benchmark reports.
    
    Query params:
    - limit: Maximum number of reports (default: 20)
    """
    try:
        from competitor_benchmark import get_benchmark_report_history, get_historical_benchmark
        
        limit = request.args.get('limit', 20, type=int)
        month = request.args.get('month', type=int)
        year = request.args.get('year', type=int)
        
        if month and year:
            # Get specific historical benchmark
            historical = get_historical_benchmark(month, year)
            return jsonify({
                'month': month,
                'year': year,
                'data': historical
            })
        
        # Get report history
        history = get_benchmark_report_history(limit)
        
        return jsonify({
            'count': len(history),
            'reports': history
        })
    except Exception as e:
        logger.error(f"Benchmark history API error: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/benchmark/schedule', methods=['POST'])
def schedule_benchmark_report():
    """
    Schedule monthly benchmark report generation.
    
    POST body:
    {
        "email_recipients": ["team@azvidi.com"],
        "day_of_month": 1,
        "hour": 8
    }
    """
    try:
        from competitor_benchmark import schedule_monthly_benchmark_report
        
        data = request.json
        email_recipients = data.get('email_recipients', [])
        day_of_month = data.get('day_of_month', 1)
        hour = data.get('hour', 8)
        
        report = schedule_monthly_benchmark_report(
            email_recipients=email_recipients,
            day_of_month=day_of_month,
            hour=hour
        )
        
        return jsonify({
            'success': True,
            'scheduled_report': report
        })
    except Exception as e:
        logger.error(f"Schedule benchmark API error: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/benchmark/trends', methods=['GET'])
def get_benchmark_trends():
    """
    Get Share of Voice trends over time.
    
    Query params:
    - entity: Entity name (required)
    - weeks: Number of weeks (default: 12)
    """
    try:
        from competitor_benchmark import calculate_sov_trend
        
        entity = request.args.get('entity', '')
        weeks = request.args.get('weeks', 12, type=int)
        
        if not entity:
            return jsonify({'error': 'entity parameter required'}), 400
        
        trends = calculate_sov_trend(entity, weeks)
        
        return jsonify({
            'entity': entity,
            'weeks': weeks,
            'trends': trends
        })
    except Exception as e:
        logger.error(f"Benchmark trends API error: {e}")
        return jsonify({'error': str(e)}), 500


# === Market Trend Prediction Endpoints ===

try:
    from trend_prediction import (
        init_prediction_tables, track_topic_frequency, detect_emerging_topics,
        get_emerging_topics, analyze_buyer_concerns, get_buyer_concerns_summary,
        predict_topic_growth, get_trend_predictions, generate_trend_report,
        get_trend_alerts, acknowledge_trend_alert, get_topic_momentum
    )
    TREND_PREDICTION_AVAILABLE = True
except ImportError as e:
    TREND_PREDICTION_AVAILABLE = False
    logger.warning(f"Trend prediction not available: {e}")


@app.route('/api/trends/init', methods=['POST'])
def init_trend_tables():
    """
    Initialize trend prediction database tables.
    """
    if not TREND_PREDICTION_AVAILABLE:
        return jsonify({'error': 'Trend prediction module not available'}), 400
    
    try:
        init_prediction_tables()
        return jsonify({
            'success': True,
            'message': 'Trend prediction tables initialized'
        })
    except Exception as e:
        logger.error(f"Error initializing trend tables: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/trends/track', methods=['POST'])
def track_trends():
    """
    Track topic frequency from mentions.
    
    Request body (optional):
    {
        "days": 30
    }
    """
    if not TREND_PREDICTION_AVAILABLE:
        return jsonify({'error': 'Trend prediction module not available'}), 400
    
    data = request.json or {}
    days = data.get('days', 30)
    
    try:
        result = track_topic_frequency(days=days)
        return jsonify({
            'success': True,
            'topics_recorded': result.get('topics_recorded', 0),
            'dates_processed': result.get('dates_processed', 0)
        })
    except Exception as e:
        logger.error(f"Error tracking trends: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/trends/emerging', methods=['GET'])
def list_emerging_topics():
    """
    Get emerging topics (rising but not yet mainstream).
    
    Query params:
    - min_velocity: Minimum velocity threshold (default: 0.15)
    - min_mentions: Minimum mention count (default: 3)
    - days: Days to analyze (default: 14)
    - status: Filter by status ('emerging', 'peaked', 'declining')
    - limit: Maximum results (default: 20)
    """
    if not TREND_PREDICTION_AVAILABLE:
        return jsonify({'error': 'Trend prediction module not available'}), 400
    
    min_velocity = request.args.get('min_velocity', 0.15, type=float)
    min_mentions = request.args.get('min_mentions', 3, type=int)
    days = request.args.get('days', 14, type=int)
    status = request.args.get('status')
    limit = request.args.get('limit', 20, type=int)
    
    try:
        if status:
            # Get from database
            topics = get_emerging_topics(status=status, limit=limit)
        else:
            # Detect fresh
            topics = detect_emerging_topics(
                min_velocity=min_velocity,
                min_mentions=min_mentions,
                days=days
            )
        
        return jsonify({
            'success': True,
            'count': len(topics),
            'topics': topics[:limit],
            'detection_criteria': {
                'min_velocity': min_velocity,
                'min_mentions': min_mentions,
                'days_analyzed': days
            }
        })
    except Exception as e:
        logger.error(f"Error detecting emerging topics: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/trends/concerns', methods=['GET', 'POST'])
def analyze_concerns():
    """
    Analyze buyer concerns from mentions.
    
    GET: Get concerns summary
    POST: Run fresh analysis
    
    Query params (GET):
    - days: Time period (default: 30)
    - severity: Filter by severity ('high', 'medium', 'low')
    """
    if not TREND_PREDICTION_AVAILABLE:
        return jsonify({'error': 'Trend prediction module not available'}), 400
    
    days = request.args.get('days', 30, type=int)
    severity = request.args.get('severity')
    
    try:
        if request.method == 'POST':
            result = analyze_buyer_concerns(days=days)
            return jsonify({
                'success': True,
                'total_mentions_analyzed': result.get('total_mentions_analyzed', 0),
                'concerns_detected': result.get('concerns_detected', 0),
                'by_type': result.get('by_type', {})
            })
        else:
            result = get_buyer_concerns_summary(days=days, severity=severity)
            return jsonify({
                'success': True,
                'period_days': days,
                'concerns': result.get('concerns', [])
            })
    except Exception as e:
        logger.error(f"Error analyzing concerns: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/trends/predict/<topic>', methods=['GET'])
def predict_topic(topic):
    """
    Predict future frequency for a topic.
    
    Path params:
    - topic: URL-encoded topic name
    
    Query params:
    - horizon: Prediction horizon in days (default: 30)
    """
    if not TREND_PREDICTION_AVAILABLE:
        return jsonify({'error': 'Trend prediction module not available'}), 400
    
    horizon = request.args.get('horizon', 30, type=int)
    
    try:
        # Decode topic from URL
        from urllib.parse import unquote
        topic_decoded = unquote(topic)
        
        prediction = predict_topic_growth(topic_decoded, horizon_days=horizon)
        return jsonify({
            'success': True,
            'prediction': prediction
        })
    except Exception as e:
        logger.error(f"Error predicting topic: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/trends/momentum/<topic>', methods=['GET'])
def get_topic_momentum_api(topic):
    """
    Get momentum metrics for a topic.
    
    Path params:
    - topic: URL-encoded topic name
    
    Query params:
    - days: Days to analyze (default: 7)
    """
    if not TREND_PREDICTION_AVAILABLE:
        return jsonify({'error': 'Trend prediction module not available'}), 400
    
    days = request.args.get('days', 7, type=int)
    
    try:
        from urllib.parse import unquote
        topic_decoded = unquote(topic)
        
        momentum = get_topic_momentum(topic_decoded, days=days)
        return jsonify({
            'success': True,
            'momentum': momentum
        })
    except Exception as e:
        logger.error(f"Error getting momentum: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/trends/predictions', methods=['GET'])
def list_predictions():
    """
    Get recent trend predictions.
    
    Query params:
    - limit: Maximum results (default: 20)
    """
    if not TREND_PREDICTION_AVAILABLE:
        return jsonify({'error': 'Trend prediction module not available'}), 400
    
    limit = request.args.get('limit', 20, type=int)
    
    try:
        predictions = get_trend_predictions(limit=limit)
        return jsonify({
            'success': True,
            'count': len(predictions),
            'predictions': predictions
        })
    except Exception as e:
        logger.error(f"Error getting predictions: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/trends/report', methods=['POST'])
def create_trend_report():
    """
    Generate comprehensive market trend prediction report.
    
    Combines:
    - Emerging topics detection
    - Buyer concerns analysis
    - Topic predictions
    - Market trend score
    
    Request body (optional):
    {
        "days": 30
    }
    """
    if not TREND_PREDICTION_AVAILABLE:
        return jsonify({'error': 'Trend prediction module not available'}), 400
    
    data = request.json or {}
    days = data.get('days', 30)
    
    try:
        report = generate_trend_report(days=days)
        return jsonify({
            'success': True,
            'report': report
        })
    except Exception as e:
        logger.error(f"Error generating trend report: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/trends/alerts', methods=['GET'])
def list_trend_alerts():
    """
    Get trend alerts.
    
    Query params:
    - status: Filter by status ('new', 'acknowledged', default: 'new')
    - limit: Maximum results (default: 50)
    """
    if not TREND_PREDICTION_AVAILABLE:
        return jsonify({'error': 'Trend prediction module not available'}), 400
    
    status = request.args.get('status', 'new')
    limit = request.args.get('limit', 50, type=int)
    
    try:
        alerts = get_trend_alerts(status=status, limit=limit)
        return jsonify({
            'success': True,
            'count': len(alerts),
            'alerts': alerts
        })
    except Exception as e:
        logger.error(f"Error getting trend alerts: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/trends/alerts/<int:alert_id>/acknowledge', methods=['POST'])
def ack_trend_alert(alert_id):
    """
    Acknowledge a trend alert.
    
    Path params:
    - alert_id: Alert ID
    
    Request body (optional):
    {
        "acknowledged_by": "username"
    }
    """
    if not TREND_PREDICTION_AVAILABLE:
        return jsonify({'error': 'Trend prediction module not available'}), 400
    
    data = request.json or {}
    acknowledged_by = data.get('acknowledged_by', 'system')
    
    try:
        result = acknowledge_trend_alert(alert_id, acknowledged_by)
        return jsonify({
            'success': True,
            **result
        })
    except Exception as e:
        logger.error(f"Error acknowledging alert: {e}")
        return jsonify({'error': str(e)}), 500


# =====================================================================
# CRISIS ALERT SYSTEM API
# =====================================================================

try:
    from crisis_alert import CrisisAlertSystem, CrisisLevel, CrisisCategory, create_default_crisis_rules
    CRISIS_AVAILABLE = True
except ImportError:
    CRISIS_AVAILABLE = False

if CRISIS_AVAILABLE:
    crisis_system = CrisisAlertSystem()
else:
    crisis_system = None


@app.route('/api/crisis/status', methods=['GET'])
def get_crisis_status():
    """Get crisis system status and configuration."""
    try:
        if not CRISIS_AVAILABLE:
            return jsonify({
                'available': False,
                'error': 'Crisis alert module not available'
            }), 503
        
        # Get active incidents count
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        
        c.execute("SELECT COUNT(*) FROM crisis_incidents WHERE status = 'active'")
        active_count = c.fetchone()[0]
        
        c.execute("""
            SELECT COUNT(*) FROM crisis_incidents 
            WHERE status = 'active' AND severity IN ('critical', 'emergency')
        """)
        critical_count = c.fetchone()[0]
        
        c.execute("""
            SELECT COUNT(*) FROM crisis_keyword_hits 
            WHERE detected_at >= datetime('now', '-24 hours')
        """)
        keywords_24h = c.fetchone()[0]
        
        conn.close()
        
        return jsonify({
            'available': True,
            'active_incidents': active_count,
            'critical_incidents': critical_count,
            'keywords_detected_24h': keywords_24h,
            'notification_channels': ['email', 'telegram', 'slack', 'zalo'],
            'crisis_levels': [level.value for level in CrisisLevel],
            'crisis_categories': [cat.value for cat in CrisisCategory]
        })
    except Exception as e:
        logger.error(f"Error getting crisis status: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/crisis/scan', methods=['POST'])
def run_crisis_scan():
    """Run crisis scan for recent mentions."""
    try:
        if not CRISIS_AVAILABLE:
            return jsonify({'error': 'Crisis alert module not available'}), 503
        
        data = request.get_json() or {}
        hours = data.get('hours', 24)
        
        results = crisis_system.run_crisis_scan(hours=hours)
        
        return jsonify({
            'success': True,
            'scan_results': results
        })
    except Exception as e:
        logger.error(f"Error running crisis scan: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/crisis/incidents', methods=['GET'])
def get_crisis_incidents():
    """Get crisis incidents."""
    try:
        if not CRISIS_AVAILABLE:
            return jsonify({'error': 'Crisis alert module not available'}), 503
        
        status = request.args.get('status', 'active')
        brand = request.args.get('brand')
        severity = request.args.get('severity')
        limit = int(request.args.get('limit', 50))
        
        incidents = crisis_system.get_crisis_incidents(
            status=status, 
            brand=brand, 
            severity=severity, 
            limit=limit
        )
        
        return jsonify({
            'success': True,
            'count': len(incidents),
            'incidents': incidents
        })
    except Exception as e:
        logger.error(f"Error getting crisis incidents: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/crisis/incidents/<int:incident_id>', methods=['GET'])
def get_crisis_incident(incident_id):
    """Get a specific crisis incident."""
    try:
        if not CRISIS_AVAILABLE:
            return jsonify({'error': 'Crisis alert module not available'}), 503
        
        incident = crisis_system.get_incident(incident_id)
        
        if not incident:
            return jsonify({'error': 'Incident not found'}), 404
        
        return jsonify({
            'success': True,
            'incident': incident
        })
    except Exception as e:
        logger.error(f"Error getting crisis incident: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/crisis/incidents/<int:incident_id>', methods=['PATCH'])
def update_crisis_incident(incident_id):
    """Update a crisis incident (assign, update status, etc.)."""
    try:
        if not CRISIS_AVAILABLE:
            return jsonify({'error': 'Crisis alert module not available'}), 503
        
        data = request.get_json()
        if not data:
            return jsonify({'error': 'No update data provided'}), 400
        
        incident = crisis_system.update_incident(incident_id, data)
        
        if not incident:
            return jsonify({'error': 'Incident not found'}), 404
        
        return jsonify({
            'success': True,
            'incident': incident
        })
    except Exception as e:
        logger.error(f"Error updating crisis incident: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/crisis/incidents/<int:incident_id>/resolve', methods=['POST'])
def resolve_crisis_incident(incident_id):
    """Resolve a crisis incident."""
    try:
        if not CRISIS_AVAILABLE:
            return jsonify({'error': 'Crisis alert module not available'}), 503
        
        data = request.get_json() or {}
        notes = data.get('notes', '')
        resolved_by = data.get('resolved_by', 'system')
        
        incident = crisis_system.resolve_incident(incident_id, notes, resolved_by)
        
        if not incident:
            return jsonify({'error': 'Incident not found'}), 404
        
        return jsonify({
            'success': True,
            'incident': incident,
            'message': 'Incident resolved successfully'
        })
    except Exception as e:
        logger.error(f"Error resolving crisis incident: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/crisis/incidents/<int:incident_id>/alert', methods=['POST'])
def trigger_crisis_alert(incident_id):
    """Trigger crisis alert for an incident."""
    try:
        if not CRISIS_AVAILABLE:
            return jsonify({'error': 'Crisis alert module not available'}), 503
        
        incident = crisis_system.get_incident(incident_id)
        if not incident:
            return jsonify({'error': 'Incident not found'}), 404
        
        data = request.get_json() or {}
        channels = data.get('channels')  # Optional override
        
        results = crisis_system.trigger_crisis_alert(incident, channels)
        
        return jsonify({
            'success': True,
            'incident_id': incident_id,
            'alert_results': results
        })
    except Exception as e:
        logger.error(f"Error triggering crisis alert: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/crisis/keywords', methods=['GET'])
def get_crisis_keywords():
    """Get all crisis keywords configuration."""
    try:
        from crisis_alert import CRISIS_KEYWORDS
        
        keywords = []
        for kw in CRISIS_KEYWORDS:
            keywords.append({
                'keyword': kw.keyword,
                'category': kw.category.value,
                'weight': kw.severity_weight,
                'variations': kw.variations
            })
        
        return jsonify({
            'success': True,
            'count': len(keywords),
            'keywords': keywords
        })
    except Exception as e:
        logger.error(f"Error getting crisis keywords: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/crisis/keywords/test', methods=['POST'])
def test_crisis_keywords():
    """Test crisis detection on sample text."""
    try:
        if not CRISIS_AVAILABLE:
            return jsonify({'error': 'Crisis alert module not available'}), 503
        
        data = request.get_json()
        if not data or 'text' not in data:
            return jsonify({'error': 'Text is required'}), 400
        
        text = data['text']
        matches = crisis_system.detect_crisis_keywords(text)
        score = crisis_system.calculate_crisis_score(matches)
        level = crisis_system.determine_crisis_level(score)
        category, breakdown = crisis_system.categorize_crisis(matches)
        
        return jsonify({
            'success': True,
            'text': text[:500],
            'matches': matches,
            'crisis_score': score,
            'crisis_level': level.value,
            'primary_category': category.value,
            'category_breakdown': breakdown
        })
    except Exception as e:
        logger.error(f"Error testing crisis keywords: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/crisis/notifications/channels', methods=['GET'])
def get_crisis_notification_channels():
    """Get configured notification channels for crisis alerts."""
    try:
        conn = sqlite3.connect(DB_PATH)
        conn.row_factory = sqlite3.Row
        c = conn.cursor()
        
        c.execute("SELECT * FROM notification_channels WHERE enabled = 1")
        rows = c.fetchall()
        conn.close()
        
        channels = []
        for row in rows:
            config = json.loads(row['config']) if row['config'] else {}
            channels.append({
                'channel': row['channel'],
                'enabled': bool(row['enabled']),
                'has_config': bool(config)
            })
        
        return jsonify({
            'success': True,
            'channels': channels
        })
    except Exception as e:
        logger.error(f"Error getting notification channels: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/crisis/notifications/channels/<channel>', methods=['POST'])
def configure_crisis_notification_channel(channel):
    """Configure a notification channel for crisis alerts."""
    try:
        from notifications import NotificationManager, NotificationChannel
        
        data = request.get_json()
        if not data:
            return jsonify({'error': 'Configuration data required'}), 400
        
        manager = NotificationManager()
        
        # Map channel names to enum
        channel_map = {
            'email': NotificationChannel.EMAIL,
            'telegram': NotificationChannel.TELEGRAM,
            'slack': NotificationChannel.SLACK,
            'zalo': NotificationChannel.ZALO,
            'webhook': NotificationChannel.WEBHOOK
        }
        
        if channel not in channel_map:
            return jsonify({'error': f'Unknown channel: {channel}'}), 400
        
        from notifications import NotificationConfig
        config = NotificationConfig(channel=channel_map[channel])
        
        # Apply channel-specific config
        if channel == 'email':
            config.smtp_host = data.get('smtp_host', 'smtp.gmail.com')
            config.smtp_port = data.get('smtp_port', 587)
            config.smtp_user = data.get('smtp_user', '')
            config.smtp_password = data.get('smtp_password', '')
            config.from_email = data.get('from_email', config.smtp_user)
            config.recipients = data.get('recipients', [])
        elif channel == 'telegram':
            config.telegram_bot_token = data.get('bot_token', '')
            config.telegram_chat_ids = data.get('chat_ids', [])
        elif channel == 'slack':
            config.webhook_url = data.get('webhook_url', '')
        elif channel == 'zalo':
            config.zalo_oa_id = data.get('oa_id', '')
            config.zalo_access_token = data.get('access_token', '')
            config.zalo_user_ids = data.get('user_ids', [])
        elif channel == 'webhook':
            config.webhook_url = data.get('webhook_url', '')
            config.webhook_headers = data.get('headers', {})
        
        manager.save_config(config)
        
        return jsonify({
            'success': True,
            'channel': channel,
            'message': f'{channel.capitalize()} notification configured successfully'
        })
    except Exception as e:
        logger.error(f"Error configuring notification channel: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/crisis/rules/defaults', methods=['POST'])
def create_default_crisis_rules():
    """Create default crisis alert rules."""
    try:
        if not CRISIS_AVAILABLE:
            return jsonify({'error': 'Crisis alert module not available'}), 503
        
        rules = create_default_crisis_rules()
        
        return jsonify({
            'success': True,
            'count': len(rules),
            'rules': rules
        })
    except Exception as e:
        logger.error(f"Error creating default rules: {e}")
        return jsonify({'error': str(e)}), 500


if __name__ == '__main__':
    init_db()
    init_default_entities()
    init_default_roles()
    init_scheduler_tables()
    # Initialize trend prediction tables
    if TREND_PREDICTION_AVAILABLE:
        try:
            init_prediction_tables()
            logger.info("Trend prediction tables initialized")
        except Exception as e:
            logger.warning(f"Could not init trend tables: {e}")
    # Initialize enrichment tables
    if profile_enrichment:
        try:
            profile_enrichment._init_enrichment_tables()
            logger.info("Profile enrichment tables initialized")
        except Exception as e:
            logger.warning(f"Could not init enrichment tables: {e}")
    # Initialize response drafts table
    try:
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        c.execute('''
            CREATE TABLE IF NOT EXISTS response_drafts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                mention_id INTEGER,
                response_text TEXT NOT NULL,
                tone TEXT,
                category TEXT,
                status TEXT DEFAULT 'draft',
                generated_by_ai INTEGER DEFAULT 0,
                edited_by TEXT,
                metadata TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                sent_at TIMESTAMP,
                FOREIGN KEY (mention_id) REFERENCES mentions(id)
            )
        ''')
        conn.commit()
        conn.close()
        logger.info("Response drafts table initialized")
    except Exception as e:
        logger.warning(f"Could not init response drafts table: {e}")
    # Initialize crisis alert tables
    if CRISIS_AVAILABLE:
        try:
            crisis_system = CrisisAlertSystem()
            logger.info("Crisis alert tables initialized")
        except Exception as e:
            logger.warning(f"Could not init crisis tables: {e}")
    print("🚀 Social Listening API running at http://localhost:5001")
    print("📊 Dashboard: https://remo.azvidi.com")
    print("🔗 CRM Enrichment: /api/enrichment/*")
    print("💬 AI Response Assistant: /api/responses/*")
    print("🚨 Crisis Alerts: /api/crisis/*")
    app.run(host='0.0.0.0', port=5001, debug=True)

