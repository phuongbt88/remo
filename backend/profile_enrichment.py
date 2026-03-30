#!/usr/bin/env python3
"""
CRM Profile Enrichment Module
Links social mentions and sentiment data to COKA CRM profiles

Features:
- Match social mentions to CRM leads by phone, email, name
- Enrich profiles with sentiment data
- Calculate engagement scores from social activity
- Provide 360-degree customer view
- Track brand mentions per customer
"""

import sqlite3
import json
import re
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Tuple, Any
from pathlib import Path
import logging

# Setup logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Database paths
SOCIAL_DB_PATH = Path(__file__).parent.parent / 'data' / 'social_listening.db'
CRM_DB_PATH = Path('/root/.openclaw/workspace/data/crm_brain.db')


class ProfileEnrichment:
    """Handles enrichment of CRM profiles with social listening data."""
    
    def __init__(self, social_db_path=None, crm_db_path=None):
        self.social_db_path = social_db_path or SOCIAL_DB_PATH
        self.crm_db_path = crm_db_path or CRM_DB_PATH
    
    def get_social_db(self):
        """Get social listening database connection."""
        conn = sqlite3.connect(self.social_db_path)
        conn.row_factory = sqlite3.Row
        return conn
    
    def get_crm_db(self):
        """Get CRM database connection."""
        conn = sqlite3.connect(self.crm_db_path)
        conn.row_factory = sqlite3.Row
        return conn
    
    def match_mention_to_lead(self, mention: Dict) -> Optional[str]:
        """
        Try to match a social mention to a CRM lead.
        
        Matching rules:
        1. Phone number in content
        2. Email in content
        3. Name matching (fuzzy)
        
        Returns lead_id if matched, None otherwise.
        """
        content = mention.get('content', '').lower()
        author = mention.get('author', '').lower()
        
        crm_conn = self.get_crm_db()
        cursor = crm_conn.cursor()
        
        # Get all leads
        cursor.execute('SELECT id, name, phone, email FROM leads')
        leads = cursor.fetchall()
        crm_conn.close()
        
        for lead in leads:
            lead_name = (lead['name'] or '').lower()
            lead_phone = (lead['phone'] or '').replace(' ', '').replace('-', '')
            lead_email = (lead['email'] or '').lower()
            
            # Match by phone (various formats)
            if lead_phone:
                phone_patterns = [
                    lead_phone,
                    lead_phone.replace('0', '+84', 1),  # +84 format
                    '0' + lead_phone[-9:] if len(lead_phone) >= 9 else lead_phone,  # Local format
                ]
                for pattern in phone_patterns:
                    if pattern in content:
                        return lead['id']
            
            # Match by email
            if lead_email and lead_email in content:
                return lead['id']
            
            # Match by name (if author name matches or name mentioned)
            if lead_name:
                # Check if author matches lead name
                if lead_name in author:
                    return lead['id']
                # Check if full name is mentioned
                name_parts = lead_name.split()
                if len(name_parts) >= 2:
                    # Check for full name
                    if lead_name in content:
                        return lead['id']
        
        return None
    
    def get_lead_mentions(self, lead_id: str) -> Dict[str, Any]:
        """
        Get all social mentions linked to a lead.
        
        Returns summary of mentions with sentiment analysis.
        """
        social_conn = self.get_social_db()
        cursor = social_conn.cursor()
        
        # Get mentions linked to this lead
        cursor.execute('''
            SELECT * FROM lead_mentions 
            WHERE lead_id = ?
            ORDER by created_at DESC
        ''', (lead_id,))
        
        mentions = [dict(row) for row in cursor.fetchall()]
        social_conn.close()
        
        if not mentions:
            return {
                'lead_id': lead_id,
                'total_mentions': 0,
                'mentions': [],
                'sentiment_summary': None,
                'brand_mentions': {},
                'engagement_score': 0.0
            }
        
        # Calculate sentiment summary
        sentiments = [m['sentiment'] for m in mentions if m.get('sentiment') is not None]
        avg_sentiment = sum(sentiments) / len(sentiments) if sentiments else 0.0
        
        # Brand mention breakdown
        brand_counts = {}
        for m in mentions:
            brand = m.get('brand', 'unknown')
            brand_counts[brand] = brand_counts.get(brand, 0) + 1
        
        # Calculate engagement score (0-100)
        total_engagement = sum(m.get('engagement', 0) for m in mentions)
        engagement_score = min(100, total_engagement / 10)  # Scale to 0-100
        
        return {
            'lead_id': lead_id,
            'total_mentions': len(mentions),
            'mentions': mentions,
            'sentiment_summary': {
                'average': round(avg_sentiment, 3),
                'positive': len([s for s in sentiments if s > 0.3]),
                'negative': len([s for s in sentiments if s < -0.3]),
                'neutral': len([s for s in sentiments if -0.3 <= s <= 0.3])
            },
            'brand_mentions': brand_counts,
            'engagement_score': round(engagement_score, 2)
        }
    
    def enrich_lead_profile(self, lead_id: str) -> Dict[str, Any]:
        """
        Enrich a CRM lead profile with social listening data.
        
        Updates the lead's engagement_score and adds enrichment metadata.
        Returns the enrichment summary.
        """
        # Get mentions summary
        mentions_data = self.get_lead_mentions(lead_id)
        
        if mentions_data['total_mentions'] == 0:
            return {
                'lead_id': lead_id,
                'enriched': False,
                'message': 'No social mentions found for this lead'
            }
        
        # Update CRM lead
        crm_conn = self.get_crm_db()
        cursor = crm_conn.cursor()
        
        # Update engagement score
        cursor.execute('''
            UPDATE leads 
            SET engagement_score = ?, updated_at = ?
            WHERE id = ?
        ''', (mentions_data['engagement_score'], datetime.now().isoformat(), lead_id))
        
        crm_conn.commit()
        crm_conn.close()
        
        return {
            'lead_id': lead_id,
            'enriched': True,
            'engagement_score': mentions_data['engagement_score'],
            'sentiment_summary': mentions_data['sentiment_summary'],
            'mention_count': mentions_data['total_mentions'],
            'brand_breakdown': mentions_data['brand_mentions']
        }
    
    def get_customer_360(self, lead_id: str) -> Dict[str, Any]:
        """
        Get 360-degree customer view combining CRM and social data.
        
        Returns:
        - Lead profile from CRM
        - Social mentions and sentiment
        - Engagement metrics
        - Brand interactions
        - Recommendations
        """
        # Get CRM data
        crm_conn = self.get_crm_db()
        cursor = crm_conn.cursor()
        cursor.execute('SELECT * FROM leads WHERE id = ?', (lead_id,))
        lead = cursor.fetchone()
        
        if not lead:
            crm_conn.close()
            return {'error': 'Lead not found', 'lead_id': lead_id}
        
        lead_dict = dict(lead)
        
        # Get interactions
        cursor.execute('SELECT * FROM interactions WHERE lead_id = ? ORDER BY created_at DESC LIMIT 20', (lead_id,))
        interactions = [dict(row) for row in cursor.fetchall()]
        
        # Get predictions
        cursor.execute('SELECT * FROM predictions WHERE lead_id = ? ORDER BY created_at DESC LIMIT 5', (lead_id,))
        predictions = [dict(row) for row in cursor.fetchall()]
        
        crm_conn.close()
        
        # Get social mentions
        social_data = self.get_lead_mentions(lead_id)
        
        # Calculate combined engagement score
        crm_engagement = lead_dict.get('engagement_score', 0) or 0
        social_engagement = social_data.get('engagement_score', 0)
        combined_engagement = min(100, (crm_engagement + social_engagement) / 2)
        
        # Generate insights
        insights = self._generate_customer_insights(lead_dict, social_data)
        
        return {
            'lead_id': lead_id,
            'profile': lead_dict,
            'interactions': interactions,
            'predictions': predictions,
            'social_presence': {
                'mentions': social_data['mentions'][:10],  # Last 10 mentions
                'sentiment_summary': social_data['sentiment_summary'],
                'brand_mentions': social_data['brand_mentions'],
                'total_mentions': social_data['total_mentions']
            },
            'engagement': {
                'crm_score': crm_engagement,
                'social_score': social_engagement,
                'combined_score': round(combined_engagement, 2)
            },
            'insights': insights
        }
    
    def _generate_customer_insights(self, lead: Dict, social_data: Dict) -> List[Dict]:
        """Generate actionable insights for customer."""
        insights = []
        
        # Sentiment-based insights
        if social_data.get('sentiment_summary'):
            sentiment = social_data['sentiment_summary']
            if sentiment['average'] < -0.3:
                insights.append({
                    'type': 'risk',
                    'severity': 'high',
                    'message': 'Customer has negative sentiment trend in social mentions',
                    'recommendation': 'Consider proactive outreach to address concerns'
                })
            elif sentiment['average'] > 0.3:
                insights.append({
                    'type': 'opportunity',
                    'severity': 'medium',
                    'message': 'Customer has positive sentiment in social mentions',
                    'recommendation': 'Good candidate for referral program or testimonial'
                })
        
        # Brand mention insights
        brands = social_data.get('brand_mentions', {})
        if brands:
            # Check if mentioning competitors
            competitors = ['CEN', 'Vinhomes', 'Novaland', 'Hung Thinh']
            mentioned_competitors = [b for b in brands if b in competitors]
            if mentioned_competitors:
                insights.append({
                    'type': 'competitive',
                    'severity': 'medium',
                    'message': f'Customer has mentioned competitors: {", ".join(mentioned_competitors)}',
                    'recommendation': 'Review competitive positioning and value proposition'
                })
            
            # Check AZVIDI/Phú Long mentions (our brands)
            our_brands = ['AZVIDI', 'Phú Long', 'Vạn Xuân', 'Nam Group', 'Đất Xanh']
            our_mentions = sum(brands.get(b, 0) for b in our_brands)
            if our_mentions > 5:
                insights.append({
                    'type': 'engagement',
                    'severity': 'low',
                    'message': f'Customer has {our_mentions} mentions of our brands',
                    'recommendation': 'High brand awareness - consider loyalty rewards'
                })
        
        # Engagement level insight
        if social_data.get('engagement_score', 0) > 50:
            insights.append({
                'type': 'engagement',
                'severity': 'low',
                'message': 'High social engagement detected',
                'recommendation': 'Customer is actively engaged - prioritize for conversion'
            })
        
        return insights
    
    def scan_and_match_all(self) -> Dict[str, Any]:
        """
        Scan all social mentions and match to CRM leads.
        
        Returns summary of matches found.
        """
        social_conn = self.get_social_db()
        cursor = social_conn.cursor()
        
        # Get all unmatched mentions
        cursor.execute('''
            SELECT m.* FROM mentions m
            LEFT JOIN lead_mentions lm ON m.id = lm.mention_id
            WHERE lm.id IS NULL
        ''')
        
        mentions = [dict(row) for row in cursor.fetchall()]
        social_conn.close()
        
        matches = []
        for mention in mentions:
            lead_id = self.match_mention_to_lead(mention)
            if lead_id:
                matches.append({
                    'mention_id': mention['id'],
                    'lead_id': lead_id,
                    'platform': mention['platform'],
                    'author': mention['author'],
                    'matched_by': 'content_analysis'
                })
        
        if matches:
            self._save_matches(matches)
        
        return {
            'scanned': len(mentions),
            'matched': len(matches),
            'matches': matches[:20]  # Return first 20 for preview
        }
    
    def _save_matches(self, matches: List[Dict]):
        """Save matched mentions to lead_mentions table."""
        # Ensure table exists
        self._init_enrichment_tables()
        
        social_conn = self.get_social_db()
        cursor = social_conn.cursor()
        
        for match in matches:
            # Check if already linked
            cursor.execute('''
                SELECT id FROM lead_mentions 
                WHERE mention_id = ? AND lead_id = ?
            ''', (match['mention_id'], match['lead_id']))
            
            if not cursor.fetchone():
                cursor.execute('''
                    INSERT INTO lead_mentions (mention_id, lead_id, platform, author, matched_by, created_at)
                    VALUES (?, ?, ?, ?, ?, ?)
                ''', (
                    match['mention_id'],
                    match['lead_id'],
                    match['platform'],
                    match['author'],
                    match['matched_by'],
                    datetime.now().isoformat()
                ))
        
        social_conn.commit()
        social_conn.close()
    
    def _init_enrichment_tables(self):
        """Initialize enrichment tables in social listening database."""
        social_conn = self.get_social_db()
        cursor = social_conn.cursor()
        
        # Lead mentions junction table
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS lead_mentions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                mention_id INTEGER NOT NULL,
                lead_id TEXT NOT NULL,
                platform TEXT,
                author TEXT,
                matched_by TEXT,
                sentiment REAL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (mention_id) REFERENCES mentions(id)
            )
        ''')
        
        # Profile enrichment cache
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS profile_enrichments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                lead_id TEXT NOT NULL UNIQUE,
                last_enriched TIMESTAMP,
                mention_count INTEGER DEFAULT 0,
                avg_sentiment REAL,
                total_engagement INTEGER DEFAULT 0,
                brand_breakdown TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        
        social_conn.commit()
        social_conn.close()
    
    def auto_enrich(self) -> Dict[str, Any]:
        """
        Automatically match mentions and enrich all lead profiles.
        
        Returns summary of enrichment process.
        """
        # Scan and match
        match_result = self.scan_and_match_all()
        
        # Get all matched leads
        social_conn = self.get_social_db()
        cursor = social_conn.cursor()
        cursor.execute('SELECT DISTINCT lead_id FROM lead_mentions')
        lead_ids = [row['lead_id'] for row in cursor.fetchall()]
        social_conn.close()
        
        # Enrich each lead
        enrichment_results = []
        for lead_id in lead_ids:
            result = self.enrich_lead_profile(lead_id)
            enrichment_results.append(result)
        
        return {
            'scanned_mentions': match_result['scanned'],
            'matched_mentions': match_result['matched'],
            'enriched_leads': len([r for r in enrichment_results if r['enriched']]),
            'enrichment_details': enrichment_results
        }


# API endpoints for Flask integration
def get_enrichment_endpoints(app, profile_enrichment=None):
    """
    Add enrichment endpoints to a Flask app.
    
    Usage:
        from profile_enrichment import get_enrichment_endpoints, ProfileEnrichment
        app = Flask(__name__)
        pe = ProfileEnrichment()
        get_enrichment_endpoints(app, pe)
    """
    pe = profile_enrichment or ProfileEnrichment()
    
    @app.route('/api/enrichment/match', methods=['POST'])
    def match_mentions():
        """Match unlinked mentions to CRM leads."""
        result = pe.scan_and_match_all()
        return jsonify(result)
    
    @app.route('/api/enrichment/auto', methods=['POST'])
    def auto_enrich():
        """Auto-enrich all lead profiles."""
        result = pe.auto_enrich()
        return jsonify(result)
    
    @app.route('/api/enrichment/lead/<lead_id>', methods=['GET'])
    def get_lead_enrichment(lead_id):
        """Get enrichment data for a lead."""
        result = pe.enrich_lead_profile(lead_id)
        return jsonify(result)
    
    @app.route('/api/enrichment/360/<lead_id>', methods=['GET'])
    def get_customer_360(lead_id):
        """Get 360-degree customer view."""
        result = pe.get_customer_360(lead_id)
        return jsonify(result)
    
    @app.route('/api/enrichment/mentions/<lead_id>', methods=['GET'])
    def get_lead_mentions(lead_id):
        """Get all mentions for a lead."""
        result = pe.get_lead_mentions(lead_id)
        return jsonify(result)
    
    return app


if __name__ == '__main__':
    # Test the enrichment
    pe = ProfileEnrichment()
    
    # Initialize tables
    pe._init_enrichment_tables()
    
    # Test auto-enrichment
    print("Testing auto-enrichment...")
    result = pe.auto_enrich()
    print(f"Scanned: {result['scanned_mentions']} mentions")
    print(f"Matched: {result['matched_mentions']} mentions")
    print(f"Enriched: {result['enriched_leads']} leads")