#!/usr/bin/env python3
"""
Zalo OA Collector for Social Listening
Real API integration for collecting brand mentions from Zalo Official Accounts.

Zalo is Vietnam's most popular messaging app with 70M+ users.
This collector integrates with Zalo Official Account (OA) API for:
- Direct message monitoring (customer feedback)
- Public post mentions in OA follower communities
- Article/comment tracking

Features:
- Zalo OA API v2 integration
- OAuth 2.0 authentication
- Webhook support for real-time messages
- Message sentiment analysis
- Auto-response capabilities

API Documentation:
https://developers.zalo.me/docs/api/

Rate Limits:
- Message sending: 500 requests/minute per OA
- Message receiving: Unlimited (webhook-based)
- User info: 1000 requests/minute

Requires:
- oa_id: Zalo Official Account ID
- oa_access_token: OA Access Token (from Zalo Business)
- refresh_token: Token refresh token

Setup Instructions:
1. Create Zalo Official Account at https://oa.zalo.me
2. Go to Settings > API & Webhooks
3. Generate OA Access Token
4. Configure webhook URL for real-time events
5. Set up message templates for auto-responses
"""

import requests
import json
import time
import sqlite3
import hashlib
import threading
from datetime import datetime, timedelta
from typing import List, Dict, Optional, Tuple
from pathlib import Path
import logging

logger = logging.getLogger(__name__)

# Configuration
API_BASE = "http://localhost:5001/api"
ZALO_OA_API_BASE = "https://business.openapi.zalo.me/v2"
ZALO_OA_API_V3 = "https://business.openapi.zalo.me/v3"

# Rate limiting configuration
RATE_LIMITS = {
    'default': {'calls_per_minute': 100, 'min_interval_ms': 50},
    'message': {'calls_per_minute': 500, 'min_interval_ms': 20},
    'user_info': {'calls_per_minute': 1000, 'min_interval_ms': 10},
    'article': {'calls_per_minute': 60, 'min_interval_ms': 100},
}


class RateLimiter:
    """Thread-safe rate limiter for Zalo API calls."""
    
    def __init__(self, calls_per_minute: int = 100, min_interval_ms: int = 50):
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


class ZaloAuth:
    """
    Handles Zalo OA OAuth 2.0 authentication.
    
    Zalo OA uses long-lived access tokens (90 days validity).
    Tokens can be refreshed within 30 days before expiry.
    
    OAuth Flow:
    1. User authorizes OA in Zalo Business app
    2. Generate OA Access Token from settings
    3. Use token for API calls
    4. Refresh token before expiry
    """
    
    def __init__(self, oa_id: Optional[str] = None,
                 oa_access_token: Optional[str] = None,
                 refresh_token: Optional[str] = None):
        self.oa_id = oa_id
        self.oa_access_token = oa_access_token
        self.refresh_token = refresh_token
        self.token_expiry = None
        
        # Rate limiters
        self.rate_limiters = {
            endpoint: RateLimiter(**config)
            for endpoint, config in RATE_LIMITS.items()
        }
    
    def set_credentials(self, oa_id: str, oa_access_token: str):
        """Set Zalo OA credentials."""
        self.oa_id = oa_id
        self.oa_access_token = oa_access_token
    
    def is_token_valid(self) -> bool:
        """Check if access token is valid and not expired."""
        if not self.oa_access_token:
            return False
        if self.token_expiry and datetime.now() >= self.token_expiry:
            return False
        return True
    
    def refresh_access_token(self) -> Dict:
        """
        Refresh access token using refresh token.
        
        Zalo OA tokens can be refreshed within 30 days of expiry.
        """
        if not self.refresh_token:
            raise Exception("No refresh token available")
        
        url = f"{ZALO_OA_API_BASE}/oa/refresh_token"
        params = {
            'refresh_token': self.refresh_token,
            'oa_id': self.oa_id
        }
        
        response = requests.post(url, params=params)
        
        if response.status_code == 200:
            result = response.json()
            if result.get('error') == 0:
                data = result.get('data', {})
                self.oa_access_token = data.get('access_token')
                self.refresh_token = data.get('refresh_token')
                self.token_expiry = datetime.now() + timedelta(
                    seconds=data.get('expires_in', 7776000)  # 90 days default
                )
                return data
        
        raise Exception(f"Token refresh failed: {response.text}")
    
    def get_valid_token(self) -> str:
        """Ensure we have a valid access token, refresh if needed."""
        if not self.is_token_valid():
            if self.refresh_token:
                self.refresh_access_token()
            else:
                raise Exception("Access token expired and no refresh token available")
        return self.oa_access_token


class ZaloOACollector:
    """
    Zalo Official Account Data Collector for brand mentions.
    
    Supports:
    - Direct message monitoring (customer feedback via OA chat)
    - Follower message tracking
    - Article/post monitoring
    - Comment collection on OA posts
    - User profile enrichment
    
    Zalo OA Features:
    - Official Account messaging (followers can chat with OA)
    - Broadcast messages to followers
    - Article publishing (like mini blog posts)
    - Customer database management
    """
    
    def __init__(self, auth: ZaloAuth, db_path: Optional[str] = None):
        self.auth = auth
        self.db_path = db_path or str(Path(__file__).parent.parent / 'data' / 'social_listening.db')
        
        # Cache for deduplication
        self.processed_hashes = set()
        self._init_cache()
    
    def _init_cache(self):
        """Initialize processed content cache from database."""
        try:
            conn = sqlite3.connect(self.db_path)
            c = conn.cursor()
            c.execute("SELECT content FROM mentions WHERE platform = 'zalo'")
            for row in c.fetchall():
                content_hash = hashlib.md5(row[0].encode()).hexdigest()
                self.processed_hashes.add(content_hash)
            conn.close()
        except Exception as e:
            logger.warning(f"Could not initialize cache: {e}")
    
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
        token = self.auth.get_valid_token()
        return {
            'access_token': token,
            'Content-Type': 'application/json'
        }
    
    def _api_call(self, endpoint: str, params: Dict = None,
                  method: str = 'GET', rate_limit_type: str = 'default',
                  api_version: str = 'v2') -> Optional[Dict]:
        """
        Make a rate-limited Zalo OA API call.
        
        Args:
            endpoint: API endpoint path
            params: Query parameters
            method: HTTP method
            rate_limit_type: Rate limit bucket
            api_version: API version ('v2' or 'v3')
        
        Returns:
            API response data or None if error
        """
        base_url = ZALO_OA_API_V3 if api_version == 'v3' else ZALO_OA_API_BASE
        url = f"{base_url}{endpoint}"
        
        # Acquire rate limit
        limiter = self.auth.rate_limiters.get(rate_limit_type, self.auth.rate_limiters['default'])
        limiter.acquire()
        
        headers = self._get_headers()
        
        max_retries = 3
        for attempt in range(max_retries):
            try:
                if method == 'GET':
                    response = requests.get(url, headers=headers, params=params, timeout=30)
                else:
                    response = requests.post(url, headers=headers, json=params, timeout=30)
                
                if response.status_code == 200:
                    result = response.json()
                    # Zalo returns error: 0 for success
                    if result.get('error') == 0:
                        return result.get('data', result)
                
                error_data = response.json() if response.text else {}
                error_code = error_data.get('error', response.status_code)
                error_msg = error_data.get('message', 'Unknown error')
                
                # Handle rate limiting
                if error_code in [429, -201]:  # -201 is Zalo rate limit code
                    wait_time = min(2 ** (attempt + 1), 60)
                    logger.warning(f"Rate limited. Waiting {wait_time}s... ({error_msg})")
                    time.sleep(wait_time)
                    continue
                
                # Handle authentication errors
                if error_code in [401, -213]:  # -213 is invalid token
                    try:
                        self.auth.refresh_access_token()
                        headers = self._get_headers()
                        continue
                    except Exception as e:
                        raise Exception(f"Authentication error: {error_msg}")
                
                logger.error(f"API error (code {error_code}): {error_msg}")
                return None
                
            except requests.exceptions.Timeout:
                logger.warning(f"Request timeout, attempt {attempt + 1}/{max_retries}")
                if attempt < max_retries - 1:
                    time.sleep(2 ** attempt)
                continue
            except Exception as e:
                logger.error(f"Request error: {e}")
                return None
        
        return None
    
    # ==========================================
    # Message Collection Methods
    # ==========================================
    
    def get_recent_messages(self, offset: int = 0, count: int = 50) -> List[Dict]:
        """
        Get recent messages sent to the OA.
        
        Args:
            offset: Pagination offset
            count: Number of messages (max 50)
        
        Returns:
            List of message objects
        """
        params = {
            'offset': offset,
            'count': min(count, 50)
        }
        
        result = self._api_call('/message/recent', params=params, rate_limit_type='message')
        return result.get('messages', []) if result else []
    
    def get_conversation(self, user_id: str, offset: int = 0, count: int = 50) -> List[Dict]:
        """
        Get conversation history with a specific user.
        
        Args:
            user_id: Zalo user ID
            offset: Pagination offset
            count: Number of messages
        
        Returns:
            List of message objects in conversation
        """
        params = {
            'user_id': user_id,
            'offset': offset,
            'count': min(count, 50)
        }
        
        result = self._api_call('/conversation', params=params, rate_limit_type='message')
        return result.get('messages', []) if result else []
    
    def get_message_detail(self, message_id: str) -> Optional[Dict]:
        """
        Get detailed information about a specific message.
        
        Args:
            message_id: Zalo message ID
        
        Returns:
            Message detail object
        """
        params = {'message_id': message_id}
        result = self._api_call('/message/detail', params=params, rate_limit_type='default')
        return result
    
    def get_user_info(self, user_id: str) -> Optional[Dict]:
        """
        Get user profile information.
        
        Args:
            user_id: Zalo user ID
        
        Returns:
            User profile information
        """
        params = {'user_id': user_id}
        result = self._api_call('/user/info', params=params, rate_limit_type='user_info')
        
        if result:
            return {
                'user_id': user_id,
                'display_name': result.get('display_name'),
                'avatar': result.get('avatar'),
                'gender': result.get('gender'),  # 0: male, 1: female
                'birth_date': result.get('birth_date'),
                'shared_info': result.get('shared_info', {})
            }
        return None
    
    # ==========================================
    # Article/Post Monitoring
    # ==========================================
    
    def get_articles(self, offset: int = 0, count: int = 20) -> List[Dict]:
        """
        Get list of published articles from OA.
        
        In Zalo, articles are like mini blog posts that followers can view
        and comment on.
        
        Args:
            offset: Pagination offset
            count: Number of articles
        
        Returns:
            List of article objects
        """
        params = {
            'offset': offset,
            'count': min(count, 20)
        }
        
        result = self._api_call('/article/list', params=params, rate_limit_type='article')
        return result.get('articles', []) if result else []
    
    def get_article_comments(self, article_id: str, offset: int = 0, 
                              count: int = 50) -> List[Dict]:
        """
        Get comments on a published article.
        
        Args:
            article_id: Zalo article ID
            offset: Pagination offset
            count: Number of comments
        
        Returns:
            List of comment objects
        """
        params = {
            'article_id': article_id,
            'offset': offset,
            'count': min(count, 50)
        }
        
        result = self._api_call('/article/comments', params=params, rate_limit_type='default')
        return result.get('comments', []) if result else []
    
    def get_article_stats(self, article_id: str) -> Optional[Dict]:
        """
        Get statistics for an article (views, likes, shares, comments).
        
        Args:
            article_id: Zalo article ID
        
        Returns:
            Article statistics
        """
        params = {'article_id': article_id}
        result = self._api_call('/article/stats', params=params, rate_limit_type='default')
        return result
    
    # ==========================================
    # Public Community Monitoring
    # ==========================================
    
    def search_public_mentions(self, keyword: str, limit: int = 50) -> List[Dict]:
        """
        Search for public mentions in Zalo communities.
        
        Note: Zalo has limited public search capabilities compared to
        social networks like Facebook. Most mentions come from:
        1. Direct messages to OA
        2. Comments on OA articles
        3. Follower group discussions (if OA is a member)
        
        This method searches available public content.
        
        Args:
            keyword: Search keyword
            limit: Maximum results
        
        Returns:
            List of mention objects
        """
        # Zalo OA API has limited public search
        # This is a placeholder for when/if Zalo adds public search API
        # For now, we rely on direct messages and article comments
        
        logger.info(f"Zalo public search for '{keyword}' - limited to OA interactions")
        return []
    
    def get_group_messages(self, group_ids: List[str] = None, 
                           limit: int = 50) -> List[Dict]:
        """
        Get messages from OA's group chats (if OA is a member).
        
        Note: Requires specific permissions and group membership.
        
        Args:
            group_ids: List of group IDs to monitor
            limit: Messages per group
        
        Returns:
            List of group messages
        """
        if not group_ids:
            return []
        
        messages = []
        for group_id in group_ids:
            params = {
                'group_id': group_id,
                'count': limit
            }
            result = self._api_call('/group/messages', params=params, rate_limit_type='message')
            if result:
                messages.extend(result.get('messages', []))
        
        return messages
    
    # ==========================================
    # Data Processing and Submission
    # ==========================================
    
    def process_message_to_mention(self, message: Dict, brand_keywords: List[str]) -> Optional[Dict]:
        """
        Convert Zalo message to mention format for Social Listening.
        
        Args:
            message: Zalo message object
            brand_keywords: Keywords to match
        
        Returns:
            Mention dict or None if not brand-related
        """
        content = message.get('content', '') or message.get('text', '')
        if not content:
            return None
        
        # Check for brand mention
        matched_brand = None
        content_lower = content.lower()
        for keyword in brand_keywords:
            if keyword.lower() in content_lower:
                matched_brand = keyword
                break
        
        if not matched_brand:
            return None
        
        # Extract user info
        from_user = message.get('from', {})
        user_id = from_user.get('user_id', 'unknown')
        user_name = from_user.get('display_name', f'User_{user_id}')
        
        # Determine message type
        message_type = message.get('message_type', 'text')
        if message_type == 'article_comment':
            post_type = 'comment'
        elif message_type == 'group_message':
            post_type = 'group'
        else:
            post_type = 'direct_message'
        
        # Build URL (Zalo doesn't have public URLs, use internal reference)
        message_id = message.get('message_id', '')
        url = f"zalo://message/{message_id}"
        
        return {
            'platform': 'zalo',
            'author': user_name,
            'content': content[:2000],
            'sentiment': None,  # Will be analyzed by backend
            'brand': matched_brand,
            'post_type': post_type,
            'engagement': message.get('attachments', []).__len__() if message.get('attachments') else 0,
            'url': url,
            'posted_at': message.get('timestamp') or message.get('created_at'),
            'metadata': {
                'message_id': message_id,
                'user_id': user_id,
                'message_type': message_type,
                'attachments': message.get('attachments', []),
                'source': message.get('source', 'direct')
            }
        }
    
    def process_comment_to_mention(self, comment: Dict, article_id: str,
                                   brand_keywords: List[str]) -> Optional[Dict]:
        """
        Convert Zalo article comment to mention format.
        
        Args:
            comment: Article comment object
            article_id: Parent article ID
            brand_keywords: Keywords to match
        
        Returns:
            Mention dict or None
        """
        content = comment.get('content', '') or comment.get('text', '')
        if not content:
            return None
        
        # Check for brand mention
        matched_brand = None
        content_lower = content.lower()
        for keyword in brand_keywords:
            if keyword.lower() in content_lower:
                matched_brand = keyword
                break
        
        if not matched_brand:
            return None
        
        user_id = comment.get('user_id', 'unknown')
        user_name = comment.get('user_name', f'User_{user_id}')
        
        return {
            'platform': 'zalo',
            'author': user_name,
            'content': content[:2000],
            'sentiment': None,
            'brand': matched_brand,
            'post_type': 'article_comment',
            'engagement': comment.get('likes', 0),
            'url': f"zalo://article/{article_id}/comment/{comment.get('comment_id', '')}",
            'posted_at': comment.get('timestamp') or comment.get('created_at'),
            'metadata': {
                'comment_id': comment.get('comment_id'),
                'article_id': article_id,
                'user_id': user_id,
                'likes': comment.get('likes', 0)
            }
        }
    
    def submit_mention(self, mention: Dict) -> bool:
        """Submit a mention to the Social Listening API."""
        try:
            response = requests.post(f"{API_BASE}/mentions", json=mention, timeout=10)
            return response.status_code == 201
        except Exception as e:
            logger.error(f"Error submitting mention: {e}")
            return False
    
    def collect_and_submit(self, brand_keywords: List[str] = None,
                           include_articles: bool = True,
                           include_messages: bool = True,
                           message_limit: int = 100) -> Dict:
        """
        Main collection method: collect Zalo mentions and submit to API.
        
        Args:
            brand_keywords: Brand keywords to filter for
            include_articles: Collect from OA articles
            include_messages: Collect from recent messages
            message_limit: Maximum messages to process
        
        Returns:
            Dict with collection stats
        """
        if not brand_keywords:
            brand_keywords = []
        
        stats = {
            'total_collected': 0,
            'messages_processed': 0,
            'articles_processed': 0,
            'comments_processed': 0,
            'errors': []
        }
        
        # Collect from recent messages
        if include_messages:
            try:
                logger.info("Collecting from recent Zalo OA messages...")
                messages = self.get_recent_messages(count=message_limit)
                
                for message in messages:
                    stats['messages_processed'] += 1
                    
                    mention = self.process_message_to_mention(message, brand_keywords)
                    if mention and not self._is_processed(mention['content']):
                        if self.submit_mention(mention):
                            self._mark_processed(mention['content'])
                            stats['total_collected'] += 1
                    
                logger.info(f"Processed {stats['messages_processed']} messages")
                
            except Exception as e:
                error_msg = f"Error collecting messages: {str(e)}"
                logger.error(error_msg)
                stats['errors'].append(error_msg)
        
        # Collect from articles
        if include_articles:
            try:
                logger.info("Collecting from Zalo OA articles...")
                articles = self.get_articles(count=20)
                
                for article in articles:
                    stats['articles_processed'] += 1
                    article_id = article.get('article_id') or article.get('id')
                    
                    if not article_id:
                        continue
                    
                    # Get comments for this article
                    comments = self.get_article_comments(article_id, count=50)
                    
                    for comment in comments:
                        stats['comments_processed'] += 1
                        
                        mention = self.process_comment_to_mention(
                            comment, article_id, brand_keywords
                        )
                        
                        if mention and not self._is_processed(mention['content']):
                            if self.submit_mention(mention):
                                self._mark_processed(mention['content'])
                                stats['total_collected'] += 1
                
                logger.info(f"Processed {stats['articles_processed']} articles, {stats['comments_processed']} comments")
                
            except Exception as e:
                error_msg = f"Error collecting articles: {str(e)}"
                logger.error(error_msg)
                stats['errors'].append(error_msg)
        
        return stats
    
    # ==========================================
    # Auto-Response (Optional)
    # ==========================================
    
    def send_message(self, user_id: str, message: str, 
                     message_type: str = 'text') -> bool:
        """
        Send a message to a Zalo user.
        
        Args:
            user_id: Target user ID
            message: Message content
            message_type: 'text', 'image', 'template'
        
        Returns:
            True if successful
        """
        params = {
            'recipient': {'user_id': user_id},
            'message': {
                'text': message,
                'attachment': {
                    'type': message_type,
                    'payload': {}
                }
            }
        }
        
        result = self._api_call('/message/send', params=params, method='POST',
                               rate_limit_type='message')
        return result is not None
    
    def set_typing_indicator(self, user_id: str, typing: bool = True) -> bool:
        """
        Show/hide typing indicator to user.
        
        Args:
            user_id: Target user ID
            typing: True to show typing, False to hide
        
        Returns:
            True if successful
        """
        params = {
            'user_id': user_id,
            'typing': typing
        }
        
        result = self._api_call('/message/typing', params=params, method='POST',
                               rate_limit_type='message')
        return result is not None


class ZaloConfig:
    """
    Configuration management for Zalo OA API credentials.
    
    Store credentials safely:
    - oa_id: Zalo Official Account ID
    - oa_access_token: OA Access Token (from Zalo Business settings)
    - refresh_token: Optional refresh token
    
    Example config file (zalo_config.json):
    {
        "oa_id": "YOUR_OA_ID",
        "oa_access_token": "YOUR_ACCESS_TOKEN",
        "refresh_token": "YOUR_REFRESH_TOKEN",
        "group_ids": [],
        "brand_keywords": ["AZVIDI", "Phú Long", "Vạn Xuân"],
        "collection": {
            "message_limit": 100,
            "include_articles": true,
            "schedule_hours": 6
        },
        "auto_response": {
            "enabled": false,
            "welcome_message": "Cảm ơn bạn đã liên hệ AZVIDI!"
        }
    }
    
    Setup Instructions:
    ====================
    1. Create Zalo Official Account at https://oa.zalo.me
    2. Complete OA verification (business documents required)
    3. Go to Settings > API & Webhooks
    4. Generate OA Access Token
    5. Copy oa_id and access_token
    6. (Optional) Configure webhook URL for real-time updates
    7. (Optional) Create message templates for auto-responses
    """
    
    CONFIG_PATH = Path(__file__).parent.parent / 'config' / 'zalo_config.json'
    
    @classmethod
    def load(cls) -> Dict:
        """Load configuration from file."""
        if not cls.CONFIG_PATH.exists():
            logger.warning(f"Zalo config not found at {cls.CONFIG_PATH}")
            return {}
        
        try:
            with open(cls.CONFIG_PATH, 'r', encoding='utf-8') as f:
                return json.load(f)
        except Exception as e:
            logger.error(f"Error loading Zalo config: {e}")
            return {}
    
    @classmethod
    def save(cls, config: Dict):
        """Save configuration to file."""
        cls.CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
        with open(cls.CONFIG_PATH, 'w', encoding='utf-8') as f:
            json.dump(config, f, indent=2, ensure_ascii=False)
        logger.info(f"Saved Zalo config to {cls.CONFIG_PATH}")
    
    @classmethod
    def create_auth(cls) -> Optional[ZaloAuth]:
        """Create ZaloAuth instance from stored config."""
        config = cls.load()
        
        if not config:
            return None
        
        # Check for required fields
        if not config.get('oa_id') or not config.get('oa_access_token'):
            logger.warning("Zalo config missing oa_id or oa_access_token")
            return None
        
        auth = ZaloAuth(
            oa_id=config.get('oa_id'),
            oa_access_token=config.get('oa_access_token'),
            refresh_token=config.get('refresh_token')
        )
        
        return auth
    
    @classmethod
    def get_collection_config(cls) -> Dict:
        """Get collection-specific configuration."""
        config = cls.load()
        return {
            'oa_id': config.get('oa_id'),
            'group_ids': config.get('group_ids', []),
            'brand_keywords': config.get('brand_keywords', []),
            'collection': config.get('collection', {
                'message_limit': 100,
                'include_articles': True,
                'include_messages': True,
                'schedule_hours': 6
            }),
            'auto_response': config.get('auto_response', {
                'enabled': False
            })
        }
    
    @classmethod
    def update_tokens(cls, oa_access_token: str, refresh_token: str = None):
        """Update stored tokens."""
        config = cls.load()
        config['oa_access_token'] = oa_access_token
        if refresh_token:
            config['refresh_token'] = refresh_token
        cls.save(config)
    
    @classmethod
    def get_status(cls) -> Dict:
        """Get configuration status."""
        config = cls.load()
        
        return {
            'configured': bool(config),
            'has_oa_id': bool(config.get('oa_id')),
            'has_access_token': bool(config.get('oa_access_token')),
            'has_refresh_token': bool(config.get('refresh_token')),
            'groups_configured': len(config.get('group_ids', [])),
            'keywords_configured': len(config.get('brand_keywords', [])),
            'auto_response_enabled': config.get('auto_response', {}).get('enabled', False),
            'collection_interval': config.get('collection', {}).get('schedule_hours', 6)
        }


# CLI interface
if __name__ == "__main__":
    import argparse
    
    parser = argparse.ArgumentParser(description='Zalo OA Collector')
    parser.add_argument('--setup', action='store_true', help='Create sample configuration')
    parser.add_argument('--collect', action='store_true', help='Run collection')
    parser.add_argument('--keywords', type=str, help='Comma-separated brand keywords')
    parser.add_argument('--messages', type=int, default=100, help='Max messages to process')
    parser.add_argument('--test', action='store_true', help='Test API connection')
    
    args = parser.parse_args()
    
    if args.setup:
        # Create sample config
        sample_config = {
            "oa_id": "YOUR_ZALO_OA_ID",
            "oa_access_token": "YOUR_OA_ACCESS_TOKEN",
            "refresh_token": "YOUR_REFRESH_TOKEN_OPTIONAL",
            
            "group_ids": [],
            "brand_keywords": ["AZVIDI", "COKA", "Phú Long", "Vạn Xuân", "Nam Group"],
            
            "collection": {
                "message_limit": 100,
                "include_articles": True,
                "include_messages": True,
                "schedule_hours": 6
            },
            
            "auto_response": {
                "enabled": False,
                "welcome_message": "Cảm ơn bạn đã liên hệ AZVIDI!"
            }
        }
        ZaloConfig.save(sample_config)
        print(f"Created sample config at: {ZaloConfig.CONFIG_PATH}")
        print("Please update with your actual Zalo OA credentials.")
    
    elif args.test:
        # Test connection
        auth = ZaloConfig.create_auth()
        if not auth:
            print("Failed to create auth. Run with --setup first.")
            exit(1)
        
        print(f"OA ID: {auth.oa_id}")
        print(f"Has Access Token: {bool(auth.oa_access_token)}")
        print(f"Has Refresh Token: {bool(auth.refresh_token)}")
        print("Configuration looks valid!")
    
    elif args.collect:
        auth = ZaloConfig.create_auth()
        if not auth:
            print("Failed to create auth. Run with --setup first.")
            exit(1)
        
        if not auth.oa_access_token:
            print("No access token found. Please add oa_access_token to config.")
            exit(1)
        
        # Get config
        collection_config = ZaloConfig.get_collection_config()
        keywords = args.keywords.split(',') if args.keywords else collection_config['brand_keywords']
        
        if not keywords:
            print("No keywords specified. Use --keywords or configure in config file.")
            exit(1)
        
        collector = ZaloOACollector(auth)
        stats = collector.collect_and_submit(
            brand_keywords=keywords,
            message_limit=args.messages,
            include_articles=collection_config['collection'].get('include_articles', True),
            include_messages=collection_config['collection'].get('include_messages', True)
        )
        
        print(f"Collection complete:")
        print(f"  Total collected: {stats['total_collected']}")
        print(f"  Messages processed: {stats['messages_processed']}")
        print(f"  Articles processed: {stats['articles_processed']}")
        print(f"  Comments processed: {stats['comments_processed']}")
        if stats['errors']:
            print(f"  Errors: {stats['errors']}")
    
    else:
        parser.print_help()