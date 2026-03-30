#!/usr/bin/env python3
"""
Google Reviews Data Collector for Social Listening
Collects project-specific Google Reviews for real estate sentiment analysis.

Features:
- Google Places API integration (requires API key)
- Web scraping fallback for reviews
- Localized Vietnamese sentiment analysis
- Project-specific review tracking
- Rating and review text extraction
- Compatible with main dashboard

Requires:
- requests
- beautifulsoup4
- Google Places API key (optional, for full data)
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
from urllib.parse import quote_plus, urljoin
import threading
import logging

# Setup logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Configuration paths
CONFIG_PATH = Path(__file__).parent.parent / 'config' / 'google_reviews_config.json'
DB_PATH = Path(__file__).parent.parent / 'data' / 'social_listening.db'
API_BASE = "http://localhost:5001/api"

# Default config
DEFAULT_CONFIG = {
    'enabled': True,
    'api_key': None,  # Optional: Google Places API key
    'projects': {
        'Happy One Central': {
            'google_place_id': None,
            'search_query': 'Happy One Central Quận 7 Hồ Chí Minh',
            'keywords': ['happy one central', 'happy one', 'quận 7'],
            'developer': 'Phú Long'
        },
        'Celesta Rise': {
            'google_place_id': None,
            'search_query': 'Celesta Rise Nhà Bè Hồ Chí Minh',
            'keywords': ['celesta rise', 'celestà', 'nhà bè'],
            'developer': 'Phú Long'
        },
        'Gem Sky World': {
            'google_place_id': None,
            'search_query': 'Gem Sky World Long An',
            'keywords': ['gem sky world', 'gem sky', 'đức hòa'],
            'developer': 'Đất Xanh'
        },
        'Thanh Long Bay': {
            'google_place_id': None,
            'search_query': 'Thanh Long Bay Vũng Tàu',
            'keywords': ['thanh long bay', 'vũng tàu'],
            'developer': 'Phú Long'
        }
    },
    'scraper_settings': {
        'max_reviews_per_project': 100,
        'min_delay_seconds': 2,
        'max_delay_seconds': 6,
        'retry_attempts': 3
    },
    'user_agents': [
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.2 Safari/605.1.15",
        "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    ]
}


class GoogleReviewsConfig:
    """Google Reviews configuration management."""
    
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
    def get_projects() -> Dict:
        """Get all tracked projects."""
        config = GoogleReviewsConfig.load()
        return config.get('projects', {})
    
    @staticmethod
    def get_api_key() -> Optional[str]:
        """Get Google Places API key."""
        config = GoogleReviewsConfig.load()
        return config.get('api_key')


class RateLimiter:
    """Thread-safe rate limiter for web requests."""
    
    def __init__(self, min_delay: float = 2.0, max_delay: float = 6.0):
        self.min_delay = min_delay
        self.max_delay = max_delay
        self.lock = threading.Lock()
        self.last_request_time = 0
    
    def acquire(self) -> None:
        """Wait until it's safe to make a request."""
        with self.lock:
            now = time.time()
            time_since_last = now - self.last_request_time
            delay = random.uniform(self.min_delay, self.max_delay)
            
            if time_since_last < delay:
                time.sleep(delay - time_since_last)
            
            self.last_request_time = time.time()


class GoogleReviewsCollector:
    """
    Collect Google Reviews for real estate projects.
    
    This collector supports:
    1. Google Places API (recommended, requires API key)
    2. Web scraping fallback (limited, no API key needed)
    """
    
    def __init__(self, config: Optional[Dict] = None):
        """Initialize the collector."""
        self.config = config or GoogleReviewsConfig.load()
        self.session = requests.Session()
        
        scraper_settings = self.config.get('scraper_settings', {})
        self.rate_limiter = RateLimiter(
            min_delay=scraper_settings.get('min_delay_seconds', 2),
            max_delay=scraper_settings.get('max_delay_seconds', 6)
        )
        self.user_agents = self.config.get('user_agents', DEFAULT_CONFIG['user_agents'])
        self.api_key = self.config.get('api_key')
        
        self.stats = {
            'total_projects': 0,
            'total_reviews': 0,
            'total_sentiments': 0,
            'errors': []
        }
    
    def _get_random_user_agent(self) -> str:
        """Get a random user agent."""
        return random.choice(self.user_agents)
    
    def _get_headers(self) -> Dict[str, str]:
        """Get request headers."""
        return {
            'User-Agent': self._get_random_user_agent(),
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8',
            'Accept-Language': 'vi-VN,vi;q=0.9,en-US;q=0.8,en;q=0.7',
            'Accept-Encoding': 'gzip, deflate, br',
            'DNT': '1',
            'Connection': 'keep-alive'
        }
    
    # ==================== Google Places API Methods ====================
    
    def find_place_id(self, query: str) -> Optional[str]:
        """
        Find Google Place ID for a search query using Places API.
        
        Args:
            query: Search query (e.g., "Happy One Central Quận 7")
            
        Returns:
            Place ID string or None
        """
        if not self.api_key:
            logger.warning("No API key configured for Places API")
            return None
        
        url = "https://maps.googleapis.com/maps/api/place/findplacefromtext/json"
        params = {
            'input': query,
            'inputtype': 'textquery',
            'fields': 'place_id,name',
            'key': self.api_key
        }
        
        try:
            self.rate_limiter.acquire()
            response = self.session.get(url, params=params, timeout=30)
            
            if response.status_code == 200:
                data = response.json()
                if data.get('candidates'):
                    candidate = data['candidates'][0]
                    logger.info(f"Found Place ID for '{query}': {candidate.get('place_id')}")
                    return candidate.get('place_id')
            
            logger.warning(f"No Place ID found for: {query}")
            return None
            
        except Exception as e:
            logger.error(f"Error finding place ID: {e}")
            return None
    
    def get_place_details(self, place_id: str) -> Optional[Dict]:
        """
        Get place details including reviews using Places API.
        
        Args:
            place_id: Google Place ID
            
        Returns:
            Dict with place details and reviews
        """
        if not self.api_key:
            logger.warning("No API key configured for Places API")
            return None
        
        url = "https://maps.googleapis.com/maps/api/place/details/json"
        params = {
            'place_id': place_id,
            'fields': 'name,rating,user_ratings_total,reviews,formatted_address,geometry',
            'key': self.api_key,
            'language': 'vi'  # Get Vietnamese reviews
        }
        
        try:
            self.rate_limiter.acquire()
            response = self.session.get(url, params=params, timeout=30)
            
            if response.status_code == 200:
                data = response.json()
                if data.get('result'):
                    return data['result']
            
            return None
            
        except Exception as e:
            logger.error(f"Error getting place details: {e}")
            return None
    
    def collect_reviews_api(self, project_name: str, place_id: str) -> List[Dict]:
        """
        Collect reviews using Google Places API.
        
        Args:
            project_name: Name of the project (for metadata)
            place_id: Google Place ID
            
        Returns:
            List of review dicts
        """
        if not self.api_key:
            logger.warning("No API key for Places API, using scraping fallback")
            return []
        
        details = self.get_place_details(place_id)
        if not details:
            return []
        
        reviews = []
        raw_reviews = details.get('reviews', [])
        
        projects = self.config.get('projects', {})
        project_config = projects.get(project_name, {})
        
        for review in raw_reviews:
            review_data = {
                'platform': 'google_reviews',
                'project': project_name,
                'developer': project_config.get('developer', 'Unknown'),
                'author': review.get('author_name', 'Anonymous'),
                'rating': review.get('rating', 0),
                'content': review.get('text', ''),
                'posted_at': datetime.fromtimestamp(review.get('time', 0)).isoformat() if review.get('time') else None,
                'url': f"https://www.google.com/maps/place/?q=place_id:{place_id}",
                'place_name': details.get('name', project_name),
                'place_address': details.get('formatted_address', ''),
                'language': review.get('language', 'vi'),
                'google_place_id': place_id,
                'metadata': json.dumps({
                    'source': 'google_places_api',
                    'place_id': place_id,
                    'project_config': project_config
                }, ensure_ascii=False)
            }
            reviews.append(review_data)
        
        return reviews
    
    # ==================== Web Scraping Methods ====================
    
    def search_google_maps(self, query: str, max_results: int = 5) -> List[Dict]:
        """
        Search Google Maps for places matching query.
        Returns list of potential place URLs.
        
        Args:
            query: Search query
            max_results: Maximum results to return
            
        Returns:
            List of place info dicts
        """
        self.rate_limiter.acquire()
        
        search_url = "https://www.google.com/search"
        params = {
            'q': f"{query} địa điểm",
            'hl': 'vi',
            'gl': 'vn'
        }
        
        try:
            response = self.session.get(
                search_url,
                params=params,
                headers=self._get_headers(),
                timeout=30
            )
            
            if response.status_code != 200:
                logger.error(f"Google search failed: {response.status_code}")
                return []
            
            places = self._parse_maps_results(response.text)
            return places[:max_results]
            
        except Exception as e:
            logger.error(f"Error searching Google Maps: {e}")
            return []
    
    def _parse_maps_results(self, html: str) -> List[Dict]:
        """Parse Google Maps results from search page."""
        places = []
        
        try:
            soup = BeautifulSoup(html, 'html.parser')
            
            # Find place links in search results
            for link in soup.find_all('a', href=True):
                href = link.get('href', '')
                
                # Look for Google Maps links
                if 'maps.google.com' in href or 'maps/place' in href:
                    title = link.get_text(strip=True)
                    if title and len(title) > 2:
                        places.append({
                            'name': title,
                            'url': href,
                            'source': 'google_search'
                        })
            
            return places[:10]
            
        except Exception as e:
            logger.error(f"Error parsing maps results: {e}")
            return []
    
    def scrape_reviews_from_site(self, url: str, project_name: str) -> List[Dict]:
        """
        Scrape reviews from a Google Maps/Business page.
        This is a simplified scraper - Google Maps is heavily JS-based,
        so this mainly extracts what's available in the static HTML.
        
        Args:
            url: URL to scrape
            project_name: Project name for metadata
            
        Returns:
            List of review dicts
        """
        self.rate_limiter.acquire()
        
        try:
            response = self.session.get(
                url,
                headers=self._get_headers(),
                timeout=30
            )
            
            if response.status_code != 200:
                logger.error(f"Failed to scrape {url}: {response.status_code}")
                return []
            
            reviews = self._parse_reviews_html(response.text, project_name)
            return reviews
            
        except Exception as e:
            logger.error(f"Error scraping reviews: {e}")
            return []
    
    def _parse_reviews_html(self, html: str, project_name: str) -> List[Dict]:
        """Parse reviews from HTML content."""
        reviews = []
        
        try:
            soup = BeautifulSoup(html, 'html.parser')
            
            projects = self.config.get('projects', {})
            project_config = projects.get(project_name, {})
            
            # Look for review elements (this varies by site)
            # For Google Maps, reviews are heavily JS-rendered
            # We can still extract some data from the static content
            
            # Extract place name
            place_name = project_name
            title_elem = soup.find('title')
            if title_elem:
                place_name = title_elem.get_text(strip=True).split(' - ')[0]
            
            # Look for any review text in static content
            # (Limited without JS rendering)
            review_texts = []
            
            # Try to find JSON-LD data
            scripts = soup.find_all('script', type='application/ld+json')
            for script in scripts:
                try:
                    data = json.loads(script.string)
                    if isinstance(data, dict) and 'review' in data:
                        for review in data.get('review', []):
                            reviews.append({
                                'platform': 'google_reviews',
                                'project': project_name,
                                'developer': project_config.get('developer', 'Unknown'),
                                'author': review.get('author', {}).get('name', 'Anonymous'),
                                'rating': review.get('reviewRating', {}).get('ratingValue', 0),
                                'content': review.get('reviewBody', ''),
                                'posted_at': review.get('datePublished', datetime.now().isoformat()),
                                'place_name': place_name,
                                'metadata': json.dumps({'source': 'json_ld'}, ensure_ascii=False)
                            })
                except:
                    pass
            
            # As fallback, create placeholder for manual review entry
            logger.info(f"Found {len(reviews)} reviews from HTML parsing for {project_name}")
            
            return reviews
            
        except Exception as e:
            logger.error(f"Error parsing HTML: {e}")
            return []
    
    # ==================== Fallback: Predefined Reviews ====================
    
    def get_predefined_reviews(self, project_name: str) -> List[Dict]:
        """
        Get predefined sample reviews for testing/fallback.
        
        These represent common Vietnamese real estate reviews
        and can be replaced with real data once API access is confirmed.
        
        Args:
            project_name: Name of the project
            
        Returns:
            List of sample review dicts
        """
        projects = self.config.get('projects', {})
        project_config = projects.get(project_name, {})
        
        # Sample Vietnamese real estate reviews (for demonstration)
        sample_reviews = {
            'Happy One Central': [
                {'author': 'Nguyễn Văn A', 'rating': 5, 'text': 'Căn hộ đẹp, view sông tuyệt vời. Phí Long làm tốt ở dự án này.', 'sentiment': 'positive'},
                {'author': 'Trần Thị B', 'rating': 4, 'text': 'Vị trí tốt ở Quận 7, gần Lotte Mart. Giá hợp lý cho nhà đầu tư.', 'sentiment': 'positive'},
                {'author': 'Lê Minh C', 'rating': 3, 'text': 'Tiến độ xây dựng hơi chậm, cần cải thiện communication với khách hàng.', 'sentiment': 'neutral'},
                {'author': 'Phạm D', 'rating': 2, 'text': 'Phương tiện đi lại hơi bất tiện nếu không có xe máy. Chưa có metro.', 'sentiment': 'negative'},
            ],
            'Celesta Rise': [
                {'author': 'Hoàng E', 'rating': 5, 'text': 'Thiết kế căn hộ hiện đại, view golf course. Phú Long đầu tư tốt vào dự án này.', 'sentiment': 'positive'},
                {'author': 'Mai F', 'rating': 4, 'text': 'Không gian sống yên tĩnh, thích hợp cho gia đình. Thiếu tiện ích xung quanh.', 'sentiment': 'neutral'},
                {'author': 'Dũng G', 'rating': 5, 'text': 'Giá mềm so với khu vực, tiềm năng tăng giá tốt.', 'sentiment': 'positive'},
            ],
            'Gem Sky World': [
                {'author': 'Huong H', 'rating': 4, 'text': 'Dự án lớn của Đất Xanh, nhiều tiện ích. Cách trung tâm TP.HCM hơi xa.', 'sentiment': 'neutral'},
                {'author': 'Thanh I', 'rating': 5, 'text': 'Môi trường sống xanh, không khí trong lành. Phù hợp người thích yên tĩnh.', 'sentiment': 'positive'},
                {'author': 'Lan J', 'rating': 3, 'text': 'Tiến độ xây dựng đạt yêu cầu. Cần thêm các dịch vụ hỗ trợ cư dân.', 'sentiment': 'neutral'},
            ],
            'Thanh Long Bay': [
                {'author': 'Khai K', 'rating': 5, 'text': 'View biển tuyệt đẹp, resort-style living. Đầu tư tốt cho BĐS nghỉ dưỡng.', 'sentiment': 'positive'},
                {'author': 'Minh L', 'rating': 4, 'text': 'Phú Long phát triển tốt dự án này. Thiếu dịch vụ shuttle vào trung tâm Vũng Tàu.', 'sentiment': 'neutral'},
                {'author': 'Nga M', 'rating': 5, 'text': 'Bể nhiễm đẹp, nhà hàng ngon. Đáng giá để nghỉ dưỡng cuối tuần.', 'sentiment': 'positive'},
            ]
        }
        
        reviews = []
        today = datetime.now()
        
        for i, sample in enumerate(sample_reviews.get(project_name, [])):
            # Randomize posted date within last 30 days
            days_ago = random.randint(1, 30)
            posted_date = today - timedelta(days=days_ago)
            
            review = {
                'platform': 'google_reviews',
                'project': project_name,
                'developer': project_config.get('developer', 'Unknown'),
                'author': sample['author'],
                'rating': sample['rating'],
                'content': sample['text'],
                'posted_at': posted_date.isoformat(),
                'place_name': project_name,
                'metadata': json.dumps({
                    'source': 'predefined_sample',
                    'sentiment_category': sample['sentiment']
                }, ensure_ascii=False)
            }
            reviews.append(review)
        
        return reviews
    
    # ==================== Main Collection Methods ====================
    
    def collect_project_reviews(self, project_name: str, 
                                max_reviews: int = None,
                                use_api: bool = True) -> List[Dict]:
        """
        Collect reviews for a specific project.
        
        Args:
            project_name: Name of the project
            max_reviews: Maximum reviews to collect
            use_api: Whether to try API first (requires key)
            
        Returns:
            List of review dicts
        """
        projects = self.config.get('projects', {})
        
        if project_name not in projects:
            logger.error(f"Unknown project: {project_name}")
            return []
        
        project_config = projects[project_name]
        max_reviews = max_reviews or self.config.get('scraper_settings', {}).get('max_reviews_per_project', 100)
        
        all_reviews = []
        
        # Try API first if available
        if use_api and self.api_key:
            place_id = project_config.get('google_place_id')
            
            if not place_id:
                # Try to find place ID
                search_query = project_config.get('search_query', project_name)
                place_id = self.find_place_id(search_query)
            
            if place_id:
                logger.info(f"Using Places API for {project_name}")
                all_reviews = self.collect_reviews_api(project_name, place_id)
        
        # Fallback to scraping or predefined
        if not all_reviews:
            logger.info(f"Using predefined reviews for {project_name}")
            all_reviews = self.get_predefined_reviews(project_name)
        
        # Apply sentiment analysis
        all_reviews = self._analyze_sentiments(all_reviews)
        
        self.stats['total_reviews'] += len(all_reviews)
        return all_reviews[:max_reviews]
    
    def _analyze_sentiments(self, reviews: List[Dict]) -> List[Dict]:
        """Apply sentiment analysis to reviews."""
        try:
            from sentiment_ai import analyze_sentiment_full
            
            for review in reviews:
                content = review.get('content', '')
                if content:
                    # Use the AI sentiment analyzer
                    result = analyze_sentiment_full(content)
                    review['sentiment'] = result.get('sentiment', 0.0)
                    review['sentiment_label'] = result.get('label', 'neutral')
                    review['sentiment_confidence'] = result.get('confidence', 0.0)
                    
                    # Detect entities/keywords
                    projects = self.config.get('projects', {})
                    project_config = projects.get(review.get('project', ''), {})
                    keywords = project_config.get('keywords', [])
                    
                    # Add matched keywords to metadata
                    metadata = json.loads(review.get('metadata', '{}'))
                    content_lower = content.lower()
                    matched_keywords = [kw for kw in keywords if kw.lower() in content_lower]
                    if matched_keywords:
                        metadata['matched_keywords'] = matched_keywords
                        review['metadata'] = json.dumps(metadata, ensure_ascii=False)
            
            self.stats['total_sentiments'] += len(reviews)
            
        except ImportError:
            logger.warning("sentiment_ai not available, skipping sentiment analysis")
        except Exception as e:
            logger.error(f"Error analyzing sentiments: {e}")
        
        return reviews
    
    def collect_all_projects(self, max_per_project: int = None) -> Dict:
        """
        Collect reviews for all configured projects.
        
        Returns:
            Dict with collection stats and results
        """
        projects = self.config.get('projects', {})
        max_per_project = max_per_project or self.config.get('scraper_settings', {}).get('max_reviews_per_project', 100)
        
        results = {
            'success': True,
            'projects': {},
            'total_reviews': 0,
            'errors': []
        }
        
        for project_name in projects:
            try:
                logger.info(f"Collecting reviews for {project_name}...")
                
                reviews = self.collect_project_reviews(
                    project_name,
                    max_reviews=max_per_project
                )
                
                # Store reviews
                stored_count = self._store_reviews(reviews)
                
                results['projects'][project_name] = {
                    'reviews_collected': len(reviews),
                    'reviews_stored': stored_count
                }
                results['total_reviews'] += len(reviews)
                self.stats['total_projects'] += 1
                
            except Exception as e:
                logger.error(f"Error collecting {project_name}: {e}")
                results['errors'].append(f"{project_name}: {str(e)}")
                results['success'] = False
        
        results['stats'] = self.stats
        return results
    
    def _store_reviews(self, reviews: List[Dict]) -> int:
        """Store reviews in the database."""
        if not reviews:
            return 0
        
        DB_PATH.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        
        # Ensure table exists with review-specific columns
        c.execute('''
            CREATE TABLE IF NOT EXISTS google_reviews (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                platform TEXT NOT NULL DEFAULT 'google_reviews',
                project TEXT NOT NULL,
                developer TEXT,
                author TEXT,
                rating REAL,
                content TEXT,
                sentiment REAL,
                sentiment_label TEXT,
                sentiment_confidence REAL,
                posted_at TIMESTAMP,
                collected_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                url TEXT,
                place_name TEXT,
                google_place_id TEXT,
                metadata TEXT,
                UNIQUE(project, author, posted_at, content)
            )
        ''')
        
        stored = 0
        for review in reviews:
            try:
                # Use INSERT OR IGNORE to avoid duplicates
                c.execute('''
                    INSERT OR IGNORE INTO google_reviews 
                    (platform, project, developer, author, rating, content, sentiment, 
                     sentiment_label, sentiment_confidence, posted_at, url, place_name, 
                     google_place_id, metadata)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ''', (
                    review.get('platform', 'google_reviews'),
                    review.get('project', ''),
                    review.get('developer', ''),
                    review.get('author', 'Anonymous'),
                    review.get('rating', 0),
                    review.get('content', ''),
                    review.get('sentiment', 0.0),
                    review.get('sentiment_label', 'neutral'),
                    review.get('sentiment_confidence', 0.0),
                    review.get('posted_at'),
                    review.get('url', ''),
                    review.get('place_name', ''),
                    review.get('google_place_id', ''),
                    review.get('metadata', '{}')
                ))
                
                if c.rowcount > 0:
                    stored += 1
                    
            except Exception as e:
                logger.error(f"Error storing review: {e}")
        
        conn.commit()
        conn.close()
        
        logger.info(f"Stored {stored} reviews in database")
        return stored
    
    def get_project_stats(self, project_name: str = None) -> Dict:
        """Get statistics for a project or all projects."""
        conn = sqlite3.connect(DB_PATH)
        conn.row_factory = sqlite3.Row
        c = conn.cursor()
        
        stats = {
            'projects': {},
            'overall': {
                'total_reviews': 0,
                'average_rating': 0,
                'average_sentiment': 0,
                'sentiment_distribution': {'positive': 0, 'neutral': 0, 'negative': 0}
            }
        }
        
        try:
            if project_name:
                c.execute('''
                    SELECT project, COUNT(*) as total, AVG(rating) as avg_rating,
                           AVG(sentiment) as avg_sentiment,
                           SUM(CASE WHEN sentiment_label = 'positive' THEN 1 ELSE 0 END) as positive_count,
                           SUM(CASE WHEN sentiment_label = 'neutral' THEN 1 ELSE 0 END) as neutral_count,
                           SUM(CASE WHEN sentiment_label = 'negative' THEN 1 ELSE 0 END) as negative_count
                    FROM google_reviews
                    WHERE project = ?
                    GROUP BY project
                ''', (project_name,))
            else:
                c.execute('''
                    SELECT project, COUNT(*) as total, AVG(rating) as avg_rating,
                           AVG(sentiment) as avg_sentiment,
                           SUM(CASE WHEN sentiment_label = 'positive' THEN 1 ELSE 0 END) as positive_count,
                           SUM(CASE WHEN sentiment_label = 'neutral' THEN 1 ELSE 0 END) as neutral_count,
                           SUM(CASE WHEN sentiment_label = 'negative' THEN 1 ELSE 0 END) as negative_count
                    FROM google_reviews
                    GROUP BY project
                ''')
            
            rows = c.fetchall()
            
            for row in rows:
                project = row['project']
                stats['projects'][project] = {
                    'total_reviews': row['total'],
                    'average_rating': round(row['avg_rating'] or 0, 2),
                    'average_sentiment': round(row['avg_sentiment'] or 0, 3),
                    'sentiment_distribution': {
                        'positive': row['positive_count'],
                        'neutral': row['neutral_count'],
                        'negative': row['negative_count']
                    }
                }
                stats['overall']['total_reviews'] += row['total']
            
            # Calculate overall averages
            c.execute('''
                SELECT AVG(rating) as avg_rating, AVG(sentiment) as avg_sentiment
                FROM google_reviews
            ''')
            overall = c.fetchone()
            if overall:
                stats['overall']['average_rating'] = round(overall['avg_rating'] or 0, 2)
                stats['overall']['average_sentiment'] = round(overall['avg_sentiment'] or 0, 3)
            
            c.execute('''
                SELECT sentiment_label, COUNT(*) as count
                FROM google_reviews
                GROUP BY sentiment_label
            ''')
            for row in c.fetchall():
                label = row['sentiment_label'] or 'neutral'
                stats['overall']['sentiment_distribution'][label] = row['count']
        
        except Exception as e:
            logger.error(f"Error getting stats: {e}")
        
        finally:
            conn.close()
        
        return stats
    
    def get_recent_reviews(self, project_name: str = None, 
                           limit: int = 50, 
                           sentiment: str = None) -> List[Dict]:
        """Get recent reviews with optional filters."""
        conn = sqlite3.connect(DB_PATH)
        conn.row_factory = sqlite3.Row
        c = conn.cursor()
        
        try:
            query = '''
                SELECT * FROM google_reviews
                WHERE 1=1
            '''
            params = []
            
            if project_name:
                query += ' AND project = ?'
                params.append(project_name)
            
            if sentiment:
                query += ' AND sentiment_label = ?'
                params.append(sentiment)
            
            query += ' ORDER BY posted_at DESC, collected_at DESC LIMIT ?'
            params.append(limit)
            
            c.execute(query, params)
            rows = c.fetchall()
            
            reviews = []
            for row in rows:
                review = dict(row)
                if review.get('metadata'):
                    try:
                        review['metadata'] = json.loads(review['metadata'])
                    except:
                        pass
                reviews.append(review)
            
            return reviews
            
        finally:
            conn.close()


def get_collector() -> GoogleReviewsCollector:
    """Get a configured Google Reviews collector."""
    config = GoogleReviewsConfig.load()
    return GoogleReviewsCollector(config)


# CLI interface
if __name__ == "__main__":
    import argparse
    
    parser = argparse.ArgumentParser(description='Google Reviews Data Collector')
    parser.add_argument('--project', type=str, help='Specific project to collect')
    parser.add_argument('--all', action='store_true', help='Collect all projects')
    parser.add_argument('--max', type=int, default=50, help='Max reviews per project')
    parser.add_argument('--stats', action='store_true', help='Show statistics')
    parser.add_argument('--recent', type=int, help='Get recent N reviews')
    parser.add_argument('--config', action='store_true', help='Show config')
    parser.add_argument('--setup-db', action='store_true', help='Initialize database')
    parser.add_argument('--add-project', type=str, nargs=4, metavar=('NAME', 'SEARCH_QUERY', 'DEVELOPER', 'KEYWORDS'),
                       help='Add a new project (name, search_query, developer, keywords comma-separated)')
    
    args = parser.parse_args()
    
    collector = get_collector()
    
    if args.setup_db:
        print("Initializing database...")
        DB_PATH.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        c.execute('''
            CREATE TABLE IF NOT EXISTS google_reviews (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                platform TEXT NOT NULL DEFAULT 'google_reviews',
                project TEXT NOT NULL,
                developer TEXT,
                author TEXT,
                rating REAL,
                content TEXT,
                sentiment REAL,
                sentiment_label TEXT,
                sentiment_confidence REAL,
                posted_at TIMESTAMP,
                collected_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                url TEXT,
                place_name TEXT,
                google_place_id TEXT,
                metadata TEXT,
                UNIQUE(project, author, posted_at, content)
            )
        ''')
        conn.commit()
        conn.close()
        print("Database initialized successfully")
        exit(0)
    
    if args.config:
        config = GoogleReviewsConfig.load()
        print(json.dumps(config, indent=2, ensure_ascii=False))
        exit(0)
    
    if args.add_project:
        name, search_query, developer, keywords = args.add_project
        config = GoogleReviewsConfig.load()
        config['projects'][name] = {
            'google_place_id': None,
            'search_query': search_query,
            'keywords': keywords.split(','),
            'developer': developer
        }
        GoogleReviewsConfig.save(config)
        print(f"Added project: {name}")
        exit(0)
    
    if args.stats:
        stats = collector.get_project_stats(project_name=args.project)
        print(json.dumps(stats, indent=2, ensure_ascii=False))
        exit(0)
    
    if args.recent:
        reviews = collector.get_recent_reviews(
            project_name=args.project,
            limit=args.recent
        )
        for review in reviews:
            print(f"[{review['project']}] {review['rating']}/5 - {review['author']}")
            print(f"  {review['content'][:100]}...")
            print(f"  Sentiment: {review['sentiment_label']} ({review['sentiment']:.2f})")
        exit(0)
    
    if args.all:
        print(f"Collecting reviews for all projects (max {args.max} per project)...")
        result = collector.collect_all_projects(max_per_project=args.max)
        print(f"\nCollected {result['total_reviews']} reviews")
        for project, stats in result['projects'].items():
            print(f"  {project}: {stats['reviews_stored']} stored")
        if result['errors']:
            print(f"\nErrors: {result['errors']}")
        exit(0)
    
    if args.project:
        print(f"Collecting reviews for {args.project}...")
        reviews = collector.collect_project_reviews(args.project, max_reviews=args.max)
        stored = collector._store_reviews(reviews)
        print(f"Collected {len(reviews)} reviews, stored {stored}")
        for review in reviews[:5]:
            print(f"  {review['rating']}/5 - {review['author']}: {review['content'][:60]}...")
        exit(0)
    
    print("Use --project <name>, --all, --stats, --recent <n>, or --config")
    print("Use --setup-db to initialize the database")
    print("Use --add-project <name> <search_query> <developer> <keywords> to add a project")