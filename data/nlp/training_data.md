# NLP Training Data for Real Estate Domain (PhoBERT Fine-tuning)

This document contains example training data for fine-tuning Vietnamese NLP models
for real estate context. Sourced from AZV-55 Real Estate Context Pack.

## Sentiment Annotated Examples

### Positive Examples (label: positive)

1. **Vị trí đắc địa, gần trung tâm thành phố**
   - Sentiment: positive
   - Aspects: {location: 0.8}
   - High-Intent: false

2. **Dự án tuyệt vời, pháp lý rõ ràng, sổ hồng sẵn**
   - Sentiment: positive
   - Aspects: {legal: 0.9}
   - High-Intent: false

3. **Tiến độ xây dựng tốt, đúng cam kết với khách hàng**
   - Sentiment: positive
   - Aspects: {progress: 0.7}
   - High-Intent: false

4. **Uy tín, chuyên nghiệp, đội ngũ sale nhiệt tình**
   - Sentiment: positive
   - Aspects: {service: 0.8, trust: 0.7}
   - High-Intent: false

5. **Giá hợp lý, thanh khoản tốt, đáng đầu tư**
   - Sentiment: positive
   - Aspects: {price: 0.6, investment: 0.8}
   - High-Intent: false

6. **Căn hộ cao cấp view biển, tiện ích đầy đủ**
   - Sentiment: positive
   - Aspects: {quality: 0.7, amenities: 0.8}
   - High-Intent: false

### Negative Examples (label: negative)

1. **Lừa đảo, chủ đầu tư bỏ trốn, mất tiền oan**
   - Sentiment: negative
   - Aspects: {trust: -0.9}
   - High-Intent: false

2. **Vị trí xa, đường hẻm nhỏ, ngập nước mùa mưa**
   - Sentiment: negative
   - Aspects: {location: -0.8}
   - High-Intent: false

3. **Pháp lý mập mờ, chưa sổ đỏ, tranh chấp đất**
   - Sentiment: negative
   - Aspects: {legal: -0.9}
   - High-Intent: false

4. **Tiến độ chậm, không đúng cam kết, thất vọng**
   - Sentiment: negative
   - Aspects: {progress: -0.7}
   - High-Intent: false

5. **Giá cắt cổ, không đáng đầu tư, lỗ vốn**
   - Sentiment: negative
   - Aspects: {price: -0.8, investment: -0.7}
   - High-Intent: false

6. **Dịch vụ tệ, sale khó chịu, không hỗ trợ khách**
   - Sentiment: negative
   - Aspects: {service: -0.8}
   - High-Intent: false

### Neutral/Mixed Examples (label: neutral)

1. **Vị trí đẹp nhưng pháp lý chưa rõ ràng**
   - Sentiment: neutral
   - Aspects: {location: 0.5, legal: -0.3}
   - High-Intent: false

2. **Giá cao so với khu vực nhưng tiện ích đầy đủ**
   - Sentiment: neutral
   - Aspects: {price: -0.4, amenities: 0.5}
   - High-Intent: false

3. **Dự án đang trong giai đoạn thi công, chưa đánh giá được**
   - Sentiment: neutral
   - Aspects: {progress: 0}
   - High-Intent: false

### Sarcasm Examples (label: negative with sarcasm detection)

1. **"Uy tín" mà lừa người ta 500 triệu ha ha**
   - Sentiment: negative
   - Sarcasm: true (confidence: 0.9)
   - Actual intent: negative

2. **Thế mà dự án "tuyệt vời" này chưa đường đi**
   - Sentiment: negative
   - Sarcasm: true (confidence: 0.85)
   - Actual intent: negative

3. **Đất vàng như quảng cáo, mà cách xa tỉnh 50km**
   - Sentiment: negative
   - Sarcasm: true (confidence: 0.75)
   - Actual intent: negative

## High-Intent Examples

### Transactional Intent (Direct Purchase Intent)

1. **Tôi muốn mua căn hộ Phú Long, gửi bảng giá cho tôi**
   - Intent Score: 0.50
   - High-Intent: true
   - Signals: {transactional: ['mua căn hộ', 'gửi bảng giá']}
   - Entities: {partners: ['Phú Long']}

2. **Cần bảng giá và chính sách thanh toán dự án Celesta Heights gấp**
   - Intent Score: 0.50
   - High-Intent: true
   - Signals: {transactional: ['bảng giá', 'chính sách thanh toán']}
   - Entities: {projects: ['Celesta Heights']}

3. **Đặt cọc căn hộ 2 phòng ngủ view biển ngay hôm nay**
   - Intent Score: 0.60
   - High-Intent: true
   - Signals: {transactional: ['đặt cọc']}

4. **Liên hệ để nhận thông tin dự án và tham quan căn hộ mẫu**
   - Intent Score: 0.45
   - High-Intent: true
   - Signals: {transactional: ['tham quan căn hộ mẫu']}

### Commercial Intent (Evaluation/Comparison)

1. **So sánh dự án Nam Group với Vạn Xuân Group xem cái nào tốt hơn**
   - Intent Score: 0.25
   - High-Intent: false
   - Signals: {commercial: ['so sánh dự án', 'cái nào tốt hơn']}
   - Entities: {partners: ['Nam Group', 'Vạn Xuân Group']}

2. **Chủ đầu tư Mailand Hanoi City uy tín không?**
   - Intent Score: 0.15
   - High-Intent: false
   - Signals: {commercial: ['uy tín không']}
   - Entities: {projects: ['Mailand Hanoi City']}

3. **Đất nền và nhà phố cái nào nên đầu tư lúc này?**
   - Intent Score: 0.30
   - High-Intent: false
   - Signals: {commercial: ['nên đầu tư'], local_niche: ['đất nền', 'nhà phố']}

### Local/Niche Intent (Property Type Interest)

1. **Nhà phố liền kề và đất nền sổ đỏ cái nào nên đầu tư?**
   - Intent Score: 0.20
   - High-Intent: false
   - Signals: {local_niche: ['nhà phố liền kề', 'đất nền sổ đỏ']}

2. **Căn hộ cao cấp view biển giá bao nhiêu?**
   - Intent Score: 0.25
   - High-Intent: true
   - Signals: {local_niche: ['căn hộ cao cấp', 'view biển'], transactional: ['giá bao nhiêu']}

### Progress/Trust Intent (Project Verification)

1. **Tiến độ xây dựng Gem Sky World thế nào rồi?**
   - Intent Score: 0.07
   - High-Intent: false
   - Signals: {progress_trust: ['tiến độ xây dựng']}
   - Entities: {projects: ['Gem Sky World']}

2. **Dự án đã hoàn thành nào chủ đầu tư này đã làm?**
   - Intent Score: 0.15
   - High-Intent: false
   - Signals: {progress_trust: ['dự án đã hoàn thành']}

## Entity Recognition Examples

### Partner Brands
- Phú Long, PHU LONG, phulong, Phú Long Corporation
- Vạn Xuân Group, Van Xuan Group, Vạn Xuân
- Nam Group, NAM GROUP, namgroup
- Đất Xanh, Dat Xanh, Đất Xanh Group
- Wyndham, Wyndham Hotels, Wyndham Garden, Wyndham Grand

### Competitor Brands
- CEN, CEN Group, cengroup, CEN Land
- Vinhomes, Vinpearl, Vingroup
- Novaland, Nova Land
- Hung Thinh, Hưng Thịnh, hungthinh
- EcoPark, Eco Park

### Project Names
- Mailand Hanoi City, Mailand
- Dragon City, Dragon City South Saigon
- Happy One Central
- Thanh Long Bay
- Gem Sky World
- Celesta Heights, Celesta
- Wyndham Garden Hanoi
- Wyndham Grand KN Paradise, KN Paradise
- Wyndham Grand Phu Quoc
- The Infinity
- Imperial Place, Imperial Oasis

## Aspect Keywords for Real Estate Domain

### Price (giá)
- giá, giá cả, chi phí, đắt, rẻ, giá tốt, giá hợp lý, triệu, tỷ
- bảng giá, chính sách thanh toán, chiết khấu, ưu đãi

### Location (vị trí)
- vị trí, địa điểm, khu vực, quận, huyện, tp, thành phố, gần, xa
- đắc địa, trung tâm, ven đô, view, gần biển

### Quality (chất lượng)
- chất lượng, xây dựng, hoàn thiện, đẹp, xấu, ổn, lỗi
- tiêu chuẩn, cao cấp, thi công, nội thất, ngoại thất

### Legal (pháp lý)
- pháp lý, sổ đỏ, sổ hồng, chủ quyền, hợp đồng, đất
- sổ riêng, sổ chung, chưa sổ, pháp lý rõ ràng, đất sổ đỏ

### Service (dịch vụ)
- dịch vụ, hỗ trợ, tư vấn, nhân viên, cskh, chăm sóc
- sale, tư vấn viên, đội ngũ

### Investment (đầu tư)
- đầu tư, lợi nhuận, sinh lời, tiềm năng, tăng giá, cho thuê
- thanh khoản, bds sinh lời, roi, lãi

### Amenities (tiện ích)
- tiện ích, hồ bơi, gym, công viên, an ninh, gara, send
- shophouse, tuyến ấm, trường học, bệnh viện, trung tâm thương mại

### Progress (tiến độ)
- tiến độ, tiến độ xây dựng, hình ảnh thực tế, cập nhật, hoàn thành
- đã cọc, đang thi công, sắp bàn giao, quý, năm

### Trust (uy tín)
- uy tín, chủ đầu tư, developer, đơn vị phát triển, vốn
- chứng thực, đối tác, thương hiệu, năm hoạt động, thành lập

## Usage Notes

### Training Recommendations

1. **Domain Adaptation**: Fine-tune PhoBERT-base-v2 on this annotated data
2. **Data Augmentation**: Use these examples as templates for generating more training data
3. **Multi-task Learning**: Train jointly for sentiment, aspect, and intent classification
4. **Entity Recognition**: Add NER task for brand/project/entity detection

### Model Architecture Suggestions

```
Input Text → PhoBERT-base-v2 → [CLS] token
                              ↓
                        Task Heads:
                        ├── Sentiment Classifier (3 classes)
                        ├── Aspect Extractor (8 aspects)
                        ├── Intent Scorer (regression 0-1)
                        └── Entity Recognizer (NER)
```

### Performance Metrics

- Sentiment: F1 > 0.85 on real estate domain
- Aspect Extraction: F1 > 0.80 for each aspect
- High-Intent Detection: Precision > 0.90, Recall > 0.75
- Entity Recognition: F1 > 0.85 for brand names

### Next Steps (Phase 2+)

1. Collect more annotated real estate sentiment data
2. Create entity recognition corpus from AZV-55 project list
3. Fine-tune PhoBERT on real estate corpus
4. Add sarcasm detection training examples
5. Integrate with Facebook/TikTok/YouTube collection
6. Build real-time intent scoring pipeline

---

**Document Source**: AZV-55 Real Estate Context Pack (Phase 2 Implementation)
**Created**: 2026-03-28
**Last Updated**: 2026-03-28