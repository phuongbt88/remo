#!/usr/bin/env python3
"""
Facebook Graph API Collector for Social Listening
Real API integration for collecting brand mentions from Facebook.

Features:
- OAuth 2.0 authentication
- Page scraping and monitoring
- Comment collection
- Rate limiting handling
- Brand mention detection

Requires:
- Facebook App ID and App Secret
- Page Access Token (for Page scraping)
- User Access Token with appropriate permissions
"""

import requests
import json
import time
import sqlite3
from datetime import datetime, timedelta
from typing import List, Dict, Optional, Tuple
from pathlib import Path
import hashlib
import threading

# Configuration
API_BASE = "http://localhost:5001/api"
GRAPH_API_VERSION = "v19.0"
GRAPH_API_BASE = f"https://graph.facebook.com/{GRAPH_API_VERSION}"

# Rate limiting configuration
RATE_LIMITS = {
    'default': {'calls_per_hour': 200, 'min_interval_ms': 100},
    'page_posts': {'calls_per_hour': 100, 'min_interval_ms': 200},
    'comments': {'calls_per_hour': 100, 'min_interval_ms': 200},
    'search': {'calls_per_hour': 50, 'min_interval_ms': 500},
}

# Facebook API error codes
FB_ERROR_CODES = {
    4: 'Application request limit reached',
    17: 'User request limit reached',
    32: 'Page request limit reached',
    190: 'Access token expired or invalid',
    368: 'Temporarily blocked',
}


class RateLimiter:
    """
    Thread-safe rate limiter for Facebook Graph API calls.
    Implements exponential backoff and respects rate limits.
    """
    
    def __init__(self, calls_per_hour: int = 200, min_interval_ms: int = 100):
        self.calls_per_hour = calls_per_hour
        self.min_interval_sec = min_interval_ms / 1000.0
        self.calls = []
        self.lock = threading.Lock()
    
    def acquire(self) -> bool:
        """Acquire permission to make an API call. Waits if necessary."""
        with self.lock:
            now = time.time()
            
            # Remove calls older than 1 hour
            self.calls = [c for c in self.calls if now - c < 3600]
            
            # Check hourly limit
            if len(self.calls) >= self.calls_per_hour:
                # Calculate wait time
                oldest_call = min(self.calls)
                wait_time = 3600 - (now - oldest_call) + 1
                time.sleep(wait_time)
                self.calls = [c for c in self.calls if time.time() - c < 3600]
            
            # Respect minimum interval
            if self.calls:
                time_since_last = now - self.calls[-1]
                if time_since_last < self.min_interval_sec:
                    time.sleep(self.min_interval_sec - time_since_last)
            
            self.calls.append(time.time())
            return True


class FacebookAuth:
    """
    Handles Facebook OAuth 2.0 authentication flow.
    
    For Page scraping, you need:
    1. Facebook App (create at developers.facebook.com)
    2. Page Access Token with pages_read_engagement permission
    3. Optional: User Access Token for search functionality
    
    Token types:
    - User Access Token: Short-lived (~1-2 hours), for user-specific queries
    - Page Access Token: Long-lived, for managing Facebook Pages
    - App Secret Proof: Additional security layer
    """
    
    def __init__(self, app_id: Optional[str] = None, app_secret: Optional[str] = None,
                 page_access_token: Optional[str] = None, user_access_token: Optional[str] = None):
        self.app_id = app_id
        self.app_secret = app_secret
        self.page_access_token = page_access_token
        self.user_access_token = user_access_token
        self.token_expiry = None
        
        # Rate limiters
        self.rate_limiters = {
            endpoint: RateLimiter(
                config['calls_per_hour'],
                config['min_interval_ms']
            )
            for endpoint, config in RATE_LIMITS.items()
        }
    
    def set_app_credentials(self, app_id: str, app_secret: str):
        """Set Facebook App credentials."""
        self.app_id = app_id
        self.app_secret = app_secret
    
    def set_page_token(self, token: str, expiry_hours: int = 5184000):  # ~60 days default
        """Set Page Access Token with optional expiry."""
        self.page_access_token = token
        self.token_expiry = datetime.now() + timedelta(seconds=expiry_hours)
    
    def set_user_token(self, token: str):
        """Set User Access Token."""
        self.user_access_token = token
    
    def get_app_secret_proof(self, token: str) -> Optional[str]:
        """
        Generate app secret proof for additional security.
        Required for production apps.
        """
        if not self.app_secret:
            return None
        return hashlib.sha256((token + self.app_secret).encode()).hexdigest()
    
    def get_valid_token(self, token_type: str = 'page') -> Tuple[Optional[str], Optional[str]]:
        """
        Get a valid access token with proof.
        Returns (token, proof) tuple.
        """
        if token_type == 'page':
            token = self.page_access_token
        else:
            token = self.user_access_token
        
        if not token:
            return None, None
        
        # Check expiry
        if self.token_expiry and datetime.now() > self.token_expiry:
            raise Exception("Access token has expired")
        
        proof = self.get_app_secret_proof(token)
        return token, proof
    
    def exchange_short_lived_token(self, short_token: str) -> Optional[str]:
        """
        Exchange short-lived user token for long-lived token.
        Long-lived tokens last ~60 days.
        """
        if not self.app_id or not self.app_secret:
            raise Exception("App credentials required")
        
        url = f"{GRAPH_API_BASE}/oauth/access_token"
        params = {
            'grant_type': 'fb_exchange_token',
            'client_id': self.app_id,
            'client_secret': self.app_secret,
            'fb_exchange_token': short_token
        }
        
        response = requests.get(url, params=params)
        if response.status_code == 200:
            data = response.json()
            self.user_access_token = data.get('access_token')
            expires_in = data.get('expires_in', 5184000)
            self.token_expiry = datetime.now() + timedelta(seconds=expires_in)
            return self.user_access_token
        
        raise Exception(f"Token exchange failed: {response.text}")
    
    def debug_token(self, token: str) -> Dict:
        """Debug token to get info about permissions and expiry."""
        if not self.app_id or not self.app_secret:
            raise Exception("App credentials required")
        
        url = f"{GRAPH_API_BASE}/debug_token"
        params = {
            'input_token': token,
            'access_token': f"{self.app_id}|{self.app_secret}"
        }
        
        response = requests.get(url, params=params)
        if response.status_code == 200:
            return response.json().get('data', {})
        
        raise Exception(f"Token debug failed: {response.text}")


class FacebookCollector:
    """
    Facebook Graph API Collector for brand mentions.
    
    Supports:
    - Page scraping (posts, comments)
    - Comment collection with replies
    - Rate limiting with backoff
    - Brand keyword monitoring
    """
    
    def __init__(self, auth: FacebookAuth, db_path: Optional[str] = None):
        self.auth = auth
        self.db_path = db_path or str(Path(__file__).parent.parent / 'data' / 'social_listening.db')
        
        # Cache for processed content (deduplication)
        self.processed_hashes = set()
        self._init_cache()
    
    def _init_cache(self):
        """Initialize processed content cache from database."""
        try:
            conn = sqlite3.connect(self.db_path)
            c = conn.cursor()
            c.execute("SELECT content FROM mentions WHERE platform = 'facebook'")
            for row in c.fetchall():
                content_hash = hashlib.md5(row[0].encode()).hexdigest()
                self.processed_hashes.add(content_hash)
            conn.close()
        except Exception as e:
            print(f"Warning: Could not initialize cache: {e}")
    
    def _hash_content(self, content: str) -> str:
        """Generate hash for content deduplication."""
        return hashlib.md5(content.encode()).hexdigest()
    
    def _is_processed(self, content: str) -> bool:
        """Check if content has already been processed."""
        return self._hash_content(content) in self.processed_hashes
    
    def _mark_processed(self, content: str):
        """Mark content as processed."""
        self.processed_hashes.add(self._hash_content(content))
    
    def _api_call(self, endpoint: str, params: Dict, token_type: str = 'page',
                  rate_limit_type: str = 'default') -> Optional[Dict]:
        """
        Make a rate-limited Graph API call with error handling.
        
        Args:
            endpoint: Graph API endpoint (e.g., '/{page_id}/posts')
            params: Query parameters
            token_type: 'page' or 'user'
            rate_limit_type: Rate limit bucket
        
        Returns:
            API response data or None if error
        """
        # Get valid token
        token, proof = self.auth.get_valid_token(token_type)
        if not token:
            raise Exception(f"No valid {token_type} token available")
        
        # Add token and proof to params
        params['access_token'] = token
        if proof:
            params['appsecret_proof'] = proof
        
        # Acquire rate limit
        limiter = self.auth.rate_limiters.get(rate_limit_type, self.auth.rate_limiters['default'])
        limiter.acquire()
        
        # Make request
        url = f"{GRAPH_API_BASE}{endpoint}"
        
        # Retry logic with exponential backoff
        max_retries = 3
        for attempt in range(max_retries):
            try:
                response = requests.get(url, params=params, timeout=30)
                
                if response.status_code == 200:
                    return response.json()
                
                error_data = response.json().get('error', {})
                error_code = error_data.get('code')
                error_msg = error_data.get('message', 'Unknown error')
                
                # Handle rate limiting
                if error_code in [4, 17, 32, 368]:
                    wait_time = min(2 ** (attempt + 1), 60)  # Exponential backoff, max 60s
                    print(f"Rate limited. Waiting {wait_time}s... ({error_msg})")
                    time.sleep(wait_time)
                    continue
                
                # Handle authentication errors
                if error_code == 190:
                    raise Exception(f"Authentication error: {error_msg}. Token may be expired.")
                
                # Other errors
                print(f"API error (code {error_code}): {error_msg}")
                return None
                
            except requests.exceptions.Timeout:
                print(f"Request timeout, attempt {attempt + 1}/{max_retries}")
                if attempt < max_retries - 1:
                    time.sleep(2 ** attempt)
                continue
            except Exception as e:
                print(f"Request error: {e}")
                return None
        
        return None
    
    def get_page_posts(self, page_id: str, limit: int = 25,
                       since: Optional[datetime] = None) -> List[Dict]:
        """
        Get posts from a Facebook Page.
        
        Args:
            page_id: Facebook Page ID or slug
            limit: Number of posts to retrieve (max 100)
            since: Only posts after this date
        
        Returns:
            List of post objects
        """
        params = {
            'fields': 'id,message,created_time,comments.summary(true).limit(10){id,message,created_time,from},reactions.summary(true)',
            'limit': min(limit, 100)
        }
        
        if since:
            params['since'] = int(since.timestamp())
        
        response = self._api_call(
            f'/{page_id}/posts',
            params,
            token_type='page',
            rate_limit_type='page_posts'
        )
        
        if response:
            return response.get('data', [])
        return []
    
    def get_post_comments(self, post_id: str, limit: int = 100,
                          since: Optional[datetime] = None) -> List[Dict]:
        """
        Get comments from a specific post.
        
        Args:
            post_id: Facebook Post ID
            limit: Number of comments to retrieve
            since: Only comments after this date
        
        Returns:
            List of comment objects
        """
        params = {
            'fields': 'id,message,created_time,from,comments.limit(5){id,message,created_time,from}',
            'limit': min(limit, 100),
            'order': 'reverse_chronological'
        }
        
        if since:
            params['since'] = int(since.timestamp())
        
        response = self._api_call(
            f'/{post_id}/comments',
            params,
            token_type='page',
            rate_limit_type='comments'
        )
        
        if response:
            return response.get('data', [])
        return []
    
    def get_comment_replies(self, comment_id: str, limit: int = 50) -> List[Dict]:
        """Get replies to a specific comment."""
        params = {
            'fields': 'id,message,created_time,from',
            'limit': limit
        }
        
        response = self._api_call(
            f'/{comment_id}/comments',
            params,
            token_type='page',
            rate_limit_type='comments'
        )
        
        if response:
            return response.get('data', [])
        return []
    
    def get_post_reactions(self, post_id: str, reaction_type: Optional[str] = None,
                          limit: int = 100) -> List[Dict]:
        """
        Get reactions on a specific post.
        
        Args:
            post_id: Facebook Post ID
            reaction_type: Filter by reaction type (NONE, LIKE, LOVE, WOW, HAHA, SORRY, ANGRY)
            limit: Maximum reactions to retrieve
        
        Returns:
            List of reaction objects with user info
        """
        params = {
            'fields': 'id,name,pic',
            'limit': min(limit, 100)
        }
        
        if reaction_type:
            params['type'] = reaction_type.upper()
        
        response = self._api_call(
            f'/{post_id}/reactions',
            params,
            token_type='page',
            rate_limit_type='default'
        )
        
        if response:
            return response.get('data', [])
        return []
    
    def get_reaction_summary(self, post_id: str) -> Dict:
        """
        Get reaction summary for a post (counts by type).
        
        Args:
            post_id: Facebook Post ID
        
        Returns:
            Dict with reaction counts by type
        """
        reaction_types = ['LIKE', 'LOVE', 'WOW', 'HAHA', 'SORRY', 'ANGRY', 'CARE']
        summary = {}
        
        for reaction_type in reaction_types:
            try:
                params = {
                    'fields': 'total_count',
                    'type': reaction_type
                }
                response = self._api_call(
                    f'/{post_id}/reactions',
                    params,
                    token_type='page',
                    rate_limit_type='default'
                )
                summary[reaction_type.lower()] = response.get('summary', {}).get('total_count', 0) if response else 0
            except Exception:
                summary[reaction_type.lower()] = 0
        
        return summary
    
    def get_page_info(self, page_id: str) -> Optional[Dict]:
        """
        Get information about a Facebook Page.
        
        Args:
            page_id: Facebook Page ID or slug
        
        Returns:
            Page information dict
        """
        params = {
            'fields': 'id,name,about,category,fan_count,talking_about_count,website,link'
        }
        
        response = self._api_call(
            f'/{page_id}',
            params,
            token_type='page',
            rate_limit_type='default'
        )
        
        return response
    
    def search_posts(self, query: str, limit: int = 50,
                     after: Optional[str] = None) -> Dict:
        """
        Search for posts matching a query with pagination support.
        
        Note: Requires user access token with appropriate permissions.
        
        Args:
            query: Search query string
            limit: Maximum results per page
            after: Cursor for pagination
        
        Returns:
            Dict with 'data' (posts) and 'paging' (pagination info)
        """
        params = {
            'q': query,
            'type': 'post',
            'fields': 'id,message,created_time,from{id,name},attachments,shares,comments.summary(true),reactions.summary(true)',
            'limit': min(limit, 100)
        }
        
        if after:
            params['after'] = after
        
        response = self._api_call(
            '/search',
            params,
            token_type='user',
            rate_limit_type='search'
        )
        
        if response:
            return {
                'data': response.get('data', []),
                'paging': response.get('paging', {})
            }
        return {'data': [], 'paging': {}}
    
    def get_comment_threads(self, post_id: str, limit: int = 100,
                            include_replies: bool = True) -> List[Dict]:
        """
        Get all comment threads for a post including nested replies.
        
        Args:
            post_id: Facebook Post ID
            limit: Maximum comments to retrieve
            include_replies: Whether to include nested replies
        
        Returns:
            List of comment objects with nested replies
        """
        params = {
            'fields': 'id,message,created_time,from{id,name},attachment,like_count',
            'limit': min(limit, 100),
            'order': 'chronological'
        }
        
        if include_replies:
            params['fields'] += ',comments.limit(50){id,message,created_time,from{id,name}}'
        
        response = self._api_call(
            f'/{post_id}/comments',
            params,
            token_type='page',
            rate_limit_type='comments'
        )
        
        if response:
            return response.get('data', [])
        return []
    
    def paginate_results(self, endpoint: str, params: Dict,
                         token_type: str = 'page',
                         max_pages: int = 5) -> List[Dict]:
        """
        Paginate through Graph API results.
        
        Args:
            endpoint: API endpoint
            params: Query parameters
            token_type: 'page' or 'user'
            max_pages: Maximum pages to retrieve
        
        Returns:
            List of all results across pages
        """
        all_data = []
        next_url = None
        
        for page in range(max_pages):
            if page == 0:
                response = self._api_call(endpoint, params, token_type)
            else:
                if not next_url:
                    break
                # Direct URL call for pagination
                token, proof = self.auth.get_valid_token(token_type)
                params['access_token'] = token
                if proof:
                    params['appsecret_proof'] = proof
                
                response = requests.get(next_url, timeout=30).json()
            
            if response and 'data' in response:
                all_data.extend(response['data'])
                
                # Get next page URL
                paging = response.get('paging', {})
                next_url = paging.get('next')
            else:
                break
        
        return all_data
    
    def search_mentions(self, query: str, limit: int = 50,
                        search_type: str = 'post') -> List[Dict]:
        """
        Search for mentions on Facebook.
        
        Note: Graph API search is limited. For full search capability,
        consider using the Social Context API or third-party services.
        
        Args:
            query: Search query string
            limit: Maximum results
            search_type: 'post', 'page', 'user'
        
        Returns:
            List of search results
        """
        params = {
            'q': query,
            'type': search_type,
            'fields': 'id,message,created_time,from{name}',
            'limit': limit
        }
        
        response = self._api_call(
            '/search',
            params,
            token_type='user',  # Search requires user token
            rate_limit_type='search'
        )
        
        if response:
            return response.get('data', [])
        return []
    
    def scrape_page_mentions(self, page_id: str, brand_keywords: List[str],
                             days_back: int = 7, max_posts: int = 50) -> List[Dict]:
        """
        Scrape a page for brand mentions in posts and comments.
        
        Args:
            page_id: Facebook Page ID
            brand_keywords: List of brand keywords to match
            days_back: How many days back to search
            max_posts: Maximum posts to check
        
        Returns:
            List of mentions found
        """
        mentions = []
        since = datetime.now() - timedelta(days=days_back)
        
        # Get page posts
        posts = self.get_page_posts(page_id, limit=max_posts, since=since)
        
        for post in posts:
            post_message = post.get('message', '')
            post_id = post.get('id')
            created_time = post.get('created_time')
            
            # Check if post matches brand
            for keyword in brand_keywords:
                if keyword.lower() in post_message.lower():
                    if not self._is_processed(post_message):
                        mentions.append({
                            'platform': 'facebook',
                            'author': post.get('from', {}).get('name', 'Unknown'),
                            'content': post_message[:2000],  # Limit content length
                            'brand': keyword,
                            'post_type': 'post',
                            'url': f"https://facebook.com/{post_id}",
                            'posted_at': created_time,
                            'metadata': {
                                'post_id': post_id,
                                'page_id': page_id
                            }
                        })
                        self._mark_processed(post_message)
                    break
            
            # Check comments for brand mentions
            comments = post.get('comments', {}).get('data', [])
            for comment in comments:
                comment_message = comment.get('message', '')
                
                for keyword in brand_keywords:
                    if keyword.lower() in comment_message.lower():
                        if not self._is_processed(comment_message):
                            mentions.append({
                                'platform': 'facebook',
                                'author': comment.get('from', {}).get('name', 'Unknown'),
                                'content': comment_message[:2000],
                                'brand': keyword,
                                'post_type': 'comment',
                                'url': f"https://facebook.com/{post_id}?comment_id={comment.get('id')}",
                                'posted_at': comment.get('created_time'),
                                'metadata': {
                                    'post_id': post_id,
                                    'comment_id': comment.get('id')
                                }
                            })
                            self._mark_processed(comment_message)
                        break
        
        return mentions
    
    def submit_mention(self, mention: Dict) -> bool:
        """Submit a mention to the Social Listening API."""
        try:
            response = requests.post(f"{API_BASE}/mentions", json=mention)
            return response.status_code == 201
        except Exception as e:
            print(f"Error submitting mention: {e}")
            return False
    
    def collect_and_submit(self, page_ids: List[str], brand_keywords: List[str],
                           days_back: int = 7, max_posts_per_page: int = 50) -> int:
        """
        Main collection method: scrape pages and submit mentions.
        
        Args:
            page_ids: List of Facebook Page IDs to monitor
            brand_keywords: Brand keywords to track
            days_back: Days back to search
            max_posts_per_page: Max posts per page
        
        Returns:
            Number of mentions collected and submitted
        """
        total_mentions = 0
        
        for page_id in page_ids:
            try:
                print(f"Scraping page: {page_id}")
                mentions = self.scrape_page_mentions(
                    page_id, brand_keywords, days_back, max_posts_per_page
                )
                
                print(f"Found {len(mentions)} mentions")
                
                for mention in mentions:
                    if self.submit_mention(mention):
                        total_mentions += 1
                
                # Small delay between pages
                time.sleep(1)
                
            except Exception as e:
                print(f"Error scraping page {page_id}: {e}")
                continue
        
        return total_mentions


class FacebookConfig:
    """
    Configuration management for Facebook API credentials.
    
    Store credentials safely:
    - App ID and Secret: Store in environment variables or config file
    - Access Tokens: Store encrypted or use secure storage
    
    Example config file (facebook_config.json):
    {
        "app_id": "YOUR_APP_ID",
        "app_secret": "YOUR_APP_SECRET",
        "access_token": "YOUR_PAGE_TOKEN"
    }
    """
    
    CONFIG_PATH = Path(__file__).parent.parent / 'config' / 'facebook_config.json'
    
    @classmethod
    def load(cls) -> Dict:
        """Load configuration from file."""
        if not cls.CONFIG_PATH.exists():
            return {}
        
        try:
            with open(cls.CONFIG_PATH, 'r') as f:
                return json.load(f)
        except Exception as e:
            print(f"Error loading config: {e}")
            return {}
    
    @classmethod
    def save(cls, config: Dict):
        """Save configuration to file."""
        cls.CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
        with open(cls.CONFIG_PATH, 'w') as f:
            json.dump(config, f, indent=2)
    
    @classmethod
    def update(cls, updates: Dict) -> bool:
        """
        Update specific configuration values.
        
        Args:
            updates: Dict of values to update
        
        Returns:
            True if successful
        """
        config = cls.load()
        config.update(updates)
        cls.save(config)
        return True
    
    @classmethod
    def get_pages(cls) -> List[Dict]:
        """
        Get list of tracked pages.
        
        Returns:
            List of page dicts with id, name, and status
        """
        config = cls.load()
        pages = config.get('pages_to_monitor', [])
        
        # Convert page_ids list to detailed format if needed
        if not pages:
            page_ids = config.get('page_ids', [])
            pages = [{'id': pid, 'name': '', 'active': True} for pid in page_ids]
        
        return pages
    
    @classmethod
    def add_page(cls, page_id: str, page_name: str = '', active: bool = True) -> bool:
        """
        Add a page to tracking list.
        
        Args:
            page_id: Facebook Page ID
            page_name: Human-readable page name
            active: Whether to collect from this page
        
        Returns:
            True if page was added
        """
        config = cls.load()
        pages = config.get('pages_to_monitor', [])
        
        # Check if page already exists
        for p in pages:
            if p.get('id') == page_id:
                return False
        
        pages.append({
            'id': page_id,
            'name': page_name,
            'active': active,
            'added_at': datetime.now().isoformat()
        })
        
        config['pages_to_monitor'] = pages
        cls.save(config)
        return True
    
    @classmethod
    def remove_page(cls, page_id: str) -> bool:
        """
        Remove a page from tracking list.
        
        Args:
            page_id: Facebook Page ID
        
        Returns:
            True if page was removed
        """
        config = cls.load()
        pages = config.get('pages_to_monitor', [])
        
        original_count = len(pages)
        config['pages_to_monitor'] = [p for p in pages if p.get('id') != page_id]
        
        if len(config['pages_to_monitor']) < original_count:
            cls.save(config)
            return True
        return False
    
    @classmethod
    def get_keywords(cls) -> List[str]:
        """Get brand keywords for tracking."""
        config = cls.load()
        return config.get('brand_keywords', [
            'AZVIDI', 'Phú Long', 'Vạn Xuân', 'Nam Group', 'Wyndham', 'Đất Xanh'
        ])
    
    @classmethod
    def set_keywords(cls, keywords: List[str]) -> bool:
        """Set brand keywords for tracking."""
        config = cls.load()
        config['brand_keywords'] = keywords
        cls.save(config)
        return True
    
    @classmethod
    def get_rate_limit_config(cls) -> Dict:
        """Get rate limit configuration."""
        config = cls.load()
        return config.get('rate_limit', {
            'requests_per_hour': 200,
            'retry_attempts': 3,
            'retry_delay_seconds': 60,
            'min_interval_ms': 100,
            'backoff_multiplier': 2
        })
    
    @classmethod
    def get_collection_config(cls) -> Dict:
        """Get collection settings."""
        config = cls.load()
        return config.get('collection', {
            'days_back': 7,
            'max_posts_per_page': 50,
            'max_comments_per_post': 100,
            'max_replies_per_comment': 50,
            'schedule_hours': 6,
            'include_reactions': True,
            'include_attachments': True
        })
    
    @classmethod
    def create_auth(cls) -> Optional[FacebookAuth]:
        """Create FacebookAuth instance from stored config."""
        config = cls.load()
        
        if not config:
            print("No Facebook configuration found. Please create config file:")
            print(f"  {cls.CONFIG_PATH}")
            print("\nExample structure:")
            print(json.dumps({
                "app_id": "YOUR_APP_ID",
                "app_secret": "YOUR_APP_SECRET",
                "page_access_token": "YOUR_PAGE_TOKEN"
            }, indent=2))
            return None
        
        auth = FacebookAuth(
            app_id=config.get('app_id'),
            app_secret=config.get('app_secret'),
            page_access_token=config.get('access_token') or config.get('page_access_token'),
            user_access_token=config.get('user_access_token')
        )
        
        return auth
    
    @classmethod
    def is_configured(cls) -> bool:
        """Check if Facebook is properly configured."""
        config = cls.load()
        return bool(config.get('app_id') and 
                   config.get('app_secret') and 
                   (config.get('access_token') or config.get('page_access_token')))
    
    @classmethod
    def get_status(cls) -> Dict:
        """
        Get configuration status.
        
        Returns:
            Dict with configuration status information
        """
        config = cls.load()
        rate_limit = cls.get_rate_limit_config()
        collection = cls.get_collection_config()
        pages = cls.get_pages()
        keywords = cls.get_keywords()
        
        return {
            'configured': cls.is_configured(),
            'has_app_id': bool(config.get('app_id')),
            'has_app_secret': bool(config.get('app_secret')),
            'has_access_token': bool(config.get('access_token') or config.get('page_access_token')),
            'pages_count': len(pages),
            'pages': pages,
            'keywords_count': len(keywords),
            'keywords': keywords,
            'rate_limit': rate_limit,
            'collection': collection,
            'api_version': config.get('api_version', 'v19.0')
        }


# CLI interface
if __name__ == "__main__":
    import argparse
    
    parser = argparse.ArgumentParser(description='Facebook Graph API Collector')
    parser.add_argument('--setup', action='store_true', help='Setup configuration')
    parser.add_argument('--collect', action='store_true', help='Run collection')
    parser.add_argument('--pages', type=str, help='Comma-separated Page IDs to scrape')
    parser.add_argument('--keywords', type=str, help='Comma-separated brand keywords')
    parser.add_argument('--days', type=int, default=7, help='Days back to search')
    parser.add_argument('--max-posts', type=int, default=50, help='Max posts per page')
    
    args = parser.parse_args()
    
    if args.setup:
        # Create sample config
        sample_config = {
            "app_id": "YOUR_FACEBOOK_APP_ID",
            "app_secret": "YOUR_FACEBOOK_APP_SECRET",
            "page_access_token": "YOUR_PAGE_ACCESS_TOKEN"
        }
        FacebookConfig.save(sample_config)
        print(f"Created sample config at: {FacebookConfig.CONFIG_PATH}")
        print("Please update with your actual credentials.")
    
    elif args.collect:
        auth = FacebookConfig.create_auth()
        if not auth:
            print("Failed to create auth. Run with --setup first.")
            exit(1)
        
        if not auth.page_access_token:
            print("No page access token found. Please add to config.")
            exit(1)
        
        # Default brand keywords for AZVIDI
        keywords = (args.keywords or "AZVIDI,Phú Long,Vạn Xuân,Nam Group,Wyndham,Đất Xanh").split(',')
        page_ids = args.pages.split(',') if args.pages else []
        
        if not page_ids:
            print("No page IDs specified. Use --pages PAGE_ID1,PAGE_ID2")
            exit(1)
        
        collector = FacebookCollector(auth)
        count = collector.collect_and_submit(
            page_ids=page_ids,
            brand_keywords=keywords,
            days_back=args.days,
            max_posts_per_page=args.max_posts
        )
        print(f"Collected and submitted {count} mentions")
    
    else:
        parser.print_help()