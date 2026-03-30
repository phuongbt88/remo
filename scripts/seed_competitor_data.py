#!/usr/bin/env python3
"""
Seed Competitor Data for Social Listening Dashboard
Creates sample mentions for Nam Group, Đất Xanh, and other real estate competitors
"""

import sqlite3
import json
from datetime import datetime, timedelta
import random
from pathlib import Path

# Database path
DB_PATH = Path(__file__).parent.parent / 'data' / 'social_listening.db'

# Sample content for competitors
COMPETITOR_CONTENT = {
    'Nam Group': [
        "Dự án Nam Group tại Nha Trang view biển đẹp quá #duanbds #namgroup",
        "Đi xem dự án Nam Group cuối tuần, không gian resort đỉnh clown",
        "Bán hàng Nam Group đợt này sôi động vãi, marketing tốt thật",
        "Chính sách Nam Group khá hấp dẫn cho nhà đầu tư",
        "Nam Group resort đẹp nhưng giá hơi cao vs phân khúc",
        "Review dự án Nam Group: Vị trí đẹp, tiềm năng cao",
        "Nam Group tung ra chương trình vip tháng này giảm 5%",
        "Tư vấn đầu tư BĐS Nam Group: Cần cân nhắc kỹ pháp lý",
        "Dự án Nam Group Phú Quốc đang hot trend",
        "Nam Group vs Đất Xanh: Ai có chiến dịch marketing tốt hơn?",
        "Dịch vụ chăm sóc khách hàng Nam Group khá nhiệt tình",
        "Hội thảo đầu tư Nam Group cuối tháng, nhiều quà ưu đãi",
        "Live streaming bán hàng Nam Group hôm nay rất đông",
        "CĐT Nam Group uy tín, đã bàn giao nhiều dự án thành công",
        "Chiến lược bán hàng Nam Group: Tập trung phân khúc nghỉ dưỡng cao cấp",
    ],
    'Đất Xanh': [
        "Đất Xanh vừa ra mắt dự án mới ở Đà Nẵng, view biển đẹp lung linh",
        "Đầu tư BĐS Đất Xanh tiềm năng nhưng cần nghiên cứu kỹ",
        "Marketing Đất Xanh đợt này rầm rộ quá, thấy everywhere",
        "Dự án Đất Xanh Quy Nhơn, view biển đỉnh của đỉnh",
        "Chính sách Đất Xánh khá linh hoạt cho khách hàng",
        "Đất Xanh Corporation đẩy mạnh dự án nghỉ dưỡng",
        "So sánh Đất Xanh vs Vinhomes: Mỗi bên có điểm mạnh riêng",
        "Đất Xanh cần cải thiện quy trình pháp lý hơn",
        "Dự án Đất Xanh gần đây được quan tâm nhiều",
        "Team sales Đất Xanh chuyên nghiệp, support nhiệt tình",
        "Đất Xanh mở rộng thị trường miền Trung",
        "Review trải nghiệm: Tour tham quan dự án Đất Xanh quite good",
        "Đất Xanh hợp tác với các ngân hàng hỗ trợ lãi suất thấp",
        "Chiến dịch marketing Đất Xanh Q1/2026 ấn tượng",
        "Đất Xanh focus vào BĐS nghỉ dưỡng ven biển",
    ],
    'Vinhomes': [
        "Vinhomes Đại World đẹp nhưng giá cháy quá",
        "Dự án Vinhomes luôn hot dù giá cao",
        "Vinhomes Ocean Park - Mỗi ngày một điểm đến nghỉ dưỡng",
        "Vingroup đẩy mạnh Vinhomes ra quốc tế",
        "Review Vinhomes: Chất lượng tốt nhưng giá premium",
        "Vinhomes Smart City ứng dụng công nghệ vào tiện ích",
        "Chiến lược Vinhomes: Tiên phong BĐS thông minh",
        "Vinhomes Safari - Resort 5 sao trong lòng Hà Nội",
        "Dịch vụ Vinhomes luôn được đánh giá cao",
        "Vinhomes mở bán đợt cuối năm, nhiều ưu đãi",
    ],
    'Novaland': [
        "Novaland đẩy mạnh bán hàng online sau Covid",
        "Dự án Novaland Bien Hoa view sông đẹp",
        "Novaland Group tái cơ cấu nợ để ổn định",
        "Review Novaland: Cần xem kỹ pháp lý trước đầu tư",
        "Novaland tập trung phân khúc trung cấp",
        "Novaland Golf Park - Đẳng cấp sân golf",
        "Marketing Novaland thay đổi chiến lược Q1",
        "Novaland cần minh bạch hơn thông tin dự án",
        "Dự án Novaland tiến độ khá tốt",
        "Novaland hợp tác ngân hàng hỗ trợ lãi suất",
    ],
    'Hung Thinh': [
        "Hung Thinh đẩy mạnh bất động sản công nghiệp",
        "Dự án Hưng Thịnh ở TP Thủ Đức đang hot",
        "Hưng Thịnh vs Nam Long: Cuộc đua BĐS TP.HCM",
        "Review Hưng Thịnh: Giá cả phải hơn các đối thủ",
        "Hưng Thịnh Invest phát triển thị trường phía Nam",
        "Marketing Hưng Thịnh khá khiêm tốn so đối thủ",
        "Hưng Thịnh cần tăng cường brand awareness",
        "Dịch vụ Hưng Thịnh khá ok với phân khúc tầm trung",
        "Hưng Thịnh mở rộng quỹ đất dự án mới Q2",
        "Hưng Thịnh focus vào khách hàng thực nhu cầu",
    ],
    'CEN': [
        "CEN Group Marketing đỉnh của đỉnh",
        "CEN Land vs CEN Group: Cùng tập đoàn khác chiến lược",
        "Review CEN: Marketing mạnh nhưng dự án chưa đa dạng",
        "CEN đẩy mạnh content marketing trên social",
        "CEN Group đầu tư mạnh vào công nghệ bán hàng",
        "Dự án CEN tại TP.HCM đang được quan tâm",
        "CEN hợp tác với KOLs BĐS hot trend",
        "CEN Group cần mở rộng quỹ dự án",
        "CEN Land marketing creative rất ấn tượng",
        "CEN tổ chức livestream bán hàng định kỳ",
    ],
}

# Positive/neutral/negative sentiment samples
SENTIMENT_OFFSETS = {
    'positive': 0.5,
    'neutral': 0.0,
    'negative': -0.5,
}

def seed_competitor_data(days_back=30, mentions_per_day=3):
    """Seed competitor mentions into the database."""
    
    # Connect to database
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    
    # Ensure competitor entities exist
    competitors = [
        ('Nam Group', 'competitor', json.dumps(['nam group', 'namgroup', 'nam group resort'])),
        ('Đất Xanh', 'competitor', json.dumps(['đất xanh', 'dat xanh', 'datxanh', 'đất xảnh'])),
        ('Vinhomes', 'competitor', json.dumps(['vinhomes', 'vin pearl', 'vinhomes ocean park'])),
        ('Novaland', 'competitor', json.dumps(['novaland', 'nova land', 'novaland group'])),
        ('Hung Thinh', 'competitor', json.dumps(['hưng thịnh', 'hung thinh', 'hungthinh', 'hưng thịnh invest'])),
        ('CEN', 'competitor', json.dumps(['cen group', 'cengroup', 'cen land', 'cen marketing'])),
    ]
    
    for name, entity_type, keywords in competitors:
        cursor.execute('''
            INSERT OR IGNORE INTO tracked_entities (name, type, keywords, is_active)
            VALUES (?, ?, ?, 1)
        ''', (name, entity_type, keywords))
    
    conn.commit()
    
    # Generate sample mentions
    platforms = ['Facebook', 'TikTok', 'YouTube', 'Instagram', 'Zalo', 'News']
    mention_count = 0
    
    for day_offset in range(days_back):
        date = datetime.now() - timedelta(days=day_offset)
        
        for brand, content_list in COMPETITOR_CONTENT.items():
            # Random number of mentions per day per brand
            daily_mentions = random.randint(1, mentions_per_day + 2)
            
            for _ in range(daily_mentions):
                content = random.choice(content_list)
                platform = random.choice(platforms)
                
                # Random sentiment based on content
                base_sentiment = random.uniform(-0.3, 0.5)
                if any(word in content.lower() for word in ['đẹp', 'tốt', 'hot', 'đỉnh', 'ấn tượng', 'uy tín', 'nhiệt tình', 'tiềm năng']):
                    base_sentiment += 0.4
                elif any(word in content.lower() for word in ['cần', 'hơi', 'khá', 'trung bình']):
                    base_sentiment += 0.0
                elif any(word in content.lower() for word in ['cao', 'kém', 'cần cải thiện', 'minh bạch']):
                    base_sentiment -= 0.2
                
                base_sentiment = max(-1, min(1, base_sentiment))
                
                # Random author
                author = f"user{random.randint(1000, 9999)}"
                
                # Random engagement
                engagement = random.randint(10, 500)
                
                # Insert mention
                cursor.execute('''
                    INSERT INTO mentions 
                    (platform, author, content, sentiment, brand, post_type, engagement, posted_at, collected_at)
                    VALUES (?, ?, ?, ?, ?, 'post', ?, ?, ?)
                ''', (
                    platform,
                    author,
                    content,
                    round(base_sentiment, 3),
                    brand,
                    engagement,
                    date.isoformat(),
                    date.isoformat()
                ))
                mention_count += 1
    
    conn.commit()
    conn.close()
    
    return mention_count


def get_competitor_stats():
    """Get competitor statistics from database."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    
    cursor.execute('''
        SELECT 
            brand,
            COUNT(*) as mentions,
            AVG(sentiment) as avg_sentiment,
            MIN(sentiment) as min_sentiment,
            MAX(sentiment) as max_sentiment,
            SUM(engagement) as total_engagement
        FROM mentions
        WHERE brand IN ('Nam Group', 'Đất Xanh', 'Vinhomes', 'Novaland', 'Hung Thinh', 'CEN')
        GROUP BY brand
        ORDER BY mentions DESC
    ''')
    
    results = [dict(row) for row in cursor.fetchall()]
    conn.close()
    
    return results


if __name__ == '__main__':
    print("🌱 Seeding competitor data...")
    count = seed_competitor_data(days_back=30, mentions_per_day=3)
    print(f"✅ Seeded {count} competitor mentions")
    
    print("\n📊 Competitor statistics:")
    stats = get_competitor_stats()
    for stat in stats:
        print(f"  {stat['brand']}: {stat['mentions']} mentions, avg sentiment: {stat['avg_sentiment']:.2f}")