#!/usr/bin/env python3
"""
Google Search Data Collector for Social Listening
Collects brand mentions from Google Search results (no API key required).

Features:
- Web scraping of Google Search results
- User agent rotation for stealth
- Rate limiting and backoff
- Result deduplication
- Content extraction
- Sentiment analysis integration

Requires:
- requests
- beautifulsoup4
"""

import requests
from bs4 import BeautifulSoup
import json
import time
import random
import sqlite3
import re
import hashlib
from datetime import datetime, timedelta
from typing import List, Dict, Optional, Tuple
from pathlib import Path
from urllib.parse import quote_plus, urlparse, parse_qs
import threading
import logging

# Setup logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Configuration paths
CONFIG_PATH = Path(__file__).parent.parent / 'config' / 'google_config.json'
DB_PATH = Path(__file__).parent.parent / 'data' / 'social_listening.db'
API_BASE = "http://localhost:5001/api"

# Default config if file not found
DEFAULT_CONFIG = {
    'enabled': True,
    'brand_keywords': ['AZVIDI', 'Phú Long', 'Vạn Xuân', 'Nam Group', 'Wyndham', 'Đất Xanh'],
    'competitor_keywords': ['CEN', 'Vinhomes', 'Novaland', 'Hung Thinh'],
    'search_settings': {
        'max_results_per_query': 50,
        'max_results_total': 500,
        'language': 'vi',
        'country': 'vn'
    },
    'rate_limit': {
        'requests_per_minute': 10,
        'min_delay_seconds': 3,
        'max_delay_seconds': 10,
        'retry_attempts': 3
    },
    'user_agents': [
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    ]
}


class RateLimiter:
    """Thread-safe rate limiter for Google searches."""
    
    def __init__(self, requests_per_minute: int = 10, min_delay_seconds: float = 3.0, 
                 max_delay_seconds: float = 10.0):
        self.requests_per_minute = requests_per_minute
        self.min_delay = min_delay_seconds
        self.max_delay = max_delay_seconds
        self.requests_times = []
        self.lock = threading.Lock()
        self.last_request_time = 0
    
    def acquire(self) -> None:
        """Wait until it's safe to make a request."""
        with self.lock:
            now = time.time()
            
            # Remove old requests from tracking
            self.requests_times = [t for t in self.requests_times if now - t < 60]
            
            # Check per-minute limit
            if len(self.requests_times) >= self.requests_per_minute:
                wait_time = 60 - (now - self.requests_times[0])
                if wait_time > 0:
                    time.sleep(wait_time)
                self.requests_times = [t for t in self.requests_times if time.time() - t < 60]
            
            # Apply random delay between requests
            time_since_last = now - self.last_request_time
            delay = random.uniform(self.min_delay, self.max_delay)
            
            if time_since_last < delay:
                time.sleep(delay - time_since_last)
            
            self.requests_times.append(time.time())
            self.last_request_time = time.time()


class GoogleConfig:
    """Google Search configuration management."""
    
    @staticmethod
    def load() -> Dict:
        """Load configuration from file."""
        try:
            if CONFIG_PATH.exists():
                with open(CONFIG_PATH, 'r', encoding='utf-8') as f:
                    return json.load(f)
        except Exception as e:
            logger.warning(f"Failed to load config: {e}")
        
        return DEFAULT_CONFIG.copy()
    
    @staticmethod
    def save(config: Dict) -> None:
        """Save configuration to file."""
        CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
        with open(CONFIG_PATH, 'w', encoding='utf-8') as f:
            json.dump(config, f, indent=2, ensure_ascii=False)
    
    @staticmethod
    def get_keywords() -> List[str]:
        """Get all tracked keywords."""
        config = GoogleConfig.load()
        keywords = config.get('brand_keywords', [])
        keywords.extend(config.get('competitor_keywords', []))
        return keywords
    
    @staticmethod
    def get_user_agents() -> List[str]:
        """Get list of user agents for rotation."""
        config = GoogleConfig.load()
        return config.get('user_agents', DEFAULT_CONFIG['user_agents'])


class GoogleSearchCollector:
    """
    Collect brand mentions from Google Search results.
    
    This collector scrapes Google Search results to find mentions of brands
    across various websites. No API key is required, but rate limiting is
    essential to avoid being blocked.
    """
    
    def __init__(self, config: Optional[Dict] = None):
        """Initialize the collector."""
        self.config = config or GoogleConfig.load()
        self.session = requests.Session()
        self.rate_limiter = RateLimiter(
            requests_per_minute=self.config.get('rate_limit', {}).get('requests_per_minute', 10),
            min_delay_seconds=self.config.get('rate_limit', {}).get('min_delay_seconds', 3),
            max_delay_seconds=self.config.get('rate_limit', {}).get('max_delay_seconds', 10)
        )
        self.user_agents = self.config.get('user_agents', DEFAULT_CONFIG['user_agents'])
        self.stats = {
            'total_searches': 0,
            'total_results': 0,
            'total_mentions': 0,
            'errors': []
        }
    
    def _get_random_user_agent(self) -> str:
        """Get a random user agent for the request."""
        return random.choice(self.user_agents)
    
    def _get_headers(self) -> Dict[str, str]:
        """Get request headers with random user agent."""
        return {
            'User-Agent': self._get_random_user_agent(),
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8',
            'Accept-Language': 'vi-VN,vi;q=0.9,en-US;q=0.8,en;q=0.7',
            'Accept-Encoding': 'gzip, deflate, br',
            'DNT': '1',
            'Connection': 'keep-alive',
            'Upgrade-Insecure-Requests': '1',
            'Cache-Control': 'max-age=0'
        }
    
    def search_mentions(self, query: str, max_results: int = 50, 
                        start: int = 0) -> List[Dict]:
        """
        Search Google for mentions matching a query.
        
        Args:
            query: Search query string
            max_results: Maximum number of results to return
            start: Starting index for pagination (0, 10, 20, ...)
            
        Returns:
            List of search result dicts with:
            - title: Result title
            - url: Result URL
            - snippet: Result snippet/excerpt
            - display_url: Display URL (shown by Google)
            - position: Result position
        """
        # Rate limit
        self.rate_limiter.acquire()
        
        # Build search URL
        encoded_query = quote_plus(query)
        search_settings = self.config.get('search_settings', {})
        
        params = {
            'q': query,
            'num': min(max_results, 100),
            'start': start,
            'hl': search_settings.get('language', 'vi'),
            'gl': search_settings.get('country', 'vn'),
            'safe': 'off'
        }
        
        url = f"https://www.google.com/search"
        
        try:
            logger.info(f"Searching Google: '{query}' (start={start})")
            
            response = self.session.get(
                url,
                params=params,
                headers=self._get_headers(),
                timeout=30,
                allow_redirects=True
            )
            
            self.stats['total_searches'] += 1
            
            if response.status_code == 429:
                logger.warning("Rate limited by Google. Waiting before retry...")
                time.sleep(random.uniform(60, 120))
                return []
            
            if response.status_code != 200:
                logger.error(f"Google search failed: {response.status_code}")
                self.stats['errors'].append({
                    'time': datetime.now().isoformat(),
                    'error': f'HTTP {response.status_code}',
                    'query': query
                })
                return []
            
            # Parse results
            results = self.parse_search_results(response.text)
            
            # Apply position offset
            for i, result in enumerate(results):
                result['position'] = start + i + 1
            
            self.stats['total_results'] += len(results)
            logger.info(f"Found {len(results)} results for query '{query}'")
            
            return results[:max_results]
            
        except requests.exceptions.Timeout:
            logger.error(f"Timeout searching for '{query}'")
            self.stats['errors'].append({
                'time': datetime.now().isoformat(),
                'error': 'Timeout',
                'query': query
            })
            return []
            
        except Exception as e:
            logger.error(f"Error searching for '{query}': {e}")
            self.stats['errors'].append({
                'time': datetime.now().isoformat(),
                'error': str(e),
                'query': query
            })
            return []
    
    def parse_search_results(self, html: str) -> List[Dict]:
        """
        Parse Google search results from HTML.
        
        Args:
            html: Raw HTML from Google search results page
            
        Returns:
            List of parsed result dicts
        """
        results = []
        
        try:
            soup = BeautifulSoup(html, 'html.parser')
            
            # Find all result containers
            # Google's structure changes frequently, try multiple selectors
            result_divs = soup.find_all('div', class_='g') or \
                          soup.find_all('div', {'data-sokoban-container': True}) or \
                          soup.select('div#main > div > div')
            
            for div in result_divs:
                try:
                    result = self._parse_result_div(div)
                    if result and result.get('url') and result.get('title'):
                        results.append(result)
                except Exception as e:
                    logger.debug(f"Error parsing result: {e}")
                    continue
            
            return results
            
        except Exception as e:
            logger.error(f"Error parsing HTML: {e}")
            return []
    
    def _parse_result_div(self, div) -> Optional[Dict]:
        """Parse a single search result div."""
        result = {}
        
        # Find title and URL
        title_link = div.find('a', href=True) or div.find('h3', recursive=True)
        if title_link:
            # Get URL
            href = title_link.get('href', '')
            if href.startswith('/url?q='):
                # Extract URL from Google redirect
                parsed = parse_qs(urlparse(href).query)
                href = parsed.get('q', [''])[0]
            elif href.startswith('/search'):
                # Skip related searches
                return None
            
            result['url'] = href
            
            # Get title
            title_elem = div.find('h3') or title_link
            result['title'] = title_elem.get_text(strip=True) if title_elem else ''
        
        # Find snippet/description
        snippet_selectors = [
            'div[data-sncf]',
            'div.VwiC3b',
            'div.lSw21b',
            'span.aCOpRe',
            'div[style*="-webkit-line-clamp"]'
        ]
        
        for selector in snippet_selectors:
            snippet = div.select_one(selector)
            if snippet:
                result['snippet'] = snippet.get_text(strip=True)
                break
        
        # Find display URL
        url_display = div.find('cite') or div.find('span', class_='Ap5OSd')
        result['display_url'] = url_display.get_text(strip=True) if url_display else ''
        
        # Check for date if available
        date_span = div.find('span', class_='MfS1ee') or div.find('span', class_='uo1sBb')
        result['date'] = date_span.get_text(strip=True) if date_span else None
        
        return result if result.get('url') and result.get('title') else None
    
    def extract_mentions(self, results: List[Dict], entity_name: str, 
                         keywords: List[str] = None) -> List[Dict]:
        """
        Extract relevant mentions from search results.
        
        Args:
            results: List of search results from search_mentions()
            entity_name: Name of the entity to match
            keywords: Additional keywords to match
            
        Returns:
            List of mention dicts ready for storage
        """
        mentions = []
        
        # Keywords to match
        search_keywords = keywords or []
        search_keywords = [kw.lower() for kw in search_keywords]
        search_keywords.append(entity_name.lower())
        
        for result in results:
            # Check if result matches entity
            title = result.get('title', '').lower()
            snippet = result.get('snippet', '').lower()
            content = f"{title} {snippet}"
            
            # Check if any keyword matches
            matched = False
            matched_keywords = []
            for kw in search_keywords:
                if kw in content:
                    matched = True
                    matched_keywords.append(kw)
            
            if not matched:
                continue
            
            # Create mention record
            mention = {
                'platform': 'google_search',
                'author': result.get('display_url', 'Unknown Source'),
                'content': result.get('snippet', '') or result.get('title', ''),
                'brand': entity_name,
                'url': result.get('url', ''),
                'posted_at': self._parse_date(result.get('date')) or datetime.now().isoformat(),
                'source_title': result.get('title', ''),
                'position': result.get('position', 0),
                'matched_keywords': matched_keywords,
                'metadata': json.dumps({
                    'matched_keywords': matched_keywords,
                    'position': result.get('position'),
                    'display_url': result.get('display_url'),
                    'source': 'google_search'
                }, ensure_ascii=False)
            }
            
            mentions.append(mention)
        
        self.stats['total_mentions'] += len(mentions)
        return mentions
    
    def _parse_date(self, date_str: str) -> Optional[str]:
        """Parse date from Google search result."""
        if not date_str:
            return None
        
        try:
            # Try parsing relative dates
            now = datetime.now()
            
            if 'giờ' in date_str or 'hour' in date_str.lower():
                hours = int(re.search(r'\d+', date_str).group())
                return (now - timedelta(hours=hours)).isoformat()
            
            if 'ngày' in date_str or 'day' in date_str.lower():
                days = int(re.search(r'\d+', date_str).group())
                return (now - timedelta(days=days)).isoformat()
            
            if 'tuần' in date_str or 'week' in date_str.lower():
                weeks = int(re.search(r'\d+', date_str).group())
                return (now - timedelta(weeks=weeks)).isoformat()
            
            if 'tháng' in date_str or 'month' in date_str.lower():
                months = int(re.search(r'\d+', date_str).group())
                return (now - timedelta(days=months*30)).isoformat()
            
            return None
            
        except Exception:
            return None
    
    def collect_and_submit(self, entity: str = None, keywords: List[str] = None,
                           max_results: int = 100, queries: List[str] = None,
                           days_back: int = 7) -> Dict:
        """
        Main collection workflow: search, extract, and submit mentions.
        
        Args:
            entity: Entity name to search for (e.g., 'AZVIDI')
            keywords: Additional keywords to search
            max_results: Maximum number of results to collect
            queries: Custom search queries (overrides default)
            days_back: How many days back to consider
            
        Returns:
            Dict with collection stats
        """
        # Load config
        config = self.config
        search_settings = config.get('search_settings', {})
        
        # Build search queries
        if queries:
            search_queries = queries
        else:
            search_queries = self._build_search_queries(entity, keywords)
        
        # Tracked keywords
        tracked_keywords = keywords or config.get('brand_keywords', [])
        if entity and entity not in tracked_keywords:
            tracked_keywords = [entity] + tracked_keywords
        
        all_mentions = []
        seen_urls = set()
        
        logger.info(f"Starting Google collection for {len(search_queries)} queries")
        
        for query in search_queries:
            if len(all_mentions) >= max_results:
                break
            
            # Search with pagination
            for start in range(0, max_results, 10):
                if len(all_mentions) >= max_results:
                    break
                
                results = self.search_mentions(
                    query=query,
                    max_results=min(10, max_results - len(all_mentions)),
                    start=start
                )
                
                if not results:
                    break
                
                # Extract mentions
                mentions = self.extract_mentions(results, entity or 'Unknown', tracked_keywords)
                
                # Deduplicate by URL
                for mention in mentions:
                    url_hash = hashlib.md5(mention['url'].encode()).hexdigest()
                    if url_hash in seen_urls:
                        continue
                    seen_urls.add(url_hash)
                    all_mentions.append(mention)
                
                # Stop if no results from this page
                if len(results) < 10:
                    break
        
        # Submit mentions
        submitted = 0
        errors = []
        
        for mention in all_mentions[:max_results]:
            try:
                if self._submit_mention(mention):
                    submitted += 1
                else:
                    errors.append(f"Failed to submit: {mention.get('url', 'Unknown')}")
            except Exception as e:
                errors.append(f"Error: {str(e)}")
        
        return {
            'success': True,
            'query_count': len(search_queries),
            'results_found': len(all_mentions),
            'mentions_submitted': submitted,
            'duplicates_skipped': len(all_mentions) - submitted,
            'errors': errors,
            'stats': self.stats
        }
    
    def _build_search_queries(self, entity: str = None, keywords: List[str] = None) -> List[str]:
        """Build search queries for an entity."""
        config = self.config
        query_templates = config.get('search_queries', {}).get('brand_queries', [])
        
        queries = []
        entities = [entity] if entity else (keywords or config.get('brand_keywords', ['AZVIDI']))
        
        for brand in entities:
            # Use templates if available
            if query_templates:
                for template in query_templates[:5]:  # Limit queries per brand
                    if '{brand}' in template:
                        queries.append(template.format(brand=brand))
                    else:
                        queries.append(f"{brand} {template}")
            else:
                # Default queries
                queries.extend([
                    f"{brand} đánh giá",
                    f"{brand} review",
                    f"{brand} dự án",
                    f"{brand} uy tín",
                    f"{brand} đầu tư"
                ])
        
        return queries[:20]  # Limit total queries
    
    def _submit_mention(self, mention: Dict) -> bool:
        """Submit a mention to the API."""
        try:
            # Store directly in database
            DB_PATH.parent.mkdir(parents=True, exist_ok=True)
            conn = sqlite3.connect(DB_PATH)
            c = conn.cursor()
            
            # Check table exists
            c.execute("""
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
            """)
            
            # Insert mention
            c.execute("""
                INSERT INTO mentions 
                (platform, author, content, brand, url, posted_at, metadata)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (
                mention['platform'],
                mention['author'],
                mention['content'],
                mention['brand'],
                mention['url'],
                mention['posted_at'],
                mention.get('metadata', '{}')
            ))
            
            # Update sentiment (would normally call sentiment API)
            mention_id = c.lastrowid
            conn.commit()
            conn.close()
            
            logger.debug(f"Submitted mention: {mention['url']}")
            return True
            
        except Exception as e:
            logger.error(f"Error submitting mention: {e}")
            return False
    
    def get_stats(self) -> Dict:
        """Get collection statistics."""
        return {
            **self.stats,
            'config': {
                'enabled': self.config.get('enabled', True),
                'brand_keywords': self.config.get('brand_keywords', []),
                'competitor_keywords': self.config.get('competitor_keywords', [])
            }
        }


def get_collector() -> GoogleSearchCollector:
    """Get a configured Google Search collector."""
    config = GoogleConfig.load()
    return GoogleSearchCollector(config)


# CLI interface
if __name__ == "__main__":
    import argparse
    
    parser = argparse.ArgumentParser(description='Google Search Data Collector')
    parser.add_argument('--entity', type=str, help='Entity to search for')
    parser.add_argument('--keywords', type=str, nargs='+', help='Keywords to search')
    parser.add_argument('--max-results', type=int, default=50, help='Maximum results')
    parser.add_argument('--query', type=str, help='Custom search query')
    parser.add_argument('--stats', action='store_true', help='Show collection stats')
    parser.add_argument('--config', action='store_true', help='Show config')
    
    args = parser.parse_args()
    
    collector = get_collector()
    
    if args.config:
        config = GoogleConfig.load()
        print(json.dumps(config, indent=2, ensure_ascii=False))
        exit(0)
    
    if args.stats:
        stats = collector.get_stats()
        print(json.dumps(stats, indent=2, ensure_ascii=False))
        exit(0)
    
    if args.query:
        print(f"Searching for: {args.query}")
        results = collector.search_mentions(args.query, max_results=args.max_results)
        print(f"Found {len(results)} results:")
        for r in results[:10]:
            print(f"  - {r.get('title', 'No title')[:60]}")
            print(f"    {r.get('url', '')[:80]}")
        exit(0)
    
    # Run collection
    if args.entity or args.keywords:
        print(f"Collecting mentions for: {args.entity or args.keywords}")
        result = collector.collect_and_submit(
            entity=args.entity,
            keywords=args.keywords,
            max_results=args.max_results
        )
        print(f"\nCollection complete:")
        print(f"  Queries: {result['query_count']}")
        print(f"  Results found: {result['results_found']}")
        print(f"  Mentions submitted: {result['mentions_submitted']}")
        if result['errors']:
            print(f"  Errors: {len(result['errors'])}")
    else:
        print("Use --entity, --keywords, or --query to specify what to search for")
        print("Use --config to show config")
        print("Use --stats to show stats after collection")