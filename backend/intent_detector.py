#!/usr/bin/env python3
"""
High-Intent Detection Module for Real Estate Social Listening

This module specializes in detecting high-intent buyer signals from Vietnamese text.
Based on AZV-55 Real Estate Context Pack for Phase 2 NLP optimization.

Intent Categories:
- Transactional: Direct purchase intent (mua, đặt cọc, bảng giá)
- Commercial: Evaluation/Comparison intent (so sánh, đánh giá)
- Local/Niche: Property type interest (nhà phố, đất nền, căn hộ cao cấp)
- Progress/Trust: Project verification intent (tiến độ, uy tín không)
"""

import re
import logging
from typing import Dict, List, Tuple, Optional
from dataclasses import dataclass
from enum import Enum

logger = logging.getLogger(__name__)


class IntentCategory(Enum):
    """Intent categories from AZV-55 Real Estate Context Pack."""
    TRANSACTIONAL = "transactional"  # Direct buying intent
    COMMERCIAL = "commercial"         # Evaluation/comparison
    LOCAL_NICHE = "local_niche"      # Property type interest
    PROGRESS_TRUST = "progress_trust"  # Project verification


@dataclass
class IntentSignal:
    """Detected intent signal with confidence."""
    category: IntentCategory
    keywords_matched: List[str]
    confidence: float
    context: str  # Surrounding text


@dataclass
class IntentAnalysis:
    """Full intent analysis result."""
    transactional: List[str]
    commercial: List[str]
    local_niche: List[str]
    progress_trust: List[str]
    entities: Dict[str, List[str]]  # Detected brands/projects
    intent_score: float  # Overall intent strength (0-1)
    is_high_intent: bool


class RealEstateIntentDetector:
    """
    Detect high-intent buyer signals from Vietnamese real estate text.
    
    Keywords sourced from AZV-55 Real Estate Context Pack:
    https://paperclip.internal/issues/AZV-55#document-real-estate-context-pack
    """
    
    def __init__(self):
        # High-intent keywords for each category
        # Vietnamese real estate specific phrases
        
        # TRANSACTIONAL: Direct purchase/buying intent
        self.transactional_keywords = [
            # Direct purchase phrases
            'mua căn hộ', 'mua nhà', 'mua đất', 'mua biệt thự', 'mua shophouse',
            'mua penthouse', 'mua duplex', 'đặt cọc', 'đặt chỗ', 'đặt mua',
            'bảng giá dự án', 'bảng giá căn hộ', 'bảng giá nhà phố',
            'chính sách thanh toán', 'chính sách ưu đãi', 'chính sách chiết khấu',
            'căn hộ mẫu', 'nhà mẫu', 'showroom', 'tham quan dự án',
            'nhận bàn giao', 'bàn giao nhà', 'hợp đồng mua bán',
            'vay ngân hàng', 'vay mua nhà', 'trả góp', 'thanh toán theo tiến độ',
            'điện thoại tư vấn', 'gặp sale', 'đặt lịch xem dự án',
            # High-intent action verbs
            'cho tôi', 'gửi cho tôi', 'tôi muốn', 'tôi cần', 'liên hệ để',
            'đăng ký nhận', 'nhận bảng giá', 'nhận thông tin',
        ]
        
        # COMMERCIAL: Evaluation/comparison intent
        self.commercial_keywords = [
            'so sánh dự án', 'so sánh với', 'đánh giá dự án', 'review dự án',
            'chủ đầu tư uy tín không', 'có uy tín không', 'developer nào tốt',
            'giá trị đầu tư', 'có nên đầu tư', 'đáng đầu tư không',
            'cho thuê được không', 'cho thuê được bao nhiêu', 'thuê bao nhiêu',
            'pháp lý như thế nào', 'pháp lý có rõ ràng không', 'sổ đỏ đủ không',
            'tiến độ ra sao', 'tiến độ thế nào', 'bao giờ xong',
            'khu vực nào tốt', 'dự án nào tốt hơn', 'cái nào tốt hơn',
            'lợi nhuận bao nhiêu', 'sinh lời không', 'roi như thế nào',
            'đánh giá', 'review', 'feedback', 'đánh giá thực tế',
        ]
        
        # LOCAL_NICHE: Property type specific interest
        self.local_niche_keywords = [
            'nhà phố liền kề', 'nhà phố', 'liền kề', 'nhà liên kế',
            'đất nền sổ đỏ', 'đất nền', 'đất sổ đỏ', 'đất thổ cư',
            'căn hộ cao cấp', 'căn hộ hạng sang', 'căn hộ luxury',
            'biệt thự', 'villa', 'biệt thự vườn', 'biệt thự đơn lập',
            'shophouse', 'kinh doanh', 'mặt bằng kinh doanh',
            'penthouse', 'duplex', 'căn hộ tầng cao',
            'căn hộ view biển', 'căn hộ view hồ', 'căn hộ view sông',
            'căn hộ 1 phòng ngủ', 'căn hộ 2 phòng ngủ', 'căn hộ 3 phòng ngủ',
            'studio', 'căn hộ diện tích lớn', 'căn hộ diện tích nhỏ',
        ]
        
        # PROGRESS_TRUST: Project verification intent
        self.progress_trust_keywords = [
            'tiến độ xây dựng', 'tiến độ dự án', 'tiến độ thi công',
            'hình ảnh thực tế', 'video thực tế', 'quay video thực tế',
            'cập nhật công trường', 'cập nhật tiến độ', 'progress update',
            'đã cọc chưa', 'đã xây đến đâu', 'bao giờ bàn giao',
            'chủ đầu tư nào', 'vốn đầu tư bao nhiêu', 'năm thành lập',
            'dự án đã hoàn thành nào', 'track record', 'lịch sử phát triển',
            'đối tác chiến lược', 'đối tác', 'hợp tác với',
            'ra mắt dự án', 'chính thức ra mắt', 'grand opening',
            'số lượng căn', 'mật độ xây dựng', 'quy mô dự án',
        ]
        
        # Entity patterns for brands/projects
        self.brand_entities = {
            'partners': [
                'Phú Long', 'PHU LONG', 'phulong', 'Phú Long Corporation',
                'Vạn Xuân Group', 'Van Xuan Group', 'Van Xuan', 'Vạn Xuân',
                'Vạn Xuân', 'vanxuan',
                'Nam Group', 'NAM GROUP', 'namgroup',
                'Đất Xanh', 'Dat Xanh', 'DAT XANH', 'Đất Xanh Group',
                'Wyndham', 'Wyndham Hotels', 'Wyndham Garden', 'Wyndham Grand',
                'AZVIDI', 'azvidi', 'COKA', 'COKA CRM',
            ],
            'competitors': [
                'CEN', 'CEN Group', 'cengroup', 'CEN Land',
                'Vinhomes', 'Vinpearl', 'Vingroup',
                'Novaland', 'Nova Land',
                'Hung Thinh', 'Hung Thinh', 'hungthinh',
                'EcoPark', 'Eco Park',
            ],
            'projects': [
                'Mailand Hanoi City', 'Mailand', 'Dragon City', 'Dragon City South Saigon',
                'Happy One Central', 'Thanh Long Bay', 'Gem Sky World',
                'Celesta Heights', 'Celesta',
                'Wyndham Garden Hanoi', 'Wyndham Grand KN Paradise',
                'Wyndham Grand Phu Quoc', 'KN Paradise', 'Cam Ranh',
                'The Infinity', 'Imperial Place', 'Imperial Oasis',
            ]
        }
        
        # Intent boosting patterns (increase intent score)
        self.intent_boosters = [
            r'tôi muốn mua', r'tôi cần mua', r'cho tôi biết giá',
            r'gửi bảng giá', r'liên hệ ngay', r'đăng ký ngay',
            r'cần tư vấn', r'tư vấn miễn phí', r'nhận thông tin',
        ]
        
        # Time-sensitive patterns (higher intent)
        self.time_sensitive_patterns = [
            r'tuần này', r'tháng này', r'trong tháng',
            r'sắp tới', r'ngay bây giờ', r'gấp',
            r'hôm nay', r'ngày mai', r'cuối tuần',
        ]
    
    def detect_intent(self, text: str) -> IntentAnalysis:
        """
        Detect high-intent signals from text.
        
        Args:
            text: Vietnamese text to analyze
            
        Returns:
            IntentAnalysis with all detected intent signals
        """
        text_lower = text.lower()
        
        # Find matched keywords for each category
        transactional = self._find_matches(text_lower, self.transactional_keywords)
        commercial = self._find_matches(text_lower, self.commercial_keywords)
        local_niche = self._find_matches(text_lower, self.local_niche_keywords)
        progress_trust = self._find_matches(text_lower, self.progress_trust_keywords)
        
        # Extract entities
        entities = self._extract_entities(text)
        
        # Calculate intent score
        intent_score = self._calculate_intent_score(
            text_lower, transactional, commercial, local_niche, progress_trust
        )
        
        # Determine if high-intent (score >= 0.5 or has transactional signals)
        is_high_intent = intent_score >= 0.5 or len(transactional) > 0
        
        return IntentAnalysis(
            transactional=transactional,
            commercial=commercial,
            local_niche=local_niche,
            progress_trust=progress_trust,
            entities=entities,
            intent_score=intent_score,
            is_high_intent=is_high_intent
        )
    
    def _find_matches(self, text: str, keywords: List[str]) -> List[str]:
        """Find matched keywords in text."""
        matched = []
        for keyword in keywords:
            if keyword.lower() in text:
                # Avoid duplicate entries (e.g., 'Phú Long' vs 'PHU LONG')
                normalized = keyword.lower()
                if normalized not in [m.lower() for m in matched]:
                    matched.append(keyword)
        return matched
    
    def _extract_entities(self, text: str) -> Dict[str, List[str]]:
        """Extract brand/project entities from text."""
        detected = {}
        text_lower = text.lower()
        
        for entity_type, entities in self.brand_entities.items():
            matched = []
            for entity in entities:
                if entity.lower() in text_lower:
                    # Use original case for entities
                    if entity not in matched:
                        matched.append(entity)
            if matched:
                detected[entity_type] = matched
        
        return detected
    
    def _calculate_intent_score(
        self, 
        text: str, 
        transactional: List[str], 
        commercial: List[str], 
        local_niche: List[str], 
        progress_trust: List[str]
    ) -> float:
        """
        Calculate overall intent score (0-1).
        
        Weighting:
        - Transactional keywords: 0.4 (strongest buying signal)
        - Commercial keywords: 0.25 (evaluation intent)
        - Local/niche keywords: 0.2 (specific interest)
        - Progress/trust keywords: 0.15 (verification intent)
        """
        score = 0.0
        
        # Transactional signals (strongest)
        if transactional:
            score += 0.4 * min(1.0, len(transactional) / 2)
        
        # Commercial evaluation
        if commercial:
            score += 0.25 * min(1.0, len(commercial) / 3)
        
        # Specific property interest
        if local_niche:
            score += 0.2 * min(1.0, len(local_niche) / 2)
        
        # Progress verification
        if progress_trust:
            score += 0.15 * min(1.0, len(progress_trust) / 2)
        
        # Boost for intent-boosting patterns
        for pattern in self.intent_boosters:
            if re.search(pattern, text):
                score += 0.1
                break
        
        # Boost for time-sensitive language
        for pattern in self.time_sensitive_patterns:
            if re.search(pattern, text):
                score += 0.05
                break
        
        # Cap at 1.0
        return min(score, 1.0)
    
    def get_intent_category_scores(self, text: str) -> Dict[str, float]:
        """
        Get intent scores by category.
        
        Returns dict with scores for each intent category.
        """
        text_lower = text.lower()
        
        scores = {
            'transactional': 0.0,
            'commercial': 0.0,
            'local_niche': 0.0,
            'progress_trust': 0.0
        }
        
        transactional = self._find_matches(text_lower, self.transactional_keywords)
        commercial = self._find_matches(text_lower, self.commercial_keywords)
        local_niche = self._find_matches(text_lower, self.local_niche_keywords)
        progress_trust = self._find_matches(text_lower, self.progress_trust_keywords)
        
        if transactional:
            scores['transactional'] = min(1.0, len(transactional) / 2)
        if commercial:
            scores['commercial'] = min(1.0, len(commercial) / 3)
        if local_niche:
            scores['local_niche'] = min(1.0, len(local_niche) / 2)
        if progress_trust:
            scores['progress_trust'] = min(1.0, len(progress_trust) / 2)
        
        return scores


# Singleton instance
_intent_detector_instance = None


def get_intent_detector() -> RealEstateIntentDetector:
    """Get or create singleton intent detector instance."""
    global _intent_detector_instance
    if _intent_detector_instance is None:
        _intent_detector_instance = RealEstateIntentDetector()
    return _intent_detector_instance


def detect_intent(text: str) -> Dict:
    """
    Detect high-intent signals from text.
    
    Wrapper function for easy API integration.
    
    Returns dict with intent analysis results.
    """
    detector = get_intent_detector()
    result = detector.detect_intent(text)
    return {
        'transactional': result.transactional,
        'commercial': result.commercial,
        'local_niche': result.local_niche,
        'progress_trust': result.progress_trust,
        'entities': result.entities,
        'intent_score': round(result.intent_score, 3),
        'is_high_intent': result.is_high_intent,
        'intent_scores': detector.get_intent_category_scores(text)
    }


if __name__ == '__main__':
    # Test intent detection
    test_texts = [
        "Tôi muốn mua căn hộ Phú Long, gửi bảng giá cho tôi",
        "So sánh dự án Nam Group với Vạn Xuân Group xem cái nào tốt hơn",
        "Chủ đầu tư Mailand Hanoi City uy tín không?",
        "Tiến độ xây dựng Gem Sky World thế nào rồi?",
        "Nhà phố liền kề và đất nền sổ đỏ cái nào nên đầu tư?",
        "Cần bảng giá và chính sách thanh toán dự án Celesta Heights gấp",
        "Dự án đẹp, view yên bình",  # Low intent
        "Căn hộ 2 phòng ngủ giá rẻ cần bán",  # Transactional
    ]
    
    detector = RealEstateIntentDetector()
    
    print("=" * 70)
    print("High-Intent Detection Test (AZV-55 Real Estate Context)")  
    print("=" * 70)
    
    for text in test_texts:
        result = detector.detect_intent(text)
        print(f"\n📝 Text: {text}")
        print(f"   Intent Score: {result.intent_score:.2f} {'🔥' if result.is_high_intent else ''}")
        print(f"   High Intent: {'YES' if result.is_high_intent else 'NO'}")
        if result.transactional:
            print(f"   Transactional: {result.transactional}")
        if result.commercial:
            print(f"   Commercial: {result.commercial}")
        if result.entities:
            print(f"   Entities: {result.entities}")