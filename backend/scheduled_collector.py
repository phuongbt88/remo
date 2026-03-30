#!/usr/bin/env python3
"""
Scheduled Social Media Collector
Runs collection tasks on a schedule for all configured platforms.

Supports:
- Facebook Graph API (real data)
- TikTok Business API (real data)
- YouTube Data API v3 (real data)
- Zalo OA API (real data)
- Simulated data for testing
- Configurable schedules per platform
"""

import json
import time
import schedule
import threading
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional

# Import collectors
try:
    from facebook_collector import FacebookCollector, FacebookConfig, FacebookAuth
    FACEBOOK_AVAILABLE = True
except ImportError:
    FACEBOOK_AVAILABLE = False

try:
    from tiktok_collector import TikTokCollector, TikTokConfig, TikTokAuth
    TIKTOK_AVAILABLE = True
except ImportError:
    TIKTOK_AVAILABLE = False

try:
    from youtube_collector import YouTubeDataCollector, YouTubeConfig, YouTubeAuth
    YOUTUBE_AVAILABLE = True
except ImportError:
    YOUTUBE_AVAILABLE = False

try:
    from zalo_collector import ZaloOACollector, ZaloAuth, ZaloConfig
    ZALO_AVAILABLE = True
except ImportError:
    ZALO_AVAILABLE = False

from collector import SocialCollector, load_sample_data

# Configuration
CONFIG_DIR = Path(__file__).parent.parent / 'config'
FACEBOOK_CONFIG_PATH = CONFIG_DIR / 'facebook_config.json'
TIKTOK_CONFIG_PATH = CONFIG_DIR / 'tiktok_config.json'
YOUTUBE_CONFIG_PATH = CONFIG_DIR / 'youtube_config.json'
ZALO_CONFIG_PATH = CONFIG_DIR / 'zalo_config.json'


class ScheduledCollector:
    """
    Manages scheduled collection from multiple social media platforms.
    """
    
    def __init__(self):
        self.running = False
        self.thread = None
        self.last_run = {}
        self.results = []
    
    def load_facebook_config(self) -> Optional[Dict]:
        """Load Facebook configuration."""
        config_path = CONFIG_DIR / 'facebook_config.json'
        
        if not config_path.exists():
            # Try example config
            example_path = CONFIG_DIR / 'facebook_config.json.example'
            if example_path.exists():
                print(f"Facebook config not found. Copy {example_path} to {config_path} and configure.")
            return None
        
        with open(config_path, 'r') as f:
            return json.load(f)
    
    def collect_facebook(self):
        """Run Facebook collection."""
        if not FACEBOOK_AVAILABLE:
            print("Facebook collector not available - missing dependencies")
            return {'platform': 'facebook', 'success': False, 'error': 'not_available'}
        
        config = self.load_facebook_config()
        if not config:
            return {'platform': 'facebook', 'success': False, 'error': 'no_config'}
        
        # Check for required fields
        if not config.get('page_access_token') and not config.get('page_tokens'):
            print("No page access token configured")
            return {'platform': 'facebook', 'success': False, 'error': 'no_token'}
        
        pages_to_monitor = config.get('pages_to_monitor', [])
        if not pages_to_monitor:
            print("No pages configured for monitoring")
            return {'platform': 'facebook', 'success': False, 'error': 'no_pages'}
        
        brand_keywords = config.get('brand_keywords', [
            'AZVIDI', 'Phú Long', 'Vạn Xuân', 'Nam Group', 'Wyndham', 'Đất Xanh'
        ])
        
        collection_config = config.get('collection', {})
        days_back = collection_config.get('days_back', 7)
        max_posts = collection_config.get('max_posts_per_page', 50)
        
        # Create auth
        auth = FacebookAuth(
            app_id=config.get('app_id'),
            app_secret=config.get('app_secret'),
            page_access_token=config.get('page_access_token')
        )
        
        # Create collector
        collector = FacebookCollector(auth)
        
        # Run collection
        try:
            count = collector.collect_and_submit(
                page_ids=pages_to_monitor,
                brand_keywords=brand_keywords,
                days_back=days_back,
                max_posts_per_page=max_posts
            )
            
            result = {
                'platform': 'facebook',
                'success': True,
                'mentions_collected': count,
                'timestamp': datetime.now().isoformat()
            }
            self.results.append(result)
            self.last_run['facebook'] = datetime.now()
            return result
            
        except Exception as e:
            print(f"Facebook collection error: {e}")
            return {'platform': 'facebook', 'success': False, 'error': str(e)}
    
    def load_tiktok_config(self) -> Optional[Dict]:
        """Load TikTok configuration."""
        config_path = CONFIG_DIR / 'tiktok_config.json'
        
        if not config_path.exists():
            return None
        
        with open(config_path, 'r') as f:
            return json.load(f)
    
    def collect_tiktok(self):
        """Run TikTok collection."""
        if not TIKTOK_AVAILABLE:
            print("TikTok collector not available - missing dependencies")
            return {'platform': 'tiktok', 'success': False, 'error': 'not_available'}
        
        config = self.load_tiktok_config()
        if not config:
            return {'platform': 'tiktok', 'success': False, 'error': 'no_config'}
        
        # Check for required fields
        if not config.get('access_token') and not config.get('client_key'):
            print("No TikTok access token configured")
            return {'platform': 'tiktok', 'success': False, 'error': 'no_token'}
        
        hashtags = config.get('hashtags', [])
        usernames = config.get('usernames', [])
        if not hashtags and not usernames:
            print("No hashtags or usernames configured for monitoring")
            return {'platform': 'tiktok', 'success': False, 'error': 'no_targets'}
        
        brand_keywords = config.get('brand_keywords', [
            'AZVIDI', 'Phú Long', 'Vạn Xuân', 'Nam Group', 'Wyndham', 'Đất Xanh'
        ])
        
        collection_config = config.get('collection', {})
        videos_per_hashtag = collection_config.get('videos_per_hashtag', 50)
        
        # Create auth
        auth = TikTokAuth(
            client_key=config.get('client_key'),
            client_secret=config.get('client_secret'),
            access_token=config.get('access_token'),
            refresh_token=config.get('refresh_token')
        )
        
        # Create collector
        collector = TikTokCollector(auth)
        
        # Run collection
        try:
            count = collector.collect_and_submit(
                hashtags=hashtags,
                usernames=usernames,
                brand_keywords=brand_keywords,
                videos_per_hashtag=videos_per_hashtag
            )
            
            result = {
                'platform': 'tiktok',
                'success': True,
                'mentions_collected': count,
                'hashtags_scanned': len(hashtags),
                'users_scanned': len(usernames),
                'timestamp': datetime.now().isoformat()
            }
            self.results.append(result)
            self.last_run['tiktok'] = datetime.now()
            return result
            
        except Exception as e:
            print(f"TikTok collection error: {e}")
            return {'platform': 'tiktok', 'success': False, 'error': str(e)}
    
    def load_youtube_config(self) -> Optional[Dict]:
        """Load YouTube configuration."""
        config_path = CONFIG_DIR / 'youtube_config.json'
        
        if not config_path.exists():
            return None
        
        with open(config_path, 'r') as f:
            return json.load(f)
    
    def collect_youtube(self):
        """Run YouTube collection."""
        if not YOUTUBE_AVAILABLE:
            print("YouTube collector not available - missing dependencies")
            return {'platform': 'youtube', 'success': False, 'error': 'not_available'}
        
        config = self.load_youtube_config()
        if not config:
            return {'platform': 'youtube', 'success': False, 'error': 'no_config'}
        
        # Check for API key
        api_key = config.get('api_key')
        if not api_key or api_key == 'PLACEHOLDER_API_KEY':
            print("YouTube API key not configured")
            return {'platform': 'youtube', 'success': False, 'error': 'no_api_key'}
        
        # Get search queries and brand keywords
        search_queries = config.get('search_queries', [])
        brand_keywords = config.get('brand_keywords', [
            'AZVIDI', 'Phú Long', 'Vạn Xuân', 'Nam Group', 'Wyndham', 'Đất Xanh'
        ])
        channel_ids = config.get('channel_ids', [])
        
        if not search_queries and not channel_ids:
            print("No search queries or channel IDs configured for YouTube")
            return {'platform': 'youtube', 'success': False, 'error': 'no_targets'}
        
        collection_config = config.get('collection', {})
        max_results = collection_config.get('max_results_per_search', 50)
        max_comments = collection_config.get('max_comments_per_video', 100)
        videos_per_channel = collection_config.get('videos_per_channel', 25)
        
        # Create auth and collector
        auth = YouTubeAuth(api_key=api_key)
        collector = YouTubeDataCollector(auth)
        
        # Run collection
        try:
            count = collector.collect_and_submit(
                search_queries=search_queries,
                brand_keywords=brand_keywords,
                channel_ids=channel_ids,
                max_results_per_query=max_results,
                max_comments_per_video=max_comments,
                max_channel_videos=videos_per_channel
            )
            
            quota_stats = collector.get_quota_usage()
            
            result = {
                'platform': 'youtube',
                'success': True,
                'mentions_collected': count,
                'queries_searched': len(search_queries),
                'channels_scanned': len(channel_ids),
                'quota_used': quota_stats['used_quota'],
                'quota_remaining': quota_stats['remaining_quota'],
                'timestamp': datetime.now().isoformat()
            }
            self.results.append(result)
            self.last_run['youtube'] = datetime.now()
            return result
            
        except Exception as e:
            print(f"YouTube collection error: {e}")
            return {'platform': 'youtube', 'success': False, 'error': str(e)}
    
    def load_zalo_config(self) -> Optional[Dict]:
        """Load Zalo OA configuration."""
        config_path = CONFIG_DIR / 'zalo_config.json'
        
        if not config_path.exists():
            return None
        
        with open(config_path, 'r') as f:
            return json.load(f)
    
    def collect_zalo(self):
        """Run Zalo OA collection."""
        if not ZALO_AVAILABLE:
            print("Zalo OA collector not available - missing dependencies")
            return {'platform': 'zalo', 'success': False, 'error': 'not_available'}
        
        config = self.load_zalo_config()
        if not config:
            return {'platform': 'zalo', 'success': False, 'error': 'no_config'}
        
        # Check for required fields
        if not config.get('oa_access_token'):
            print("No Zalo OA access token configured")
            return {'platform': 'zalo', 'success': False, 'error': 'no_token'}
        
        # Get collection settings
        collection_config = config.get('collection', {})
        message_limit = collection_config.get('message_limit', 100)
        include_articles = collection_config.get('include_articles', True)
        include_messages = collection_config.get('include_messages', True)
        
        brand_keywords = config.get('brand_keywords', [
            'AZVIDI', 'Phú Long', 'Vạn Xuân', 'Nam Group', 'Wyndham', 'Đất Xanh'
        ])
        
        if not brand_keywords:
            print("No brand keywords configured")
            return {'platform': 'zalo', 'success': False, 'error': 'no_keywords'}
        
        # Create auth
        auth = ZaloAuth(
            oa_id=config.get('oa_id'),
            oa_access_token=config.get('oa_access_token'),
            refresh_token=config.get('refresh_token')
        )
        
        # Create collector
        collector = ZaloOACollector(auth)
        
        # Run collection
        try:
            stats = collector.collect_and_submit(
                brand_keywords=brand_keywords,
                include_articles=include_articles,
                include_messages=include_messages,
                message_limit=message_limit
            )
            
            result = {
                'platform': 'zalo',
                'success': True,
                'total_collected': stats['total_collected'],
                'messages_processed': stats['messages_processed'],
                'articles_processed': stats['articles_processed'],
                'comments_processed': stats['comments_processed'],
                'timestamp': datetime.now().isoformat()
            }
            
            if stats['errors']:
                result['errors'] = stats['errors']
            
            self.results.append(result)
            self.last_run['zalo'] = datetime.now()
            return result
            
        except Exception as e:
            print(f"Zalo collection error: {e}")
            return {'platform': 'zalo', 'success': False, 'error': str(e)}
    
    def collect_sample_data(self, count: int = 50):
        """Load sample data for testing."""
        try:
            success_count = load_sample_data(count)
            result = {
                'platform': 'sample',
                'success': True,
                'mentions_collected': success_count,
                'timestamp': datetime.now().isoformat()
            }
            self.results.append(result)
            self.last_run['sample'] = datetime.now()
            return result
        except Exception as e:
            print(f"Sample data error: {e}")
            return {'platform': 'sample', 'success': False, 'error': str(e)}
    
    def run_collection_cycle(self):
        """Run one collection cycle for all enabled platforms."""
        print(f"\n{'='*50}")
        print(f"Starting collection cycle at {datetime.now().isoformat()}")
        
        # Facebook
        if FACEBOOK_AVAILABLE:
            config = self.load_facebook_config()
            if config and config.get('enabled', True):
                print("Collecting from Facebook...")
                result = self.collect_facebook()
                print(f"Facebook result: {result}")
        
        # TikTok
        if TIKTOK_AVAILABLE:
            config = self.load_tiktok_config()
            if config and config.get('enabled', True):
                print("Collecting from TikTok...")
                result = self.collect_tiktok()
                print(f"TikTok result: {result}")
        
        # YouTube
        if YOUTUBE_AVAILABLE:
            config = self.load_youtube_config()
            if config and config.get('enabled', True):
                print("Collecting from YouTube...")
                result = self.collect_youtube()
                print(f"YouTube result: {result}")
        
        # Zalo OA
        if ZALO_AVAILABLE:
            config = self.load_zalo_config()
            if config and config.get('enabled', True):
                print("Collecting from Zalo OA...")
                result = self.collect_zalo()
                print(f"Zalo result: {result}")
        
        print(f"Collection cycle complete")
        print(f"{'='*50}\n")
    
    def start_schedule(self, interval_hours: int = 6):
        """Start scheduled collection."""
        if self.running:
            print("Scheduler already running")
            return
        
        self.running = True
        
        def run_scheduler():
            schedule.every(interval_hours).hours.do(self.run_collection_cycle)
            
            # Run once on start
            self.run_collection_cycle()
            
            while self.running:
                schedule.run_pending()
                time.sleep(60)
        
        self.thread = threading.Thread(target=run_scheduler, daemon=True)
        self.thread.start()
        print(f"Scheduler started - collecting every {interval_hours} hours")
    
    def stop_schedule(self):
        """Stop scheduled collection."""
        self.running = False
        schedule.clear()
        print("Scheduler stopped")
    
    def get_last_results(self, limit: int = 10) -> List[Dict]:
        """Get recent collection results."""
        return self.results[-limit:]


# Singleton instance
_scheduler = None

def get_scheduler() -> ScheduledCollector:
    """Get the global scheduler instance."""
    global _scheduler
    if _scheduler is None:
        _scheduler = ScheduledCollector()
    return _scheduler


def run_once():
    """Run a single collection cycle."""
    scheduler = get_scheduler()
    scheduler.run_collection_cycle()
    return scheduler.get_last_results()


def start_background(hours: int = 6):
    """Start background scheduled collection."""
    scheduler = get_scheduler()
    scheduler.start_schedule(interval_hours=hours)
    return scheduler


def stop_background():
    """Stop background collection."""
    global _scheduler
    if _scheduler:
        _scheduler.stop_schedule()


# CLI interface
if __name__ == "__main__":
    import argparse
    
    parser = argparse.ArgumentParser(description='Scheduled Social Media Collector')
    parser.add_argument('--run', action='store_true', help='Run single collection cycle')
    parser.add_argument('--start', action='store_true', help='Start scheduled collection')
    parser.add_argument('--stop', action='store_true', help='Stop scheduled collection')
    parser.add_argument('--sample', type=int, default=0, help='Load sample data (count)')
    parser.add_argument('--hours', type=int, default=6, help='Collection interval in hours')
    parser.add_argument('--setup-facebook', action='store_true', help='Setup Facebook config')
    parser.add_argument('--setup-tiktok', action='store_true', help='Setup TikTok config')
    parser.add_argument('--setup-youtube', action='store_true', help='Setup YouTube config')
    parser.add_argument('--setup-zalo', action='store_true', help='Setup Zalo OA config')
    
    args = parser.parse_args()
    
    if args.setup_facebook:
        # Create example config
        CONFIG_DIR.mkdir(parents=True, exist_ok=True)
        example_path = CONFIG_DIR / 'facebook_config.json.example'
        
        if not example_path.exists():
            with open(example_path, 'w') as f:
                json.dump({
                    "app_id": "YOUR_FACEBOOK_APP_ID",
                    "app_secret": "YOUR_FACEBOOK_APP_SECRET",
                    "page_access_token": "YOUR_PAGE_ACCESS_TOKEN",
                    "pages_to_monitor": ["PAGE_ID_1", "PAGE_ID_2"],
                    "brand_keywords": ["AZVIDI", "Phú Long", "Vạn Xuân"],
                    "collection": {
                        "days_back": 7,
                        "max_posts_per_page": 50,
                        "schedule_hours": 6
                    }
                }, f, indent=2)
        
        print(f"Example config created at: {example_path}")
        print("Copy to facebook_config.json and configure your credentials.")
    
    elif args.setup_tiktok:
        # Create example config
        CONFIG_DIR.mkdir(parents=True, exist_ok=True)
        example_path = CONFIG_DIR / 'tiktok_config.json.example'
        
        if not example_path.exists():
            with open(example_path, 'w') as f:
                json.dump({
                    "client_key": "YOUR_TIKTOK_CLIENT_KEY",
                    "client_secret": "YOUR_TIKTOK_CLIENT_SECRET",
                    "access_token": "YOUR_ACCESS_TOKEN",
                    "refresh_token": "YOUR_REFRESH_TOKEN",
                    "hashtags": ["AZVIDI", "PhuLong", "BatDongSan"],
                    "usernames": [],
                    "brand_keywords": ["AZVIDI", "Phú Long", "Vạn Xuân"],
                    "collection": {
                        "videos_per_hashtag": 50,
                        "comments_per_video": 100,
                        "schedule_hours": 6
                    }
                }, f, indent=2)
        
        print(f"Example config created at: {example_path}")
        print("Copy to tiktok_config.json and configure your credentials.")
    
    elif args.setup_youtube:
        # Create example config for YouTube
        CONFIG_DIR.mkdir(parents=True, exist_ok=True)
        example_path = CONFIG_DIR / 'youtube_config.json.example'
        
        if not example_path.exists():
            with open(example_path, 'w') as f:
                json.dump({
                    "api_key": "YOUR_YOUTUBE_API_KEY",
                    "enabled": True,
                    "quota_limit": 10000,
                    "rate_limit_delay": 1,
                    "search_queries": ["AZVIDI", "Phú Long", "Vạn Xuân", "Nam Group"],
                    "channel_ids": [],
                    "brand_keywords": ["AZVIDI", "COKA", "Phú Long", "Vạn Xuân", "Nam Group", "Đất Xanh"],
                    "collection": {
                        "max_results_per_search": 50,
                        "max_comments_per_video": 100,
                        "videos_per_channel": 25
                    },
                    "_comment": "To get a YouTube API Key: 1) Go to https://console.cloud.google.com 2) Create a project 3) Enable YouTube Data API v3 4) Create credentials (API Key)"
                }, f, indent=2)
        
        print(f"Example config created at: {example_path}")
        print("Copy to youtube_config.json and configure your API key.")
        print("\nHow to get YouTube API Key:")
        print("1. Go to https://console.cloud.google.com")
        print("2. Create a new project or select existing")
        print("3. Enable YouTube Data API v3")
        print("4. Create credentials > API Key")
        print("5. Add key to the config file")
    
    elif args.setup_zalo:
        # Create example config for Zalo OA
        CONFIG_DIR.mkdir(parents=True, exist_ok=True)
        example_path = CONFIG_DIR / 'zalo_config.json.example'
        
        if not example_path.exists():
            with open(example_path, 'w', encoding='utf-8') as f:
                json.dump({
                    "oa_id": "YOUR_ZALO_OA_ID",
                    "oa_access_token": "YOUR_OA_ACCESS_TOKEN",
                    "refresh_token": "YOUR_REFRESH_TOKEN_OPTIONAL",
                    
                    "group_ids": [],
                    "brand_keywords": ["AZVIDI", "COKA", "Phú Long", "Vạn Xuân", "Nam Group", "Đất Xanh"],
                    
                    "collection": {
                        "message_limit": 100,
                        "include_articles": True,
                        "include_messages": True,
                        "schedule_hours": 6
                    },
                    
                    "auto_response": {
                        "enabled": False,
                        "welcome_message": "Cảm ơn bạn đã liên hệ AZVIDI!"
                    },
                    
                    "_comment": "To get Zalo OA credentials: 1) Create OA at https://oa.zalo.me 2) Complete verification 3) Go to Settings > API & Webhooks 4) Generate OA Access Token"
                }, f, indent=2, ensure_ascii=False)
        
        print(f"Example config created at: {example_path}")
        print("Copy to zalo_config.json and configure your credentials.")
        print("\nHow to get Zalo OA Access Token:")
        print("1. Create Zalo Official Account at https://oa.zalo.me")
        print("2. Complete OA verification (business documents required)")
        print("3. Go to Settings > API & Webhooks")
        print("4. Generate OA Access Token")
        print("5. Copy oa_id and access_token to config file")
    
    elif args.run:
        results = run_once()
        print("Collection results:")
        for r in results:
            print(f"  {r}")
    
    elif args.start:
        scheduler = start_background(hours=args.hours)
        print(f"Scheduler started. Press Ctrl+C to stop.")
        try:
            while True:
                time.sleep(1)
        except KeyboardInterrupt:
            scheduler.stop_schedule()
    
    elif args.stop:
        stop_background()
        print("Scheduler stopped")
    
    elif args.sample > 0:
        scheduler = get_scheduler()
        result = scheduler.collect_sample_data(args.sample)
        print(f"Loaded {result.get('mentions_collected', 0)} sample mentions")
    
    else:
        parser.print_help()