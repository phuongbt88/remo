#!/usr/bin/env python3
"""
YouTube Data API v3 Collector for Social Listening
Real API integration for collecting brand mentions from YouTube.

Features:
- Video search by keywords/hashtags
- Video comment collection
- Channel information retrieval
- Rate limiting and quota management
- Brand mention detection

YouTube Data API v3 Documentation:
- https://developers.google.com/youtube/v3
- https://developers.google.com/youtube/v3/docs
- https://developers.google.com/youtube/v3/getting-started#quota

Authentication Methods:
1. API Key - Simple, for public data only (search, videos, channels)
2. OAuth 2.0 - For user-specific data (requires user consent)

This module uses API Key authentication for public data collection.

Rate Limits (as of 2024):
- Default quota: 10,000 units/day
- Search: 100 units per request
- Videos: 1 unit per request
- Comments: 1 unit per request
- Channels: 1 unit per request

To get a YouTube API Key:
1. Go to Google Cloud Console: https://console.cloud.google.com
2. Create a new project or select existing
3. Enable YouTube Data API v3:
   - Go to "APIs & Services" > "Library"
   - Search for "YouTube Data API v3"
   - Click "Enable"
4. Create credentials:
   - Go to "APIs & Services" > "Credentials"
   - Click "Create Credentials" > "API Key"
   - Optionally restrict the key to YouTube Data API v3
5. Copy the API key and add to config/youtube_config.json

Best Practices:
- Use quota efficiently (cache results, batch requests)
- Implement exponential backoff for quota errors
- Monitor quota usage with quotaUser parameter
- Store API key securely (environment variable recommended)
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
import os

# Configuration
API_BASE = "http://localhost:5001/api"
YOUTUBE_API_BASE = "https://www.googleapis.com/youtube/v3"

# Quota costs per API method (units)
QUOTA_COSTS = {
    'search': 100,        # search.list
    'videos': 1,          # videos.list
    'channels': 1,        # channels.list
    'comments': 1,        # commentThreads.list
    'comment_replies': 1, # comments.list
    'playlists': 1,       # playlists.list
    'playlist_items': 1,  # playlistItems.list
}

# YouTube API error codes
YOUTUBE_ERROR_CODES = {
    400: 'Bad Request - Invalid parameter or malformed request',
    401: 'Unauthorized - Invalid or missing API key',
    403: 'Forbidden - Quota exceeded or access denied',
    404: 'Not Found - Resource not found',
    409: 'Conflict - Resource already exists',
    429: 'Too Many Requests - Rate limit exceeded',
    500: 'Internal Server Error',
}


class QuotaManager:
    """
    Track and manage YouTube API quota usage.
    
    YouTube API has a daily quota limit (default 10,000 units).
    Different operations cost different amounts of quota.
    """
    
    def __init__(self, daily_limit: int = 10000):
        self.daily_limit = daily_limit
        self.used_quota = 0
        self.quota_reset_time = None
        self.lock = threading.Lock()
        
        # Calculate reset time (midnight Pacific Time)
        self._calculate_reset_time()
    
    def _calculate_reset_time(self):
        """Calculate when quota resets (midnight PT)."""
        # YouTube quota resets at midnight Pacific Time
        # For simplicity, we'll use 24 hours from start
        self.quota_reset_time = datetime.now() + timedelta(days=1)
    
    def can_make_request(self, cost: int = 1) -> bool:
        """Check if we have enough quota for a request."""
        with self.lock:
            # Check if quota has reset
            if self.quota_reset_time and datetime.now() > self.quota_reset_time:
                self.used_quota = 0
                self._calculate_reset_time()
            
            return (self.used_quota + cost) <= self.daily_limit
    
    def use_quota(self, cost: int = 1) -> bool:
        """Consume quota for a request."""
        with self.lock:
            if not self.can_make_request(cost):
                return False
            self.used_quota += cost
            return True
    
    def get_remaining_quota(self) -> int:
        """Get remaining quota for the day."""
        with self.lock:
            if self.quota_reset_time and datetime.now() > self.quota_reset_time:
                self.used_quota = 0
                self._calculate_reset_time()
            return max(0, self.daily_limit - self.used_quota)
    
    def get_usage_stats(self) -> Dict:
        """Get quota usage statistics."""
        return {
            'daily_limit': self.daily_limit,
            'used_quota': self.used_quota,
            'remaining_quota': self.get_remaining_quota(),
            'reset_time': self.quota_reset_time.isoformat() if self.quota_reset_time else None,
            'usage_percent': round((self.used_quota / self.daily_limit) * 100, 2)
        }


class RateLimiter:
    """
    Thread-safe rate limiter for YouTube API calls.
    Implements rate limiting to prevent quota exhaustion.
    """
    
    def __init__(self, requests_per_second: float = 1.0, min_interval_ms: int = 200):
        self.requests_per_second = requests_per_second
        self.min_interval_sec = min_interval_ms / 1000.0
        self.last_request_time = 0
        self.requests = []
        self.lock = threading.Lock()
    
    def acquire(self) -> bool:
        """Acquire permission to make an API call. Waits if necessary."""
        with self.lock:
            now = time.time()
            
            # Remove requests older than 1 second
            self.requests = [r for r in self.requests if now - r < 1.0]
            
            # Check per-second limit
            if len(self.requests) >= self.requests_per_second:
                time.sleep(1.0 - (now - self.requests[0]))
                self.requests = [r for r in self.requests if time.time() - r < 1.0]
            
            # Respect minimum interval
            time_since_last = now - self.last_request_time
            if time_since_last < self.min_interval_sec:
                time.sleep(self.min_interval_sec - time_since_last)
            
            self.last_request_time = time.time()
            self.requests.append(time.time())
            return True


class YouTubeAuth:
    """
    Handles YouTube API authentication.
    
    For public data (search, videos, channels), an API Key is sufficient.
    For user-specific data, OAuth 2.0 is required (not implemented here).
    
    API Key Setup:
    1. Go to https://console.cloud.google.com
    2. Create/select a project
    3. Enable YouTube Data API v3
    4. Create credentials > API Key
    5. Optionally restrict the key
    """
    
    def __init__(self, api_key: Optional[str] = None):
        self.api_key = api_key or os.environ.get('YOUTUBE_API_KEY')
        
        # Rate limiter
        self.rate_limiter = RateLimiter(
            requests_per_second=10.0,  # YouTube allows ~10 req/sec
            min_interval_ms=100
        )
    
    def set_api_key(self, api_key: str):
        """Set the API key."""
        self.api_key = api_key
    
    def get_api_key(self) -> Optional[str]:
        """Get the current API key."""
        return self.api_key
    
    def is_configured(self) -> bool:
        """Check if API key is configured."""
        return bool(self.api_key)


class YouTubeDataCollector:
    """
    YouTube Data API v3 Collector for brand mentions.
    
    Supports:
    - Video search by keywords
    - Comment collection from videos
    - Channel information retrieval
    - Quota tracking and rate limiting
    - Brand keyword monitoring
    
    Usage Examples:
    
    # Initialize
    from youtube_collector import YouTubeDataCollector, YouTubeConfig
    
    auth = YouTubeConfig.create_auth()
    if auth:
        collector = YouTubeDataCollector(auth)
        
        # Search for videos
        videos = collector.search_videos("AZVIDI real estate", max_results=50)
        
        # Get video comments
        comments = collector.get_video_comments("VIDEO_ID", max_comments=100)
        
        # Get channel info
        channel = collector.get_channel_info("CHANNEL_ID")
        
        # Collect and submit mentions to Social Listening
        count = collector.collect_and_submit(
            search_queries=["AZVIDI", "Phú Long"],
            brand_keywords=["AZVIDI", "Phú Long"],
            max_results_per_query=50
        )
    """
    
    def __init__(self, auth: YouTubeAuth, db_path: Optional[str] = None):
        self.auth = auth
        self.db_path = db_path or str(Path(__file__).parent.parent / 'data' / 'social_listening.db')
        
        # Quota manager
        self.quota = QuotaManager()
        
        # Cache for processed content (deduplication)
        self.processed_hashes = set()
        self._init_cache()
    
    def _init_cache(self):
        """Initialize processed content cache from database."""
        try:
            conn = sqlite3.connect(self.db_path)
            c = conn.cursor()
            c.execute("SELECT content FROM mentions WHERE platform = 'youtube'")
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
    
    def _api_call(self, endpoint: str, params: Dict,
                  quota_cost_type: str = 'videos',
                  max_retries: int = 3) -> Optional[Dict]:
        """
        Make a rate-limited YouTube Data API call with error handling.
        
        Args:
            endpoint: API endpoint (e.g., 'search', 'videos')
            params: Query parameters (without key)
            quota_cost_type: Type for quota calculation
            max_retries: Maximum retry attempts
        
        Returns:
            API response data or None if error
        """
        if not self.auth.api_key:
            raise Exception("YouTube API key not configured")
        
        # Calculate quota cost
        quota_cost = QUOTA_COSTS.get(quota_cost_type, 1)
        
        # Check quota
        if not self.quota.can_make_request(quota_cost):
            remaining = self.quota.get_remaining_quota()
            raise Exception(f"Quota exceeded. Remaining: {remaining} units")
        
        # Respect rate limiter
        self.auth.rate_limiter.acquire()
        
        # Build URL
        url = f"{YOUTUBE_API_BASE}/{endpoint}"
        params['key'] = self.auth.api_key
        
        # Make request with retry
        for attempt in range(max_retries):
            try:
                response = requests.get(url, params=params, timeout=30)
                
                # Consume quota
                self.quota.use_quota(quota_cost)
                
                if response.status_code == 200:
                    return response.json()
                
                # Handle errors
                error_data = response.json() if response.headers.get('content-type', '').startswith('application/json') else {}
                error_code = response.status_code
                error_msg = error_data.get('error', {}).get('message', YOUTUBE_ERROR_CODES.get(error_code, 'Unknown error'))
                
                # Quota exceeded
                if error_code == 403 and 'quota' in error_msg.lower():
                    print(f"Quota exceeded: {error_msg}")
                    return None
                
                # Rate limited
                if error_code == 429:
                    wait_time = min(2 ** (attempt + 1), 60)
                    print(f"Rate limited. Waiting {wait_time}s...")
                    time.sleep(wait_time)
                    continue
                
                # Authentication error
                if error_code == 401:
                    raise Exception(f"Authentication error: {error_msg}. Check API key.")
                
                # Other errors
                print(f"API error ({error_code}): {error_msg}")
                return None
                
            except requests.exceptions.Timeout:
                print(f"Request timeout, attempt {attempt + 1}/{max_retries}")
                if attempt < max_retries - 1:
                    time.sleep(2 ** attempt)
                continue
            except requests.exceptions.RequestException as e:
                print(f"Request error: {e}")
                if attempt < max_retries - 1:
                    time.sleep(1)
                continue
            except Exception as e:
                print(f"Unexpected error: {e}")
                return None
        
        return None
    
    def search_videos(self, query: str, max_results: int = 50,
                      order: str = 'relevance',
                      video_duration: str = None,
                      published_after: datetime = None,
                      region_code: str = 'VN') -> List[Dict]:
        """
        Search for YouTube videos matching a query.
        
        Args:
            query: Search query string
            max_results: Maximum results to return (1-50)
            order: Order by 'relevance', 'date', 'rating', 'viewCount'
            video_duration: Filter by duration 'short', 'medium', 'long'
            published_after: Only videos after this date
            region_code: Region code for results (default: VN for Vietnam)
        
        Returns:
            List of video objects with id, title, description, statistics
        
        Quota cost: 100 units per request
        """
        params = {
            'part': 'snippet',
            'q': query,
            'type': 'video',
            'maxResults': min(max_results, 50),
            'order': order,
            'regionCode': region_code,
        }
        
        if video_duration:
            params['videoDuration'] = video_duration
        
        if published_after:
            params['publishedAfter'] = published_after.isoformat() + 'Z'
        
        response = self._api_call('search', params, quota_cost_type='search')
        
        if not response:
            return []
        
        videos = []
        for item in response.get('items', []):
            video_id = item['id']['videoId']
            snippet = item['snippet']
            
            videos.append({
                'video_id': video_id,
                'title': snippet.get('title', ''),
                'description': snippet.get('description', ''),
                'channel_id': snippet.get('channelId'),
                'channel_title': snippet.get('channelTitle'),
                'published_at': snippet.get('publishedAt'),
                'thumbnail': snippet.get('thumbnails', {}).get('default', {}).get('url'),
                'url': f"https://www.youtube.com/watch?v={video_id}"
            })
        
        # Get video statistics
        if videos:
            video_ids = [v['video_id'] for v in videos]
            stats = self._get_video_statistics(video_ids)
            
            for video in videos:
                video_stats = stats.get(video['video_id'], {})
                video['statistics'] = video_stats
        
        return videos
    
    def _get_video_statistics(self, video_ids: List[str]) -> Dict[str, Dict]:
        """Get statistics for multiple videos."""
        if not video_ids:
            return {}
        
        # Batch requests (max 50 videos per request)
        all_stats = {}
        
        for i in range(0, len(video_ids), 50):
            batch = video_ids[i:i+50]
            
            params = {
                'part': 'statistics,contentDetails',
                'id': ','.join(batch)
            }
            
            response = self._api_call('videos', params, quota_cost_type='videos')
            
            if response:
                for item in response.get('items', []):
                    video_id = item['id']
                    stats = item.get('statistics', {})
                    details = item.get('contentDetails', {})
                    
                    all_stats[video_id] = {
                        'view_count': int(stats.get('viewCount', 0)),
                        'like_count': int(stats.get('likeCount', 0)),
                        'comment_count': int(stats.get('commentCount', 0)),
                        'duration': details.get('duration', '')
                    }
        
        return all_stats
    
    def get_video_details(self, video_id: str) -> Optional[Dict]:
        """
        Get detailed information for a single video.
        
        Args:
            video_id: YouTube video ID
        
        Returns:
            Video details or None if not found
        
        Quota cost: 1 unit
        """
        params = {
            'part': 'snippet,statistics,contentDetails',
            'id': video_id
        }
        
        response = self._api_call('videos', params, quota_cost_type='videos')
        
        if not response or not response.get('items'):
            return None
        
        item = response['items'][0]
        snippet = item.get('snippet', {})
        stats = item.get('statistics', {})
        details = item.get('contentDetails', {})
        
        return {
            'video_id': video_id,
            'title': snippet.get('title'),
            'description': snippet.get('description'),
            'channel_id': snippet.get('channelId'),
            'channel_title': snippet.get('channelTitle'),
            'published_at': snippet.get('publishedAt'),
            'tags': snippet.get('tags', []),
            'thumbnail': snippet.get('thumbnails', {}).get('default', {}).get('url'),
            'statistics': {
                'view_count': int(stats.get('viewCount', 0)),
                'like_count': int(stats.get('likeCount', 0)),
                'comment_count': int(stats.get('commentCount', 0)),
            },
            'duration': details.get('duration'),
            'url': f"https://www.youtube.com/watch?v={video_id}"
        }
    
    def get_video_comments(self, video_id: str, max_comments: int = 100,
                           order: str = 'relevance') -> List[Dict]:
        """
        Get comments from a YouTube video.
        
        Args:
            video_id: YouTube video ID
            max_comments: Maximum comments to retrieve
            order: Order by 'relevance' or 'time'
        
        Returns:
            List of comment objects
        
        Quota cost: 1 unit per request (max ~100 comments per request)
        """
        params = {
            'part': 'snippet',
            'videoId': video_id,
            'maxResults': 100,
            'order': order,
            'textFormat': 'plainText'
        }
        
        all_comments = []
        next_page_token = None
        
        while len(all_comments) < max_comments:
            if next_page_token:
                params['pageToken'] = next_page_token
            
            response = self._api_call('commentThreads', params, quota_cost_type='comments')
            
            if not response:
                break
            
            for item in response.get('items', []):
                comment_snippet = item['snippet']['topLevelComment']['snippet']
                
                all_comments.append({
                    'comment_id': item['id'],
                    'video_id': video_id,
                    'author_name': comment_snippet.get('authorDisplayName'),
                    'author_channel_id': comment_snippet.get('authorChannelId', {}).get('value'),
                    'text': comment_snippet.get('textDisplay'),
                    'like_count': comment_snippet.get('likeCount', 0),
                    'published_at': comment_snippet.get('publishedAt'),
                    'reply_count': item['snippet'].get('totalReplyCount', 0)
                })
            
            # Check for more pages
            next_page_token = response.get('nextPageToken')
            if not next_page_token or len(all_comments) >= max_comments:
                break
        
        return all_comments[:max_comments]
    
    def get_comment_replies(self, parent_comment_id: str, max_replies: int = 50) -> List[Dict]:
        """
        Get replies to a specific comment.
        
        Args:
            parent_comment_id: Parent comment ID
            max_replies: Maximum replies to retrieve
        
        Returns:
            List of reply objects
        """
        params = {
            'part': 'snippet',
            'parentId': parent_comment_id,
            'maxResults': min(max_replies, 100),
            'textFormat': 'plainText'
        }
        
        response = self._api_call('comments', params, quota_cost_type='comment_replies')
        
        if not response:
            return []
        
        replies = []
        for item in response.get('items', []):
            snippet = item['snippet']
            replies.append({
                'comment_id': item['id'],
                'parent_id': parent_comment_id,
                'author_name': snippet.get('authorDisplayName'),
                'text': snippet.get('textDisplay'),
                'like_count': snippet.get('likeCount', 0),
                'published_at': snippet.get('publishedAt')
            })
        
        return replies
    
    def get_channel_info(self, channel_id: str = None, username: str = None) -> Optional[Dict]:
        """
        Get channel information.
        
        Args:
            channel_id: YouTube channel ID
            username: Channel username (forUsername parameter)
        
        Returns:
            Channel details or None if not found
        
        Quota cost: 1 unit
        """
        if not channel_id and not username:
            raise Exception("Either channel_id or username is required")
        
        params = {
            'part': 'snippet,statistics,brandingSettings'
        }
        
        if channel_id:
            params['id'] = channel_id
        elif username:
            params['forUsername'] = username
        
        response = self._api_call('channels', params, quota_cost_type='channels')
        
        if not response or not response.get('items'):
            return None
        
        item = response['items'][0]
        snippet = item.get('snippet', {})
        stats = item.get('statistics', {})
        branding = item.get('brandingSettings', {})
        
        return {
            'channel_id': item['id'],
            'title': snippet.get('title'),
            'description': snippet.get('description'),
            'custom_url': snippet.get('customUrl'),
            'published_at': snippet.get('publishedAt'),
            'thumbnail': snippet.get('thumbnails', {}).get('default', {}).get('url'),
            'statistics': {
                'subscriber_count': int(stats.get('subscriberCount', 0)),
                'video_count': int(stats.get('videoCount', 0)),
                'view_count': int(stats.get('viewCount', 0))
            },
            'keywords': branding.get('channel', {}).get('keywords', ''),
            'url': f"https://www.youtube.com/channel/{item['id']}"
        }
    
    def get_channel_videos(self, channel_id: str, max_videos: int = 25) -> List[Dict]:
        """
        Get recent videos from a channel.
        
        Args:
            channel_id: YouTube channel ID
            max_videos: Maximum videos to retrieve
        
        Returns:
            List of video objects
        """
        # First get the uploads playlist ID
        params = {
            'part': 'contentDetails',
            'id': channel_id
        }
        
        response = self._api_call('channels', params, quota_cost_type='channels')
        
        if not response or not response.get('items'):
            return []
        
        uploads_playlist_id = response['items'][0]['contentDetails']['relatedPlaylists']['uploads']
        
        # Get videos from uploads playlist
        params = {
            'part': 'snippet,contentDetails',
            'playlistId': uploads_playlist_id,
            'maxResults': min(max_videos, 50)
        }
        
        response = self._api_call('playlistItems', params, quota_cost_type='playlist_items')
        
        if not response:
            return []
        
        videos = []
        for item in response.get('items', []):
            video_id = item['contentDetails']['videoId']
            snippet = item['snippet']
            
            videos.append({
                'video_id': video_id,
                'title': snippet.get('title'),
                'description': snippet.get('description'),
                'published_at': snippet.get('publishedAt'),
                'channel_id': channel_id,
                'url': f"https://www.youtube.com/watch?v={video_id}"
            })
        
        return videos
    
    def detect_brand_mentions(self, content: str, brand_keywords: List[str]) -> List[str]:
        """
        Detect brand mentions in content.
        
        Args:
            content: Text content to analyze
            brand_keywords: List of brand keywords to detect
        
        Returns:
            List of detected brands
        """
        content_lower = content.lower()
        detected = []
        
        for keyword in brand_keywords:
            if keyword.lower() in content_lower:
                detected.append(keyword)
        
        return detected
    
    def collect_search_mentions(self, queries: List[str], brand_keywords: List[str],
                                max_results_per_query: int = 50) -> List[Dict]:
        """
        Collect brand mentions from video searches.
        
        Args:
            queries: List of search queries
            brand_keywords: Keywords to detect in results
            max_results_per_query: Max videos per query
        
        Returns:
            List of mentions found
        """
        mentions = []
        
        for query in queries:
            try:
                print(f"Searching: {query}")
                videos = self.search_videos(query, max_results=max_results_per_query)
                
                for video in videos:
                    # Check video title and description
                    content = f"{video['title']} {video['description']}"
                    detected_brands = self.detect_brand_mentions(content, brand_keywords)
                    
                    for brand in detected_brands:
                        if not self._is_processed(video['video_id']):
                            mentions.append({
                                'platform': 'youtube',
                                'author': video.get('channel_title', 'Unknown'),
                                'content': content[:2000],
                                'brand': brand,
                                'post_type': 'video',
                                'url': video['url'],
                                'posted_at': video.get('published_at'),
                                'engagement': video.get('statistics', {}).get('view_count', 0),
                                'metadata': {
                                    'video_id': video['video_id'],
                                    'title': video['title'],
                                    'channel_id': video.get('channel_id'),
                                    'statistics': video.get('statistics', {}),
                                    'source': 'search'
                                }
                            })
                            self._mark_processed(video['video_id'])
                            break  # Only one mention per video
                
            except Exception as e:
                print(f"Error searching '{query}': {e}")
                continue
        
        return mentions
    
    def collect_video_comments(self, video_ids: List[str], brand_keywords: List[str],
                               max_comments_per_video: int = 100) -> List[Dict]:
        """
        Collect brand mentions from video comments.
        
        Args:
            video_ids: List of video IDs to check
            brand_keywords: Keywords to detect in comments
            max_comments_per_video: Max comments per video
        
        Returns:
            List of mentions found
        """
        mentions = []
        
        for video_id in video_ids:
            try:
                comments = self.get_video_comments(video_id, max_comments=max_comments_per_video)
                
                for comment in comments:
                    text = comment.get('text', '')
                    detected_brands = self.detect_brand_mentions(text, brand_keywords)
                    
                    for brand in detected_brands:
                        comment_key = f"{video_id}_{comment['comment_id']}"
                        if not self._is_processed(comment_key):
                            mentions.append({
                                'platform': 'youtube',
                                'author': comment.get('author_name', 'Unknown'),
                                'content': text[:2000],
                                'brand': brand,
                                'post_type': 'comment',
                                'url': f"https://www.youtube.com/watch?v={video_id}&lc={comment['comment_id']}",
                                'posted_at': comment.get('published_at'),
                                'engagement': comment.get('like_count', 0),
                                'metadata': {
                                    'video_id': video_id,
                                    'comment_id': comment['comment_id'],
                                    'reply_count': comment.get('reply_count', 0),
                                    'source': 'comment'
                                }
                            })
                            self._mark_processed(comment_key)
                            break
                
            except Exception as e:
                print(f"Error getting comments for {video_id}: {e}")
                continue
        
        return mentions
    
    def submit_mention(self, mention: Dict) -> bool:
        """Submit a mention to the Social Listening API."""
        try:
            response = requests.post(f"{API_BASE}/mentions", json=mention)
            return response.status_code == 201
        except Exception as e:
            print(f"Error submitting mention: {e}")
            return False
    
    def collect_and_submit(self, search_queries: List[str], brand_keywords: List[str],
                           channel_ids: List[str] = None,
                           max_results_per_query: int = 50,
                           max_comments_per_video: int = 100,
                           max_channel_videos: int = 25) -> int:
        """
        Main collection method: search videos and collect mentions.
        
        Args:
            search_queries: List of search queries
            brand_keywords: Brand keywords to track
            channel_ids: Optional list of channel IDs to monitor
            max_results_per_query: Max videos per search query
            max_comments_per_video: Max comments to check per video
            max_channel_videos: Max videos per channel
        
        Returns:
            Number of mentions collected and submitted
        """
        all_mentions = []
        
        # 1. Collect from search queries
        print(f"Searching {len(search_queries)} queries...")
        search_mentions = self.collect_search_mentions(
            search_queries, brand_keywords, max_results_per_query
        )
        all_mentions.extend(search_mentions)
        
        # 2. Collect from channel videos (if specified)
        if channel_ids:
            print(f"Checking {len(channel_ids)} channels...")
            for channel_id in channel_ids:
                try:
                    videos = self.get_channel_videos(channel_id, max_channel_videos)
                    video_ids = [v['video_id'] for v in videos]
                    
                    comment_mentions = self.collect_video_comments(
                        video_ids, brand_keywords, max_comments_per_video
                    )
                    all_mentions.extend(comment_mentions)
                except Exception as e:
                    print(f"Error collecting from channel {channel_id}: {e}")
        
        # 3. Submit all mentions
        print(f"Found {len(all_mentions)} mentions")
        submitted = 0
        
        for mention in all_mentions:
            if self.submit_mention(mention):
                submitted += 1
        
        return submitted
    
    def get_quota_usage(self) -> Dict:
        """Get current quota usage statistics."""
        return self.quota.get_usage_stats()


class YouTubeConfig:
    """
    Configuration management for YouTube API credentials.
    
    Store credentials safely:
    - API Key: Store in config file or environment variable
    - Never commit real API keys to version control
    
    Example config file (youtube_config.json):
    {
        "api_key": "YOUR_YOUTUBE_API_KEY",
        "enabled": true,
        "quota_limit": 10000,
        "rate_limit_delay": 1,
        "search_queries": ["AZVIDI", "Phú Long"],
        "brand_keywords": ["AZVIDI", "COKA", "Phú Long"]
    }
    
    How to get YouTube API Key:
    1. Go to https://console.cloud.google.com
    2. Create a new project or select existing
    3. Enable YouTube Data API v3:
       - Go to "APIs & Services" > "Library"
       - Search for "YouTube Data API v3"
       - Click "Enable"
    4. Create API Key:
       - Go to "APIs & Services" > "Credentials"
       - Click "Create Credentials" > "API Key"
       - Copy the generated key
    5. (Optional) Restrict the key:
       - Click on the key to edit
       - Under "API restrictions", select "YouTube Data API v3"
       - This prevents unauthorized use
    """
    
    CONFIG_PATH = Path(__file__).parent.parent / 'config' / 'youtube_config.json'
    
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
    def create_auth(cls) -> Optional[YouTubeAuth]:
        """Create YouTubeAuth instance from stored config."""
        config = cls.load()
        
        if not config:
            print("No YouTube configuration found. Please create config file:")
            print(f"  {cls.CONFIG_PATH}")
            print("\nHow to get YouTube API Key:")
            print("1. Go to https://console.cloud.google.com")
            print("2. Create/select a project")
            print("3. Enable YouTube Data API v3")
            print("4. Create credentials > API Key")
            print("\nExample config:")
            print(json.dumps({
                "api_key": "YOUR_YOUTUBE_API_KEY",
                "enabled": True,
                "quota_limit": 10000,
                "search_queries": ["AZVIDI", "Phú Long"],
                "brand_keywords": ["AZVIDI", "Phú Long"]
            }, indent=2))
            return None
        
        api_key = config.get('api_key')
        if not api_key or api_key == 'PLACEHOLDER_API_KEY':
            print("YouTube API key not configured. Please update config file:")
            print(f"  {cls.CONFIG_PATH}")
            return None
        
        auth = YouTubeAuth(api_key=api_key)
        
        # Set quota limit from config
        if 'quota_limit' in config:
            auth.rate_limiter = RateLimiter(
                requests_per_second=10.0,
                min_interval_ms=config.get('rate_limit_delay', 1) * 1000
            )
        
        return auth
    
    @classmethod
    def get_collection_config(cls) -> Dict:
        """Get collection-specific configuration."""
        config = cls.load()
        
        return {
            'search_queries': config.get('search_queries', []),
            'channel_ids': config.get('channel_ids', []),
            'brand_keywords': config.get('brand_keywords', []),
            'max_results_per_search': config.get('collection', {}).get('max_results_per_search', 50),
            'max_comments_per_video': config.get('collection', {}).get('max_comments_per_video', 100),
            'videos_per_channel': config.get('collection', {}).get('videos_per_channel', 25)
        }


# CLI interface
if __name__ == "__main__":
    import argparse
    
    parser = argparse.ArgumentParser(description='YouTube Data API v3 Collector')
    parser.add_argument('--setup', action='store_true', help='Setup configuration')
    parser.add_argument('--collect', action='store_true', help='Run collection')
    parser.add_argument('--search', type=str, help='Search query')
    parser.add_argument('--video-id', type=str, help='Video ID for comments')
    parser.add_argument('--channel-id', type=str, help='Channel ID')
    parser.add_argument('--keywords', type=str, help='Comma-separated brand keywords')
    parser.add_argument('--max-results', type=int, default=50, help='Max results')
    parser.add_argument('--quota', action='store_true', help='Show quota usage')
    
    args = parser.parse_args()
    
    if args.setup:
        # Create sample config
        sample_config = {
            "api_key": "YOUR_YOUTUBE_API_KEY",
            "enabled": True,
            "quota_limit": 10000,
            "rate_limit_delay": 1,
            "search_queries": ["AZVIDI", "Phú Long", "Vạn Xuân"],
            "channel_ids": [],
            "brand_keywords": ["AZVIDI", "COKA", "Phú Long", "Vạn Xuân", "Nam Group"]
        }
        YouTubeConfig.save(sample_config)
        print(f"Created sample config at: {YouTubeConfig.CONFIG_PATH}")
        print("Please update with your actual API key.")
    
    elif args.collect:
        auth = YouTubeConfig.create_auth()
        if not auth:
            print("Failed to create auth. Run with --setup first.")
            exit(1)
        
        config = YouTubeConfig.get_collection_config()
        
        # Get parameters from command line or config
        queries = [args.search] if args.search else config['search_queries']
        keywords = args.keywords.split(',') if args.keywords else config['brand_keywords']
        channels = config['channel_ids']
        
        if not queries:
            print("No search queries specified. Use --search or configure in file.")
            exit(1)
        
        collector = YouTubeDataCollector(auth)
        count = collector.collect_and_submit(
            search_queries=queries,
            brand_keywords=keywords,
            channel_ids=channels,
            max_results_per_query=args.max_results
        )
        print(f"Collected and submitted {count} mentions")
        print(f"Quota used: {collector.get_quota_usage()['used_quota']} units")
    
    elif args.search:
        auth = YouTubeConfig.create_auth()
        if not auth:
            print("Failed to create auth. Run with --setup first.")
            exit(1)
        
        collector = YouTubeDataCollector(auth)
        videos = collector.search_videos(args.search, args.max_results)
        print(f"Found {len(videos)} videos:")
        for v in videos[:10]:
            print(f"  - {v['title']} ({v['statistics'].get('view_count', 0)} views)")
    
    elif args.video_id:
        auth = YouTubeConfig.create_auth()
        if not auth:
            print("Failed to create auth. Run with --setup first.")
            exit(1)
        
        collector = YouTubeDataCollector(auth)
        comments = collector.get_video_comments(args.video_id, args.max_results)
        print(f"Found {len(comments)} comments:")
        for c in comments[:10]:
            print(f"  - {c['author_name']}: {c['text'][:100]}...")
    
    elif args.channel_id:
        auth = YouTubeConfig.create_auth()
        if not auth:
            print("Failed to create auth. Run with --setup first.")
            exit(1)
        
        collector = YouTubeDataCollector(auth)
        channel = collector.get_channel_info(channel_id=args.channel_id)
        if channel:
            print(f"Channel: {channel['title']}")
            print(f"Subscribers: {channel['statistics']['subscriber_count']}")
            print(f"Videos: {channel['statistics']['video_count']}")
    
    elif args.quota:
        auth = YouTubeConfig.create_auth()
        if not auth:
            print("Failed to create auth. Run with --setup first.")
            exit(1)
        
        collector = YouTubeDataCollector(auth)
        stats = collector.get_quota_usage()
        print(f"Quota Usage:")
        print(f"  Daily Limit: {stats['daily_limit']} units")
        print(f"  Used: {stats['used_quota']} units")
        print(f"  Remaining: {stats['remaining_quota']} units")
        print(f"  Usage: {stats['usage_percent']}%")
    
    else:
        parser.print_help()