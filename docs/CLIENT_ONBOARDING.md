# Client Onboarding Guide - Social Listening Dashboard

## Chào mừng đến với AZVIDI Social Listening!

Dashboard theo dõi thương hiệu và đối thủ ngành Bất động sản.

---

## 1. Setup Guide (Hướng dẫn cài đặt)

### 1.1 Yêu cầu hệ thống

| Yêu cầu | Chi tiết |
|---------|----------|
| Python | 3.8 hoặc cao hơn |
| pip | Python package manager |
| Browser | Chrome, Firefox, Safari, Edge (bất kỳ version mới) |
| OS | Linux, macOS, Windows |

### 1.2 Cài đặt Backend

```bash
# Bước 1: Di chuyển vào thư mục backend
cd social-listening/backend

# Bước 2: Tạo virtual environment (lần đầu)
python3 -m venv .venv

# Bước 3: Kích hoạt virtual environment
# Linux/macOS:
source .venv/bin/activate
# Windows:
.\.venv\Scripts\activate

# Bước 4: Cài đặt dependencies
pip install -r requirements.txt

# Bước 5: Khởi động backend server
python app.py
```

**Kết quả:**
```
🚀 Social Listening API running at http://localhost:5001
📊 Dashboard: Open frontend/index.html in browser
```

### 1.3 Khởi động nhanh (Quick Start)

```bash
# Sử dụng script tự động
cd social-listening
./start.sh
```

Script sẽ tự động:
- Kiểm tra Python
- Tạo virtual environment
- Cài đặt dependencies
- Khởi động backend server
- Load sample data (nếu database trống)

### 1.4 Truy cập Dashboard

**Option 1: Mở trực tiếp**
```bash
# Mở file trong browser
open frontend/index.html        # macOS
xdg-open frontend/index.html    # Linux
start frontend/index.html       # Windows
```

**Option 2: HTTP Server**
```bash
cd frontend
python -m http.server 8000
# Truy cập: http://localhost:8000
```

---

## 2. Feature Walkthrough (Chi tiết tính năng)

### 2.1 Tổng quan Dashboard

Dashboard hiển thị 4 chỉ số chính:

| Chỉ số | Ý nghĩa | Nhận định |
|--------|---------|-----------|
| **Tổng Mention** | Số lượng nhắc đến thương hiệu | Càng cao = brand awareness tốt |
| **Sentiment TB** | Điểm cảm xúc trung bình (-1 đến 1) | > 0.3 = tích cực, < -0.3 = tiêu cực |
| **Tích cực** | Số mention có sentiment > 0.3 | Indikator sự hài lòng khách hàng |
| **Tiêu cực** | Số mention có sentiment < -0.3 | Cần chú ý và xử lý |

### 2.2 Brand Tracking (Theo dõi thương hiệu)

**Thương hiệu được theo dõi mặc định:**

#### AZVIDI Brands
- AZVIDI
- COKA CRM

#### Partner Brands
- Phú Long
- Vạn Xuân Group
- Nam Group
- Wyndham
- Đất Xanh

#### Competitors
- CEN Group
- EcoPark
- Vinhomes
- Novaland
- Hung Thinh

**API để thêm brand mới:**
```bash
curl -X POST http://localhost:5001/api/entities \
  -H "Content-Type: application/json" \
  -d '{
    "name": "Brand Name",
    "type": "brand|partner|competitor",
    "keywords": ["keyword1", "keyword2"]
  }'
```

### 2.3 Sentiment Analysis

**Cách tính điểm sentiment:**

Hệ thống sử dụng từ điển tiếng Việt chuyên ngành BĐS:

| Loại | Từ khóa ví dụ |
|------|---------------|
| **Tích cực** | tuyệt, đẹp, xuất sắc, hài lòng, uy tín, chuyên nghiệp, tốt, sinh lời, tiềm năng |
| **Tiêu cực** | tệ, xấu, lừa đảo, scam, thất vọng, chán, đắt, tranh chấp |

**Điểm = (Số từ tích cực - Số từ tiêu cực) / Tổng từ**

Ví dụ:
- "Vừa ký hợp đồng căn hộ AZVIDI. Rất hài lòng với hỗ trợ!" 
  - → 2 từ tích cực = +0.67 điểm
- "Phàn nàn về tiến độ xây dựng chậm hơn dự kiến."
  - → 1 từ tiêu cực = -0.33 điểm

### 2.4 Mention Filtering

**API Endpoints hỗ trợ filter:**

```bash
# Lấy mentions với các filter
GET /api/mentions?platform=facebook&brand=AZVIDI&sentiment=positive&days=7&limit=100

# Các tham số:
# - platform: facebook|zalo|youtube|tiktok
# - brand: tên brand (AZVIDI, Phú Long, ...)
# - sentiment: positive|negative|neutral
# - days: số ngày (default: 7)
# - limit: giới hạn kết quả (default: 100)
```

### 2.5 Analytics & Reports

**Overview Analytics:**
```bash
GET /api/analytics/overview?days=7
```

Trả về:
- Total mentions
- Mentions by platform
- Average sentiment
- Sentiment distribution
- Top brands by mention count

**Trend Analysis:**
```bash
GET /api/analytics/trends?days=30&brand=AZVIDI
```

Trả về xu hướng theo ngày.

**Competitor Analysis:**
```bash
GET /api/analytics/competitors?days=7
```

So sánh các competitor về số mention và sentiment.

### 2.6 Data Ingestion

**Thêm mention mới (webhook/API):**

```bash
curl -X POST http://localhost:5001/api/mentions \
  -H "Content-Type: application/json" \
  -d '{
    "platform": "facebook",
    "author": "user_123",
    "content": "Vừa ký hợp đồng căn hộ AZVIDI tại TP.HCM. Rất hài lòng!",
    "url": "https://facebook.com/post/123",
    "posted_at": "2026-03-24T10:00:00Z",
    "metadata": {
      "likes": 50,
      "comments": 10
    }
  }'
```

Hệ thống sẽ tự động:
- Detect brand từ content
- Phân tích sentiment
- Lưu vào database

---

## 3. Troubleshooting (Khắc phục sự cố)

### 3.1 Backend không khởi động

**Lỗi: "Address already in use"**
```bash
# Kiểm tra process đang dùng port 5001
lsof -i :5001

# Kill process
kill -9 <PID>

# Hoặc đổi port
# Trong app.py, đổi: app.run(host='0.0.0.0', port=5002)
```

**Lỗi: "Module not found"**
```bash
# Đảm bảo virtual environment đã được kích hoạt
source .venv/bin/activate

# Cài đặt lại dependencies
pip install -r requirements.txt
```

### 3.2 Database Issues

**Database locked:**
```bash
# Stop backend
# Xóa database lock file
rm data/social_listening.db-journal

# Restart backend
```

**Database corrupted:**
```bash
# Backup data cũ (nếu cần)
cp data/social_listening.db data/backup.db

# Xóa và tạo lại
rm data/social_listening.db
python app.py  # Will auto-create fresh DB
```

### 3.3 API không phản hồi

**Kiểm tra API health:**
```bash
curl http://localhost:5001/api/health
# Expected: {"status": "healthy", "timestamp": "..."}
```

**Nếu không có phản hồi:**
1. Kiểm tra backend đang chạy: `ps aux | grep python`
2. Kiểm tra logs: Xem terminal chạy `python app.py`
3. Restart backend

### 3.4 Dashboard Hiển thị sai dữ liệu

**Load lại sample data:**
```bash
cd backend
python collector.py --sample 100
```

**Clear và reload:**
```bash
# Xóa database
rm data/social_listening.db

# Restart backend (tạo DB mới)
python app.py

# Load sample data
python collector.py --sample 100
```

### 3.5 Sentiment Analysis không chính xác

**Vấn đề:** Sentiment tính sai cho tiếng Việt

**Giải pháp:**
1. Kiểm tra encoding của input text
2. Đảm bảo text là UTF-8
3. Review từ điển keywords trong `app.py`

**Thêm từ khóa mới:**
```python
# Trong app.py, tìm POSITIVE_KEYWORDS và NEGATIVE_KEYWORDS
# Thêm từ khóa mới vào list tương ứng

POSITIVE_KEYWORDS = [
    'tuyệt', 'đẹp', ..., 'từ_khóa_mới'
]
```

### 3.6 CORS Errors

**Lỗi: "CORS policy blocked"**

**Giải pháp:**
```bash
# Đảm bảo backend đã bật CORS
# Trong app.py:
from flask_cors import CORS
CORS(app)  # Đã có sẵn
```

**Nếu vẫn lỗi:**
- Đảm bảo backend đang chạy
- Dùng HTTP server cho frontend thay vì file:// protocol

---

## 4. FAQ

### Q: Làm sao để thêm brand mới để theo dõi?
```bash
curl -X POST http://localhost:5001/api/entities \
  -H "Content-Type: application/json" \
  -d '{"name": "Brand Mới", "type": "brand", "keywords": ["brand", "moi"]}'
```

### Q: Làm sao để tích hợp với Facebook/TikTok API?
Hiện tại hệ thống có framework sẵn nhưng cần API credentials. Liên hệ Tech Lead để setup integration.

### Q: Dữ liệu lưu ở đâu?
Database SQLite tại: `social-listening/data/social_listening.db`

### Q: Làm sao để backup data?
```bash
# Backup database
cp data/social_listening.db backups/social_listening_$(date +%Y%m%d).db
```

### Q: Dashboard chạy trên production như thế nào?
Cần setup:
1. Production WSGI server (gunicorn/unicorn)
2. Reverse proxy (nginx)
3. HTTPS certificate
4. Database backup cron job

---

## 5. Support & Contacts

| Role | Contact |
|------|---------|
| Tech Lead | Xem Paperclip agent "Tech Lead" |
| Performance Lead | Xem Paperclip agent "Performance Lead" |
| Client Success | Liên hệ team AZVIDI |

---

**Document Version:** 1.0  
**Last Updated:** 2026-03-24  
**Author:** Client Success Agent  
**AZVIDI Technology Team**