# Social Listening API Setup Guide

## 📘 Facebook Graph API

### Bước 1: Tạo Facebook Developer Account
1. Truy cập https://developers.facebook.com
2. Đăng nhập bằng tài khoản Facebook
3. Vào **My Apps** → **Create App**
4. Chọn loại **Business**

### Bước 2: Lấy App ID và App Secret
1. Vào **Settings** → **Basic**
2. Sao chép `App ID` và `App Secret`

### Bước 3: Cấu hình Permissions
Cần các permissions sau:
- `pages_search` - Tìm kiếm pages
- `pages_read_engagement` - Đọc tương tác
- `pages_read_user_content` - Đọc nội dung

### Bước 4: Tạo Access Token
1. Vào **Tools** → **Graph API Explorer**
2. Chọn App và Permissions
3. Generate User Access Token

### Bước 5: Cập nhật config
```json
{
  "app_id": "YOUR_APP_ID",
  "app_secret": "YOUR_APP_SECRET",
  "access_token": "YOUR_ACCESS_TOKEN",
  "api_version": "v18.0"
}
```

---

## 🎵 TikTok API

### Option A: TikTok Research API (Official)
1. Truy cập https://developers.tiktok.com
2. Đăng ký tài khoản Developer
3. Tạo Project
4. Apply for Research API access

### Option B: Web Scraping (Alternative)
- Puppeteer/Playwright
- Selenium
- Third-party APIs (Apify, RapidAPI)

### Config:
```json
{
  "api_key": "YOUR_TIKTOK_KEY",
  "api_secret": "YOUR_TIKTOK_SECRET",
  "rate_limit": {
    "requests_per_hour": 100
  }
}
```

---

## 📺 YouTube Data API v3

### Bước 1: Tạo Google Cloud Project
1. Truy cập https://console.cloud.google.com
2. Tạo Project mới

### Bước 2: Enable YouTube Data API
1. Vào **APIs & Services** → **Library**
2. Tìm **YouTube Data API v3**
3. Click **Enable**

### Bước 3: Tạo API Key
1. Vào **APIs & Services** → **Credentials**
2. Click **Create Credentials** → **API Key**
3. Restrict key to YouTube Data API only

### Bước 4: Cấu hình
```json
{
  "api_key": "AIzaSyXXXXXXXXXXXXXXXXXXXXXXXXX",
  "rate_limit": {
    "requests_per_day": 10000
  }
}
```

### Quota Limits (Free Tier)
- 10,000 units/day
- 100 units/search
- 1 unit/video details

---

## ⚙️ Thiết lập trên Server

### Vị trí file cấu hình
```
/root/.openclaw/workspace/social-listening/config/
├── facebook_config.json
├── tiktok_config.json
└── youtube_config.json
```

### Cập nhật và Restart
```bash
# Edit configs
cd /root/.openclaw/workspace/social-listening/config
nano facebook_config.json

# Restart backend
pkill -f "python.*app.py"
cd ../backend
python3 app.py &
```

### Test kết nối
```bash
cd /root/.openclaw/workspace/social-listening/backend/collectors
python3 facebook_collector.py
python3 youtube_collector.py
```

---

## 📌 Lưu ý quan trọng

1. **Facebook**: Access Token có hạn 60 ngày, cần refresh định kỳ
2. **TikTok**: Research API cần phê duyệt
3. **YouTube**: Free tier 10,000 requests/ngày
4. **Rate Limiting**: Tuân thủ rate limit của mỗi API
5. **Security**: Không commit API keys vào Git!

---

## 📞 Support

Nếu cần hỗ trợ, liên hệ qua:
- Email: tech@azvidi.com
- Discord: AZVIDI Community
