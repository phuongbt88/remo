#!/usr/bin/env python3
"""
Social Listening Dashboard - Export Module
PDF and Excel/CSV export handlers for reports.

Features:
- PDF report generation with charts
- Excel/CSV data export
- Branded report templates
- Multi-sheet Excel exports
"""

from datetime import datetime, timedelta
from typing import Dict, List, Optional, Any
import sqlite3
import json
import io
import os
import tempfile
from pathlib import Path

# Database connection
DB_PATH = Path(__file__).parent.parent / 'data' / 'social_listening.db'

# Try to import optional dependencies
try:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, letter
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.units import inch, cm
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, Image, PageBreak
    from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT
    REPORTLAB_AVAILABLE = True
except ImportError:
    REPORTLAB_AVAILABLE = False
    print("Warning: reportlab not installed. PDF export will be disabled.")

try:
    import pandas as pd
    PANDAS_AVAILABLE = True
except ImportError:
    PANDAS_AVAILABLE = False
    print("Warning: pandas not installed. Excel export will be limited.")

try:
    from openpyxl import Workbook
    from openpyxl.styles import Font, Alignment, Border, Side, PatternFill
    from openpyxl.chart import LineChart, BarChart, PieChart, Reference
    from openpyxl.utils.dataframe import dataframe_to_rows
    OPENPYXL_AVAILABLE = True
except ImportError:
    OPENPYXL_AVAILABLE = False
    print("Warning: openpyxl not installed. Advanced Excel features will be disabled.")


def get_db_connection():
    """Get database connection with row factory."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


# =============================================================================
# PDF REPORT GENERATION
# =============================================================================

def generate_pdf_report(
    report_type: str = 'overview',
    days: int = 7,
    entities: List[str] = None,
    include_charts: bool = True,
    brand_name: str = 'AZVIDI',
    output_path: str = None
) -> str:
    """
    Generate a PDF report for social listening analytics.
    
    Args:
        report_type: Type of report ('overview', 'competitor', 'sentiment', 'health')
        days: Time period in days
        entities: Optional list of specific entities to include
        include_charts: Whether to include chart placeholders
        brand_name: Brand name for branding
        output_path: Optional output path (default: temp file)
    
    Returns:
        Path to generated PDF file
    """
    if not REPORTLAB_AVAILABLE:
        raise ImportError("reportlab is required for PDF generation. Install with: pip install reportlab")
    
    from analytics import (
        compare_competitors, get_sentiment_trends, detect_sentiment_anomalies,
        calculate_brand_health_score, get_all_brands_health
    )
    
    # Create output path if not provided
    if not output_path:
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        output_dir = Path(__file__).parent.parent / 'reports'
        output_dir.mkdir(parents=True, exist_ok=True)
        output_path = output_dir / f'social_listening_{report_type}_{timestamp}.pdf'
    
    # Create PDF document
    doc = SimpleDocTemplate(
        str(output_path),
        pagesize=A4,
        rightMargin=1*cm,
        leftMargin=1*cm,
        topMargin=2*cm,
        bottomMargin=2*cm
    )
    
    # Styles
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        'CustomTitle',
        parent=styles['Heading1'],
        fontSize=24,
        spaceAfter=30,
        alignment=TA_CENTER,
        textColor=colors.HexColor('#1e40af')
    )
    heading_style = ParagraphStyle(
        'CustomHeading',
        parent=styles['Heading2'],
        fontSize=14,
        spaceBefore=20,
        spaceAfter=10,
        textColor=colors.HexColor('#374151')
    )
    subheading_style = ParagraphStyle(
        'CustomSubheading',
        parent=styles['Heading3'],
        fontSize=12,
        spaceBefore=15,
        spaceAfter=8,
        textColor=colors.HexColor('#4b5563')
    )
    body_style = ParagraphStyle(
        'CustomBody',
        parent=styles['Normal'],
        fontSize=10,
        spaceAfter=10,
        leading=14
    )
    
    # Build document content
    content = []
    
    # Title and header
    content.append(Paragraph(f"{brand_name} - Social Listening Report", title_style))
    content.append(Paragraph(f"Report Type: {report_type.title()}", body_style))
    content.append(Paragraph(f"Period: Last {days} days", body_style))
    content.append(Paragraph(f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}", body_style))
    content.append(Spacer(1, 20))
    
    # Report content based on type
    if report_type == 'overview':
        content.extend(_generate_overview_section(days, styles, heading_style, body_style, subheading_style))
    elif report_type == 'competitor':
        content.extend(_generate_competitor_section(days, entities, styles, heading_style, body_style, subheading_style))
    elif report_type == 'sentiment':
        content.extend(_generate_sentiment_section(days, entities, styles, heading_style, body_style, subheading_style))
    elif report_type == 'health':
        content.extend(_generate_health_section(days, entities, styles, heading_style, body_style, subheading_style))
    elif report_type == 'benchmark':
        content.extend(_generate_benchmark_section(days, entities, styles, heading_style, body_style, subheading_style))
    
    # Footer
    content.append(Spacer(1, 30))
    content.append(Paragraph(f"Generated by {brand_name} Social Listening Dashboard", body_style))
    content.append(Paragraph(f"© {datetime.now().year} {brand_name}. All rights reserved.", body_style))
    
    # Build PDF
    doc.build(content)
    
    return str(output_path)


def _generate_overview_section(days, styles, heading_style, body_style, subheading_style) -> list:
    """Generate overview report section."""
    from analytics import compare_competitors
    
    content = []
    
    # Overview section
    content.append(Paragraph("Executive Summary", heading_style))
    
    # Get overview data
    conn = get_db_connection()
    c = conn.cursor()
    
    c.execute('''
        SELECT COUNT(*) as total FROM mentions 
        WHERE collected_at >= datetime('now', '-' || ? || ' days')
    ''', (days,))
    total_mentions = c.fetchone()['total']
    
    c.execute('''
        SELECT AVG(sentiment) as avg_sent FROM mentions 
        WHERE collected_at >= datetime('now', '-' || ? || ' days')
    ''', (days,))
    avg_sentiment = c.fetchone()['avg_sent'] or 0
    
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
    sentiment_dist = {row['sentiment_type']: row['count'] for row in c.fetchall()}
    
    c.execute('''
        SELECT platform, COUNT(*) as count 
        FROM mentions 
        WHERE collected_at >= datetime('now', '-' || ? || ' days')
        GROUP BY platform
        ORDER BY count DESC
    ''', (days,))
    platforms = c.fetchall()
    
    conn.close()
    
    # Summary table
    summary_data = [
        ['Metric', 'Value'],
        ['Total Mentions', str(total_mentions)],
        ['Average Sentiment', f'{avg_sentiment:.2f}'],
        ['Positive Mentions', str(sentiment_dist.get('positive', 0))],
        ['Negative Mentions', str(sentiment_dist.get('negative', 0))],
        ['Neutral Mentions', str(sentiment_dist.get('neutral', 0))],
    ]
    
    summary_table = Table(summary_data, colWidths=[3*inch, 2*inch])
    summary_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#1e40af')),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
        ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, -1), 10),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 8),
        ('TOPPADDING', (0, 0), (-1, -1), 8),
        ('GRID', (0, 0), (-1, -1), 1, colors.HexColor('#e5e7eb')),
    ]))
    content.append(summary_table)
    content.append(Spacer(1, 20))
    
    # Platform breakdown
    content.append(Paragraph("Platform Distribution", subheading_style))
    platform_data = [['Platform', 'Mentions', 'Percentage']]
    for p in platforms:
        pct = (p['count'] / total_mentions * 100) if total_mentions > 0 else 0
        platform_data.append([p['platform'], str(p['count']), f'{pct:.1f}%'])
    
    platform_table = Table(platform_data, colWidths=[2*inch, 1.5*inch, 1.5*inch])
    platform_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#374151')),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
        ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, -1), 9),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 6),
        ('GRID', (0, 0), (-1, -1), 1, colors.HexColor('#e5e7eb')),
    ]))
    content.append(platform_table)
    
    return content


def _generate_competitor_section(days, entities, styles, heading_style, body_style, subheading_style) -> list:
    """Generate competitor analysis section."""
    from analytics import compare_competitors, get_all_brands_health
    
    content = []
    
    content.append(Paragraph("Competitor Analysis", heading_style))
    
    # Get competitor comparison data
    comparison = compare_competitors(entities, days)
    
    # Competitor metrics table
    if comparison['metrics']:
        content.append(Paragraph("Competitor Metrics", subheading_style))
        
        table_data = [['Entity', 'Mentions', 'Avg Sentiment', 'Engagement', 'Growth %']]
        for m in comparison['metrics'][:10]:  # Top 10
            table_data.append([
                m['entity_name'],
                str(m['mention_count']),
                f"{m['avg_sentiment']:.2f}",
                str(m['total_engagement']),
                f"{m['mention_growth_rate']:.1f}%"
            ])
        
        table = Table(table_data, colWidths=[1.5*inch, 1*inch, 1.2*inch, 1*inch, 1*inch])
        table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#1e40af')),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
            ('ALIGN', (1, 0), (-1, -1), 'CENTER'),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, -1), 9),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 6),
            ('GRID', (0, 0), (-1, -1), 1, colors.HexColor('#e5e7eb')),
        ]))
        content.append(table)
    
    # Summary insights
    content.append(Spacer(1, 15))
    content.append(Paragraph("Key Insights", subheading_style))
    
    summary = comparison['summary']
    insights = [
        f"Total entities analyzed: {summary['entities_analyzed']}",
        f"Combined mentions: {summary['total_mentions']}",
        f"Average sentiment across entities: {summary['avg_sentiment_overall']:.2f}"
    ]
    
    for insight in insights:
        content.append(Paragraph(f"• {insight}", body_style))
    
    return content


def _generate_sentiment_section(days, entities, styles, heading_style, body_style, subheading_style) -> list:
    """Generate sentiment analysis section."""
    from analytics import get_sentiment_trends, detect_sentiment_anomalies
    
    content = []
    
    content.append(Paragraph("Sentiment Analysis", heading_style))
    
    # Get sentiment trends
    trends = get_sentiment_trends(entities[0] if entities else None, days)
    
    if trends:
        content.append(Paragraph("Sentiment Trends (Recent Period)", subheading_style))
        
        # Trend table
        table_data = [['Date', 'Brand', 'Mentions', 'Avg Sentiment', 'Engagement']]
        for t in trends[:20]:  # Limit to 20 rows
            table_data.append([
                t['period'],
                t['brand'] or 'N/A',
                str(t['mention_count']),
                f"{t['avg_sentiment']:.2f}",
                str(t['total_engagement'])
            ])
        
        table = Table(table_data, colWidths=[1*inch, 1.2*inch, 0.8*inch, 1.2*inch, 1*inch])
        table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#1e40af')),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
            ('ALIGN', (2, 0), (-1, -1), 'CENTER'),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, -1), 8),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 4),
            ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#e5e7eb')),
        ]))
        content.append(table)
    
    # Anomaly detection
    content.append(Spacer(1, 15))
    content.append(Paragraph("Detected Anomalies", subheading_style))
    
    anomalies = detect_sentiment_anomalies(entities[0] if entities else None, days)
    
    if anomalies:
        anomaly_data = [['Brand', 'Date', 'Sentiment', 'Expected', 'Severity']]
        for a in anomalies[:10]:
            anomaly_data.append([
                a['brand'],
                a['date'],
                f"{a['sentiment']:.2f}",
                f"{a['expected_sentiment']:.2f}",
                a['severity']
            ])
        
        anomaly_table = Table(anomaly_data, colWidths=[1.3*inch, 1*inch, 1*inch, 1*inch, 1*inch])
        anomaly_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#991b1b')),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
            ('ALIGN', (1, 0), (-1, -1), 'CENTER'),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, -1), 8),
            ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#e5e7eb')),
        ]))
        content.append(anomaly_table)
    else:
        content.append(Paragraph("No significant anomalies detected in the selected period.", body_style))
    
    return content


def _generate_health_section(days, entities, styles, heading_style, body_style, subheading_style) -> list:
    """Generate brand health section."""
    from analytics import get_all_brands_health, calculate_brand_health_score
    
    content = []
    
    content.append(Paragraph("Brand Health Scores", heading_style))
    
    # Get health scores
    health_scores = get_all_brands_health(days)
    
    if health_scores:
        content.append(Paragraph("Health Score Summary", subheading_style))
        
        table_data = [['Brand', 'Type', 'Health Score', 'Category', 'Alerts']]
        for h in health_scores:
            table_data.append([
                h['name'],
                h['type'],
                f"{h['health_score']:.0f}",
                h['health_category'].title(),
                str(h['alerts'])
            ])
        
        table = Table(table_data, colWidths=[1.5*inch, 1*inch, 1.2*inch, 1*inch, 0.8*inch])
        table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#1e40af')),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
            ('ALIGN', (2, 0), (-1, -1), 'CENTER'),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, -1), 9),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 6),
            ('GRID', (0, 0), (-1, -1), 1, colors.HexColor('#e5e7eb')),
        ]))
        content.append(table)
        
        # Legend
        content.append(Spacer(1, 10))
        content.append(Paragraph("Health Score Interpretation:", subheading_style))
        content.append(Paragraph("• Excellent (80-100): Strong brand presence and positive sentiment", body_style))
        content.append(Paragraph("• Good (60-79): Healthy metrics with room for improvement", body_style))
        content.append(Paragraph("• Fair (40-59): Moderate performance, monitor closely", body_style))
        content.append(Paragraph("• Poor (20-39): Requires attention and improvement strategy", body_style))
        content.append(Paragraph("• Critical (0-19): Immediate action needed", body_style))
    else:
        content.append(Paragraph("No brand health data available for the selected period.", body_style))
    
    return content


def _generate_benchmark_section(days, entities, styles, heading_style, body_style, subheading_style) -> list:
    """Generate competitor benchmark section using the competitor_benchmark module."""
    from competitor_benchmark import (
        calculate_share_of_voice, compare_sentiment, 
        generate_monthly_benchmark_report
    )
    from analytics import get_all_brands_health
    
    content = []
    
    content.append(Paragraph("Competitor Benchmark Report", heading_style))
    
    # Title
    content.append(Paragraph(f"Monthly Benchmark Analysis (Last {days} Days)", subheading_style))
    content.append(Spacer(1, 10))
    
    # Share of Voice section
    content.append(Paragraph("Share of Voice Analysis", subheading_style))
    
    sov_data = calculate_share_of_voice(entities, days)
    
    if sov_data['share_of_voice']:
        sov_table_data = [['Brand', 'Type', 'Mentions', 'SoV %', 'Avg Sentiment']]
        for e in sov_data['share_of_voice'][:15]:  # Top 15
            sov_table_data.append([
                e['brand'][:20],  # Truncate long names
                e.get('type', 'unknown'),
                str(e['mentions']),
                f"{e['share_of_voice']:.1f}%",
                f"{e['avg_sentiment']:.2f}" if e.get('avg_sentiment') else 'N/A'
            ])
        
        sov_table = Table(sov_table_data, colWidths=[2*inch, 1*inch, 1*inch, 1*inch, 1.2*inch])
        sov_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#059669')),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
            ('ALIGN', (2, 0), (-1, -1), 'CENTER'),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, -1), 9),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 6),
            ('GRID', (0, 0), (-1, -1), 1, colors.HexColor('#e5e7eb')),
        ]))
        content.append(sov_table)
    
    content.append(Spacer(1, 15))
    
    # Sentiment Comparison
    content.append(Paragraph("Sentiment Comparison", subheading_style))
    
    sentiment_data = compare_sentiment(entities, days)
    
    if sentiment_data['comparison']:
        sent_table_data = [['Entity', 'Avg Sentiment', 'Positive %', 'Neutral %', 'Negative %', 'Velocity']]
        for e in sentiment_data['comparison'][:15]:
            dist = e['sentiment_distribution']['percentages']
            sent_table_data.append([
                e['entity'][:20],
                f"{e['avg_sentiment']:.2f}",
                f"{dist['positive']:.1f}%",
                f"{dist['neutral']:.1f}%",
                f"{dist['negative']:.1f}%",
                f"{e['sentiment_velocity']:.4f}"
            ])
        
        sent_table = Table(sent_table_data, colWidths=[1.8*inch, 1*inch, 0.9*inch, 0.9*inch, 0.9*inch, 0.9*inch])
        sent_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#7c3aed')),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
            ('ALIGN', (1, 0), (-1, -1), 'CENTER'),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, -1), 9),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 6),
            ('GRID', (0, 0), (-1, -1), 1, colors.HexColor('#e5e7eb')),
        ]))
        content.append(sent_table)
    
    content.append(Spacer(1, 15))
    
    # Health Scores
    content.append(Paragraph("Brand Health Ranking", subheading_style))
    
    health_scores = get_all_brands_health(days)
    
    if health_scores:
        health_table_data = [['Rank', 'Brand', 'Type', 'Health Score', 'Category']]
        for i, h in enumerate(health_scores[:15], 1):
            health_table_data.append([
                str(i),
                h['name'][:20],
                h['type'],
                f"{h['health_score']:.0f}",
                h['health_category'].title()
            ])
        
        health_table = Table(health_table_data, colWidths=[0.5*inch, 1.8*inch, 1*inch, 1.2*inch, 1*inch])
        health_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#dc2626')),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
            ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, -1), 9),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 6),
            ('GRID', (0, 0), (-1, -1), 1, colors.HexColor('#e5e7eb')),
        ]))
        content.append(health_table)
    
    content.append(Spacer(1, 15))
    
    # Key Insights
    content.append(Paragraph("Key Insights", subheading_style))
    
    # Generate insights from the data
    insights = []
    if sov_data['share_of_voice']:
        top_brand = sov_data['share_of_voice'][0]
        insights.append(f"• {top_brand['brand']} leads Share of Voice at {top_brand['share_of_voice']:.1f}%")
    
    if sentiment_data['comparison']:
        top_sentiment = sentiment_data['comparison'][0]
        insights.append(f"• {top_sentiment['entity']} has highest sentiment score ({top_sentiment['avg_sentiment']:.2f})")
    
    if health_scores and health_scores[0]['health_score'] >= 80:
        insights.append(f"• {health_scores[0]['name']} shows excellent brand health ({health_scores[0]['health_score']:.0f})")
    
    for insight in insights:
        content.append(Paragraph(insight, body_style))
    
    # Summary
    content.append(Spacer(1, 20))
    content.append(Paragraph("Summary Statistics", subheading_style))
    content.append(Paragraph(f"• Total Mentions Analyzed: {sov_data['total_mentions']:,}", body_style))
    content.append(Paragraph(f"• Entities Tracked: {len(sov_data['share_of_voice'])}", body_style))
    content.append(Paragraph(f"• Period: Last {days} days", body_style))
    
    return content


# =============================================================================
# EXCEL/CSV EXPORT
# =============================================================================

def generate_excel_export(
    export_type: str = 'full',
    days: int = 7,
    entities: List[str] = None,
    output_path: str = None
) -> str:
    """
    Generate Excel export with multiple sheets.
    
    Args:
        export_type: Type of export ('full', 'mentions', 'analytics', 'health')
        days: Time period in days
        entities: Optional filter by entities
        output_path: Optional output path
    
    Returns:
        Path to generated Excel file
    """
    if not OPENPYXL_AVAILABLE:
        raise ImportError("openpyxl is required for Excel export. Install with: pip install openpyxl")
    
    from analytics import (
        compare_competitors, get_sentiment_trends, get_all_brands_health,
        calculate_share_of_voice
    )
    
    # Create output path if not provided
    if not output_path:
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        output_dir = Path(__file__).parent.parent / 'reports'
        output_dir.mkdir(parents=True, exist_ok=True)
        output_path = output_dir / f'social_listening_export_{timestamp}.xlsx'
    
    # Create workbook
    wb = Workbook()
    
    # Styles
    header_font = Font(bold=True, color='FFFFFF')
    header_fill = PatternFill(start_color='1e40af', end_color='1e40af', fill_type='solid')
    border = Border(
        left=Side(style='thin'),
        right=Side(style='thin'),
        top=Side(style='thin'),
        bottom=Side(style='thin')
    )
    
    # Sheet 1: Overview
    ws_overview = wb.active
    ws_overview.title = 'Overview'
    _populate_overview_sheet(ws_overview, days, header_font, header_fill, border)
    
    # Sheet 2: Mentions
    if export_type in ['full', 'mentions']:
        ws_mentions = wb.create_sheet('Mentions')
        _populate_mentions_sheet(ws_mentions, days, entities, header_font, header_fill, border)
    
    # Sheet 3: Competitor Analysis
    if export_type in ['full', 'analytics']:
        ws_competitor = wb.create_sheet('Competitor Analysis')
        _populate_competitor_sheet(ws_competitor, days, entities, header_font, header_fill, border)
    
    # Sheet 4: Sentiment Trends
    if export_type in ['full', 'analytics']:
        ws_sentiment = wb.create_sheet('Sentiment Trends')
        _populate_sentiment_sheet(ws_sentiment, days, entities, header_font, header_fill, border)
    
    # Sheet 5: Brand Health
    if export_type in ['full', 'health']:
        ws_health = wb.create_sheet('Brand Health')
        _populate_health_sheet(ws_health, days, header_font, header_fill, border)
    
    # Sheet 6: Share of Voice
    if export_type in ['full', 'analytics']:
        ws_sov = wb.create_sheet('Share of Voice')
        _populate_sov_sheet(ws_sov, days, entities, header_font, header_fill, border)
    
    # Save workbook
    wb.save(str(output_path))
    
    return str(output_path)


def _populate_overview_sheet(ws, days, header_font, header_fill, border):
    """Populate overview sheet."""
    conn = get_db_connection()
    c = conn.cursor()
    
    # Title
    ws['A1'] = 'AZVIDI Social Listening Dashboard'
    ws['A1'].font = Font(bold=True, size=16)
    ws['A2'] = f'Report Generated: {datetime.now().strftime("%Y-%m-%d %H:%M:%S")}'
    ws['A3'] = f'Period: Last {days} days'
    
    # Get summary data
    c.execute('''
        SELECT COUNT(*) as total FROM mentions 
        WHERE collected_at >= datetime('now', '-' || ? || ' days')
    ''', (days,))
    total_mentions = c.fetchone()['total']
    
    c.execute('''
        SELECT AVG(sentiment) as avg_sent FROM mentions 
        WHERE collected_at >= datetime('now', '-' || ? || ' days')
    ''', (days,))
    avg_sentiment = c.fetchone()['avg_sent'] or 0
    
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
    sentiment_dist = {row['sentiment_type']: row['count'] for row in c.fetchall()}
    
    conn.close()
    
    # Summary table
    row = 5
    headers = ['Metric', 'Value']
    for col, header in enumerate(headers, 1):
        cell = ws.cell(row=row, column=col, value=header)
        cell.font = header_font
        cell.fill = header_fill
        cell.border = border
    
    data = [
        ['Total Mentions', total_mentions],
        ['Average Sentiment', round(avg_sentiment, 2)],
        ['Positive Mentions', sentiment_dist.get('positive', 0)],
        ['Negative Mentions', sentiment_dist.get('negative', 0)],
        ['Neutral Mentions', sentiment_dist.get('neutral', 0)]
    ]
    
    for i, (metric, value) in enumerate(data, 1):
        ws.cell(row=row+i, column=1, value=metric).border = border
        ws.cell(row=row+i, column=2, value=value).border = border
    
    # Adjust column widths
    ws.column_dimensions['A'].width = 20
    ws.column_dimensions['B'].width = 15


def _populate_mentions_sheet(ws, days, entities, header_font, header_fill, border):
    """Populate mentions sheet."""
    conn = get_db_connection()
    c = conn.cursor()
    
    # Build query
    query = '''
        SELECT DATE(collected_at) as date, platform, brand, author, content, 
               sentiment, engagement, url
        FROM mentions 
        WHERE collected_at >= datetime('now', '-' || ? || ' days')
    '''
    params = [days]
    
    if entities:
        placeholders = ','.join(['?' for _ in entities])
        query += f' AND brand IN ({placeholders})'
        params.extend(entities)
    
    query += ' ORDER BY collected_at DESC LIMIT 1000'
    
    c.execute(query, params)
    mentions = c.fetchall()
    conn.close()
    
    # Headers
    headers = ['Date', 'Platform', 'Brand', 'Author', 'Content', 'Sentiment', 'Engagement', 'URL']
    for col, header in enumerate(headers, 1):
        cell = ws.cell(row=1, column=col, value=header)
        cell.font = header_font
        cell.fill = header_fill
        cell.border = border
    
    # Data
    for row_idx, mention in enumerate(mentions, 2):
        ws.cell(row=row_idx, column=1, value=mention['date']).border = border
        ws.cell(row=row_idx, column=2, value=mention['platform']).border = border
        ws.cell(row=row_idx, column=3, value=mention['brand']).border = border
        ws.cell(row=row_idx, column=4, value=mention['author']).border = border
        ws.cell(row=row_idx, column=5, value=mention['content'][:200] if mention['content'] else '').border = border
        ws.cell(row=row_idx, column=6, value=round(mention['sentiment'], 3) if mention['sentiment'] else 0).border = border
        ws.cell(row=row_idx, column=7, value=mention['engagement']).border = border
        ws.cell(row=row_idx, column=8, value=mention['url']).border = border
    
    # Adjust column widths
    ws.column_dimensions['A'].width = 12
    ws.column_dimensions['B'].width = 12
    ws.column_dimensions['C'].width = 15
    ws.column_dimensions['D'].width = 15
    ws.column_dimensions['E'].width = 50
    ws.column_dimensions['F'].width = 10
    ws.column_dimensions['G'].width = 12
    ws.column_dimensions['H'].width = 30


def _populate_competitor_sheet(ws, days, entities, header_font, header_fill, border):
    """Populate competitor analysis sheet."""
    from analytics import compare_competitors
    
    comparison = compare_competitors(entities, days)
    
    # Title
    ws['A1'] = 'Competitor Analysis'
    ws['A1'].font = Font(bold=True, size=14)
    
    # Headers
    headers = ['Entity', 'Mentions', 'Avg Sentiment', 'Total Engagement', 'Growth Rate %', 'Sentiment Velocity']
    for col, header in enumerate(headers, 1):
        cell = ws.cell(row=3, column=col, value=header)
        cell.font = header_font
        cell.fill = header_fill
        cell.border = border
    
    # Data
    for row_idx, m in enumerate(comparison['metrics'], 4):
        ws.cell(row=row_idx, column=1, value=m['entity_name']).border = border
        ws.cell(row=row_idx, column=2, value=m['mention_count']).border = border
        ws.cell(row=row_idx, column=3, value=round(m['avg_sentiment'], 3)).border = border
        ws.cell(row=row_idx, column=4, value=m['total_engagement']).border = border
        ws.cell(row=row_idx, column=5, value=round(m['mention_growth_rate'], 2)).border = border
        ws.cell(row=row_idx, column=6, value=round(m['sentiment_velocity'], 4)).border = border
    
    # Adjust column widths
    for col in range(1, 7):
        ws.column_dimensions[chr(64 + col)].width = 15


def _populate_sentiment_sheet(ws, days, entities, header_font, header_fill, border):
    """Populate sentiment trends sheet."""
    from analytics import get_sentiment_trends
    
    trends = get_sentiment_trends(entities[0] if entities else None, days)
    
    # Headers
    headers = ['Period', 'Brand', 'Mentions', 'Avg Sentiment', 'Min Sentiment', 'Max Sentiment', 'Total Engagement']
    for col, header in enumerate(headers, 1):
        cell = ws.cell(row=1, column=col, value=header)
        cell.font = header_font
        cell.fill = header_fill
        cell.border = border
    
    # Data
    for row_idx, t in enumerate(trends, 2):
        ws.cell(row=row_idx, column=1, value=t['period']).border = border
        ws.cell(row=row_idx, column=2, value=t['brand']).border = border
        ws.cell(row=row_idx, column=3, value=t['mention_count']).border = border
        ws.cell(row=row_idx, column=4, value=round(t['avg_sentiment'], 3)).border = border
        ws.cell(row=row_idx, column=5, value=round(t['min_sentiment'], 3)).border = border
        ws.cell(row=row_idx, column=6, value=round(t['max_sentiment'], 3)).border = border
        ws.cell(row=row_idx, column=7, value=t['total_engagement']).border = border
    
    # Adjust column widths
    for col in range(1, 8):
        ws.column_dimensions[chr(64 + col)].width = 14


def _populate_health_sheet(ws, days, header_font, header_fill, border):
    """Populate brand health sheet."""
    from analytics import get_all_brands_health
    
    health_scores = get_all_brands_health(days)
    
    # Headers
    headers = ['Brand', 'Type', 'Health Score', 'Category', 'Alerts Count']
    for col, header in enumerate(headers, 1):
        cell = ws.cell(row=1, column=col, value=header)
        cell.font = header_font
        cell.fill = header_fill
        cell.border = border
    
    # Data
    for row_idx, h in enumerate(health_scores, 2):
        ws.cell(row=row_idx, column=1, value=h['name']).border = border
        ws.cell(row=row_idx, column=2, value=h['type']).border = border
        ws.cell(row=row_idx, column=3, value=round(h['health_score'], 1)).border = border
        ws.cell(row=row_idx, column=4, value=h['health_category']).border = border
        ws.cell(row=row_idx, column=5, value=h['alerts']).border = border
    
    # Adjust column widths
    ws.column_dimensions['A'].width = 20
    ws.column_dimensions['B'].width = 12
    ws.column_dimensions['C'].width = 15
    ws.column_dimensions['D'].width = 12
    ws.column_dimensions['E'].width = 15


def _populate_sov_sheet(ws, days, entities, header_font, header_fill, border):
    """Populate share of voice sheet."""
    from analytics import calculate_share_of_voice
    
    sov = calculate_share_of_voice(entities, days)
    
    # Headers
    headers = ['Brand', 'Mentions', 'Share of Voice %', 'Avg Sentiment']
    for col, header in enumerate(headers, 1):
        cell = ws.cell(row=1, column=col, value=header)
        cell.font = header_font
        cell.fill = header_fill
        cell.border = border
    
    # Data
    for row_idx, s in enumerate(sov, 2):
        ws.cell(row=row_idx, column=1, value=s['brand']).border = border
        ws.cell(row=row_idx, column=2, value=s['mentions']).border = border
        ws.cell(row=row_idx, column=3, value=round(s['share_of_voice'], 2)).border = border
        ws.cell(row=row_idx, column=4, value=round(s['avg_sentiment'], 3)).border = border
    
    # Adjust column widths
    for col in range(1, 5):
        ws.column_dimensions[chr(64 + col)].width = 18


def generate_csv_export(
    export_type: str = 'mentions',
    days: int = 7,
    entities: List[str] = None
) -> str:
    """
    Generate CSV export.
    
    Returns:
        CSV content as string
    """
    import csv
    from io import StringIO
    
    output = StringIO()
    writer = csv.writer(output)
    
    conn = get_db_connection()
    c = conn.cursor()
    
    if export_type == 'mentions':
        # Headers
        writer.writerow(['Date', 'Platform', 'Brand', 'Author', 'Content', 'Sentiment', 'Engagement'])
        
        # Query
        query = '''
            SELECT DATE(collected_at) as date, platform, brand, author, content, 
                   sentiment, engagement
            FROM mentions 
            WHERE collected_at >= datetime('now', '-' || ? || ' days')
        '''
        params = [days]
        
        if entities:
            placeholders = ','.join(['?' for _ in entities])
            query += f' AND brand IN ({placeholders})'
            params.extend(entities)
        
        query += ' ORDER BY collected_at DESC LIMIT 10000'
        
        c.execute(query, params)
        for row in c.fetchall():
            writer.writerow([
                row['date'], row['platform'], row['brand'], row['author'],
                row['content'][:200] if row['content'] else '',
                round(row['sentiment'], 3) if row['sentiment'] else 0,
                row['engagement']
            ])
    
    conn.close()
    return output.getvalue()


# =============================================================================
# BRANDED REPORT TEMPLATES
# =============================================================================

def generate_custom_report(
    title: str,
    sections: List[str],
    days: int = 7,
    entities: List[str] = None,
    brand_name: str = 'AZVIDI',
    brand_logo: str = None,
    output_format: str = 'pdf'
) -> str:
    """
    Generate a custom branded report.
    
    Args:
        title: Report title
        sections: List of sections to include ('overview', 'competitor', 'sentiment', 'health')
        days: Time period in days
        entities: Optional entity filter
        brand_name: Brand name for branding
        brand_logo: Optional path to logo image
        output_format: 'pdf' or 'excel'
    
    Returns:
        Path to generated file
    """
    if output_format == 'pdf':
        # Generate PDF report with custom sections
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        output_dir = Path(__file__).parent.parent / 'reports'
        output_dir.mkdir(parents=True, exist_ok=True)
        output_path = output_dir / f'{title.replace(" ", "_")}_{timestamp}.pdf'
        
        # Generate report for each section and combine
        # For now, use first section type
        report_type = sections[0] if sections else 'overview'
        return generate_pdf_report(
            report_type=report_type,
            days=days,
            entities=entities,
            brand_name=brand_name,
            output_path=str(output_path)
        )
    else:
        return generate_excel_export(
            export_type='full',
            days=days,
            entities=entities
        )