#!/usr/bin/env python3
"""
YouTube Data API Collector Stub
Redirects to the main youtube_collector.py module.

This file provides backward compatibility and imports from the main module.
Use the main youtube_collector.py for full functionality.
"""

import sys
from pathlib import Path

# Add parent directory to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent))

# Re-export from main module
from youtube_collector import (
    YouTubeDataCollector,
    YouTubeConfig,
    YouTubeAuth,
    QuotaManager,
    RateLimiter,
    YOUTUBE_API_BASE,
    QUOTA_COSTS,
    YOUTUBE_ERROR_CODES
)

__all__ = [
    'YouTubeDataCollector',
    'YouTubeConfig',
    'YouTubeAuth',
    'QuotaManager',
    'RateLimiter',
    'YOUTUBE_API_BASE',
    'QUOTA_COSTS',
    'YOUTUBE_ERROR_CODES'
]


class YouTubeCollector(YouTubeDataCollector):
    """
    Legacy compatibility class.
    Use YouTubeDataCollector directly for new code.
    """
    pass


if __name__ == '__main__':
    print("YouTube Collector - use youtube_collector.py module directly")
    print("See: youtube_collector.py --help")