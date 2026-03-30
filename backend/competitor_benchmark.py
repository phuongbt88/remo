#!/usr/bin/env python3
"""
Social Listening Dashboard - Competitor Benchmarking Reports Module
Automated monthly reports on Share of Voice (SoV) and sentiment comparison.

Features:
- Share of Voice (SoV) calculation and tracking
- Sentiment comparison across competitors
- Historical benchmark tracking
- Monthly automated report generation
- Export to PDF/Excel
- Email delivery integration

Key Metrics:
- Share of Voice (SoV): Mention volume relative to total market
- Sentiment Score: Average sentiment weighted by engagement
- Brand Health: Composite score (0-100)
- Trend Analysis: Week-over-week and month-over-month changes

Target Brands:
- Partners: Phú Long, Vạn Xuân Group, Nam Group, Wyndham, Đất Xanh
- Competitors: CEN, Vinhomes, Novaland, Hung Thinh, EcoPark
- Internal: AZVIDI, COKA CRM
"""

from datetime import datetime, timedelta
from typing import Dict, List, Optional, Any, Tuple
from pathlib import Path
import sqlite3
import json
import statistics
from collections import defaultdict

# Database path
DB_PATH = Path(__file__).parent.parent / 'data' / 'social_listening.db'
REPORTS_DIR = Path(__file__).parent.parent / 'reports'


def get_db_connection():
    """Get database connection with row factory."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_benchmark_tables():
    """Initialize benchmark-related database tables."""
    conn = get_db_connection()
    c = conn.cursor()
    
    # Monthly benchmark snapshots
    c.execute('''
        CREATE TABLE IF NOT EXISTS benchmark_snapshots (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            snapshot_date DATE NOT NULL,
            snapshot_type TEXT NOT NULL,
            period_start DATE NOT NULL,
            period_end DATE NOT NULL,
            data JSON NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(snapshot_date, snapshot_type)
        )
    ''')
    
    # Benchmark report history
    c.execute('''
        CREATE TABLE IF NOT EXISTS benchmark_reports (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            report_name TEXT NOT NULL,
            report_type TEXT NOT NULL,
            period_start DATE NOT NULL,
            period_end DATE NOT NULL,
            file_path TEXT,
            file_format TEXT,
            file_size INTEGER,
            email_sent INTEGER DEFAULT 0,
            email_recipients TEXT,
            generated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            status TEXT DEFAULT 'completed'
        )
    ''')
    
    # Competitor ranking history
    c.execute('''
        CREATE TABLE IF NOT EXISTS competitor_rankings (
            rank_date DATE NOT NULL,
            entity_name TEXT NOT NULL,
            entity_type TEXT NOT NULL,
            rank INTEGER NOT NULL,
            mention_count INTEGER,
            share_of_voice REAL,
            avg_sentiment REAL,
            health_score REAL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            PRIMARY KEY(rank_date, entity_name)
        )
    ''')
    
    conn.commit()
    conn.close()
    
    # Ensure reports directory exists
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)


# =============================================================================
# SHARE OF VOICE (SOV) CALCULATIONS
# =============================================================================

def calculate_share_of_voice(
    entities: List[str] = None,
    days: int = 30,
    group_by_type: bool = True
) -> Dict:
    """
    Calculate Share of Voice for brands in a time period.
    
    Share of Voice = (Entity Mentions / Total Mentions) * 100
    
    Args:
        entities: Optional list of entity names to filter
        days: Time period in days
        group_by_type: Group results by entity type (brand, partner, competitor)
    
    Returns:
        Dictionary with SoV data and rankings
    """
    conn = get_db_connection()
    c = conn.cursor()
    
    # Get total mentions in period
    c.execute('''
        SELECT COUNT(*) as total FROM mentions 
        WHERE collected_at >= datetime('now', '-' || ? || ' days')
        AND brand IS NOT NULL
    ''', (days,))
    total_mentions = c.fetchone()['total']
    
    # Get entity types
    entity_types = {}
    c.execute("SELECT name, type FROM tracked_entities WHERE is_active = 1")
    for row in c.fetchall():
        entity_types[row['name']] = row['type']
    
    # Get mentions by brand
    query = '''
        SELECT brand, COUNT(*) as count, AVG(sentiment) as avg_sentiment,
               SUM(COALESCE(engagement, 0)) as total_engagement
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
    
    # Process results
    sov_data = []
    total_counted = 0
    
    for row in rows:
        sov = (row['count'] / total_mentions * 100) if total_mentions > 0 else 0
        entity_type = entity_types.get(row['brand'], 'unknown')
        
        sov_data.append({
            'brand': row['brand'],
            'type': entity_type,
            'mentions': row['count'],
            'share_of_voice': round(sov, 2),
            'avg_sentiment': round(row['avg_sentiment'], 3) if row['avg_sentiment'] else 0,
            'total_engagement': row['total_engagement'] or 0
        })
        total_counted += row['count']
    
    # Calculate "other" if not filtered
    if not entities and total_mentions > total_counted:
        sov_data.append({
            'brand': 'Other/Untracked',
            'type': 'other',
            'mentions': total_mentions - total_counted,
            'share_of_voice': round(((total_mentions - total_counted) / total_mentions * 100), 2),
            'avg_sentiment': None,
            'total_engagement': 0
        })
    
    # Group by type if requested
    grouped = None
    if group_by_type:
        grouped = defaultdict(lambda: {'mentions': 0, 'share': 0, 'entities': []})
        for item in sov_data:
            grouped[item['type']]['mentions'] += item['mentions']
            grouped[item['type']]['share'] += item['share_of_voice']
            grouped[item['type']]['entities'].append(item['brand'])
        grouped = dict(grouped)
    
    return {
        'period_days': days,
        'total_mentions': total_mentions,
        'share_of_voice': sov_data,
        'by_type': grouped,
        'generated_at': datetime.now().isoformat()
    }


def calculate_sov_trend(entity_name: str, weeks: int = 12) -> List[Dict]:
    """
    Calculate Share of Voice trend over multiple weeks.
    
    Returns week-by-week SoV percentage for trend analysis.
    """
    conn = get_db_connection()
    c = conn.cursor()
    
    trends = []
    
    for week in range(weeks):
        # Calculate date range for this week
        end_date = datetime.now() - timedelta(days=week * 7)
        start_date = end_date - timedelta(days=7)
        
        # Get total mentions for this week
        c.execute('''
            SELECT COUNT(*) as total FROM mentions
            WHERE collected_at >= ? AND collected_at < ?
            AND brand IS NOT NULL
        ''', (start_date.isoformat(), end_date.isoformat()))
        total = c.fetchone()['total']
        
        # Get entity mentions for this week
        c.execute('''
            SELECT COUNT(*) as count
            FROM mentions
            WHERE brand = ? AND collected_at >= ? AND collected_at < ?
        ''', (entity_name, start_date.isoformat(), end_date.isoformat()))
        entity_count = c.fetchone()['count']
        
        sov = (entity_count / total * 100) if total > 0 else 0
        
        trends.append({
            'week_start': start_date.strftime('%Y-%m-%d'),
            'week_end': end_date.strftime('%Y-%m-%d'),
            'week_number': weeks - week,
            'entity_mentions': entity_count,
            'total_mentions': total,
            'share_of_voice': round(sov, 2)
        })
    
    conn.close()
    return trends[::-1]  # Return in chronological order


# =============================================================================
# SENTIMENT COMPARISON
# =============================================================================

def compare_sentiment(
    entities: List[str] = None,
    days: int = 30,
    include_trends: bool = True
) -> Dict:
    """
    Compare sentiment across competitors/partners.
    
    Includes:
    - Average sentiment
    - Sentiment distribution (positive/neutral/negative)
    - Sentiment trend over period
    - Sentiment velocity (rate of change)
    """
    conn = get_db_connection()
    c = conn.cursor()
    
    if not entities:
        # Get all tracked brands
        c.execute("SELECT name FROM tracked_entities WHERE is_active = 1")
        entities = [row['name'] for row in c.fetchall()]
    
    results = []
    
    for entity in entities:
        # Get sentiment data for entity
        c.execute('''
            SELECT 
                sentiment,
                engagement,
                DATE(collected_at) as date
            FROM mentions
            WHERE brand = ? 
            AND collected_at >= datetime('now', '-' || ? || ' days')
        ''', (entity, days))
        
        rows = c.fetchall()
        
        if not rows:
            continue
        
        sentiments = [row['sentiment'] for row in rows if row['sentiment'] is not None]
        
        if not sentiments:
            continue
        
        # Calculate basic stats
        avg_sentiment = statistics.mean(sentiments)
        try:
            stdev_sentiment = statistics.stdev(sentiments) if len(sentiments) > 1 else 0
        except:
            stdev_sentiment = 0
        
        # Sentiment distribution
        positive = sum(1 for s in sentiments if s > 0.1)
        negative = sum(1 for s in sentiments if s < -0.1)
        neutral = len(sentiments) - positive - negative
        
        total = len(sentiments)
        
        # Sentiment trend (daily averages)
        daily_sentiments = defaultdict(list)
        for row in rows:
            if row['sentiment'] is not None:
                daily_sentiments[row['date']].append(row['sentiment'])
        
        trend_data = []
        for date in sorted(daily_sentiments.keys()):
            avg = statistics.mean(daily_sentiments[date])
            trend_data.append({'date': date, 'sentiment': round(avg, 3)})
        
        # Calculate sentiment velocity (trend slope)
        velocity = 0.0
        if len(trend_data) >= 2:
            n = len(trend_data)
            x = list(range(n))
            y = [t['sentiment'] for t in trend_data]
            x_mean = sum(x) / n
            y_mean = sum(y) / n
            
            numerator = sum((x[i] - x_mean) * (y[i] - y_mean) for i in range(n))
            denominator = sum((x[i] - x_mean) ** 2 for i in range(n))
            
            if denominator != 0:
                velocity = numerator / denominator
        
        results.append({
            'entity': entity,
            'avg_sentiment': round(avg_sentiment, 3),
            'sentiment_stdev': round(stdev_sentiment, 3),
            'sentiment_distribution': {
                'positive': positive,
                'neutral': neutral,
                'negative': negative,
                'percentages': {
                    'positive': round(positive / total * 100, 1) if total > 0 else 0,
                    'neutral': round(neutral / total * 100, 1) if total > 0 else 0,
                    'negative': round(negative / total * 100, 1) if total > 0 else 0
                }
            },
            'sentiment_velocity': round(velocity, 4),
            'mention_count': total,
            'sentiment_trend': trend_data if include_trends else None
        })
    
    conn.close()
    
    # Sort by average sentiment
    results.sort(key=lambda x: x['avg_sentiment'], reverse=True)
    
    return {
        'period_days': days,
        'entities_analyzed': len(results),
        'comparison': results,
        'generated_at': datetime.now().isoformat()
    }


def get_sentiment_benchmark(
    entity_name: str,
    competitors: List[str] = None,
    days: int = 30
) -> Dict:
    """
    Get sentiment benchmark for an entity against competitors.
    
    Returns percentile ranking and comparison metrics.
    """
    comparison = compare_sentiment(competitors, days)
    
    if not comparison['comparison']:
        return {
            'entity': entity_name,
            'error': 'No data available'
        }
    
    sentiments = [e['avg_sentiment'] for e in comparison['comparison']]
    entity_data = next((e for e in comparison['comparison'] if e['entity'] == entity_name), None)
    
    if not entity_data:
        # Add entity if not in comparison
        entity_comparison = compare_sentiment([entity_name], days)
        if entity_comparison['comparison']:
            entity_data = entity_comparison['comparison'][0]
            sentiments.append(entity_data['avg_sentiment'])
            comparison['comparison'].append(entity_data)
        else:
            return {
                'entity': entity_name,
                'error': 'No data available for entity'
            }
    
    # Calculate percentiles
    sorted_sentiments = sorted(sentiments)
    entity_rank = sorted_sentiments.index(entity_data['avg_sentiment']) + 1
    percentile = (entity_rank / len(sorted_sentiments)) * 100
    
    # Calculate position relative to average
    avg_sentiment = statistics.mean(sentiments)
    position = entity_data['avg_sentiment'] - avg_sentiment
    
    return {
        'entity': entity_name,
        'avg_sentiment': entity_data['avg_sentiment'],
        'percentile_rank': round(percentile, 1),
        'rank': entity_rank,
        'total_entities': len(sentiments),
        'sentiment_vs_avg': round(position, 3),
        'sentiment_distribution': entity_data['sentiment_distribution'],
        'sentiment_velocity': entity_data['sentiment_velocity'],
        'mention_count': entity_data['mention_count'],
        'benchmark': {
            'market_avg_sentiment': round(avg_sentiment, 3),
            'market_sentiment_stdev': round(statistics.stdev(sentiments) if len(sentiments) > 1 else 0, 3),
            'top_performer': max(comparison['comparison'], key=lambda x: x['avg_sentiment'])['entity'],
            'bottom_performer': min(comparison['comparison'], key=lambda x: x['avg_sentiment'])['entity']
        }
    }


# =============================================================================
# MONTHLY BENCHMARK REPORT
# =============================================================================

def generate_monthly_benchmark_report(
    month: int = None,
    year: int = None,
    entities: List[str] = None,
    include_history: bool = True
) -> Dict:
    """
    Generate comprehensive monthly benchmark report.
    
    Includes:
    - Share of Voice ranking
    - Sentiment comparison
    - Brand health scores
    - Week-over-week trends
    - Historical comparison (if available)
    
    Args:
        month: Month to report (default: last month)
        year: Year to report
        entities: Optional entity filter
        include_history: Include historical data
    
    Returns:
        Dictionary with all report data
    """
    # Default to previous month
    if not month or not year:
        today = datetime.now()
        if today.month == 1:
            month = 12
            year = today.year - 1
        else:
            month = today.month - 1
            year = today.year
    
    # Calculate period
    period_start = datetime(year, month, 1)
    if month == 12:
        period_end = datetime(year + 1, 1, 1) - timedelta(days=1)
    else:
        period_end = datetime(year, month + 1, 1) - timedelta(days=1)
    
    days_in_period = (period_end - period_start).days + 1
    
    # Get entity types
    conn = get_db_connection()
    c = conn.cursor()
    c.execute("SELECT name, type FROM tracked_entities WHERE is_active = 1")
    entity_types = {row['name']: row['type'] for row in c.fetchall()}
    conn.close()
    
    # Calculate metrics
    sov_data = calculate_share_of_voice(entities, days_in_period)
    sentiment_comparison = compare_sentiment(entities, days_in_period)
    
    # Get brand health scores
    from analytics import calculate_brand_health_score, get_all_brands_health
    
    health_scores = []
    for entity in [e['brand'] for e in sov_data['share_of_voice'] if e['brand'] != 'Other/Untracked']:
        try:
            health = calculate_brand_health_score(entity, days_in_period)
            health_scores.append({
                'entity': entity,
                'type': entity_types.get(entity, 'unknown'),
                'health_score': health['health_score'],
                'health_category': health['health_category'],
                'components': health['components'],
                'alerts': health['alerts']
            })
        except Exception as e:
            print(f"Error calculating health for {entity}: {e}")
    
    # Sort by health score
    health_scores.sort(key=lambda x: x['health_score'], reverse=True)
    
    # Historical comparison
    historical = None
    if include_history:
        historical = get_historical_benchmark(month, year)
    
    # Generate insights
    insights = generate_benchmark_insights(
        sov_data=sov_data,
        sentiment_comparison=sentiment_comparison,
        health_scores=health_scores,
        historical=historical
    )
    
    report = {
        'report_info': {
            'type': 'monthly_benchmark',
            'period': f"{year}-{month:02d}",
            'period_start': period_start.strftime('%Y-%m-%d'),
            'period_end': period_end.strftime('%Y-%m-%d'),
            'generated_at': datetime.now().isoformat()
        },
        'share_of_voice': sov_data,
        'sentiment_analysis': sentiment_comparison,
        'brand_health': health_scores,
        'rankings': {
            'sov_ranking': [e for e in sov_data['share_of_voice'] if e['brand'] != 'Other/Untracked'][:10],
            'sentiment_ranking': [e for e in sentiment_comparison['comparison']][:10],
            'health_ranking': health_scores[:10]
        },
        'historical_comparison': historical,
        'insights': insights,
        'recommendations': generate_recommendations(health_scores, sov_data, sentiment_comparison)
    }
    
    # Save snapshot
    save_benchmark_snapshot(
        snapshot_date=period_end.strftime('%Y-%m-%d'),
        snapshot_type='monthly',
        data=report
    )
    
    return report


def get_historical_benchmark(month: int, year: int) -> Optional[Dict]:
    """Get historical benchmark data for comparison."""
    conn = get_db_connection()
    c = conn.cursor()
    
    # Look for previous month's snapshot
    prev_month = month - 1 if month > 1 else 12
    prev_year = year if month > 1 else year - 1
    
    c.execute('''
        SELECT data FROM benchmark_snapshots
        WHERE snapshot_type = 'monthly'
        AND strftime('%m', snapshot_date) = ?
        AND strftime('%Y', snapshot_date) = ?
    ''', (f'{prev_month:02d}', str(prev_year)))
    
    row = c.fetchone()
    conn.close()
    
    if row:
        return json.loads(row['data'])
    
    return None


def save_benchmark_snapshot(
    snapshot_date: str,
    snapshot_type: str,
    data: Dict
) -> int:
    """Save benchmark snapshot to database."""
    conn = get_db_connection()
    c = conn.cursor()
    
    # Calculate period
    date_obj = datetime.strptime(snapshot_date, '%Y-%m-%d')
    period_start = date_obj.replace(day=1)
    period_end = (period_start + timedelta(days=32)).replace(day=1) - timedelta(days=1)
    
    c.execute('''
        INSERT OR REPLACE INTO benchmark_snapshots
        (snapshot_date, snapshot_type, period_start, period_end, data)
        VALUES (?, ?, ?, ?, ?)
    ''', (
        snapshot_date,
        snapshot_type,
        period_start.strftime('%Y-%m-%d'),
        period_end.strftime('%Y-%m-%d'),
        json.dumps(data, default=str)
    ))
    
    snapshot_id = c.lastrowid
    conn.commit()
    conn.close()
    
    return snapshot_id


def generate_benchmark_insights(
    sov_data: Dict,
    sentiment_comparison: Dict,
    health_scores: List[Dict],
    historical: Optional[Dict] = None
) -> List[Dict]:
    """Generate automated insights from benchmark data."""
    insights = []
    
    # SoV Insights
    if sov_data['share_of_voice']:
        top_sov = sov_data['share_of_voice'][0]
        insights.append({
            'type': 'sov_leader',
            'priority': 'high',
            'message': f"{top_sov['brand']} leads Share of Voice at {top_sov['share_of_voice']:.1f}%",
            'data': top_sov
        })
        
        # Check for dominant player
        if top_sov['share_of_voice'] > 50:
            insights.append({
                'type': 'sov_dominance',
                'priority': 'medium',
                'message': f"Market dominance detected: {top_sov['brand']} has over 50% Share of Voice",
                'data': top_sov
            })
    
    # Sentiment Insights
    if sentiment_comparison['comparison']:
        top_sentiment = sentiment_comparison['comparison'][0]
        worst_sentiment = sentiment_comparison['comparison'][-1]
        
        insights.append({
            'type': 'sentiment_leader',
            'priority': 'high',
            'message': f"{top_sentiment['entity']} has highest sentiment ({top_sentiment['avg_sentiment']:.2f})",
            'data': {
                'entity': top_sentiment['entity'],
                'sentiment': top_sentiment['avg_sentiment']
            }
        })
        
        # Negative sentiment alert
        if worst_sentiment['avg_sentiment'] < -0.3:
            insights.append({
                'type': 'negative_sentiment',
                'priority': 'high',
                'message': f"{worst_sentiment['entity']} has concerning negative sentiment ({worst_sentiment['avg_sentiment']:.2f})",
                'data': worst_sentiment
            })
    
    # Health Score Insights
    if health_scores:
        avg_health = statistics.mean([h['health_score'] for h in health_scores])
        
        insights.append({
            'type': 'health_average',
            'priority': 'medium',
            'message': f"Average brand health score: {avg_health:.1f}/100",
            'data': {'average': avg_health}
        })
        
        # Alert for low health scores
        for h in health_scores:
            if h['health_score'] < 40:
                insights.append({
                    'type': 'health_warning',
                    'priority': 'high',
                    'message': f"{h['entity']} has low health score ({h['health_score']:.0f})",
                    'data': h
                })
    
    # Historical comparison insights
    if historical:
        # Compare SoV changes
        prev_sov = historical.get('share_of_voice', {}).get('share_of_voice', [])
        for current in sov_data['share_of_voice'][:5]:
            prev = next((p for p in prev_sov if p['brand'] == current['brand']), None)
            if prev:
                change = current['share_of_voice'] - prev.get('share_of_voice', 0)
                if abs(change) > 5:
                    direction = 'increased' if change > 0 else 'decreased'
                    insights.append({
                        'type': 'sov_change',
                        'priority': 'medium',
                        'message': f"{current['brand']}'s Share of Voice {direction} by {abs(change):.1f}pp",
                        'data': {
                            'entity': current['brand'],
                            'change': change,
                            'current': current['share_of_voice'],
                            'previous': prev.get('share_of_voice', 0)
                        }
                    })
    
    return insights


def generate_recommendations(
    health_scores: List[Dict],
    sov_data: Dict,
    sentiment_comparison: Dict
) -> List[Dict]:
    """Generate actionable recommendations based on benchmark data."""
    recommendations = []
    
    # Health-based recommendations
    for h in health_scores:
        if h['health_score'] < 40:
            recommendations.append({
                'entity': h['entity'],
                'priority': 'high',
                'category': 'health',
                'recommendation': f"Investigate negative factors affecting {h['entity']}'s brand health. Focus on {'sentiment improvement' if h['components']['sentiment_score'] < 50 else 'engagement increase'}.",
                'action_items': [
                    f"Monitor {h['entity']}'s mentions more frequently",
                    "Address any emerging negative trends",
                    "Evaluate marketing campaign effectiveness"
                ]
            })
    
    # SoV-based recommendations
    if sov_data['share_of_voice']:
        # Low SoV entities
        low_sov = [e for e in sov_data['share_of_voice'] if e['share_of_voice'] < 10 and e['brand'] != 'Other/Untracked']
        for entity in low_sov[:3]:
            recommendations.append({
                'entity': entity['brand'],
                'priority': 'medium',
                'category': 'visibility',
                'recommendation': f"{entity['brand']} has low Share of Voice ({entity['share_of_voice']:.1f}%). Consider increasing content marketing efforts.",
                'action_items': [
                    "Increase social media content frequency",
                    "Engage with user-generated content",
                    "Monitor competitor strategies for inspiration"
                ]
            })
    
    # Sentiment-based recommendations
    if sentiment_comparison['comparison']:
        # Negative sentiment entities
        negative_entities = [e for e in sentiment_comparison['comparison'] if e['avg_sentiment'] < 0]
        for entity in negative_entities[:3]:
            recommendations.append({
                'entity': entity['entity'],
                'priority': 'high',
                'category': 'sentiment',
                'recommendation': f"{entity['entity']} has negative sentiment ({entity['avg_sentiment']:.2f}). Implement sentiment improvement strategy.",
                'action_items': [
                    "Analyze negative feedback patterns",
                    "Develop response templates for common issues",
                    "Improve customer service touchpoints"
                ]
            })
    
    return recommendations


# =============================================================================
# REPORT EXPORT
# =============================================================================

def export_benchmark_report(
    report_type: str = 'monthly',
    month: int = None,
    year: int = None,
    format: str = 'json',
    output_path: str = None
) -> str:
    """
    Export benchmark report to file.
    
    Args:
        report_type: 'monthly', 'quarterly', or 'custom'
        month: Month to report
        year: Year to report
        format: 'json', 'pdf', or 'excel'
        output_path: Custom output path
    
    Returns:
        Path to exported file
    """
    report = generate_monthly_benchmark_report(month, year)
    
    timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
    filename = f"benchmark_report_{report['report_info']['period']}_{timestamp}"
    
    if output_path:
        filepath = Path(output_path)
    else:
        REPORTS_DIR.mkdir(parents=True, exist_ok=True)
        filepath = REPORTS_DIR / f"{filename}.json"
    
    if format == 'json':
        with open(filepath, 'w', encoding='utf-8') as f:
            json.dump(report, f, ensure_ascii=False, indent=2, default=str)
    
    elif format in ('pdf', 'excel'):
        # Use existing exports module
        from exports import generate_pdf_report, generate_excel_export
        
        if format == 'pdf':
            filepath = generate_pdf_report(
                report_type='competitor',
                days=30,
                output_path=str(REPORTS_DIR / f"{filename}.pdf")
            )
        else:
            filepath = generate_excel_export(
                export_type='competitor',
                days=30,
                output_path=str(REPORTS_DIR / f"{filename}.xlsx")
            )
    
    # Record in database
    conn = get_db_connection()
    c = conn.cursor()
    c.execute('''
        INSERT INTO benchmark_reports
        (report_name, report_type, period_start, period_end, file_path, file_format, status)
        VALUES (?, ?, ?, ?, ?, ?, 'completed')
    ''', (
        filename,
        report_type,
        report['report_info']['period_start'],
        report['report_info']['period_end'],
        str(filepath),
        format
    ))
    conn.commit()
    conn.close()
    
    return str(filepath)


def get_benchmark_report_history(limit: int = 20) -> List[Dict]:
    """Get list of generated benchmark reports."""
    conn = get_db_connection()
    c = conn.cursor()
    
    c.execute('''
        SELECT * FROM benchmark_reports
        ORDER BY generated_at DESC
        LIMIT ?
    ''', (limit,))
    
    reports = [dict(row) for row in c.fetchall()]
    conn.close()
    
    return reports


# =============================================================================
# SCHEDULED BENCHMARK REPORTS
# =============================================================================

def schedule_monthly_benchmark_report(
    email_recipients: List[str] = None,
    day_of_month: int = 1,
    hour: int = 8
) -> Dict:
    """
    Schedule monthly benchmark report generation and delivery.
    
    Args:
        email_recipients: List of email addresses
        day_of_month: Day of month to generate report
        hour: Hour to generate (0-23)
    
    Returns:
        Scheduled report configuration
    """
    from reports import create_scheduled_report
    
    report = create_scheduled_report(
        name=f'Monthly Competitor Benchmark Report',
        report_type='competitor',
        schedule_type='monthly',
        schedule_config={'day': day_of_month, 'hour': hour},
        days=30,  # Last 30 days
        email_recipients=email_recipients,
        email_subject='Monthly Competitor Benchmark Report - AZVIDI Social Listening'
    )
    
    return report


# =============================================================================
# API ENDPOINTS (for app.py)
# =============================================================================

def get_api_endpoints():
    """
    Return list of API endpoints to add to app.py.
    
    These endpoints should be added to app.py for REST API access.
    """
    return {
        '/api/benchmark/sov': {
            'methods': ['GET'],
            'function': 'get_share_of_voice',
            'description': 'Get Share of Voice data'
        },
        '/api/benchmark/sentiment': {
            'methods': ['GET'],
            'function': 'get_sentiment_comparison',
            'description': 'Get sentiment comparison across brands'
        },
        '/api/benchmark/health': {
            'methods': ['GET'],
            'function': 'get_health_benchmark',
            'description': 'Get brand health benchmark'
        },
        '/api/benchmark/report': {
            'methods': ['GET', 'POST'],
            'function': 'generate_benchmark_report',
            'description': 'Generate monthly benchmark report'
        },
        '/api/benchmark/history': {
            'methods': ['GET'],
            'function': 'get_benchmark_history',
            'description': 'Get historical benchmark reports'
        }
    }


# Initialize tables on module load
init_benchmark_tables()


if __name__ == '__main__':
    # Test the module
    print("Testing Competitor Benchmarking Module...")
    
    # Test SoV
    print("\n--- Share of Voice ---")
    sov = calculate_share_of_voice(days=30)
    print(f"Total mentions: {sov['total_mentions']}")
    print("Top 5 by SoV:")
    for entity in sov['share_of_voice'][:5]:
        print(f"  {entity['brand']}: {entity['share_of_voice']:.2f}%")
    
    # Test Sentiment Comparison
    print("\n--- Sentiment Comparison ---")
    sentiment = compare_sentiment(days=30)
    print(f"Entities analyzed: {sentiment['entities_analyzed']}")
    print("Top 3 by sentiment:")
    for entity in sentiment['comparison'][:3]:
        print(f"  {entity['entity']}: {entity['avg_sentiment']:.2f}")
    
    # Test Monthly Report
    print("\n--- Monthly Benchmark Report ---")
    report = generate_monthly_benchmark_report()
    print(f"Period: {report['report_info']['period']}")
    print(f"Insights generated: {len(report['insights'])}")
    print(f"Recommendations: {len(report['recommendations'])}")
    
    print("\n✅ Module test complete!")