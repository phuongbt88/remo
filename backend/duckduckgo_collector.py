#!/usr/bin/env python3
"""
DuckDuckGo Search Collector for Social Listening
Alternative to Google Search - more permissive for automation

Uses duckduckgo-search library for web search
"""

import json
import logging
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path
from typing import List, Dict, Optional, Any
import hashlib
import asyncio

# Try to import duckduckgo_search
try:
    from duckduckgo_search import DDGS
    from duckduckgo_search.exceptions import DuckDuckGoSearchException
    DDGS_AVAILABLE = True
except ImportError:
    DDGS_AVAILABLE = False

# Sentiment analysis
try:
    from sentiment_ai import analyze_sentiment
    SENTIMENT_AVAILABLE = True
except ImportError:
    SENTIMENT_AVAILABLE = False

# Setup logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Database path
DB_PATH = Path(__file__).parent.parent / 'data' / 'social_listening.db'
CONFIG_PATH = Path(__file__).parent.parent / 'config' / 'rss_feeds.json'


class DuckDuckGoCollector:
    """DuckDuckGo Search Collector - Alternative to Google"""

    def __init__(self):
        """Initialize collector"""
        self.brand_keywords = self._load_brand_keywords()
        self._processed_urls = set()
        self._load_processed_urls()

    def _load_brand_keywords(self) -> List[str]:
        """Load brand keywords from config"""
        try:
            if CONFIG_PATH.exists():
                with open(CONFIG_PATH, 'r', encoding='utf-8') as f:
                    config = json.load(f)
                    return config.get('brand_keywords', [])
        except Exception as e:
            logger.warning(f"Could not load brand keywords: {e}")
        return []

    def _load_processed_urls(self):
        """Load previously processed URLs from database"""
        try:
            conn = sqlite3.connect(DB_PATH)
            c = conn.cursor()
            c.execute('''
                SELECT DISTINCT url FROM mentions 
                WHERE platform = 'DuckDuckGo'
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
        """Normalize URL for deduplication"""
        if not url:
            return ""
        return hashlib.md5(url.encode()).hexdigest()

    def _search_brand(self, brand: str, max_results: int = 30) -> List[Dict]:
        """Search for a brand on DuckDuckGo"""
        if not DDGS_AVAILABLE:
            logger.error("duckduckgo_search not installed. Run: pip install duckduckgo-search")
            return []

        results = []
        try:
            with DDGS() as ddgs:
                # Search for brand news in Vietnamese
                search_query = f"{brand} Vietnam tin tức"
                
                for result in ddgs.text(
                    keywords=search_query,
                    region='vn-vi',
                    max_results=max_results,
                    timelimit='w'  # Last week
                ):
                    results.append({
                        'title': result.get('title', ''),
                        'url': result.get('href', result.get('url', '')),
                        'snippet': result.get('body', result.get('description', '')),
                        'source': result.get('source', 'DuckDuckGo'),
                        'brand': brand
                    })
        except DuckDuckGoSearchException as e:
            logger.warning(f"DuckDuckGo search error for {brand}: {e}")
        except Exception as e:
            logger.error(f"Error searching for {brand}: {e}")

        return results

    def collect_all(self) -> Dict[str, Any]:
        """Collect mentions for all brands"""
        if not DDGS_AVAILABLE:
            return {
                'success': False,
                'error': 'duckduckgo_search not installed',
                'total_mentions': 0
            }

        results = {
            'success': True,
            'timestamp': datetime.now().isoformat(),
            'total_brands': len(self.brand_keywords),
            'total_results': 0,
            'mentions_found': 0,
            'mentions_inserted': 0,
            'brand_results': {}
        }

        for brand in self.brand_keywords:
            try:
                logger.info(f"Searching for: {brand}")
                search_results = self._search_brand(brand)
                results['brand_results'][brand] = {
                    'count': len(search_results),
                    'results': search_results[:10]  # Store first 10 for reference
                }
                results['total_results'] += len(search_results)

                # Store in database
                inserted = self._store_mentions(search_results)
                results['mentions_inserted'] += inserted
                results['mentions_found'] += inserted

                # Rate limiting
                import time
                time.sleep(2)  # Be nice to DuckDuckGo

            except Exception as e:
                logger.error(f"Error collecting for {brand}: {e}")
                results['brand_results'][brand] = {'error': str(e)}

        logger.info(
            f"DuckDuckGo collection complete: {results['mentions_found']} mentions "
            f"from {results['total_results']} results"
        )

        return results

    def _store_mentions(self, results: List[Dict]) -> int:
        """Store mentions in database"""
        inserted = 0

        try:
            conn = sqlite3.connect(DB_PATH)
            c = conn.cursor()

            for result in results:
                # Skip if already processed
                url_hash = self._normalize_url(result.get('url', ''))
                if url_hash in self._processed_urls:
                    continue

                # Analyze sentiment
                content = f"{result.get('title', '')} {result.get('snippet', '')}"
                sentiment = 0.0
                if SENTIMENT_AVAILABLE:
                    try:
                        sentiment = analyze_sentiment(content)
                    except:
                        sentiment = 0.0

                # Store mention
                c.execute('''
                    INSERT INTO mentions 
                    (platform, author, content, sentiment, brand, post_type, engagement, url, posted_at, metadata)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ''', (
                    'DuckDuckGo',
                    result.get('source', 'Web'),
                    content[:500],
                    sentiment,
                    result.get('brand', 'Unknown'),
                    'search_result',
                    0,
                    result.get('url', ''),
                    datetime.now(),
                    json.dumps({
                        'title': result.get('title', ''),
                        'snippet': result.get('snippet', ''),
                        'source': result.get('source', '')
                    })
                ))
                inserted += 1
                self._processed_urls.add(url_hash)

            conn.commit()
            conn.close()

        except Exception as e:
            logger.error(f"Error storing mentions: {e}")

        return inserted

    def get_status(self) -> Dict[str, Any]:
        """Get status of DuckDuckGo collector"""
        return {
            'available': DDGS_AVAILABLE,
            'brand_keywords': self.brand_keywords,
            'processed_urls': len(self._processed_urls)
        }


# CLI interface
if __name__ == '__main__':
    import argparse

    parser = argparse.ArgumentParser(description='DuckDuckGo Search Collector')
    parser.add_argument('--collect', action='store_true', help='Run collection')
    parser.add_argument('--status', action='store_true', help='Show status')

    args = parser.parse_args()

    if args.collect:
        print("Starting DuckDuckGo collection...")
        collector = DuckDuckGoCollector()
        results = collector.collect_all()
        print(f"\nCollection complete:")
        print(f"  - Brands searched: {results['total_brands']}")
        print(f"  - Total results: {results['total_results']}")
        print(f"  - Mentions found: {results['mentions_found']}")
        print(f"  - Inserted: {results['mentions_inserted']}")

    elif args.status:
        collector = DuckDuckGoCollector()
        status = collector.get_status()
        print(f"DuckDuckGo Collector Status:")
        print(f"  - Available: {status['available']}")
        print(f"  - Brand keywords: {len(status['brand_keywords'])}")
        print(f"  - Processed URLs: {status['processed_urls']}")

    else:
        parser.print_help()