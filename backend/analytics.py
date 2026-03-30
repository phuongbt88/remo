#!/usr/bin/env python3
"""
Social Listening Dashboard - Advanced Analytics Module
Comprehensive analytics for competitor comparison, sentiment trends, and brand health.

Features:
- Multi-metric competitor comparison
- Sentiment trend analysis with velocity and anomaly detection
- Brand health scoring (0-100 composite)
- Time-period comparisons (7d, 14d, 30d)
"""

from datetime import datetime, timedelta
from typing import Dict, List, Optional, Tuple
import sqlite3
import json
import math
from pathlib import Path
from collections import defaultdict
import statistics

# Database path
DB_PATH = Path(__file__).parent.parent / 'data' / 'social_listening.db'


def get_db_connection():
    """Get database connection with row factory."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


# =============================================================================
# COMPETITOR COMPARISON ANALYTICS
# =============================================================================

def get_competitor_metrics(entity_name: str, days: int = 7) -> Dict:
    """
    Get comprehensive metrics for a single entity/brand.
    
    Returns:
        - mention_count: Total mentions
        - avg_sentiment: Average sentiment score
        - total_engagement: Sum of engagement metrics
        - mention_growth: Growth rate compared to previous period
        - sentiment_velocity: Rate of sentiment change
    """
    conn = get_db_connection()
    c = conn.cursor()
    
    # Current period metrics
    c.execute('''
        SELECT 
            COUNT(*) as count,
            AVG(sentiment) as avg_sentiment,
            SUM(COALESCE(engagement, 0)) as total_engagement
        FROM mentions 
        WHERE brand = ? 
        AND collected_at >= datetime('now', '-' || ? || ' days')
    ''', (entity_name, days))
    
    current = c.fetchone()
    
    # Previous period for growth calculation
    c.execute('''
        SELECT COUNT(*) as count
        FROM mentions 
        WHERE brand = ? 
        AND collected_at >= datetime('now', '-' || ? || ' days')
        AND collected_at < datetime('now', '-' || ? || ' days')
    ''', (entity_name, days * 2, days))
    
    previous = c.fetchone()
    
    # Daily trend for velocity calculation
    c.execute('''
        SELECT 
            DATE(collected_at) as date,
            AVG(sentiment) as daily_sentiment
        FROM mentions
        WHERE brand = ?
        AND collected_at >= datetime('now', '-' || ? || ' days')
        GROUP BY DATE(collected_at)
        ORDER BY date
    ''', (entity_name, days))
    
    daily_sentiments = [row['daily_sentiment'] for row in c.fetchall() if row['daily_sentiment'] is not None]
    
    conn.close()
    
    # Calculate growth rate
    current_count = current['count'] or 0
    previous_count = previous['count'] or 0
    growth_rate = 0.0
    if previous_count > 0:
        growth_rate = ((current_count - previous_count) / previous_count) * 100
    
    # Calculate sentiment velocity (rate of change)
    sentiment_velocity = 0.0
    if len(daily_sentiments) >= 2:
        # Linear regression for velocity
        n = len(daily_sentiments)
        x = list(range(n))
        y = daily_sentiments
        x_mean = sum(x) / n
        y_mean = sum(y) / n
        
        numerator = sum((x[i] - x_mean) * (y[i] - y_mean) for i in range(n))
        denominator = sum((x[i] - x_mean) ** 2 for i in range(n))
        
        if denominator != 0:
            sentiment_velocity = numerator / denominator
    
    return {
        'entity_name': entity_name,
        'period_days': days,
        'mention_count': current_count,
        'avg_sentiment': round(current['avg_sentiment'] or 0, 3),
        'total_engagement': current['total_engagement'] or 0,
        'mention_growth_rate': round(growth_rate, 2),
        'sentiment_velocity': round(sentiment_velocity, 4),
        'data_points': len(daily_sentiments)
    }


def compare_competitors(entities: List[str] = None, days: int = 7) -> Dict:
    """
    Compare multiple entities/competitors across metrics.
    
    Args:
        entities: List of entity names to compare (default: all competitors)
        days: Time period in days
    
    Returns:
        Comparison data including rankings and head-to-head analysis
    """
    conn = get_db_connection()
    c = conn.cursor()
    
    # Get competitors if not specified
    if not entities:
        c.execute("SELECT name FROM tracked_entities WHERE type = 'competitor' AND is_active = 1")
        entities = [row['name'] for row in c.fetchall()]
        
        # Also include key brands
        c.execute("SELECT name FROM tracked_entities WHERE type IN ('brand', 'partner') AND is_active = 1")
        entities.extend([row['name'] for row in c.fetchall()])
    
    conn.close()
    
    # Get metrics for each entity
    metrics = []
    for entity in entities:
        try:
            m = get_competitor_metrics(entity, days)
            metrics.append(m)
        except Exception as e:
            print(f"Error getting metrics for {entity}: {e}")
    
    # Sort by mention count
    metrics.sort(key=lambda x: x['mention_count'], reverse=True)
    
    # Calculate rankings
    rankings = {
        'mentions': sorted(metrics, key=lambda x: x['mention_count'], reverse=True),
        'sentiment': sorted(metrics, key=lambda x: x['avg_sentiment'], reverse=True),
        'engagement': sorted(metrics, key=lambda x: x['total_engagement'], reverse=True),
        'growth': sorted(metrics, key=lambda x: x['mention_growth_rate'], reverse=True)
    }
    
    # Summary statistics
    summary = {
        'total_mentions': sum(m['mention_count'] for m in metrics),
        'avg_sentiment_overall': statistics.mean([m['avg_sentiment'] for m in metrics]) if metrics else 0,
        'entities_analyzed': len(metrics),
        'period_days': days,
        'generated_at': datetime.now().isoformat()
    }
    
    return {
        'summary': summary,
        'metrics': metrics,
        'rankings': rankings
    }


def head_to_head_comparison(entity1: str, entity2: str, days: int = 7) -> Dict:
    """
    Direct comparison between two entities.
    
    Returns detailed side-by-side analysis.
    """
    m1 = get_competitor_metrics(entity1, days)
    m2 = get_competitor_metrics(entity2, days)
    
    def calc_winner(val1, val2, higher_better=True):
        if higher_better:
            if val1 > val2:
                return entity1
            elif val2 > val1:
                return entity2
        else:
            if val1 < val2:
                return entity1
            elif val2 < val1:
                return entity2
        return 'tie'
    
    comparison = {
        'entity1': m1,
        'entity2': m2,
        'winners': {
            'mentions': calc_winner(m1['mention_count'], m2['mention_count']),
            'sentiment': calc_winner(m1['avg_sentiment'], m2['avg_sentiment']),
            'engagement': calc_winner(m1['total_engagement'], m2['total_engagement']),
            'growth': calc_winner(m1['mention_growth_rate'], m2['mention_growth_rate'])
        },
        'differences': {
            'mentions_diff': m1['mention_count'] - m2['mention_count'],
            'sentiment_diff': round(m1['avg_sentiment'] - m2['avg_sentiment'], 3),
            'engagement_diff': m1['total_engagement'] - m2['total_engagement'],
            'growth_diff_pct': round(m1['mention_growth_rate'] - m2['mention_growth_rate'], 2)
        }
    }
    
    return comparison


# =============================================================================
# SENTIMENT TREND ANALYSIS
# =============================================================================

def get_sentiment_trends(entity_name: str = None, days: int = 7, granularity: str = 'daily') -> List[Dict]:
    """
    Get sentiment trends over time for an entity or all entities.
    
    Args:
        entity_name: Optional entity name filter
        days: Time period in days
        granularity: 'daily' or 'weekly'
    
    Returns:
        List of time-bucketed sentiment data
    """
    conn = get_db_connection()
    c = conn.cursor()
    
    # Build query based on granularity
    if granularity == 'weekly':
        date_format = "strftime('%Y-%W', collected_at)"
    else:
        date_format = "DATE(collected_at)"
    
    query = f'''
        SELECT 
            {date_format} as period,
            brand,
            COUNT(*) as mention_count,
            AVG(sentiment) as avg_sentiment,
            MIN(sentiment) as min_sentiment,
            MAX(sentiment) as max_sentiment,
            SUM(COALESCE(engagement, 0)) as total_engagement
        FROM mentions
        WHERE collected_at >= datetime('now', '-' || ? || ' days')
    '''
    params = [days]
    
    if entity_name:
        query += ' AND brand = ?'
        params.append(entity_name)
    
    query += ' GROUP BY period, brand ORDER BY period, brand'
    
    c.execute(query, params)
    rows = c.fetchall()
    conn.close()
    
    trends = []
    for row in rows:
        trends.append({
            'period': row['period'],
            'brand': row['brand'],
            'mention_count': row['mention_count'],
            'avg_sentiment': round(row['avg_sentiment'], 3) if row['avg_sentiment'] else 0,
            'min_sentiment': round(row['min_sentiment'], 3) if row['min_sentiment'] else 0,
            'max_sentiment': round(row['max_sentiment'], 3) if row['max_sentiment'] else 0,
            'total_engagement': row['total_engagement'] or 0
        })
    
    return trends


def detect_sentiment_anomalies(entity_name: str = None, days: int = 30, threshold: float = 2.0) -> List[Dict]:
    """
    Detect sentiment anomalies (sudden shifts) using statistical methods.
    
    Args:
        entity_name: Optional entity filter
        days: Time period to analyze
        threshold: Standard deviation threshold for anomaly detection
    
    Returns:
        List of detected anomalies with severity levels
    """
    # Get daily sentiment data
    trends = get_sentiment_trends(entity_name, days, 'daily')
    
    if not trends:
        return []
    
    # Group by brand
    brand_data = defaultdict(list)
    for t in trends:
        if t['brand']:
            brand_data[t['brand']].append(t)
    
    anomalies = []
    
    for brand, data in brand_data.items():
        if len(data) < 3:
            continue
        
        sentiments = [d['avg_sentiment'] for d in data]
        
        # Calculate statistics
        mean_sentiment = statistics.mean(sentiments)
        try:
            stdev_sentiment = statistics.stdev(sentiments)
        except:
            stdev_sentiment = 0.1  # Small default for very stable data
        
        # Find anomalies
        for i, d in enumerate(data):
            z_score = 0
            if stdev_sentiment > 0:
                z_score = abs(d['avg_sentiment'] - mean_sentiment) / stdev_sentiment
            
            if z_score > threshold:
                severity = 'high' if z_score > threshold * 1.5 else 'medium'
                if z_score > threshold * 2:
                    severity = 'critical'
                
                direction = 'positive' if d['avg_sentiment'] > mean_sentiment else 'negative'
                
                anomalies.append({
                    'brand': brand,
                    'date': d['period'],
                    'sentiment': d['avg_sentiment'],
                    'expected_sentiment': round(mean_sentiment, 3),
                    'deviation': round(d['avg_sentiment'] - mean_sentiment, 3),
                    'z_score': round(z_score, 2),
                    'direction': direction,
                    'severity': severity,
                    'mention_count': d['mention_count']
                })
    
    # Sort by severity and date
    severity_order = {'critical': 0, 'high': 1, 'medium': 2}
    anomalies.sort(key=lambda x: (severity_order.get(x['severity'], 3), x['date']), reverse=True)
    
    return anomalies


# =============================================================================
# BRAND HEALTH SCORE
# =============================================================================

def calculate_brand_health_score(entity_name: str, days: int = 7) -> Dict:
    """
    Calculate composite brand health score (0-100).
    
    Components:
    - Mention Volume (25%): Normalized mention count
    - Sentiment Score (30%): Average sentiment weighted by engagement
    - Engagement Rate (20%): Average engagement per mention
    - Trend Direction (25%): Growth rate and sentiment velocity
    
    Returns detailed breakdown of health score calculation.
    """
    conn = get_db_connection()
    c = conn.cursor()
    
    # Get entity metrics
    metrics = get_competitor_metrics(entity_name, days)
    
    # Get all brands for normalization
    c.execute('''
        SELECT brand, COUNT(*) as count, AVG(sentiment) as avg_sent
        FROM mentions 
        WHERE collected_at >= datetime('now', '-' || ? || ' days')
        AND brand IS NOT NULL
        GROUP BY brand
    ''', (days,))
    
    all_brands = c.fetchall()
    
    # Calculate normalization factors
    max_mentions = max(row['count'] for row in all_brands) if all_brands else 1
    avg_mentions = sum(row['count'] for row in all_brands) / len(all_brands) if all_brands else 1
    max_engagement = max(row['count'] for row in all_brands) if all_brands else 1  # Use count as proxy
    
    conn.close()
    
    # Component 1: Mention Volume Score (25%)
    # Normalized 0-100 based on relative position
    mention_ratio = metrics['mention_count'] / max_mentions if max_mentions > 0 else 0
    volume_score = min(100, mention_ratio * 100)
    
    # Component 2: Sentiment Score (30%)
    # Map sentiment (-1 to 1) to 0-100
    sentiment_normalized = (metrics['avg_sentiment'] + 1) / 2  # Map to 0-1
    sentiment_score = sentiment_normalized * 100
    
    # Component 3: Engagement Rate (20%)
    # Average engagement per mention
    avg_engagement = metrics['total_engagement'] / max(metrics['mention_count'], 1)
    engagement_score = min(100, (avg_engagement / 100) * 100)  # Assuming 100 is high engagement
    
    # Component 4: Trend Direction (25%)
    # Growth rate contribution (positive growth is good)
    trend_score = 50  # Neutral baseline
    if metrics['mention_growth_rate'] > 0:
        trend_score += min(25, metrics['mention_growth_rate'])  # Cap at +25 for growth
    else:
        trend_score += max(-25, metrics['mention_growth_rate'])  # Cap at -25 for decline
    
    # Sentiment velocity bonus/penalty
    if metrics['sentiment_velocity'] > 0.1:
        trend_score = min(100, trend_score + 10)
    elif metrics['sentiment_velocity'] < -0.1:
        trend_score = max(0, trend_score - 10)
    
    # Calculate composite score
    composite_score = (
        volume_score * 0.25 +
        sentiment_score * 0.30 +
        engagement_score * 0.20 +
        trend_score * 0.25
    )
    
    # Determine health category
    if composite_score >= 80:
        health_category = 'excellent'
    elif composite_score >= 60:
        health_category = 'good'
    elif composite_score >= 40:
        health_category = 'fair'
    elif composite_score >= 20:
        health_category = 'poor'
    else:
        health_category = 'critical'
    
    # Generate alerts
    alerts = []
    if metrics['avg_sentiment'] < -0.3:
        alerts.append({
            'type': 'sentiment_low',
            'severity': 'warning',
            'message': f'Negative sentiment trending ({metrics["avg_sentiment"]:.2f})'
        })
    if metrics['mention_growth_rate'] < -20:
        alerts.append({
            'type': 'declining_mentions',
            'severity': 'warning',
            'message': f'Mention volume declined by {abs(metrics["mention_growth_rate"]):.1f}%'
        })
    if metrics['sentiment_velocity'] < -0.1:
        alerts.append({
            'type': 'sentiment_declining',
            'severity': 'info',
            'message': 'Sentiment is trending downward'
        })
    if composite_score < 40:
        alerts.append({
            'type': 'health_low',
            'severity': 'critical',
            'message': f'Brand health score is low ({composite_score:.0f})'
        })
    
    return {
        'entity_name': entity_name,
        'health_score': round(composite_score, 1),
        'health_category': health_category,
        'components': {
            'volume_score': round(volume_score, 1),
            'sentiment_score': round(sentiment_score, 1),
            'engagement_score': round(engagement_score, 1),
            'trend_score': round(trend_score, 1)
        },
        'component_weights': {
            'volume': 0.25,
            'sentiment': 0.30,
            'engagement': 0.20,
            'trend': 0.25
        },
        'raw_metrics': metrics,
        'alerts': alerts,
        'period_days': days,
        'calculated_at': datetime.now().isoformat()
    }


def get_brand_health_history(entity_name: str, days: int = 30) -> List[Dict]:
    """
    Get historical health scores for trend analysis.
    Calculates health scores for each day in the period.
    """
    history = []
    
    # Calculate health score for rolling windows
    for i in range(days, 0, -7):
        score_data = calculate_brand_health_score(entity_name, days=i)
        history.append({
            'date': (datetime.now() - timedelta(days=i)).strftime('%Y-%m-%d'),
            'health_score': score_data['health_score'],
            'health_category': score_data['health_category'],
            'mention_count': score_data['raw_metrics']['mention_count'],
            'avg_sentiment': score_data['raw_metrics']['avg_sentiment']
        })
    
    return history


def get_all_brands_health(days: int = 7) -> List[Dict]:
    """
    Get health scores for all tracked brands.
    """
    conn = get_db_connection()
    c = conn.cursor()
    
    c.execute("SELECT name, type FROM tracked_entities WHERE is_active = 1")
    entities = c.fetchall()
    conn.close()
    
    health_scores = []
    for entity in entities:
        try:
            score = calculate_brand_health_score(entity['name'], days)
            health_scores.append({
                'name': entity['name'],
                'type': entity['type'],
                'health_score': score['health_score'],
                'health_category': score['health_category'],
                'alerts': len(score['alerts'])
            })
        except Exception as e:
            print(f"Error calculating health for {entity['name']}: {e}")
    
    # Sort by health score
    health_scores.sort(key=lambda x: x['health_score'], reverse=True)
    
    return health_scores


# =============================================================================
# TIME-PERIOD COMPARISONS
# =============================================================================

def compare_periods(entity_name: str, period1_days: int = 7, period2_days: int = 14) -> Dict:
    """
    Compare metrics between two time periods for an entity.
    
    Args:
        entity_name: Brand/entity to analyze
        period1_days: Most recent period
        period2_days: Comparison period (should be larger or prior)
    
    Returns:
        Period-over-period comparison with changes
    """
    conn = get_db_connection()
    c = conn.cursor()
    
    # Current period (period1_days)
    c.execute('''
        SELECT 
            COUNT(*) as count,
            AVG(sentiment) as avg_sentiment,
            SUM(COALESCE(engagement, 0)) as total_engagement
        FROM mentions 
        WHERE brand = ? 
        AND collected_at >= datetime('now', '-' || ? || ' days')
    ''', (entity_name, period1_days))
    current = c.fetchone()
    
    # Previous period (period2_days - period1_days, i.e., overlapping)
    c.execute('''
        SELECT 
            COUNT(*) as count,
            AVG(sentiment) as avg_sentiment,
            SUM(COALESCE(engagement, 0)) as total_engagement
        FROM mentions 
        WHERE brand = ? 
        AND collected_at >= datetime('now', '-' || ? || ' days')
        AND collected_at < datetime('now', '-' || ? || ' days')
    ''', (entity_name, period2_days, period1_days))
    previous = c.fetchone()
    
    conn.close()
    
    # Calculate changes
    current_count = current['count'] or 0
    previous_count = previous['count'] or 0
    
    mentions_change = current_count - previous_count
    mentions_change_pct = (mentions_change / previous_count * 100) if previous_count > 0 else 0
    
    current_sentiment = current['avg_sentiment'] or 0
    previous_sentiment = previous['avg_sentiment'] or 0
    sentiment_change = current_sentiment - previous_sentiment
    
    current_engagement = current['total_engagement'] or 0
    previous_engagement = previous['total_engagement'] or 0
    engagement_change = current_engagement - previous_engagement
    engagement_change_pct = (engagement_change / previous_engagement * 100) if previous_engagement > 0 else 0
    
    return {
        'entity_name': entity_name,
        'current_period': {
            'days': period1_days,
            'mentions': current_count,
            'avg_sentiment': round(current_sentiment, 3),
            'total_engagement': current_engagement
        },
        'previous_period': {
            'days': period2_days - period1_days,
            'mentions': previous_count,
            'avg_sentiment': round(previous_sentiment, 3),
            'total_engagement': previous_engagement
        },
        'changes': {
            'mentions': mentions_change,
            'mentions_pct': round(mentions_change_pct, 2),
            'sentiment': round(sentiment_change, 3),
            'engagement': engagement_change,
            'engagement_pct': round(engagement_change_pct, 2)
        },
        'trend_analysis': {
            'mentions_trend': 'increasing' if mentions_change > 0 else 'decreasing' if mentions_change < 0 else 'stable',
            'sentiment_trend': 'improving' if sentiment_change > 0.05 else 'declining' if sentiment_change < -0.05 else 'stable',
            'overall_outlook': 'positive' if mentions_change >= 0 and current_sentiment >= 0 else 'negative' if mentions_change < 0 and current_sentiment < 0 else 'neutral'
        }
    }


# =============================================================================
# UTILITY FUNCTIONS
# =============================================================================

def get_monthly_summary(entity_name: str = None, year: int = None, month: int = None) -> Dict:
    """
    Get monthly summary statistics.
    """
    if not year:
        year = datetime.now().year
    if not month:
        month = datetime.now().month
    
    conn = get_db_connection()
    c = conn.cursor()
    
    query = '''
        SELECT 
            brand,
            COUNT(*) as mentions,
            AVG(sentiment) as avg_sentiment,
            SUM(engagement) as total_engagement
        FROM mentions
        WHERE strftime('%Y', collected_at) = ?
        AND strftime('%m', collected_at) = ?
    '''
    params = [str(year), f'{month:02d}']
    
    if entity_name:
        query += ' AND brand = ?'
        params.append(entity_name)
    
    query += ' GROUP BY brand ORDER BY mentions DESC'
    
    c.execute(query, params)
    rows = c.fetchall()
    conn.close()
    
    return {
        'year': year,
        'month': month,
        'month_name': datetime(year, month, 1).strftime('%B'),
        'data': [dict(row) for row in rows]
    }


def calculate_share_of_voice(entities: List[str] = None, days: int = 7) -> List[Dict]:
    """
    Calculate share of voice for brands in a time period.
    """
    conn = get_db_connection()
    c = conn.cursor()
    
    # Get total mentions in period
    c.execute('''
        SELECT COUNT(*) as total FROM mentions 
        WHERE collected_at >= datetime('now', '-' || ? || ' days')
    ''', (days,))
    total_mentions = c.fetchone()['total']
    
    # Get mentions by brand
    query = '''
        SELECT brand, COUNT(*) as count, AVG(sentiment) as avg_sentiment
        FROM mentions 
        WHERE collected_at >= datetime('now', '-' || ? || ' days')
        AND brand IS NOT NULL
    '''
    
    if entities:
        placeholders = ','.join(['?' for _ in entities])
        query += f' AND brand IN ({placeholders})'
        params = [days] + entities
    else:
        params = [days]
    
    query += ' GROUP BY brand ORDER BY count DESC'
    
    c.execute(query, params)
    rows = c.fetchall()
    conn.close()
    
    share_of_voice = []
    for row in rows:
        sov = (row['count'] / total_mentions * 100) if total_mentions > 0 else 0
        share_of_voice.append({
            'brand': row['brand'],
            'mentions': row['count'],
            'share_of_voice': round(sov, 2),
            'avg_sentiment': round(row['avg_sentiment'], 3) if row['avg_sentiment'] else 0
        })
    
    return share_of_voice