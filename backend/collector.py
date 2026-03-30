#!/usr/bin/env python3
"""
Social Listening Data Collector
Collects mentions from various sources and feeds them to the dashboard.

For MVP, this includes:
- Manual entry
- Simulated/sample data for testing
- Placeholder integrations for future expansion
"""

import requests
import json
import random
from datetime import datetime, timedelta
from typing import List, Dict, Optional
import time

API_BASE = "http://localhost:5001/api"

# Real estate sample content for testing
SAMPLE_TEMPLATES = {
    'positive': [
        "Vừa ký hợp đồng căn hộ {brand} tại {location}. Rất hài lòng với hỗ trợ từ team {brand}!",
        "{brand} có vị trí đắc địa, tiện ích đầy đủ. Đáng đầu tư!",
        "Tham quan dự án {brand} hôm nay, không gian xanh mát, thiết kế hiện đại.",
        "Dịch vụ của {brand} chuyên nghiệp, thủ tục nhanh gọn. Recommend!",
        "Đầu tư {brand} từ {year} giờ đã sinh lời tốt. Uy tín!",
        "Team {brand} hỗ trợ nhiệt tình, giải đáp mọi thắc mắc về pháp lý.",
        "Căn hộ {brand} view biển đẹp, giá hợp lý so với mặt bằng chung.",
        "{brand} đang có chương trình ưu đãi hấp dẫn cho khách hàng mới."
    ],
    'negative': [
        "Phàn nàn về tiến độ xây dựng {brand} chậm hơn dự kiến.",
        "Giá {brand} tăng quá nhanh trong thời gian ngắn.",
        "Có vài tranh chấp về pháp lý tại dự án {brand}, cần tìm hiểu kỹ.",
        "Dịch vụ CSKH của {brand} cần cải thiện, phản hồi chậm.",
        "Thông tin dự án {brand} không rõ ràng, khách hàng cần cẩn trọng."
    ],
    'neutral': [
        "{brand} đang triển khai dự án mới tại {location}",
        "Hôm nay đi xem dự án {brand}, chưa quyết định.",
        "So sánh {brand} với các dự án khác trong khu vực {location}",
        "Ai đã mua {brand} cho xin review với?",
        "Thông tin về thanh toán và ngân hàng hỗ trợ của {brand}?"
    ]
}

BRANDS = [
    'AZVIDI', 'Phú Long', 'Vạn Xuân Group', 'Nam Group', 'Wyndham', 
    'Đất Xanh', 'CEN', 'Vinhomes', 'Novaland', 'Hung Thinh'
]

LOCATIONS = [
    'TP.HCM', 'Bình Dương', 'Đồng Nai', 'Phú Quốc', 'Vũng Tàu',
    'Hà Nội', 'Đà Nẵng', 'Nha Trang', 'Hải Phòng'
]

PLATFORMS = [
    {'name': 'Facebook', 'weight': 40},
    {'name': 'Zalo', 'weight': 25},
    {'name': 'YouTube', 'weight': 15},
    {'name': 'TikTok', 'weight': 20}
]


def generate_sample_mentions(count: int = 50) -> List[Dict]:
    """Generate sample mentions for testing."""
    mentions = []
    now = datetime.now()
    
    for i in range(count):
        # Random sentiment
        sentiment_type = random.choices(
            ['positive', 'negative', 'neutral'],
            weights=[50, 15, 35]
        )[0]
        
        # Select brand based on type (partners more likely positive)
        if sentiment_type == 'positive':
            brand = random.choice(['AZVIDI', 'Phú Long', 'Vạn Xuân Group', 'Nam Group', 'Wyndham'])
        elif sentiment_type == 'negative':
            brand = random.choice(['Đất Xanh', 'CEN', 'Hung Thinh'])
        else:
            brand = random.choice(BRANDS)
        
        # Generate content
        template = random.choice(SAMPLE_TEMPLATES[sentiment_type])
        content = template.format(
            brand=brand,
            location=random.choice(LOCATIONS),
            year=random.choice(['2022', '2023', '2024', '2025'])
        )
        
        # Random platform
        platform = random.choices(
            [p['name'] for p in PLATFORMS],
            weights=[p['weight'] for p in PLATFORMS]
        )[0]
        
        # Random time in last 7 days
        days_ago = random.randint(0, 7)
        hours_ago = random.randint(0, 23)
        posted_at = now - timedelta(days=days_ago, hours=hours_ago)
        
        mentions.append({
            'platform': platform,
            'author': f"user_{random.randint(1000, 9999)}",
            'content': content,
            'brand': brand,
            'engagement': random.randint(0, 500) if sentiment_type != 'neutral' else random.randint(0, 100),
            'posted_at': posted_at.isoformat(),
            'metadata': {
                'sentiment_type': sentiment_type,
                'is_sample': True
            }
        })
    
    return mentions


def submit_mention(mention: Dict) -> bool:
    """Submit a mention to the API."""
    try:
        response = requests.post(f"{API_BASE}/mentions", json=mention)
        return response.status_code == 201
    except Exception as e:
        print(f"Error submitting mention: {e}")
        return False


def load_sample_data(count: int = 100):
    """Load sample data into the dashboard."""
    print(f"Generating {count} sample mentions...")
    mentions = generate_sample_mentions(count)
    
    success_count = 0
    for mention in mentions:
        if submit_mention(mention):
            success_count += 1
    
    print(f"Successfully loaded {success_count}/{count} mentions")
    return success_count


def collect_from_webhook(data: Dict) -> bool:
    """
    Accept mentions from external webhooks.
    Expected format:
    {
        "platform": "facebook|zalo|youtube|tiktok",
        "author": "username",
        "content": "mention content",
        "url": "optional_url",
        "posted_at": "ISO timestamp"
    }
    """
    return submit_mention(data)


class SocialCollector:
    """
    Base class for social media collectors.
    Extend this class for each platform.
    """
    
    def __init__(self, platform: str):
        self.platform = platform
        self.api_base = API_BASE
    
    def collect(self, keywords: List[str], limit: int = 100) -> List[Dict]:
        """Collect mentions matching keywords. Override in subclasses."""
        raise NotImplementedError("Subclasses must implement collect()")
    
    def submit_batch(self, mentions: List[Dict]) -> int:
        """Submit multiple mentions at once."""
        success_count = 0
        for mention in mentions:
            if submit_mention(mention):
                success_count += 1
            time.sleep(0.1)  # Rate limiting
        return success_count


class FacebookCollector(SocialCollector):
    """Facebook data collector (placeholder for API integration)."""
    
    def __init__(self):
        super().__init__("facebook")
    
    def collect(self, keywords: List[str], limit: int = 100) -> List[Dict]:
        """
        Collect mentions from Facebook.
        Note: Requires Facebook Graph API access token.
        This is a placeholder that returns simulated data.
        """
        # In production, integrate with Facebook Graph API
        # For MVP, return placeholder
        print("Facebook collector requires API integration")
        return []


class TikTokCollector(SocialCollector):
    """TikTok data collector."""
    
    def __init__(self):
        super().__init__("tiktok")
    
    def collect(self, keywords: List[str], limit: int = 100) -> List[Dict]:
        """
        Collect mentions from TikTok.
        Note: Requires TikTok API access.
        """
        print("TikTok collector requires API integration")
        return []


class YouTubeCollector(SocialCollector):
    """YouTube comments collector."""
    
    def __init__(self):
        super().__init__("youtube")
    
    def collect(self, keywords: List[str], limit: int = 100) -> List[Dict]:
        """
        Collect mentions from YouTube comments.
        Note: Requires YouTube Data API key.
        """
        print("YouTube collector requires API integration")
        return []


# CLI interface
if __name__ == "__main__":
    import argparse
    
    parser = argparse.ArgumentParser(description='Social Listening Data Collector')
    parser.add_argument('--sample', type=int, default=0, help='Load sample data (specify count)')
    parser.add_argument('--api-check', action='store_true', help='Check API health')
    
    args = parser.parse_args()
    
    if args.api_check:
        try:
            response = requests.get(f"{API_BASE}/health")
            print(f"API Status: {response.json()}")
        except:
            print("API not available - start backend first: python app.py")
    
    if args.sample:
        load_sample_data(args.sample)