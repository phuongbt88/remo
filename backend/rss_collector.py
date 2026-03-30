#!/usr/bin/env python3
"""
RSS News Feed Collector for Social Listening
Collects brand mentions from Vietnamese news RSS feeds

Features:
- Fetches RSS/Atom feeds from Vietnamese news sites
- Detects brand mentions in article titles and content
- Performs sentiment analysis on matched articles
- Deduplicates by article URL
- Stores mentions in database
"""

import json
import logging
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path
from typing import List, Dict, Optional, Any
from urllib.parse import urlparse
import hashlib
import re

# RSS parsing
try:
    import feedparser
    FEEDPARSER_AVAILABLE = True
except ImportError:
    FEEDPARSER_AVAILABLE = False

# HTTP requests
try:
    import requests
    REQUESTS_AVAILABLE = True
except ImportError:
    REQUESTS_AVAILABLE = False

# Sentiment analysis
try:
    from sentiment_ai import analyze_sentiment, get_analyzer
    SENTIMENT_AVAILABLE = True
except ImportError:
    SENTIMENT_AVAILABLE = False

# Setup logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Database path
DB_PATH = Path(__file__).parent.parent / 'data' / 'social_listening.db'
CONFIG_PATH = Path(__file__).parent.parent / 'config' / 'rss_feeds.json'


class RSSConfig:
    """RSS configuration management."""
    
    @staticmethod
    def load() -> Dict[str, Any]:
        """Load RSS configuration from file."""
        if not CONFIG_PATH.exists():
            return RSSConfig.create_default()
        
        try:
            with open(CONFIG_PATH, 'r', encoding='utf-8') as f:
                return json.load(f)
        except Exception as e:
            logger.error(f"Error loading RSS config: {e}")
            return RSSConfig.create_default()
    
    @staticmethod
    def save(config: Dict[str, Any]) -> bool:
        """Save RSS configuration to file."""
        try:
            CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
            with open(CONFIG_PATH, 'w', encoding='utf-8') as f:
                json.dump(config, f, ensure_ascii=False, indent=2)
            return True
        except Exception as e:
            logger.error(f"Error saving RSS config: {e}")
            return False
    
    @staticmethod
    def create_default() -> Dict[str, Any]:
        """Create default configuration."""
        default = {
            "feeds": [
                {
                    "id": "vnexpress",
                    "name": "VnExpress - Tin mới nhất",
                    "url": "https://vnexpress.net/rss/tin-moi-nhat.rss",
                    "category": "news",
                    "active": True
                },
                {
                    "id": "tuoitre",
                    "name": "Tuổi Trẻ - Tin mới",
                    "url": "https://tuoitre.vn/rss/tin-moi-nhat.rss",
                    "category": "news",
                    "active": True
                },
                {
                    "id": "dantri",
                    "name": "Dân Trí - Tin mới",
                    "url": "https://dantri.com.vn/rss/tin-moi.rss",
                    "category": "news",
                    "active": True
                },
                {
                    "id": "zingnews",
                    "name": "Zing News - Tin mới",
                    "url": "https://news.zing.vn/rss/tin-moi.rss",
                    "category": "news",
                    "active": True
                },
                {
                    "id": "cafef",
                    "name": "CafeF - Tin mới",
                    "url": "https://cafef.vn/rss/tin-moi.rss",
                    "category": "news",
                    "active": True
                },
                {
                    "id": "batdongsan",
                    "name": "Bất động sản",
                    "url": "https://batdongsan.com.vn/rss",
                    "category": "real_estate",
                    "active": True
                }
            ],
            "brand_keywords": [
                "AZVIDI", "Phú Long", "Vạn Xuân", "Nam Group", 
                "Wyndham", "Đất Xanh", "COKA", "COKA CRM"
            ],
            "collection": {
                "hours_back": 24,
                "max_articles_per_feed": 100,
                "deduplicate_by_url": True,
                "schedule_hours": 6
            }
        }
        RSSConfig.save(default)
        return default
    
    @staticmethod
    def get_feeds() -> List[Dict[str, Any]]:
        """Get list of RSS feeds."""
        config = RSSConfig.load()
        return config.get('feeds', [])
    
    @staticmethod
    def get_active_feeds() -> List[Dict[str, Any]]:
        """Get list of active RSS feeds."""
        feeds = RSSConfig.get_feeds()
        return [f for f in feeds if f.get('active', True)]
    
    @staticmethod
    def get_keywords() -> List[str]:
        """Get brand keywords for matching."""
        config = RSSConfig.load()
        return config.get('brand_keywords', [])
    
    @staticmethod
    def get_collection_settings() -> Dict[str, Any]:
        """Get collection settings."""
        config = RSSConfig.load()
        return config.get('collection', {
            "hours_back": 24,
            "max_articles_per_feed": 100
        })
    
    @staticmethod
    def add_feed(feed_id: str, name: str, url: str, category: str = "news") -> bool:
        """Add a new RSS feed."""
        config = RSSConfig.load()
        
        # Check for duplicate ID
        if any(f['id'] == feed_id for f in config.get('feeds', [])):
            logger.warning(f"Feed with ID {feed_id} already exists")
            return False
        
        # Check for duplicate URL
        if any(f['url'] == url for f in config.get('feeds', [])):
            logger.warning(f"Feed with URL {url} already exists")
            return False
        
        config.setdefault('feeds', []).append({
            'id': feed_id,
            'name': name,
            'url': url,
            'category': category,
            'active': True
        })
        
        return RSSConfig.save(config)
    
    @staticmethod
    def remove_feed(feed_id: str) -> bool:
        """Remove an RSS feed."""
        config = RSSConfig.load()
        original_count = len(config.get('feeds', []))
        
        config['feeds'] = [f for f in config.get('feeds', []) if f['id'] != feed_id]
        
        if len(config['feeds']) == original_count:
            logger.warning(f"Feed {feed_id} not found")
            return False
        
        return RSSConfig.save(config)
    
    @staticmethod
    def set_keywords(keywords: List[str]) -> bool:
        """Set brand keywords."""
        config = RSSConfig.load()
        config['brand_keywords'] = keywords
        return RSSConfig.save(config)


class RSSCollector:
    """RSS News Feed Collector for Vietnamese news sites."""
    
    def __init__(self, config: Optional[Dict] = None):
        """
        Initialize the RSS collector.
        
        Args:
            config: Optional configuration dict. If not provided, loads from file.
        """
        self.config = config or RSSConfig.load()
        self.feeds = self.config.get('feeds', [])
        self.brand_keywords = self.config.get('brand_keywords', [])
        self.brand_variations = self.config.get('brand_variations', {})
        self.project_keywords = self.config.get('project_keywords', [])
        self.collection_settings = self.config.get('collection', {
            'hours_back': 24,
            'max_articles_per_feed': 100
        })
        
        # Build expanded keyword list with all variations
        self._build_expanded_keywords()
        
        # Track processed URLs for deduplication
        self._processed_urls = set()
        self._load_processed_urls()
    
    def _build_expanded_keywords(self):
        """Build expanded keyword list including all variations."""
        self._all_keywords = list(set(self.brand_keywords))  # Start with base keywords
        
        # Add all variations
        for brand, variations in self.brand_variations.items():
            for var in variations:
                if var not in self._all_keywords:
                    self._all_keywords.append(var)
        
        # Add project keywords
        for proj in self.project_keywords:
            if proj not in self._all_keywords:
                self._all_keywords.append(proj)
        
        # Create lowercase mapping for case-insensitive matching
        self._keyword_lower_map = {kw.lower(): kw for kw in self._all_keywords}
        
        logger.info(f"Loaded {len(self._all_keywords)} keyword variations for matching")
    
    def _load_processed_urls(self):
        """Load previously processed URLs from database."""
        try:
            conn = sqlite3.connect(DB_PATH)
            c = conn.cursor()
            
            # Get URLs from mentions with source='RSS' or 'News' in last 30 days
            c.execute('''
                SELECT DISTINCT url FROM mentions 
                WHERE (platform = 'RSS' OR platform = 'News')
                AND url IS NOT NULL
                AND collected_at >= datetime('now', '-30 days')
            ''')
            
            for row in c.fetchall():
                if row[0]:
                    self._processed_urls.add(self._normalize_url(row[0]))
            
            conn.close()
            logger.info(f"Loaded {len(self._processed_urls)} previously processed URLs")
            
        except Exception as e:
            logger.warning(f"Could not load processed URLs: {e}")
    
    def _normalize_url(self, url: str) -> str:
        """Normalize URL for deduplication."""
        if not url:
            return ""
        
        # Remove query parameters and hash
        parsed = urlparse(url)
        normalized = f"{parsed.scheme}://{parsed.netloc}{parsed.path}"
        
        # Create hash for long URLs
        return hashlib.md5(normalized.encode()).hexdigest()
    
    def fetch_feed(self, feed_url: str, timeout: int = 30) -> Optional[Any]:
        """
        Fetch RSS feed from URL.
        
        Args:
            feed_url: RSS feed URL
            timeout: Request timeout in seconds
            
        Returns:
            Parsed feed object or None on error
        """
        if not FEEDPARSER_AVAILABLE:
            logger.error("feedparser not installed. Run: pip install feedparser")
            return None
        
        try:
            # Use requests first for better timeout handling
            if REQUESTS_AVAILABLE:
                headers = {
                    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36'
                }
                response = requests.get(feed_url, headers=headers, timeout=timeout)
                response.raise_for_status()
                
                # Parse with feedparser
                feed = feedparser.parse(response.content)
            else:
                # Fallback to feedparser's built-in fetching
                feed = feedparser.parse(feed_url)
            
            return feed
            
        except requests.exceptions.Timeout:
            logger.error(f"Timeout fetching feed: {feed_url}")
            return None
        except requests.exceptions.RequestException as e:
            logger.error(f"Error fetching feed {feed_url}: {e}")
            return None
        except Exception as e:
            logger.error(f"Error parsing feed {feed_url}: {e}")
            return None
    
    def parse_feed(self, feed) -> List[Dict[str, Any]]:
        """
        Parse RSS/Atom feed entries.
        
        Args:
            feed: Parsed feed object from feedparser
            
        Returns:
            List of article dicts with title, summary, link, published, author
        """
        if not feed:
            return []
        
        entries = []
        
        for entry in feed.entries:
            try:
                article = {
                    'title': entry.get('title', ''),
                    'summary': entry.get('summary', entry.get('description', '')),
                    'content': entry.get('content', [{}])[0].get('value', '') if entry.get('content') else '',
                    'link': entry.get('link', entry.get('url', '')),
                    'published': entry.get('published', entry.get('pubDate', '')),
                    'author': entry.get('author', entry.get('dc_creator', 'Unknown')),
                    'source': feed.feed.get('title', 'RSS Feed')
                }
                
                # Parse published date
                if entry.get('published_parsed'):
                    try:
                        article['published_date'] = datetime(
                            entry.published_parsed.tm_year,
                            entry.published_parsed.tm_mon,
                            entry.published_parsed.tm_mday,
                            entry.published_parsed.tm_hour,
                            entry.published_parsed.tm_min,
                            entry.published_parsed.tm_sec
                        )
                    except:
                        article['published_date'] = datetime.now()
                else:
                    article['published_date'] = datetime.now()
                
                entries.append(article)
                
            except Exception as e:
                logger.warning(f"Error parsing feed entry: {e}")
                continue
        
        return entries
    
    def extract_mentions(
        self, 
        entries: List[Dict[str, Any]], 
        brand_keywords: Optional[List[str]] = None
    ) -> List[Dict[str, Any]]:
        """
        Find brand mentions in articles.
        
        Args:
            entries: List of article dicts from parse_feed()
            brand_keywords: Optional list of keywords. If not provided, uses expanded keywords.
            
        Returns:
            List of articles that contain brand mentions
        """
        # Use expanded keywords if no override provided
        if not brand_keywords:
            brand_keywords = self._all_keywords if hasattr(self, '_all_keywords') else self.brand_keywords
        
        if not brand_keywords:
            logger.warning("No brand keywords configured")
            return []
        
        mentions = []
        
        for article in entries:
            # Combine title, summary, and content for matching
            text_to_match = f"{article.get('title', '')} {article.get('summary', '')} {article.get('content', '')}"
            text_lower = text_to_match.lower()
            
            # Find matching keywords (case-insensitive)
            matched_keywords = []
            matched_brands = set()
            
            for keyword in brand_keywords:
                kw_lower = keyword.lower()
                if kw_lower in text_lower:
                    matched_keywords.append(keyword)
                    # Try to find the main brand name for this keyword
                    main_brand = self._find_main_brand(keyword)
                    if main_brand:
                        matched_brands.add(main_brand)
            
            if matched_keywords:
                article['matched_keywords'] = matched_keywords
                article['matched_brands'] = list(matched_brands) if matched_brands else matched_keywords
                mentions.append(article)
        
        return mentions
    
    def _find_main_brand(self, keyword: str) -> Optional[str]:
        """Find the main brand name for a keyword variation."""
        kw_lower = keyword.lower()
        
        # Check brand_variations mapping
        for brand, variations in self.brand_variations.items():
            if keyword in variations or kw_lower in [v.lower() for v in variations]:
                return brand
            if brand.lower() == kw_lower:
                return brand
        
        # Check project keywords
        for proj in self.project_keywords:
            if proj.lower() == kw_lower:
                return proj
        
        # Check direct brand keywords
        for brand in self.brand_keywords:
            if brand.lower() == kw_lower:
                return brand
        
        return None
    
    def collect_feed(self, feed: Dict[str, Any]) -> Dict[str, Any]:
        """
        Collect mentions from a single feed.
        
        Args:
            feed: Feed configuration dict
            
        Returns:
            Result dict with status, entries found, mentions extracted
        """
        result = {
            'feed_id': feed.get('id'),
            'feed_name': feed.get('name'),
            'url': feed.get('url'),
            'status': 'unknown',
            'entries_total': 0,
            'entries_processed': 0,
            'mentions_found': 0,
            'error': None,
            'articles': []
        }
        
        # Skip inactive feeds
        if not feed.get('active', True):
            result['status'] = 'inactive'
            return result
        
        # Fetch feed
        feed_data = self.fetch_feed(feed['url'])
        if not feed_data:
            result['status'] = 'fetch_failed'
            result['error'] = 'Could not fetch feed'
            return result
        
        # Check for feed errors
        if hasattr(feed_data, 'bozo') and feed_data.bozo:
            logger.warning(f"Feed {feed['name']} has parse issues: {feed_data.bozo_exception}")
        
        # Parse entries
        entries = self.parse_feed(feed_data)
        result['entries_total'] = len(entries)
        
        # Filter by time
        hours_back = self.collection_settings.get('hours_back', 24)
        cutoff_time = datetime.now() - timedelta(hours=hours_back)
        
        recent_entries = []
        for entry in entries:
            published = entry.get('published_date', datetime.now())
            if published and published >= cutoff_time:
                recent_entries.append(entry)
        
        result['entries_processed'] = len(recent_entries)
        
        # Deduplicate by URL
        new_entries = []
        for entry in recent_entries:
            url_hash = self._normalize_url(entry.get('link', ''))
            if url_hash and url_hash not in self._processed_urls:
                new_entries.append(entry)
                self._processed_urls.add(url_hash)
        
        # Extract mentions
        mentions = self.extract_mentions(new_entries)
        result['mentions_found'] = len(mentions)
        result['status'] = 'success'
        result['articles'] = mentions
        
        return result
    
    def collect_all(self) -> Dict[str, Any]:
        """
        Collect mentions from all configured feeds.
        
        Returns:
            Summary dict with total feeds, successful, mentions found, etc.
        """
        if not FEEDPARSER_AVAILABLE:
            logger.error("feedparser not installed. Run: pip install feedparser")
            return {
                'success': False,
                'error': 'feedparser not installed',
                'total_mentions': 0,
                'total_articles': 0
            }
        
        active_feeds = [f for f in self.feeds if f.get('active', True)]
        
        results = {
            'success': True,
            'timestamp': datetime.now().isoformat(),
            'total_feeds': len(active_feeds),
            'successful_feeds': 0,
            'failed_feeds': 0,
            'total_articles': 0,
            'total_mentions': 0,
            'mentions_inserted': 0,
            'feed_results': []
        }
        
        for feed in active_feeds:
            feed_result = self.collect_feed(feed)
            results['feed_results'].append(feed_result)
            results['total_articles'] += feed_result['entries_processed']
            results['total_mentions'] += feed_result['mentions_found']
            
            if feed_result['status'] == 'success':
                results['successful_feeds'] += 1
            else:
                results['failed_feeds'] += 1
        
        # Store mentions in database
        mentions_inserted = self._store_mentions(results['feed_results'])
        results['mentions_inserted'] = mentions_inserted
        
        logger.info(
            f"RSS collection complete: {results['total_mentions']} mentions from "
            f"{results['total_articles']} articles ({results['successful_feeds']}/{results['total_feeds']} feeds)"
        )
        
        return results
    
    def _store_mentions(self, feed_results: List[Dict[str, Any]]) -> int:
        """
        Store mentions in database.
        
        Args:
            feed_results: List of feed collection results
            
        Returns:
            Number of mentions inserted
        """
        inserted = 0
        
        try:
            conn = sqlite3.connect(DB_PATH)
            c = conn.cursor()
            
            for feed_result in feed_results:
                for article in feed_result.get('articles', []):
                    # Analyze sentiment
                    content = f"{article.get('title', '')} {article.get('summary', '')}"
                    sentiment = 0.0
                    
                    if SENTIMENT_AVAILABLE:
                        try:
                            sentiment = analyze_sentiment(content)
                        except Exception as e:
                            logger.warning(f"Sentiment analysis failed: {e}")
                            sentiment = 0.0
                    
                    # Detect brand
                    brand = article.get('matched_brands', ['Unknown'])[0] if article.get('matched_brands') else 'Unknown'
                    
                    # Create content preview
                    content_preview = (article.get('title', '') + ' ' + article.get('summary', ''))[:500]
                    
                    # Insert mention
                    c.execute('''
                        INSERT INTO mentions 
                        (platform, author, content, sentiment, brand, post_type, engagement, url, posted_at, metadata)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ''', (
                        'RSS',  # platform
                        article.get('author', article.get('source', 'Unknown')),
                        content_preview,
                        sentiment,
                        brand,
                        'article',
                        0,  # engagement (not applicable for RSS)
                        article.get('link', ''),
                        article.get('published_date'),
                        json.dumps({
                            'feed_id': feed_result.get('feed_id'),
                            'feed_name': feed_result.get('feed_name'),
                            'matched_keywords': article.get('matched_keywords', []),
                            'original_title': article.get('title', ''),
                            'original_url': article.get('link', '')
                        })
                    ))
                    inserted += 1
            
            conn.commit()
            conn.close()
            
        except Exception as e:
            logger.error(f"Error storing mentions: {e}")
        
        return inserted
    
    def add_feed(
        self, 
        feed_id: str, 
        name: str, 
        url: str, 
        category: str = "news"
    ) -> bool:
        """
        Add a new RSS feed.
        
        Args:
            feed_id: Unique identifier for the feed
            name: Display name
            url: RSS feed URL
            category: Feed category (news, real_estate, etc.)
            
        Returns:
            True if successful, False otherwise
        """
        # Validate URL
        try:
            parsed = urlparse(url)
            if not parsed.scheme or not parsed.netloc:
                logger.error(f"Invalid URL: {url}")
                return False
        except:
            logger.error(f"Invalid URL: {url}")
            return False
        
        # Check for duplicate
        if any(f['id'] == feed_id for f in self.feeds):
            logger.warning(f"Feed ID {feed_id} already exists")
            return False
        
        # Add to config
        self.feeds.append({
            'id': feed_id,
            'name': name,
            'url': url,
            'category': category,
            'active': True
        })
        
        # Save config
        self.config['feeds'] = self.feeds
        return RSSConfig.save(self.config)
    
    def remove_feed(self, feed_id: str) -> bool:
        """
        Remove an RSS feed.
        
        Args:
            feed_id: Feed ID to remove
            
        Returns:
            True if successful, False otherwise
        """
        original_count = len(self.feeds)
        self.feeds = [f for f in self.feeds if f['id'] != feed_id]
        
        if len(self.feeds) == original_count:
            logger.warning(f"Feed {feed_id} not found")
            return False
        
        # Update config
        self.config['feeds'] = self.feeds
        return RSSConfig.save(self.config)
    
    def get_status(self) -> Dict[str, Any]:
        """
        Get RSS collector status.
        
        Returns:
            Status dict with feed counts, last run info, etc.
        """
        status = {
            'available': FEEDPARSER_AVAILABLE,
            'total_feeds': len(self.feeds),
            'active_feeds': len([f for f in self.feeds if f.get('active', True)]),
            'brand_keywords': self.brand_keywords,
            'last_collection': None,
            'processed_urls_count': len(self._processed_urls)
        }
        
        # Get last collection from database
        try:
            conn = sqlite3.connect(DB_PATH)
            c = conn.cursor()
            
            c.execute('''
                SELECT collected_at, COUNT(*) 
                FROM mentions 
                WHERE platform = 'RSS'
                GROUP BY DATE(collected_at)
                ORDER BY collected_at DESC 
                LIMIT 1
            ''')
            
            row = c.fetchone()
            if row:
                status['last_collection'] = {
                    'date': row[0],
                    'mentions_count': row[1]
                }
            
            # Get mentions by feed
            c.execute('''
                SELECT json_extract(metadata, '$.feed_name') as feed_name, COUNT(*) as count
                FROM mentions 
                WHERE platform = 'RSS' AND metadata IS NOT NULL
                GROUP BY feed_name
                ORDER BY count DESC
                LIMIT 10
            ''')
            
            status['mentions_by_feed'] = [{'feed': r[0], 'count': r[1]} for r in c.fetchall()]
            
            conn.close()
            
        except Exception as e:
            logger.warning(f"Could not get last collection: {e}")
        
        return status


def create_sample_data(count: int = 10) -> int:
    """
    Create sample RSS mentions for testing.
    
    Args:
        count: Number of sample mentions to create
        
    Returns:
        Number of mentions created
    """
    sample_articles = [
        {
            'title': 'AZVIDI ra mắt giải pháp COKA CRM mới cho bất động sản',
            'summary': 'Công ty AZVIDI vừa công bố phiên bản mới của COKA CRM với nhiều tính năng ưu việt.',
            'brand': 'AZVIDI'
        },
        {
            'title': 'Phú Long tổ chức sự kiện ra mắt dự án mới tại TP.HCM',
            'summary': 'Phú Long Group tiếp tục mở rộng với dự án bất động sản cao cấp tại khu vực phía Nam.',
            'brand': 'Phú Long'
        },
        {
            'title': 'Vạn Xuân Group hợp tác chiến lược với Wyndham Hotels',
            'summary': 'Hợp tác giữa Vạn Xuân Group và Wyndham Hotels đánh dấu bước phát triển mới trong lĩnh vực nghỉ dưỡng.',
            'brand': 'Vạn Xuân Group'
        },
        {
            'title': 'Thị trường bất động sản Việt Nam năm 2024: Cơ hội và thách thức',
            'summary': 'Các chuyên gia đánh giá tích cực về triển vọng thị trường bất động sản trong năm tới.',
            'brand': None
        },
        {
            'title': 'Nam Group công bố kết quả kinh doanh ấn tượng Q3',
            'summary': 'Nam Group ghi nhận tăng trưởng doanh thu mạnh trong quý 3 nhờ chiến lược đa dạng hóa.',
            'brand': 'Nam Group'
        }
    ]
    
    collector = RSSCollector.__new__(RSSCollector)
    
    try:
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        
        inserted = 0
        for i in range(count):
            article = sample_articles[i % len(sample_articles)]
            
            title = article['title'] + f' - Bài {i+1}'
            content = article['summary'] + f' (Nguồn: Dữ liệu mẫu)'
            
            # Random sentiment
            import random
            sentiment = random.uniform(-0.5, 0.8)
            
            c.execute('''
                INSERT INTO mentions 
                (platform, author, content, sentiment, brand, post_type, engagement, url, posted_at, metadata)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ''', (
                'RSS',
                'VnExpress',
                f"{title}\n{content}",
                sentiment,
                article['brand'],
                'article',
                random.randint(0, 100),
                f'https://example.com/news/{i+1}',
                datetime.now(),
                json.dumps({
                    'feed_id': 'sample',
                    'feed_name': 'Sample RSS Feed',
                    'matched_keywords': [article['brand']] if article['brand'] else [],
                    'original_title': title
                })
            ))
            inserted += 1
        
        conn.commit()
        conn.close()
        
        return inserted
        
    except Exception as e:
        logger.error(f"Error creating sample data: {e}")
        return 0


# CLI interface
if __name__ == '__main__':
    import argparse
    
    parser = argparse.ArgumentParser(description='RSS News Feed Collector')
    parser.add_argument('--collect', action='store_true', help='Run collection')
    parser.add_argument('--status', action='store_true', help='Show status')
    parser.add_argument('--sample', type=int, help='Create sample data')
    parser.add_argument('--list-feeds', action='store_true', help='List configured feeds')
    
    args = parser.parse_args()
    
    if args.collect:
        print("Starting RSS collection...")
        collector = RSSCollector()
        results = collector.collect_all()
        print(f"\nCollection complete:")
        print(f"  - Feeds processed: {results['successful_feeds']}/{results['total_feeds']}")
        print(f"  - Articles found: {results['total_articles']}")
        print(f"  - Mentions: {results['total_mentions']}")
        print(f"  - Inserted: {results['mentions_inserted']}")
        
    elif args.status:
        collector = RSSCollector()
        status = collector.get_status()
        print(f"RSS Collector Status:")
        print(f"  - Available: {status['available']}")
        print(f"  - Total feeds: {status['total_feeds']}")
        print(f"  - Active feeds: {status['active_feeds']}")
        print(f"  - Brand keywords: {len(status['brand_keywords'])}")
        print(f"  - Processed URLs: {status['processed_urls_count']}")
        
    elif args.sample:
        count = create_sample_data(args.sample)
        print(f"Created {count} sample mentions")
        
    elif args.list_feeds:
        feeds = RSSConfig.get_feeds()
        print(f"Configured RSS Feeds ({len(feeds)}):")
        for feed in feeds:
            status = '✓' if feed.get('active', True) else '✗'
            print(f"  [{status}] {feed['name']}: {feed['url']}")
    
    else:
        parser.print_help()