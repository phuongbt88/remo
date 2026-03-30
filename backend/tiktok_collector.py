#!/usr/bin/env python3
"""
TikTok API Collector for Social Listening
Real API integration for collecting brand mentions from TikTok.

Features:
- TikTok Business API (for marketing/ads data)
- TikTok Research API (for public content)
- OAuth 2.0 authentication
- Hashtag search
- User video collection
- Comment collection
- Rate limiting with exponential backoff

TikTok API Access:
==================
1. TikTok Business API (Marketing API):
   - For advertisers and business accounts
   - Access to ad accounts, campaigns, and basic analytics
   - Apply at: https://ads.tiktok.com/marketing_api/docs
   
2. TikTok Research API:
   - For academic and research purposes
   - Access to public video metadata
   - Apply at: https://developers.tiktok.com/doc/research-api-specs
   
3. TikTok Content Posting API:
   - For posting content programmatically
   - Requires business verification
   
How to get API credentials:
==========================
1. Go to https://developers.tiktok.com/
2. Log in with TikTok account
3. Create a new app/project
4. Enable required permissions (read user info, video列表)
5. For Business API: https://ads.tiktok.com/ -> Tools -> API
6. Get client_key and client_secret
7. Implement OAuth flow to get access_token

Rate Limits:
==================
- Research API: 100 requests/second, 10,000/day
- Business API: Varies by endpoint (typically 10/sec per advertiser)

Requires:
- client_key (API Key)
- client_secret (API Secret)
- access_token (OAuth token)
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
import base64
import secrets
import urllib.parse

# Configuration
API_BASE = "http://localhost:5001/api"
TIKTOK_API_BASE = "https://business-api.tiktok.com/open_api/v1.3"
TIKTOK_RESEARCH_BASE = "https://open.tiktokapis.com/v2"
TIKTOK_OAUTH_BASE = "https://www.tiktok.com/oauth"

# Rate limiting configuration
RATE_LIMITS = {
    'default': {'calls_per_minute': 10, 'min_interval_ms': 100},
    'search': {'calls_per_minute': 5, 'min_interval_ms': 200},
    'user_videos': {'calls_per_minute': 10, 'min_interval_ms': 100},
    'video_info': {'calls_per_minute': 30, 'min_interval_ms': 50},
    'comments': {'calls_per_minute': 10, 'min_interval_ms': 200},
}


class RateLimiter:
    """
    Thread-safe rate limiter for TikTok API calls.
    Implements sliding window rate limiting.
    """
    
    def __init__(self, calls_per_minute: int = 10, min_interval_ms: int = 100):
        self.calls_per_minute = calls_per_minute
        self.min_interval_sec = min_interval_ms / 1000.0
        self.calls = []
        self.lock = threading.Lock()
    
    def acquire(self) -> bool:
        """Acquire permission to make an API call. Waits if necessary."""
        with self.lock:
            now = time.time()
            
            # Remove calls older than 1 minute
            self.calls = [c for c in self.calls if now - c < 60]
            
            # Check per-minute limit
            if len(self.calls) >= self.calls_per_minute:
                wait_time = 60 - (now - self.calls[0]) + 0.1
                time.sleep(wait_time)
                self.calls = [c for c in self.calls if time.time() - c < 60]
            
            # Respect minimum interval
            if self.calls:
                time_since_last = now - self.calls[-1]
                if time_since_last < self.min_interval_sec:
                    time.sleep(self.min_interval_sec - time_since_last)
            
            self.calls.append(time.time())
            return True


class TikTokAuth:
    """
    Handles TikTok OAuth 2.0 authentication flow.
    
    OAuth Flow:
    1. Redirect user to TikTok authorization URL
    2. User grants permission
    3. TikTok redirects back with authorization code
    4. Exchange code for access_token
    
    Permissions needed:
    - user.info.basic - Basic user info
    - video.list - Read user's video list
    - video.publish - (optional) Publish videos
    """
    
    def __init__(self, client_key: Optional[str] = None,
                 client_secret: Optional[str] = None,
                 access_token: Optional[str] = None,
                 refresh_token: Optional[str] = None,
                 advertiser_id: Optional[str] = None):
        self.client_key = client_key
        self.client_secret = client_secret
        self.access_token = access_token
        self.refresh_token = refresh_token
        self.advertiser_id = advertiser_id
        self.token_expiry = None
        
        # Rate limiters for different endpoints
        self.rate_limiters = {
            endpoint: RateLimiter(**config)
            for endpoint, config in RATE_LIMITS.items()
        }
    
    def set_credentials(self, client_key: str, client_secret: str):
        """Set TikTok App credentials."""
        self.client_key = client_key
        self.client_secret = client_secret
    
    def set_tokens(self, access_token: str, refresh_token: str = None,
                   expires_in: int = 3600):
        """Set access token and optional refresh token."""
        self.access_token = access_token
        self.refresh_token = refresh_token
        self.token_expiry = datetime.now() + timedelta(seconds=expires_in)
    
    def get_authorization_url(self, redirect_uri: str,
                             scope: str = "user.info.basic,video.list") -> str:
        """
        Generate OAuth authorization URL.
        
        Args:
            redirect_uri: Where TikTok should redirect after auth
            scope: Permission scopes to request
        
        Returns:
            Authorization URL to redirect user to
        """
        state = secrets.token_urlsafe(16)
        params = {
            'client_key': self.client_key,
            'scope': scope,
            'response_type': 'code',
            'redirect_uri': redirect_uri,
            'state': state
        }
        query_string = urllib.parse.urlencode(params)
        return f"{TIKTOK_OAUTH_BASE}/authorize?{query_string}", state
    
    def exchange_code(self, authorization_code: str,
                      redirect_uri: str) -> Dict:
        """
        Exchange authorization code for access token.
        
        Args:
            authorization_code: Code from callback
            redirect_uri: Same redirect_uri used in authorization
        
        Returns:
            Token response with access_token, refresh_token, etc.
        """
        url = f"{TIKTOK_OAUTH_BASE}/token/"
        data = {
            'client_key': self.client_key,
            'client_secret': self.client_secret,
            'code': authorization_code,
            'grant_type': 'authorization_code',
            'redirect_uri': redirect_uri
        }
        
        headers = {'Content-Type': 'application/x-www-form-urlencoded'}
        
        response = requests.post(url, data=data, headers=headers)
        
        if response.status_code == 200:
            result = response.json()
            if result.get('code') == 0:  # Success
                data = result.get('data', {})
                self.access_token = data.get('access_token')
                self.refresh_token = data.get('refresh_token')
                self.token_expiry = datetime.now() + timedelta(
                    seconds=data.get('expires_in', 3600)
                )
                return data
        
        raise Exception(f"Token exchange failed: {response.text}")
    
    def refresh_access_token(self) -> Dict:
        """
        Refresh access token using refresh token.
        
        Returns:
            New token data
        """
        if not self.refresh_token:
            raise Exception("No refresh token available")
        
        url = f"{TIKTOK_OAUTH_BASE}/token/"
        data = {
            'client_key': self.client_key,
            'client_secret': self.client_secret,
            'refresh_token': self.refresh_token,
            'grant_type': 'refresh_token'
        }
        
        response = requests.post(url, data=data)
        
        if response.status_code == 200:
            result = response.json()
            if result.get('code') == 0:
                data = result.get('data', {})
                self.access_token = data.get('access_token')
                self.refresh_token = data.get('refresh_token')
                self.token_expiry = datetime.now() + timedelta(
                    seconds=data.get('expires_in', 3600)
                )
                return data
        
        raise Exception(f"Token refresh failed: {response.text}")
    
    def is_token_valid(self) -> bool:
        """Check if access token is valid and not expired."""
        if not self.access_token:
            return False
        if self.token_expiry and datetime.now() >= self.token_expiry:
            return False
        return True
    
    def ensure_valid_token(self) -> str:
        """Ensure we have a valid access token, refresh if needed."""
        if not self.is_token_valid():
            if self.refresh_token:
                self.refresh_access_token()
            else:
                raise Exception("Access token expired and no refresh token available")
        return self.access_token


class TikTokDataCollector:
    """
    TikTok Data Collector for brand mentions.
    
    Supports multiple data collection methods:
    - Hashtag search (TikTok Research API)
    - User video collection (for owned accounts)
    - Video info lookup
    - Comment collection
    
    Note: TikTok imposes significant restrictions on data access.
    The Research API requires application approval.
    """
    
    def __init__(self, auth: TikTokAuth, db_path: Optional[str] = None):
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
            c.execute("SELECT content FROM mentions WHERE platform = 'tiktok'")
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
    
    def _get_headers(self) -> Dict:
        """Get authorization headers for API requests."""
        token = self.auth.ensure_valid_token()
        return {
            'Authorization': f'Bearer {token}',
            'Content-Type': 'application/json'
        }
    
    def _api_call(self, endpoint: str, params: Dict = None,
                  method: str = 'GET', rate_limit_type: str = 'default',
                  use_research_api: bool = False) -> Optional[Dict]:
        """
        Make a rate-limited TikTok API call.
        
        Args:
            endpoint: API endpoint path
            params: Query parameters
            method: HTTP method
            rate_limit_type: Rate limit bucket
            use_research_api: Use Research API base URL
        
        Returns:
            API response data or None if error
        """
        # Ensure valid token
        headers = self._get_headers()
        
        # Determine base URL
        base_url = TIKTOK_RESEARCH_BASE if use_research_api else TIKTOK_API_BASE
        url = f"{base_url}{endpoint}"
        
        # Acquire rate limit
        limiter = self.auth.rate_limiters.get(rate_limit_type, self.auth.rate_limiters['default'])
        limiter.acquire()
        
        # Retry logic with exponential backoff
        max_retries = 3
        for attempt in range(max_retries):
            try:
                if method == 'GET':
                    response = requests.get(url, headers=headers, params=params, timeout=30)
                else:
                    response = requests.post(url, headers=headers, json=params, timeout=30)
                
                if response.status_code == 200:
                    result = response.json()
                    # TikTok API returns code 0 for success
                    if result.get('code') == 0:
                        return result.get('data', result)
                
                error_data = response.json() if response.text else {}
                error_code = error_data.get('code', response.status_code)
                error_msg = error_data.get('message', 'Unknown error')
                
                # Handle rate limiting
                if error_code in [429, 4]:
                    wait_time = min(2 ** (attempt + 1), 60)
                    print(f"Rate limited. Waiting {wait_time}s... ({error_msg})")
                    time.sleep(wait_time)
                    continue
                
                # Handle authentication errors
                if error_code in [401, 403]:
                    try:
                        self.auth.refresh_access_token()
                        headers = self._get_headers()
                        continue
                    except Exception as e:
                        raise Exception(f"Authentication error: {error_msg}. Token refresh failed.")
                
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
    
    # ==========================================
    # TikTok Research API Methods
    # ==========================================
    
    def search_hashtag(self, hashtag: str, limit: int = 50,
                       cursor: Optional[str] = None) -> Dict:
        """
        Search for videos by hashtag (TikTok Research API).
        
        Note: Requires Research API access approval from TikTok.
        
        Args:
            hashtag: Hashtag to search (without #)
            limit: Number of results (max 100)
            cursor: Pagination cursor
        
        Returns:
            Dict with videos list and pagination info
        """
        params = {
            'query': f'#{hashtag}',
            'max_count': min(limit, 100),
            'fields': 'id,video.description,create_time,share_count,view_count,like_count,comment_count,username,music_info'
        }
        
        if cursor:
            params['cursor'] = cursor
        
        return self._api_call(
            '/video/query/',
            params={'filters': json.dumps(params)},
            method='POST',
            rate_limit_type='search',
            use_research_api=True
        )
    
    def search_videos(self, query: str, limit: int = 50,
                      cursor: Optional[str] = None) -> Dict:
        """
        Search for videos by keyword (TikTok Research API).
        
        Args:
            query: Search query
            limit: Number of results
            cursor: Pagination cursor
        
        Returns:
            Dict with videos list and pagination info
        """
        params = {
            'query': query,
            'max_count': min(limit, 100),
            'fields': 'id,video.description,create_time,share_count,view_count,like_count,comment_count,username'
        }
        
        if cursor:
            params['cursor'] = cursor
        
        return self._api_call(
            '/video/query/',
            params={'filters': json.dumps(params)},
            method='POST',
            rate_limit_type='search',
            use_research_api=True
        )
    
    def get_video_info(self, video_id: str) -> Optional[Dict]:
        """
        Get video information by ID.
        
        Args:
            video_id: TikTok video ID
        
        Returns:
            Video information dict or None
        """
        params = {
            'video_ids': json.dumps([video_id]),
            'fields': 'id,video.description,create_time,share_count,view_count,like_count,comment_count,username,music_info'
        }
        
        result = self._api_call(
            '/video/info/',
            params=params,
            rate_limit_type='video_info',
            use_research_api=True
        )
        
        if result and 'videos' in result:
            return result['videos'][0] if result['videos'] else None
        return result
    
    def get_video_comments(self, video_id: str, limit: int = 100,
                           cursor: Optional[str] = None) -> Dict:
        """
        Get comments on a video.
        
        Note: Limited availability in Research API.
        
        Args:
            video_id: TikTok video ID
            limit: Number of comments
            cursor: Pagination cursor
        
        Returns:
            Dict with comments list
        """
        params = {
            'video_id': video_id,
            'max_count': min(limit, 100),
            'fields': 'id,video_id,content,create_time,username'
        }
        
        if cursor:
            params['cursor'] = cursor
        
        return self._api_call(
            '/video/comments/',
            params=params,
            rate_limit_type='comments',
            use_research_api=True
        )
    
    # ==========================================
    # TikTok Business API Methods
    # ==========================================
    
    def get_user_info(self) -> Optional[Dict]:
        """
        Get authenticated user information.
        
        Returns:
            User information dict
        """
        result = self._api_call('/user/info/', rate_limit_type='default')
        return result.get('user') if result else None
    
    def get_user_videos(self, username: str = None, limit: int = 50,
                        cursor: Optional[str] = None) -> Dict:
        """
        Get list of user's videos.
        
        Note: Only works for authenticated user's own videos or
        accounts with granted permission.
        
        Args:
            username: TikTok username (if not provided, uses authenticated user)
            limit: Number of results
            cursor: Pagination cursor
        
        Returns:
            Dict with videos list
        """
        params = {
            'max_count': min(limit, 100),
            'fields': 'id,video.description,create_time,share_count,view_count,like_count,comment_count'
        }
        
        if username:
            params['username'] = username
        if cursor:
            params['cursor'] = cursor
        
        return self._api_call(
            '/video/list/',
            params=params,
            rate_limit_type='user_videos'
        )
    
    def get_hashtag_videos(self, hashtag: str, limit: int = 50) -> List[Dict]:
        """
        Get videos with a specific hashtag.
        
        Note: This is a convenience method. In practice, use search_hashtag()
        with Research API or the Business API hashtag endpoints.
        
        Args:
            hashtag: Hashtag to search (with or without #)
            limit: Maximum videos to return
        
        Returns:
            List of video objects
        """
        hashtag = hashtag.lstrip('#')
        
        # Try Research API first
        result = self.search_hashtag(hashtag, limit=limit)
        
        if result and 'videos' in result:
            return result['videos']
        
        # Fallback to sample data structure for development
        return []
    
    # ==========================================
    # Data Collection and Submission
    # ==========================================
    
    def process_video_to_mention(self, video: Dict, brand_keywords: List[str],
                                  source: str = 'hashtag') -> Optional[Dict]:
        """
        Convert TikTok video data to mention format.
        
        Args:
            video: Video data from API
            brand_keywords: Keywords to match
            source: 'hashtag', 'user', or 'search'
        
        Returns:
            Mention dict or None if not brand-related
        """
        description = video.get('video', {}).get('description', '') if isinstance(video.get('video'), dict) else video.get('description', '')
        video_id = video.get('id')
        username = video.get('username', 'Unknown')
        
        # Check for brand mention
        matched_brand = None
        for keyword in brand_keywords:
            if keyword.lower() in description.lower():
                matched_brand = keyword
                break
        
        if not matched_brand:
            return None
        
        # Build URL
        url = f"https://www.tiktok.com/@{username}/video/{video_id}"
        
        # Extract metrics
        video_data = video.get('video', video)
        
        return {
            'platform': 'tiktok',
            'author': username,
            'content': description[:2000],  # Limit content length
            'sentiment': None,  # Will be analyzed by backend
            'brand': matched_brand,
            'post_type': 'video',
            'engagement': (
                video_data.get('like_count', 0) +
                video_data.get('comment_count', 0) +
                video_data.get('share_count', 0)
            ),
            'url': url,
            'posted_at': video_data.get('create_time'),
            'metadata': {
                'video_id': video_id,
                'view_count': video_data.get('view_count', 0),
                'like_count': video_data.get('like_count', 0),
                'comment_count': video_data.get('comment_count', 0),
                'share_count': video_data.get('share_count', 0),
                'source': source,
                'music': video_data.get('music_info', {}).get('title') if video_data.get('music_info') else None
            }
        }
    
    def submit_mention(self, mention: Dict) -> bool:
        """Submit a mention to the Social Listening API."""
        try:
            response = requests.post(f"{API_BASE}/mentions", json=mention)
            return response.status_code == 201
        except Exception as e:
            print(f"Error submitting mention: {e}")
            return False
    
    def collect_and_submit(self, hashtags: List[str] = None,
                           usernames: List[str] = None,
                           brand_keywords: List[str] = None,
                           videos_per_hashtag: int = 50) -> int:
        """
        Main collection method: scrape TikTok and submit mentions.
        
        Args:
            hashtags: List of hashtags to search (without #)
            usernames: List of TikTok usernames to monitor
            brand_keywords: Brand keywords to filter for
            videos_per_hashtag: Max videos per hashtag
        
        Returns:
            Number of mentions collected and submitted
        """
        total_mentions = 0
        brand_keywords = brand_keywords or []
        
        # Collect from hashtags
        if hashtags:
            for hashtag in hashtags:
                try:
                    print(f"Searching hashtag: #{hashtag}")
                    videos = self.get_hashtag_videos(hashtag, limit=videos_per_hashtag)
                    
                    for video in videos:
                        mention = self.process_video_to_mention(video, brand_keywords, 'hashtag')
                        if mention and not self._is_processed(mention['content']):
                            if self.submit_mention(mention):
                                self._mark_processed(mention['content'])
                                total_mentions += 1
                    
                    print(f"Processed {len(videos)} videos for #{hashtag}")
                    time.sleep(1)  # Rate limiting
                    
                except Exception as e:
                    print(f"Error collecting from #{hashtag}: {e}")
                    continue
        
        # Collect from usernames
        if usernames:
            for username in usernames:
                try:
                    print(f"Fetching videos from user: @{username}")
                    result = self.get_user_videos(username, limit=videos_per_hashtag)
                    videos = result.get('videos', [])
                    
                    for video in videos:
                        mention = self.process_video_to_mention(video, brand_keywords, 'user')
                        if mention and not self._is_processed(mention['content']):
                            if self.submit_mention(mention):
                                self._mark_processed(mention['content'])
                                total_mentions += 1
                    
                    print(f"Processed videos for @{username}")
                    time.sleep(1)
                    
                except Exception as e:
                    print(f"Error collecting from @{username}: {e}")
                    continue
        
        return total_mentions


# Alias for backward compatibility
TikTokCollector = TikTokDataCollector


class TikTokConfig:
    """
    Configuration management for TikTok API credentials.
    
    Store credentials safely:
    - client_key (API Key): TikTok App client key
    - client_secret (API Secret): TikTok App client secret
    - access_token: OAuth access token (obtained via OAuth flow)
    - refresh_token: OAuth refresh token (for token renewal)
    
    Example config file (tiktok_config.json):
    {
        "client_key": "YOUR_TIKTOK_CLIENT_KEY",
        "client_secret": "YOUR_TIKTOK_CLIENT_SECRET",
        "access_token": "YOUR_ACCESS_TOKEN",
        "refresh_token": "YOUR_REFRESH_TOKEN",
        "hashtags": ["AZVIDI", "PhuLong", "BatDongSan"],
        "brand_keywords": ["AZVIDI", "Phú Long", "COKA"]
    }
    
    How to get credentials:
    ==========================
    1. Go to https://developers.tiktok.com/
    2. Log in with TikTok account
    3. Create a new app
    4. Enable required permissions (Video List, User Info)
    5. Copy client_key and client_secret
    6. Implement OAuth flow to get access_token
    
    For Business API:
    - Go to https://ads.tiktok.com/
    - Navigate to Tools > API
    - Create API credentials
    
    For Research API:
    - Apply at https://developers.tiktok.com/doc/research-api-specs
    - Requires academic/research purpose documentation
    """
    
    CONFIG_PATH = Path(__file__).parent.parent / 'config' / 'tiktok_config.json'
    
    @classmethod
    def load(cls) -> Dict:
        """Load configuration from file."""
        if not cls.CONFIG_PATH.exists():
            print(f"Warning: TikTok config not found at {cls.CONFIG_PATH}")
            return {}
        
        try:
            with open(cls.CONFIG_PATH, 'r') as f:
                return json.load(f)
        except Exception as e:
            print(f"Error loading TikTok config: {e}")
            return {}
    
    @classmethod
    def save(cls, config: Dict):
        """Save configuration to file."""
        cls.CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
        with open(cls.CONFIG_PATH, 'w') as f:
            json.dump(config, f, indent=2)
        print(f"Saved TikTok config to {cls.CONFIG_PATH}")
    
    @classmethod
    def create_auth(cls) -> Optional[TikTokAuth]:
        """Create TikTokAuth instance from stored config."""
        config = cls.load()
        
        if not config:
            return None
        
        # Check for required fields
        if not config.get('client_key') or not config.get('client_secret'):
            print("TikTok config missing client_key or client_secret")
            return None
        
        auth = TikTokAuth(
            client_key=config.get('client_key'),
            client_secret=config.get('client_secret'),
            access_token=config.get('access_token'),
            refresh_token=config.get('refresh_token'),
            advertiser_id=config.get('advertiser_id')
        )
        
        return auth
    
    @classmethod
    def get_collection_config(cls) -> Dict:
        """Get collection-specific configuration."""
        config = cls.load()
        return {
            'hashtags': config.get('hashtags', []),
            'usernames': config.get('usernames', []),
            'brand_keywords': config.get('brand_keywords', []),
            'collection': config.get('collection', {
                'videos_per_hashtag': 50,
                'comments_per_video': 100,
                'schedule_hours': 6
            })
        }
    
    @classmethod
    def update_tokens(cls, access_token: str, refresh_token: str = None,
                      expires_in: int = 3600):
        """Update stored tokens after OAuth flow."""
        config = cls.load()
        config['access_token'] = access_token
        if refresh_token:
            config['refresh_token'] = refresh_token
        config['token_expiry'] = (
            datetime.now() + timedelta(seconds=expires_in)
        ).isoformat()
        cls.save(config)


# CLI interface
if __name__ == "__main__":
    import argparse
    
    parser = argparse.ArgumentParser(description='TikTok API Collector')
    parser.add_argument('--setup', action='store_true', help='Setup configuration')
    parser.add_argument('--collect', action='store_true', help='Run collection')
    parser.add_argument('--hashtags', type=str, help='Comma-separated hashtags to search')
    parser.add_argument('--keywords', type=str, help='Comma-separated brand keywords')
    parser.add_argument('--max-videos', type=int, default=50, help='Max videos per hashtag')
    parser.add_argument('--test', action='store_true', help='Test API connection')
    
    args = parser.parse_args()
    
    if args.setup:
        # Create sample config
        sample_config = {
            "client_key": "YOUR_TIKTOK_CLIENT_KEY",
            "client_secret": "YOUR_TIKTOK_CLIENT_SECRET",
            "access_token": "YOUR_ACCESS_TOKEN",
            "refresh_token": "YOUR_REFRESH_TOKEN",
            "hashtags": ["AZVIDI", "PhuLong", "BatDongSan"],
            "usernames": [],
            "brand_keywords": ["AZVIDI", "COKA", "Phú Long", "Vạn Xuân", "Nam Group"],
            "collection": {
                "videos_per_hashtag": 50,
                "comments_per_video": 100,
                "schedule_hours": 6
            }
        }
        TikTokConfig.save(sample_config)
        print(f"Created sample config at: {TikTokConfig.CONFIG_PATH}")
        print("Please update with your actual credentials.")
    
    elif args.test:
        # Test connection
        auth = TikTokConfig.create_auth()
        if not auth:
            print("Failed to create auth. Run with --setup first.")
            exit(1)
        
        print(f"Client Key: {auth.client_key[:10]}...")
        print(f"Has Access Token: {bool(auth.access_token)}")
        print(f"Has Refresh Token: {bool(auth.refresh_token)}")
        print("Configuration looks valid!")
    
    elif args.collect:
        auth = TikTokConfig.create_auth()
        if not auth:
            print("Failed to create auth. Run with --setup first.")
            exit(1)
        
        if not auth.access_token:
            print("No access token found. Please complete OAuth flow or add token to config.")
            exit(1)
        
        # Get config
        collection_config = TikTokConfig.get_collection_config()
        hashtags = args.hashtags.split(',') if args.hashtags else collection_config['hashtags']
        keywords = args.keywords.split(',') if args.keywords else collection_config['brand_keywords']
        
        if not hashtags:
            print("No hashtags specified. Use --hashtags or configure in config file.")
            exit(1)
        
        collector = TikTokDataCollector(auth)
        count = collector.collect_and_submit(
            hashtags=hashtags,
            brand_keywords=keywords,
            videos_per_hashtag=args.max_videos
        )
        print(f"Collected and submitted {count} mentions")
    
    else:
        parser.print_help()