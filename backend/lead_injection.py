#!/usr/bin/env python3
"""
Automated Lead Injection Module for COKA CRM Integration

This module bridges the social-listening intent detector with COKA CRM:
1. Fetches high-intent mentions from social-listening database
2. Transforms them into COKA CRM lead format
3. Injects them into the CRM via the integration API

AZV-60: Implement Automated Lead Injection into COKA CRM
"""

import sqlite3
import requests
import json
import logging
import uuid
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Any
from dataclasses import dataclass, asdict
import sys
import os

# Add path for imports
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from intent_detector import detect_intent as detect_intent_signal

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Configuration - Use relative paths based on script location
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
SOCIAL_LISTENING_DB = os.path.join(SCRIPT_DIR, '..', 'data', 'social_listening.db')
SOCIAL_LISTENING_DB = os.path.normpath(SOCIAL_LISTENING_DB)
CRM_API_URL = 'http://127.0.0.1:5002'  # COKA CRM Integration API
CRM_DB_PATH = '/root/.openclaw/workspace/data/crm_brain.db'

# High-intent thresholds
MIN_INTENT_SCORE = 0.5  # Minimum score to consider as high-intent
MIN_TRANSACTIONAL_SIGNALS = 1  # At least one transactional signal required

# Lead source mapping
PLATFORM_TO_SOURCE = {
    'facebook': 'Facebook Mention',
    'tiktok': 'TikTok Mention',
    'youtube': 'YouTube Comment',
    'zalo': 'Zalo Message',
    'google': 'Google Review',
    'rss': 'RSS Feed',
    'duckduckgo': 'Web Search'
}

# Project mapping from brand mentions
BRAND_TO_PROJECT = {
    'Phú Long': 'PHÚ LONG PROJECTS',
    'PHU LONG': 'PHÚ LONG PROJECTS',
    'phulong': 'PHÚ LONG PROJECTS',
    'Vạn Xuân Group': 'VẠN XUÂN PROJECTS',
    'Van Xuan Group': 'VẠN XUÂN PROJECTS',
    'Vạn Xuân': 'VẠN XUÂN PROJECTS',
    'Nam Group': 'NAM GROUP PROJECTS',
    'NAM GROUP': 'NAM GROUP PROJECTS',
    'namgroup': 'NAM GROUP PROJECTS',
    'Đất Xanh': 'ĐẤT XANH PROJECTS',
    'Dat Xanh': 'ĐẤT XANH PROJECTS',
    'DAT XANH': 'ĐẤT XANH PROJECTS',
    'Wyndham': 'WYNDHAM PROJECTS',
    'Wyndham Hotels': 'WYNDHAM PROJECTS',
    'Wyndham Garden': 'WYNDHAM PROJECTS',
    'Wyndham Grand': 'WYNDHAM PROJECTS',
    'The Infinity': 'THE INFINITY',
    'Imperial Place': 'IMPERIAL PLACE',
    'Imperial Oasis': 'IMPERIAL OASIS',
}

# Tier mapping based on intent score
INTENT_TO_TIER = {
    (0.8, 1.0): 'HOT',
    (0.6, 0.8): 'WARM',
    (0.5, 0.6): 'NURTURE',
    (0.0, 0.5): 'COLD'
}


@dataclass
class HighIntentLead:
    """Represents a high-intent lead from social mention."""
    mention_id: str
    content: str
    author: str
    platform: str
    sentiment: float
    brand: str
    posted_at: str
    intent_score: float
    transactional_signals: List[str]
    commercial_signals: List[str]
    entities: Dict[str, List[str]]
    
    # Derived fields
    estimated_project: Optional[str] = None
    estimated_name: Optional[str] = None
    estimated_contact: Optional[str] = None


class LeadInjector:
    """
    Inject high-intent leads from social listening into COKA CRM.
    """
    
    def __init__(self, social_db_path: str = SOCIAL_LISTENING_DB,
                 crm_api_url: str = CRM_API_URL,
                 crm_db_path: str = CRM_DB_PATH):
        self.social_db_path = social_db_path
        self.crm_api_url = crm_api_url
        self.crm_db_path = crm_db_path
        self._synced_ids = set()
        self._load_synced_ids()
    
    def _load_synced_ids(self):
        """Load previously synced mention IDs to avoid duplicates."""
        try:
            conn = sqlite3.connect(self.crm_db_path)
            cursor = conn.cursor()
            
            # Create sync tracking table if not exists
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS lead_sync_tracking (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    mention_id TEXT UNIQUE,
                    lead_id TEXT,
                    synced_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    intent_score REAL,
                    platform TEXT,
                    brand TEXT
                )
            ''')
            conn.commit()
            
            # Load synced IDs
            cursor.execute('SELECT mention_id FROM lead_sync_tracking')
            self._synced_ids = {row[0] for row in cursor.fetchall()}
            
            conn.close()
            logger.info(f"Loaded {len(self._synced_ids)} previously synced mention IDs")
        except Exception as e:
            logger.warning(f"Could not load sync tracking: {e}")
            self._synced_ids = set()
    
    def _get_social_db_connection(self) -> sqlite3.Connection:
        """Get connection to social listening database."""
        return sqlite3.connect(self.social_db_path)
    
    def _get_crm_db_connection(self) -> sqlite3.Connection:
        """Get connection to CRM database."""
        return sqlite3.connect(self.crm_db_path)
    
    def fetch_high_intent_mentions(self, 
                                    days: int = 7,
                                    min_score: float = MIN_INTENT_SCORE,
                                    limit: int = 100) -> List[HighIntentLead]:
        """
        Fetch high-intent mentions from social listening database.
        
        Args:
            days: Time range in days
            min_score: Minimum intent score threshold
            limit: Maximum number of mentions to process
            
        Returns:
            List of HighIntentLead objects
        """
        conn = self._get_social_db_connection()
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        
        # Get mentions within time range
        cursor.execute('''
            SELECT id, content, author, platform, sentiment, brand, 
                   posted_at, metadata, collected_at
            FROM mentions 
            WHERE collected_at >= datetime('now', '-' || ? || ' days')
            ORDER BY collected_at DESC
            LIMIT ?
        ''', (days, limit * 3))  # Fetch more to filter
        
        rows = cursor.fetchall()
        conn.close()
        
        high_intent_leads = []
        
        for row in rows:
            # Skip already synced
            if row['id'] in self._synced_ids:
                continue
            
            # Analyze intent
            try:
                intent_result = detect_intent_signal(row['content'])
            except Exception as e:
                logger.warning(f"Intent detection failed for mention {row['id']}: {e}")
                continue
            
            # Filter by intent score
            if not intent_result['is_high_intent']:
                continue
            
            if intent_result['intent_score'] < min_score:
                continue
            
            # Require at least one transactional signal for lead creation
            if not intent_result['transactional']:
                continue
            
            lead = HighIntentLead(
                mention_id=row['id'],
                content=row['content'],
                author=row['author'] or 'Unknown',
                platform=row['platform'] or 'Unknown',
                sentiment=row['sentiment'] or 0.0,
                brand=row['brand'] or 'Unknown',
                posted_at=row['posted_at'] or datetime.now().isoformat(),
                intent_score=intent_result['intent_score'],
                transactional_signals=intent_result['transactional'],
                commercial_signals=intent_result['commercial'],
                entities=intent_result.get('entities', {})
            )
            
            # Derive project from brand/entities
            lead.estimated_project = self._derive_project(lead)
            
            # Derive contact info from content/author
            lead.estimated_name = self._derive_name(lead)
            
            high_intent_leads.append(lead)
            
            if len(high_intent_leads) >= limit:
                break
        
        # Sort by intent score
        high_intent_leads.sort(key=lambda x: x.intent_score, reverse=True)
        
        logger.info(f"Found {len(high_intent_leads)} high-intent leads from {len(rows)} mentions")
        return high_intent_leads
    
    def _derive_project(self, lead: HighIntentLead) -> Optional[str]:
        """Derive project interest from brand mentions and entities."""
        # Check brand first
        if lead.brand:
            for brand_key, project in BRAND_TO_PROJECT.items():
                if brand_key.lower() in lead.brand.lower():
                    return project
        
        # Check entities
        entities = lead.entities
        if 'partners' in entities:
            for partner in entities['partners']:
                for brand_key, project in BRAND_TO_PROJECT.items():
                    if brand_key.lower() in partner.lower():
                        return project
        
        if 'projects' in entities:
            return entities['projects'][0] if entities['projects'] else None
        
        return None
    
    def _derive_name(self, lead: HighIntentLead) -> str:
        """Derive lead name from author or content."""
        # Try to extract name from author
        if lead.author and lead.author != 'Unknown':
            # Clean up author name
            name = lead.author.strip()
            # Remove platform prefixes
            for prefix in ['fb_', 'tt_', 'yt_', 'zl_']:
                if name.startswith(prefix):
                    name = name[len(prefix):]
            return name
        
        # Fallback to "Lead from {Platform}"
        return f"Lead from {lead.platform.title()}"
    
    def _determine_tier(self, intent_score: float) -> str:
        """Determine lead tier based on intent score."""
        for (low, high), tier in INTENT_TO_TIER.items():
            if low <= intent_score < high:
                return tier
        return 'NURTURE'
    
    def inject_lead_to_crm(self, lead: HighIntentLead) -> Optional[str]:
        """
        Inject a high-intent lead into COKA CRM.
        
        Args:
            lead: HighIntentLead to inject
            
        Returns:
            Lead ID if successful, None otherwise
        """
        try:
            lead_id = str(uuid.uuid4())
            source = PLATFORM_TO_SOURCE.get(lead.platform.lower(), f'{lead.platform} Mention')
            tier = self._determine_tier(lead.intent_score)
            
            # Create lead record for CRM API
            lead_data = {
                'id': lead_id,
                'name': lead.estimated_name,
                'phone': None,  # Would need extraction from content
                'email': None,
                'project_interest': lead.estimated_project or 'General Inquiry',
                'lead_source': source,
                'budget_range': None,
                'timeline': None,
                'status': 'new',
                'lead_score': lead.intent_score * 100,  # Convert to 0-100 scale
                'notes': f"Auto-created from social mention. Intent: {lead.intent_score:.2f}\n"
                         f"Transactional: {', '.join(lead.transactional_signals)}\n"
                         f"Source: {lead.platform} - {lead.brand}\n"
                         f"Content: {lead.content[:500]}",
                'intent_signals': {
                    'transactional': lead.transactional_signals,
                    'commercial': lead.commercial_signals,
                    'entities': lead.entities
                },
                'tier': tier,
                'mention_id': lead.mention_id,
                'platform': lead.platform,
                'sentiment': lead.sentiment
            }
            
            # Try to inject via CRM API
            try:
                response = requests.post(
                    f"{self.crm_api_url}/api/leads",
                    json=lead_data,
                    timeout=10
                )
                
                if response.status_code == 201:
                    result = response.json()
                    lead_id = result.get('id', lead_id)
                    logger.info(f"Lead {lead_id} created via API from mention {lead.mention_id}")
                else:
                    logger.warning(f"API returned {response.status_code}, falling back to direct DB insert")
                    raise Exception(f"API error: {response.status_code}")
                    
            except Exception as api_error:
                # Fallback to direct database insert
                logger.info(f"Injecting lead directly to database: {lead_id}")
                lead_id = self._direct_db_insert(lead, lead_id, source, tier)
            
            # Track sync
            self._track_sync(lead, lead_id)
            
            return lead_id
            
        except Exception as e:
            logger.error(f"Failed to inject lead {lead.mention_id}: {e}")
            return None
    
    def _direct_db_insert(self, lead: HighIntentLead, lead_id: str, 
                          source: str, tier: str) -> str:
        """Insert lead directly into CRM database."""
        conn = self._get_crm_db_connection()
        cursor = conn.cursor()
        
        now = datetime.now().isoformat()
        
        cursor.execute('''
            INSERT INTO leads (
                id, name, phone, email, project_interest,
                lead_source, budget_range, timeline, status,
                lead_score, conversion_probability, notes,
                created_at, updated_at, engagement_score
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ''', (
            lead_id,
            lead.estimated_name,
            None,
            None,
            lead.estimated_project or 'General Inquiry',
            source,
            None,
            None,
            'new',
            lead.intent_score * 100,  # 0-100 scale
            lead.intent_score,  # Probability
            f"Auto-created from {lead.platform} mention. Intent: {lead.intent_score:.2f}. "
            f"Transactional signals: {', '.join(lead.transactional_signals[:3])}. "
            f"Platform: {lead.platform}, Brand: {lead.brand}",
            now,
            now,
            lead.sentiment * 100  # Engagement proxy
        ))
        
        conn.commit()
        conn.close()
        
        return lead_id
    
    def _track_sync(self, lead: HighIntentLead, lead_id: str):
        """Track synced mention to prevent duplicates."""
        try:
            conn = self._get_crm_db_connection()
            cursor = conn.cursor()
            
            cursor.execute('''
                INSERT OR IGNORE INTO lead_sync_tracking 
                (mention_id, lead_id, intent_score, platform, brand)
                VALUES (?, ?, ?, ?, ?)
            ''', (
                lead.mention_id,
                lead_id,
                lead.intent_score,
                lead.platform,
                lead.brand
            ))
            
            conn.commit()
            conn.close()
            
            self._synced_ids.add(lead.mention_id)
            
        except Exception as e:
            logger.warning(f"Failed to track sync: {e}")
    
    def run_injection(self, 
                       days: int = 7,
                       min_score: float = MIN_INTENT_SCORE,
                       limit: int = 50,
                       dry_run: bool = False) -> Dict[str, Any]:
        """
        Run the full lead injection process.
        
        Args:
            days: Days to look back for mentions
            min_score: Minimum intent score threshold
            limit: Maximum leads to process
            dry_run: If True, don't actually inject leads
            
        Returns:
            Summary of injection results
        """
        logger.info(f"Starting lead injection (days={days}, min_score={min_score}, limit={limit})")
        
        # Fetch high-intent mentions
        leads = self.fetch_high_intent_mentions(
            days=days,
            min_score=min_score,
            limit=limit
        )
        
        if dry_run:
            logger.info(f"DRY RUN: Would inject {len(leads)} leads")
            return {
                'success': True,
                'dry_run': True,
                'found': len(leads),
                'leads': [asdict(l) for l in leads[:5]]  # Return first 5 for preview
            }
        
        # Inject leads
        injected_ids = []
        failed_ids = []
        
        for lead in leads:
            lead_id = self.inject_lead_to_crm(lead)
            if lead_id:
                injected_ids.append(lead_id)
            else:
                failed_ids.append(lead.mention_id)
        
        result = {
            'success': True,
            'timestamp': datetime.now().isoformat(),
            'stats': {
                'found': len(leads),
                'injected': len(injected_ids),
                'failed': len(failed_ids),
                'skipped': len(self._synced_ids)
            },
            'injected_lead_ids': injected_ids,
            'failed_mentions': failed_ids
        }
        
        logger.info(f"Injection complete: {len(injected_ids)} leads injected, {len(failed_ids)} failed")
        
        return result
    
    def get_injection_stats(self) -> Dict[str, Any]:
        """Get statistics about lead injection."""
        try:
            conn = self._get_crm_db_connection()
            cursor = conn.cursor()
            
            # Total synced
            cursor.execute('SELECT COUNT(*) FROM lead_sync_tracking')
            total_synced = cursor.fetchone()[0]
            
            # By platform
            cursor.execute('''
                SELECT platform, COUNT(*) as count, AVG(intent_score) as avg_score
                FROM lead_sync_tracking
                GROUP BY platform
                ORDER BY count DESC
            ''')
            by_platform = [dict(zip(['platform', 'count', 'avg_score'], row)) 
                          for row in cursor.fetchall()]
            
            # By brand
            cursor.execute('''
                SELECT brand, COUNT(*) as count
                FROM lead_sync_tracking
                GROUP BY brand
                ORDER BY count DESC
                LIMIT 10
            ''')
            by_brand = [dict(zip(['brand', 'count'], row)) 
                       for row in cursor.fetchall()]
            
            # Recent syncs
            cursor.execute('''
                SELECT mention_id, lead_id, intent_score, platform, brand, synced_at
                FROM lead_sync_tracking
                ORDER BY synced_at DESC
                LIMIT 10
            ''')
            recent = [dict(zip(['mention_id', 'lead_id', 'intent_score', 'platform', 'brand', 'synced_at'], row))
                     for row in cursor.fetchall()]
            
            conn.close()
            
            return {
                'total_synced': total_synced,
                'by_platform': by_platform,
                'by_brand': by_brand,
                'recent_syncs': recent
            }
            
        except Exception as e:
            logger.error(f"Failed to get stats: {e}")
            return {'error': str(e)}


# Singleton instance
_injector_instance = None


def get_injector() -> LeadInjector:
    """Get or create singleton injector instance."""
    global _injector_instance
    if _injector_instance is None:
        _injector_instance = LeadInjector()
    return _injector_instance


def run_injection(days: int = 7, min_score: float = 0.5, 
                   limit: int = 50, dry_run: bool = False) -> Dict:
    """
    Run lead injection process.
    
    Args:
        days: Days to look back
        min_score: Minimum intent score
        limit: Maximum leads to process
        dry_run: Preview mode without injection
        
    Returns:
        Injection results
    """
    injector = get_injector()
    return injector.run_injection(
        days=days,
        min_score=min_score,
        limit=limit,
        dry_run=dry_run
    )


if __name__ == '__main__':
    import argparse
    
    parser = argparse.ArgumentParser(description='Inject high-intent leads into COKA CRM')
    parser.add_argument('--days', type=int, default=7, help='Days to look back')
    parser.add_argument('--min-score', type=float, default=0.5, help='Minimum intent score')
    parser.add_argument('--limit', type=int, default=50, help='Max leads to process')
    parser.add_argument('--dry-run', action='store_true', help='Preview without injection')
    parser.add_argument('--stats', action='store_true', help='Show injection stats')
    
    args = parser.parse_args()
    
    if args.stats:
        injector = get_injector()
        stats = injector.get_injection_stats()
        print(json.dumps(stats, indent=2, ensure_ascii=False))
    else:
        result = run_injection(
            days=args.days,
            min_score=args.min_score,
            limit=args.limit,
            dry_run=args.dry_run
        )
        print(json.dumps(result, indent=2, ensure_ascii=False))