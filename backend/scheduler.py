#!/usr/bin/env python3
"""
Data Collection Scheduler for Social Listening
Runs periodic data collection from all platforms
"""

import schedule
import time
import threading
import logging
from datetime import datetime
from pathlib import Path
import sys
import sqlite3
import json

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent))

from collectors.facebook_collector import FacebookCollector
from collectors.tiktok_collector import TikTokCollector  
from collectors.youtube_collector import YouTubeCollector
from sentiment_ai import analyze_sentiment

logger = logging.getLogger(__name__)

class DataCollectionScheduler:
    def __init__(self, db_path='../data/social_listening.db'):
        self.db_path = Path(__file__).parent.parent / 'data' / 'social_listening.db'
        self.collectors = {
            'facebook': FacebookCollector(),
            'tiktok': TikTokCollector(),
            'youtube': YouTubeCollector()
        }
        self.running = False
        self._init_scheduler()
    
    def _init_google_reviews_collector(self):
        """Initialize Google Reviews collector lazily."""
        try:
            from google_reviews_collector import get_collector
            return get_collector()
        except ImportError:
            logger.warning("google_reviews_collector not available")
            return None
    
    def _init_scheduler(self):
        """Initialize scheduled jobs."""
        # Collect data every 6 hours
        schedule.every(6).hours.do(self._collect_all)
        
        # Quick collection every hour
        schedule.every().hour.do(self._quick_collect)
        
        logger.info("Scheduler initialized")
    
    def get_tracked_entities(self):
        """Get list of tracked entities from database."""
        conn = sqlite3.connect(self.db_path)
        c = conn.cursor()
        c.execute('SELECT name, type, keywords FROM tracked_entities WHERE is_active = 1')
        entities = c.fetchall()
        conn.close()
        
        result = []
        for name, etype, keywords in entities:
            keyword_list = json.loads(keywords) if keywords else [name]
            result.append({
                'name': name,
                'type': etype,
                'keywords': keyword_list
            })
        return result
    
    def _collect_all(self):
        """Full collection from all platforms."""
        logger.info("Starting full data collection...")
        
        entities = self.get_tracked_entities()
        brands = [e['name'] for e in entities if e['type'] in ('brand', 'partner')]
        competitors = [e['name'] for e in entities if e['type'] == 'competitor']
        
        total_collected = 0
        
        # Collect Facebook mentions
        if self.collectors['facebook'].config.get('access_token'):
            for brand in brands + competitors:
                try:
                    mentions = self.collectors['facebook'].search_mentions(brand)
                    self.collectors['facebook'].save_mentions(mentions, brand)
                    total_collected += len(mentions)
                except Exception as e:
                    logger.error(f"Facebook collection error for {brand}: {e}")
                time.sleep(1)
        
        # Collect YouTube mentions
        if self.collectors['youtube'].config.get('api_key'):
            for brand in brands + competitors:
                try:
                    count = self.collectors['youtube'].collect_brands([brand])
                    total_collected += count
                except Exception as e:
                    logger.error(f"YouTube collection error for {brand}: {e}")
                time.sleep(1)
        
        # Collect Google Reviews
        try:
            google_reviews = self._init_google_reviews_collector()
            if google_reviews:
                result = google_reviews.collect_all_projects(max_per_project=50)
                total_collected += result.get('total_reviews', 0)
                logger.info(f"Google Reviews: {result.get('total_reviews', 0)} collected")
        except Exception as e:
            logger.error(f"Google Reviews collection error: {e}")
        
        logger.info(f"Full collection complete. Total: {total_collected} mentions")
        return total_collected
    
    def _quick_collect(self):
        """Quick collection - only recent mentions."""
        logger.info("Starting quick data collection...")
        # Implement quick collection logic here
        pass
    
    def start(self):
        """Start the scheduler."""
        self.running = True
        logger.info("Scheduler started")
        
        while self.running:
            schedule.run_pending()
            time.sleep(60)
    
    def stop(self):
        """Stop the scheduler."""
        self.running = False
        logger.info("Scheduler stopped")
    
    def run_once(self):
        """Run collection once (for testing)."""
        return self._collect_all()


if __name__ == '__main__':
    import json
    
    print("Data Collection Scheduler")
    print("=" * 50)
    
    scheduler = DataCollectionScheduler()
    
    # Get tracked entities
    entities = scheduler.get_tracked_entities()
    print(f"Tracked entities: {len(entities)}")
    for e in entities:
        print(f"  - {e['name']} ({e['type']})")
    
    print("\nTo run collection:")
    print("  scheduler.run_once()  # One-time collection")
    print("  scheduler.start()     # Start scheduled collection")
