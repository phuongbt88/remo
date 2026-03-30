#!/usr/bin/env python3
"""
AI-Assisted Response Generator for Social Listening Dashboard

Generates contextual response suggestions for community managers to engage
with leads and customers. Leverages the NLP model for tone and context.

Features:
- Context-aware response templates
- Intent-based response generation
- Brand voice consistency
- Multi-platform support (Facebook, Zalo, TikTok, YouTube)
- Vietnamese language optimized for real estate
"""

import re
import logging
from typing import Dict, List, Optional, Tuple
from dataclasses import dataclass
from enum import Enum
import json

# Import intent detection and sentiment analysis
from sentiment_ai import analyze_sentiment_full, get_analyzer
from intent_detector import detect_intent, get_intent_detector

logger = logging.getLogger(__name__)


class ResponseTone(Enum):
    """Response tone options."""
    PROFESSIONAL = "professional"
    FRIENDLY = "friendly"
    EMPATHETIC = "empathetic"
    ENTHUSIASTIC = "enthusiastic"
    NEUTRAL = "neutral"


class ResponseCategory(Enum):
    """Response categories based on context."""
    INQUIRY = "inquiry"           # Customer asking about products/services
    COMPLAINT = "complaint"       # Negative feedback/issue
    PRAISE = "praise"             # Positive feedback
    COMPARISON = "comparison"      # Comparing products/projects
    PROGRESS_CHECK = "progress"   # Asking about project progress
    COMMERICAL = "commercial"     # Commercial/buying intent
    GENERAL = "general"           # General mention/comment


@dataclass
class ResponseContext:
    """Context extracted from mention for response generation."""
    sentiment_score: float
    sentiment_label: str
    sarcasm_detected: bool
    intent_category: str
    intent_score: float
    is_high_intent: bool
    detected_entities: Dict[str, List[str]]
    aspects: Dict[str, float]
    platform: str
    category: ResponseCategory
    suggested_tone: ResponseTone


@dataclass
class ResponseSuggestion:
    """Generated response suggestion."""
    text: str
    tone: ResponseTone
    category: ResponseCategory
    confidence: float
    context_summary: str
    variables: Dict[str, str]  # Variables to fill in


class ResponseTemplateLibrary:
    """Library of response templates for different scenarios."""
    
    def __init__(self):
        # Brand voice and signature
        self.brand_name = "AZVIDI"
        self.signature_friendly = "\n\nTrân trọng,\nĐội ngũ AZVIDI 💼"
        self.signature_formal = "\n\nTrân trọng,\nAZVIDI Team"
        
        # Response templates organized by category and sentiment
        self.templates = {
            # INQUIRY responses - for questions about products/services
            ResponseCategory.INQUIRY: {
                ResponseTone.FRIENDLY: [
                    "Chào bạn! 😊 Cảm ơn bạn đã quan tâm đến {project}. Để mình hỗ trợ tốt hơn, bạn có thể cho mình biết:\n\n• Bạn quan tâm đến loại căn hộ nào? (1PN, 2PN, 3PN)\n• Ngân sách dự kiến của bạn?\n\nMình sẽ gửi thông tin chi tiết và chính sách ưu đãi mới nhất cho bạn nhé! 📋",
                    "Chào bạn! 🏠 {project} đang có nhiều căn đẹp với view tuyệt vời. Mình có thể gửi cho bạn:\n\n✅ Bảng giá cập nhật mới nhất\n✅ Chính sách thanh toán linh hoạt\n✅ Ưu đãi đặc biệt tháng này\n\nBạn nhắn số điện thoại để được tư vấn chi tiết nhé! 📞",
                    "Chào bạn! 😊 Cảm ơn bạn đã nhắn tin đến AZVIDI. Về {topic}, mình xin chia sẻ như sau:\n\n{information}\n\nBạn cần thêm thông tin gì, cứ hỏi mình nhé! 🙏",
                ],
                ResponseTone.PROFESSIONAL: [
                    "Chào bạn, cảm ơn bạn đã quan tâm đến {project}.\n\nĐể được tư vấn chi tiết về:\n• Bảng giá và chính sách thanh toán\n• Tiến độ xây dựng\n• Pháp lý dự án\n\nVui lòng để lại số điện thoại, đội ngũ tư vấn sẽ liên hệ trong 24h. Trân trọng.",
                    "Chào bạn, AZVIDI cảm ơn bạn đã quan tâm đến dự án {project}.\n\nMình đã nhận được yêu cầu về {topic}. Để hỗ trợ tốt nhất, vui lòng cung cấp:\n1. Loại căn hộ quan tâm\n2. Nhu cầu (đầu tư/nghỉ dưỡng/sống)\n\nĐội ngũ sẽ liên hệ tư vấn chi tiết. Xin cảm ơn.",
                ],
                ResponseTone.ENTHUSIASTIC: [
                    "Chào bạn! 🎉 Tuyệt vời khi thấy bạn quan tâm {project}!\n\nDự án đang rất HOT với ưu đãi đặc biệt:\n🔥 Chiết khấu lên đến {discount}%\n🎁 Voucher nội thất {voucher}triệu\n📅 Thanh toán kéo dài {payment}số\n\nĐăng ký ngay để giữ căn đẹp nhất bạn nhé! 📝",
                    "Chào bạn! 🌟 Cảm ơn bạn đã quan tâm!\n\n{project} chính là lựa chọn hoàn hảo với:\n✨ Vị trí đắc địa\n✨ Tiện ích đẳng cấp\n✨ Tiềm năng tăng giá cao\n\nBạn để lại SĐT, bên mình tư vấn A-Z cho bạn nhé! 💪",
                ],
            },
            
            # COMPLAINT responses - for negative feedback
            ResponseCategory.COMPLAINT: {
                ResponseTone.EMPATHETIC: [
                    "Chào bạn, rất tiếc khi nghe về trải nghiệm chưa tốt của bạn tại {brand}. 😔\n\nAZVIDI rất mong được lắng nghe và giải quyết vấn đề của bạn. Bạn có thể chia sẻ thêm chi tiết qua:\n📞 Hotline: {hotline}\n📧 Email: {email}\n\nĐội ngũ sẽ liên hệ hỗ trợ bạn trong 24h. Trân trọng.",
                    "Chào bạn, AZVIDI thành thật xin lỗi vì sự bất tiện bạn gặp phải.\n\nMình đã ghi nhận phản ánh của bạn về {issue}. Đội ngũ CSKH sẽ:\n• Kiểm tra và xử lý ngay\n• Cập nhật kết quả cho bạn\n• Đền bù nếu có thiệt hại\n\nMong bạn thông cảm và cho AZVIDI cơ hội phục vụ lại. 🙏",
                ],
                ResponseTone.PROFESSIONAL: [
                    "Chào bạn, AZVIDI xin nhận phản hồi của bạn về {issue}.\n\nChúng tôi cam kết:\n1. Điều tra sự việc trong 48h\n2. Phản hồi kết quả cho bạn\n3. Xử lý theo quy định công ty\n\nQuý khách vui lòng cung cấp thông tin liên hệ để được hỗ trợ. Xin cảm ơn.",
                ],
            },
            
            # PRAISE responses - for positive feedback
            ResponseCategory.PRAISE: {
                ResponseTone.FRIENDLY: [
                    "Cảm ơn bạn đã dành thời gian chia sẻ! 😊 Rất vui khi nhận được phản hồi tích cực từ bạn về {project}.\n\nĐội ngũ AZVIDI luôn nỗ lực mang đến trải nghiệm tốt nhất. Nếu bạn cần hỗ trợ thêm, đừng ngần ngại liên hệ nhé!\n\nChúc bạn và gia đình nhiều sức khỏe! 🌸",
                    "Wow! Cảm ơn bạn nhiều nè! 🎉 Rất vui khi bạn hài lòng với {project}.\n\nNếu có bạn bè người thân quan tâm BĐS, bạn cứ giới thiệu bên mình nhé. AZVIDI luôn sẵn sàng hỗ trợ!\n\nCảm ơn bạn một lần nữa! ❤️",
                ],
                ResponseTone.PROFESSIONAL: [
                    "Chào bạn, AZVIDI chân thành cảm ơn phản hồi tích cực của bạn về {project}.\n\nÝ kiến của bạn là động lực để chúng tôi hoàn thiện dịch vụ ngày càng tốt hơn.\n\nTrân trọng,\nĐội ngũ AZVIDI",
                ],
            },
            
            # COMPARISON responses - for comparing projects
            ResponseCategory.COMPARISON: {
                ResponseTone.FRIENDLY: [
                    "Chào bạn! 😊 Câu hỏi hay đó! Để mình so sánh giúp bạn:\n\n📊 **{project1}**\n• Vị trí: {location1}\n• Giá: {price1}\n• Tiện ích: {amenities1}\n\n📊 **{project2}**\n• Vị trí: {location2}\n• Giá: {price2}\n• Tiện ích: {amenities2}\n\nMỗi dự án phù hợp nhu cầu khác nhau. Bạn nhắn SĐT, mình set lịch tham quan và tư vấn chi tiết cho bạn nhé! 📋",
                    "Chào bạn! So sánh dự án là cách tốt để đưa ra quyết định đúng đắn. 👍\n\nĐể mình phân tích giúp bạn:\n\n{comparison}\n\nTùy vào ngân sách và mục đích (đầu tư/sống), mỗi dự án có ưu điểm riêng. Bạn liên hệ hotline để được tư vấn A-Z nhé! 📞",
                ],
                ResponseTone.PROFESSIONAL: [
                    "Chào bạn, cảm ơn câu hỏi về việc so sánh các dự án.\n\nAZVIDI hiện đang phân phối nhiều dự án với đặc điểm khác nhau. Để so sánh khách quan:\n\n{comparison}\n\nĐề xuất bạn đặt lịch tham quan thực tế để có cái nhìn trực quan. Đội ngũ sẵn sàng hỗ trợ.",
                ],
            },
            
            # PROGRESS_CHECK responses - for asking about project progress
            ResponseCategory.PROGRESS_CHECK: {
                ResponseTone.FRIENDLY: [
                    "Chào bạn! 😊 Cảm ơn bạn quan tâm tiến độ {project}.\n\n📸 Tình hình hiện tại:\n• {progress_update}\n• {next_milestone}\n\nMình có hình ảnh/video mới nhất, bạn để lại SĐT để mình gửi nhé! 📱",
                    "Chào bạn! 🏗️ Tiến độ {project} đang rất tốt:\n\n✅ {completed}\n🚧 {in_progress}\n📅 Dự kiến bàn giao: {handover_date}\n\nCần hình ảnh thực tế mình gửi ngay cho bạn. Bạn nhắn Zalo nhé! 📲",
                ],
                ResponseTone.PROFESSIONAL: [
                    "Chào bạn, cảm ơn bạn đã theo dõi tiến độ {project}.\n\nCập nhật mới nhất ({date}):\n{progress_details}\n\nQuý khách có thể đăng ký tham quan công trường để kiểm chứng trực tiếp. Xin cảm ơn.",
                ],
            },
            
            # COMMERCIAL responses - for high buying intent
            ResponseCategory.COMMERICAL: {
                ResponseTone.ENTHUSIASTIC: [
                    "Chào bạn! 🔥 Cảm ơn bạn đã quan tâm!\n\n{project} hiện đang có căn đẹp với ưu đãi cực tốt:\n\n🎁 Chiết khấu: {discount}%\n🎁 Voucher: {voucher}\n🎁 Thanh toán: {payment_terms}\n\n🔥 Số lượng căn đẹp hạn chế! Bạn để lại SĐT ngay để giữ căn nhé! 📞",
                ],
                ResponseTone.FRIENDLY: [
                    "Chào bạn! 😊 Cảm ơn bạn quan tâm đến việc đầu tư tại {project}.\n\nĐể tư vấn phù hợp nhu cầu, bạn cho mình biết:\n1. Mục đích: (đầu tư/nghỉ dưỡng/sống)\n2. Ngân sách dự kiến\n3. Loại căn quan tâm\n\nMình sẽ gửi bảng giá và chính sách tốt nhất cho bạn! 📋",
                ],
                ResponseTone.PROFESSIONAL: [
                    "Chào bạn, AZVIDI cảm ơn sự quan tâm của bạn đến {project}.\n\nĐể được tư vấn về:\n• Bảng giá và chính sách bán hàng\n• Pháp lý và tiến độ\n• Tiềm năng đầu tư\n\nVui lòng cung cấp thông tin liên hệ để đội ngũ tư vấn liên hệ trong 24h. Trân trọng.",
                ],
            },
            
            # GENERAL responses - for general mentions
            ResponseCategory.GENERAL: {
                ResponseTone.FRIENDLY: [
                    "Chào bạn! 😊 Cảm ơn bạn đã nhắc đến {brand}. AZVIDI luôn sẵn sàng hỗ trợ bạn mọi thắc mắc về bất động sản.\n\nBạn cần tư vấn gì cứ nhắn nhé! 🙏",
                    "Chào bạn! 🏠 AZVIDI cảm ơn bạn đã quan tâm. Nếu cần thông tin về dự án, bảng giá, hay chính sách, cứ nhắn cho team nhé!\n\nSẵn sàng hỗ trợ bạn 24/7! 💪",
                ],
                ResponseTone.NEUTRAL: [
                    "Cảm ơn bạn đã quan tâm đến {brand}. Nếu cần hỗ trợ, vui lòng liên hệ hotline hoặc nhắn tin để được tư vấn.",
                ],
            },
        }
        
        # Follow-up templates
        self.follow_up_templates = {
            "no_response": "Dạ, nếu bạn cần thêm thông tin gì cứ nhắn tin hoặc gọi hotline {hotline} nhé. AZVIDI luôn sẵn sàng hỗ trợ bạn! 😊",
            "contact_request": "Dạ, bạn để lại số điện thoại nhé. Đội ngũ tư vấn sẽ liên hệ bạn trong thời gian sớm nhất! 📞",
            "appointment": "Dạ, bạn muốn đặt lịch tham quan dự án đúng không? Cho mình biết ngày giờ phù hợp, mình sẽ set lịch cho bạn. 📅",
        }
        
        # Project information database (would be dynamic in production)
        self.project_info = {
            "Phú Long": {
                "hotline": "1900 xxxx",
                "discount": "5-8",
                "payment_terms": "10 đợt trong 24 tháng",
                "projects": ["Dragon City", "Happy One Central", "Gem Sky World"]
            },
            "Vạn Xuân Group": {
                "hotline": "1900 yyyy",
                "discount": "3-7",
                "payment_terms": "8 đợt trong 20 tháng",
                "projects": ["Thanh Long Bay", "Celesta Heights"]
            },
            "Nam Group": {
                "hotline": "1900 zzzz",
                "discount": "7-10",
                "payment_terms": "12 đợt trong 30 tháng",
                "projects": ["The Infinity", "Imperial Oasis"]
            },
            "Wyndham": {
                "hotline": "1800 wwww",
                "discount": "6-9",
                "payment_terms": "8 đợt trong 24 tháng",
                "projects": ["Wyndham Garden Hanoi", "Wyndham Grand Phu Quoc", "Wyndham Grand KN Paradise"]
            },
            "Đất Xanh": {
                "hotline": "1900 dddd",
                "discount": "5-7",
                "payment_terms": "10 đợt trong 24 tháng",
                "projects": ["Mailand Hanoi City"]
            },
        }
        
        # Default brand info
        self.default_brand = {
            "hotline": "0901 234 567",
            "email": "support@azvidi.com",
            "website": "azvidi.com"
        }
    
    def get_project_info(self, project_name: str) -> Dict:
        """Get project information by name."""
        project_lower = project_name.lower().strip()
        
        # Check each brand's projects
        for brand, info in self.project_info.items():
            if project_lower in [p.lower() for p in info.get("projects", [])]:
                return {
                    "brand": brand,
                    "project": project_name,
                    **info
                }
            if brand.lower() in project_lower:
                return {
                    "brand": brand,
                    "project": project_name,
                    **info
                }
        
        # Check if brand name is in the project name
        for brand, info in self.project_info.items():
            if brand.lower() in project_lower:
                return {
                    "brand": brand,
                    "project": project_name,
                    **info
                }
        
        return None


class AIResponseGenerator:
    """
    AI-Assisted Response Generator.
    
    Uses sentiment analysis and intent detection to generate
    contextual response suggestions for community managers.
    """
    
    def __init__(self):
        self.template_lib = ResponseTemplateLibrary()
        self.sentiment_analyzer = get_analyzer()
        self.intent_detector = get_intent_detector()
    
    def analyze_context(self, mention_text: str, platform: str = "facebook") -> ResponseContext:
        """
        Analyze the context of a mention for response generation.
        
        Args:
            mention_text: The text content of the mention
            platform: Social media platform (facebook, zalo, tiktok, youtube)
            
        Returns:
            ResponseContext with all analysis components
        """
        # Get full sentiment analysis
        sentiment_result = analyze_sentiment_full(mention_text)
        
        # Get intent analysis
        intent_result = detect_intent(mention_text)
        
        # Determine response category
        category = self._determine_category(sentiment_result, intent_result, mention_text)
        
        # Determine suggested tone
        tone = self._determine_tone(category, sentiment_result, intent_result)
        
        # Extract entities
        entities = sentiment_result.get('entities', {})
        if not entities:
            entities = intent_result.get('entities', {})
        
        return ResponseContext(
            sentiment_score=sentiment_result.get('score', 0),
            sentiment_label=sentiment_result.get('label', 'neutral'),
            sarcasm_detected=sentiment_result.get('sarcasm_detected', False),
            intent_category=self._get_primary_intent_category(intent_result),
            intent_score=intent_result.get('intent_score', 0),
            is_high_intent=intent_result.get('is_high_intent', False),
            detected_entities=entities,
            aspects=sentiment_result.get('aspects', {}),
            platform=platform,
            category=category,
            suggested_tone=tone
        )
    
    def _determine_category(
        self, 
        sentiment_result: Dict, 
        intent_result: Dict, 
        text: str
    ) -> ResponseCategory:
        """Determine the response category based on analysis."""
        text_lower = text.lower()
        
        # Check for high-intent commercial signals first
        if intent_result.get('is_high_intent') or intent_result.get('transactional'):
            return ResponseCategory.COMMERICAL
        
        # Check for complaints/negative sentiment
        if sentiment_result.get('label') == 'negative' or sentiment_result.get('score', 0) < -0.3:
            # Complaint indicators
            complaint_keywords = ['lừa', 'scam', 'tệ', 'thất vọng', 'khiếu nại', 'tranh chấp', 
                                 'pháp lý', 'báo động', 'chậm', 'chưa', 'không']
            if any(kw in text_lower for kw in complaint_keywords):
                return ResponseCategory.COMPLAINT
        
        # Check for praise/positive sentiment
        if sentiment_result.get('label') == 'positive' and sentiment_result.get('score', 0) > 0.4:
            praise_keywords = ['tuyệt', 'đẹp', 'hay', 'cảm ơn', 'hài lòng', 'uy tín', 'tốt']
            if any(kw in text_lower for kw in praise_keywords):
                return ResponseCategory.PRAISE
        
        # Check for comparison
        comparison_keywords = ['so sánh', 'khác nhau', 'nào tốt', 'nào hơn', 'vs', 'versus', 'hay']
        if any(kw in text_lower for kw in comparison_keywords):
            return ResponseCategory.COMPARISON
        
        # Check for progress check
        progress_keywords = ['tiến độ', 'xây dựng', 'hoàn thành', 'bao giờ', 'khi nào', 
                            'cập nhật', 'hình ảnh', 'thực tế']
        if any(kw in text_lower for kw in progress_keywords):
            return ResponseCategory.PROGRESS_CHECK
        
        # Check for inquiry
        inquiry_keywords = ['bao nhiêu', 'giá', 'như thế nào', 'có', 'ở đâu', 'sao', 
                           'liên hệ', 'tư vấn', 'mua', 'thông tin']
        if any(kw in text_lower for kw in inquiry_keywords) or '?' in text:
            return ResponseCategory.INQUIRY
        
        return ResponseCategory.GENERAL
    
    def _determine_tone(
        self, 
        category: ResponseCategory, 
        sentiment_result: Dict, 
        intent_result: Dict
    ) -> ResponseTone:
        """Determine the suggested response tone."""
        # Category-based tone mapping
        category_tones = {
            ResponseCategory.COMPLAINT: ResponseTone.EMPATHETIC,
            ResponseCategory.PRAISE: ResponseTone.FRIENDLY,
            ResponseCategory.COMPARISON: ResponseTone.FRIENDLY,
            ResponseCategory.PROGRESS_CHECK: ResponseTone.FRIENDLY,
            ResponseCategory.COMMERICAL: ResponseTone.ENTHUSIASTIC,
            ResponseCategory.INQUIRY: ResponseTone.FRIENDLY,
            ResponseCategory.GENERAL: ResponseTone.NEUTRAL,
        }
        
        base_tone = category_tones.get(category, ResponseTone.FRIENDLY)
        
        # Adjust tone based on sentiment
        score = sentiment_result.get('score', 0)
        
        # For very negative sentiment, use empathetic tone
        if score < -0.5:
            return ResponseTone.EMPATHETIC
        
        # For very high-intent, use enthusiastic tone
        if intent_result.get('is_high_intent') and intent_result.get('intent_score', 0) > 0.7:
            return ResponseTone.ENTHUSIASTIC
        
        return base_tone
    
    def _get_primary_intent_category(self, intent_result: Dict) -> str:
        """Get the primary intent category from analysis."""
        categories = ['transactional', 'commercial', 'local_niche', 'progress_trust']
        
        for cat in categories:
            if intent_result.get(cat):
                return cat
        
        return 'general'
    
    def generate_response(
        self, 
        mention_text: str, 
        platform: str = "facebook",
        custom_tone: Optional[ResponseTone] = None,
        custom_category: Optional[ResponseCategory] = None
    ) -> List[ResponseSuggestion]:
        """
        Generate response suggestions for a mention.
        
        Args:
            mention_text: The text content of the mention
            platform: Social media platform
            custom_tone: Override the suggested tone
            custom_category: Override the detected category
            
        Returns:
            List of ResponseSuggestion objects
        """
        # Analyze context
        context = self.analyze_context(mention_text, platform)
        
        # Use custom tone/category if provided
        tone = custom_tone or context.suggested_tone
        category = custom_category or context.category
        
        # Get templates for this category
        templates = self.template_lib.templates.get(category, {})
        template_list = templates.get(tone, templates.get(ResponseTone.FRIENDLY, []))
        
        if not template_list:
            # Fallback to general templates
            templates = self.template_lib.templates.get(ResponseCategory.GENERAL, {})
            template_list = templates.get(ResponseTone.FRIENDLY, [])
        
        suggestions = []
        
        for i, template in enumerate(template_list[:3]):  # Max 3 suggestions
            # Fill in variables
            filled_template, variables = self._fill_template(
                template, 
                context, 
                mention_text
            )
            
            # Calculate confidence based on context match
            confidence = self._calculate_confidence(context, category, tone)
            
            # Generate context summary
            context_summary = self._generate_context_summary(context)
            
            suggestions.append(ResponseSuggestion(
                text=filled_template,
                tone=tone,
                category=category,
                confidence=confidence,
                context_summary=context_summary,
                variables=variables
            ))
        
        return suggestions
    
    def _fill_template(
        self, 
        template: str, 
        context: ResponseContext, 
        original_text: str
    ) -> Tuple[str, Dict[str, str]]:
        """Fill template variables with context information."""
        variables = {}
        
        # Get brand/project from entities
        entities = context.detected_entities
        brand = None
        project = None
        
        if entities.get('partners'):
            brand = entities['partners'][0]
        if entities.get('projects'):
            project = entities['projects'][0]
        
        # Get project info
        project_info = None
        if project:
            project_info = self.template_lib.get_project_info(project)
        elif brand:
            project_info = self.template_lib.get_project_info(brand)
        
        # Fill brand
        if '{brand}' in template:
            brand_name = brand or 'AZVIDI'
            template = template.replace('{brand}', brand_name)
            variables['brand'] = brand_name
        
        # Fill project
        if '{project}' in template:
            project_name = project or 'dự án'
            template = template.replace('{project}', project_name)
            variables['project'] = project_name
        
        # Fill discount
        if '{discount}' in template:
            discount = project_info.get('discount', '5-10') if project_info else '5-10'
            template = template.replace('{discount}', discount)
            variables['discount'] = discount
        
        # Fill payment terms
        if '{payment_terms}' in template:
            terms = project_info.get('payment_terms', 'linh hoạt') if project_info else 'linh hoạt'
            template = template.replace('{payment_terms}', terms)
            variables['payment_terms'] = terms
        
        # Fill voucher (placeholder)
        if '{voucher}' in template:
            voucher = '50'
            template = template.replace('{voucher}', voucher)
            variables['voucher'] = voucher
        
        # Fill hotline
        if '{hotline}' in template:
            hotline = project_info.get('hotline', self.template_lib.default_brand['hotline']) if project_info else self.template_lib.default_brand['hotline']
            template = template.replace('{hotline}', hotline)
            variables['hotline'] = hotline
        
        # Fill email
        if '{email}' in template:
            email = self.template_lib.default_brand['email']
            template = template.replace('{email}', email)
            variables['email'] = email
        
        # Fill topic (placeholder based on context)
        if '{topic}' in template:
            topic = self._infer_topic(context, original_text)
            template = template.replace('{topic}', topic)
            variables['topic'] = topic
        
        # Fill information (placeholder based on context)
        if '{information}' in template:
            information = self._generate_information(context)
            template = template.replace('{information}', information)
            variables['information'] = information
        
        return template, variables
    
    def _infer_topic(self, context: ResponseContext, original_text: str) -> str:
        """Infer the topic of inquiry from context."""
        text_lower = original_text.lower()
        
        if context.intent_category == 'transactional':
            return "việc mua căn hộ/dự án"
        elif context.intent_category == 'commercial':
            return "đánh giá và so sánh dự án"
        elif any(kw in text_lower for kw in ['giá', 'bảng giá']):
            return "bảng giá"
        elif any(kw in text_lower for kw in ['tiến độ', 'xây dựng']):
            return "tiến độ dự án"
        elif any(kw in text_lower for kw in ['pháp lý', 'sổ']):
            return "pháp lý"
        elif any(kw in text_lower for kw in ['tiện ích', 'hồ bơi', 'gym']):
            return "tiện ích"
        else:
            return "dự án"
    
    def _generate_information(self, context: ResponseContext) -> str:
        """Generate information snippet based on context."""
        aspects = context.aspects
        
        if not aspects:
            return "Thông tin chi tiết về dự án sẽ được tư vấn viên cung cấp qua điện thoại."
        
        info_parts = []
        for aspect, score in aspects.items():
            if score > 0.3:
                info_parts.append(f"✅ {aspect.title()}: được đánh giá tốt")
            elif score < -0.3:
                info_parts.append(f"⚠️ {aspect.title()}: cần xem xét kỹ")
        
        if info_parts:
            return "\n".join(info_parts)
        
        return "Đội ngũ tư vấn sẽ cung cấp thông tin chi tiết."
    
    def _calculate_confidence(
        self, 
        context: ResponseContext, 
        category: ResponseCategory, 
        tone: ResponseTone
    ) -> float:
        """Calculate confidence score for the response."""
        base_confidence = 0.7
        
        # Boost for high-intent detection
        if context.is_high_intent:
            base_confidence += 0.15
        
        # Boost for clear sentiment
        if abs(context.sentiment_score) > 0.5:
            base_confidence += 0.1
        
        # Boost for entity detection
        if context.detected_entities:
            base_confidence += 0.05 * len(context.detected_entities)
        
        # Reduce for sarcasm (less certain)
        if context.sarcasm_detected:
            base_confidence -= 0.15
        
        return min(base_confidence, 1.0)
    
    def _generate_context_summary(self, context: ResponseContext) -> str:
        """Generate a summary of the context for the community manager."""
        parts = []
        
        # Sentiment
        sentiment_emoji = {
            'positive': '😊',
            'neutral': '😐',
            'negative': '😟'
        }
        parts.append(f"Sentiment: {context.sentiment_label.title()} {sentiment_emoji.get(context.sentiment_label, '')} ({context.sentiment_score:.2f})")
        
        # Intent
        if context.is_high_intent:
            parts.append(f"Intent: 🔥 High ({context.intent_score:.0%}) - {context.intent_category}")
        else:
            parts.append(f"Intent: {context.intent_category} ({context.intent_score:.0%})")
        
        # Entities
        if context.detected_entities:
            entity_str = ", ".join([f"{k}: {v[0]}" for k, v in context.detected_entities.items()])
            parts.append(f"Entities: {entity_str}")
        
        # Sarcasm warning
        if context.sarcasm_detected:
            parts.append("⚠️ Sarcasm detected - respond carefully")
        
        return " | ".join(parts)
    
    def generate_follow_up(self, context: ResponseContext) -> str:
        """Generate follow-up response if needed."""
        # Check if conversation needs follow-up
        if context.category == ResponseCategory.COMPLAINT:
            return self.template_lib.follow_up_templates.get("contact_request", "")
        elif context.is_high_intent:
            return self.template_lib.follow_up_templates.get("appointment", "")
        else:
            return self.template_lib.follow_up_templates.get("no_response", "")


# Singleton instance
_response_generator_instance = None


def get_response_generator() -> AIResponseGenerator:
    """Get or create singleton response generator instance."""
    global _response_generator_instance
    if _response_generator_instance is None:
        _response_generator_instance = AIResponseGenerator()
    return _response_generator_instance


def generate_responses(
    text: str, 
    platform: str = "facebook",
    tone: Optional[str] = None,
    category: Optional[str] = None
) -> Dict:
    """
    Generate AI-assisted responses for a mention.
    
    Main API function for response generation.
    
    Args:
        text: Mention text to analyze
        platform: Social media platform
        tone: Optional tone override (professional, friendly, empathetic, enthusiastic, neutral)
        category: Optional category override (inquiry, complaint, praise, comparison, progress, commercial, general)
    
    Returns:
        Dict with response suggestions and context analysis
    """
    generator = get_response_generator()
    
    # Convert tone string to enum
    tone_enum = None
    if tone:
        tone_map = {
            'professional': ResponseTone.PROFESSIONAL,
            'friendly': ResponseTone.FRIENDLY,
            'empathetic': ResponseTone.EMPATHETIC,
            'enthusiastic': ResponseTone.ENTHUSIASTIC,
            'neutral': ResponseTone.NEUTRAL,
        }
        tone_enum = tone_map.get(tone.lower())
    
    # Convert category string to enum
    category_enum = None
    if category:
        cat_map = {
            'inquiry': ResponseCategory.INQUIRY,
            'complaint': ResponseCategory.COMPLAINT,
            'praise': ResponseCategory.PRAISE,
            'comparison': ResponseCategory.COMPARISON,
            'progress': ResponseCategory.PROGRESS_CHECK,
            'commercial': ResponseCategory.COMMERICAL,
            'general': ResponseCategory.GENERAL,
        }
        category_enum = cat_map.get(category.lower())
    
    # Generate responses
    suggestions = generator.generate_response(text, platform, tone_enum, category_enum)
    
    # Get context
    context = generator.analyze_context(text, platform)
    
    # Generate follow-up
    follow_up = generator.generate_follow_up(context)
    
    return {
        'suggestions': [
            {
                'id': i,
                'text': s.text,
                'tone': s.tone.value,
                'category': s.category.value,
                'confidence': s.confidence,
                'variables': s.variables
            }
            for i, s in enumerate(suggestions)
        ],
        'context': {
            'sentiment_score': context.sentiment_score,
            'sentiment_label': context.sentiment_label,
            'sarcasm_detected': context.sarcasm_detected,
            'intent_category': context.intent_category,
            'intent_score': context.intent_score,
            'is_high_intent': context.is_high_intent,
            'entities': context.detected_entities,
            'aspects': context.aspects,
            'suggested_tone': context.suggested_tone.value,
            'suggested_category': context.category.value,
            'platform': context.platform,
            'context_summary': generator._generate_context_summary(context)
        },
        'follow_up': follow_up,
        'tone_options': [t.value for t in ResponseTone],
        'category_options': [c.value for c in ResponseCategory]
    }


def analyze_mention_context(text: str, platform: str = "facebook") -> Dict:
    """
    Analyze mention context without generating responses.
    
    Returns full context analysis for display purposes.
    """
    generator = get_response_generator()
    context = generator.analyze_context(text, platform)
    
    return {
        'sentiment': {
            'score': context.sentiment_score,
            'label': context.sentiment_label,
            'sarcasm_detected': context.sarcasm_detected
        },
        'intent': {
            'category': context.intent_category,
            'score': context.intent_score,
            'is_high_intent': context.is_high_intent
        },
        'entities': context.detected_entities,
        'aspects': context.aspects,
        'suggested_response': {
            'tone': context.suggested_tone.value,
            'category': context.category.value
        },
        'context_summary': generator._generate_context_summary(context)
    }


if __name__ == '__main__':
    # Test the response generator
    test_mentions = [
        "Tôi muốn mua căn hộ Phú Long, bảng giá dự án gửi cho tôi",
        "Dự án này lừa đảo, mất tiền rồi, thất vọng quá!",
        "Tuyệt vời! Dịch vụ tốt, nhân viên nhiệt tình. Cảm ơn AZVIDI!",
        "So sánh dự án Nam Group với Vạn Xuân Group xem cái nào tốt hơn",
        "Tiến độ xây dựng Gem Sky World thế nào rồi? Cập nhật giúp tôi",
        "Chủ đầu tư Mailand Hanoi City uy tín không?",
        "Cần bảng giá và chính sách thanh toán dự án Celesta Heights gấp",
    ]
    
    generator = get_response_generator()
    
    print("=" * 70)
    print("AI-Assisted Response Generator Test")
    print("=" * 70)
    
    for mention in test_mentions:
        print(f"\n📝 Mention: {mention}")
        print("-" * 70)
        
        result = generate_responses(mention)
        
        print(f"Context: {result['context']['context_summary']}")
        print(f"Suggested Tone: {result['context']['suggested_tone']}")
        print(f"Suggested Category: {result['context']['suggested_category']}")
        
        print(f"\n💡 Suggestions ({len(result['suggestions'])} total):")
        for s in result['suggestions']:
            print(f"\n  [{s['confidence']:.0%} confidence] [{s['tone']}]:")
            print(f"  {s['text'][:100]}...")
        
        print(f"\n📩 Follow-up: {result['follow_up'][:80]}...")
        print()