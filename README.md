# Social Listening Dashboard - AZVIDI

Real-time social media monitoring for Vietnamese real estate brands.

## Features

- ✅ **AI-Powered Sentiment Analysis** - PhoBERT/ViBERT ready with Vietnamese real estate domain optimization
- ✅ **Sarcasm Detection** - Pattern-based detection of ironic/sarcastic statements
- ✅ **Aspect-Based Sentiment** - Extract sentiment by price, location, quality, legal, service, investment
- ✅ **Brand Tracking** - AZVIDI, Phú Long, Vạn Xuân, Nam Group, Wyndham, Đất Xanh
- ✅ **Competitor Monitoring** - CEN, Vinhomes, Novaland, Hung Thinh
- ✅ **Facebook Graph API Integration** - Real data collection
- ✅ **TikTok Business API Integration** - Hashtag tracking, video comments, user mentions
- ✅ **Scheduled Collection** - Automated brand mention collection
- ✅ **REST API** - Full backend for dashboard integration
- ✅ **Alert System** - Real-time alerts with threshold, sentiment spike, and competitor tracking
- ✅ **Notifications** - Email & Telegram notifications for critical alerts

## Quick Start

### 1. Start Backend API

```bash
cd backend
pip install -r requirements.txt
python app.py
```

API will run at: http://localhost:5001

### 2. Open Dashboard

```bash
# Open frontend/dashboard in browser
open ../frontend/index.html
```

### 3. Generate Sample Data (Optional)

```bash
python collector.py --sample 100
# Or via API:
curl -X POST http://localhost:5001/api/collection/samples/generate -H "Content-Type: application/json" -d '{"count": 100}'
```

## Facebook Graph API Integration

### Setup

1. Create Facebook App at [developers.facebook.com](https://developers.facebook.com)
2. Get App ID and App Secret
3. Generate Page Access Token with `pages_read_engagement` permission

### Configuration

```bash
# Copy example config
cd ../config
cp facebook_config.json.example facebook_config.json

# Edit with your credentials
nano facebook_config.json
```

Required config fields:
- `app_id` - Your Facebook App ID
- `app_secret` - Your Facebook App Secret
- `page_access_token` - Long-lived Page Access Token
- `pages_to_monitor` - List of Page IDs to scrape

### Collect Mentions

```bash
# One-time collection
python scheduled_collector.py --run

# Start scheduled collection (every 6 hours)
python scheduled_collector.py --start --hours 6
```

### API Endpoints

| Endpoint | Method | Description |
|----------|--------|-------------|
| `GET /api/collection/facebook/status` | GET | Check Facebook integration status |
| `GET /api/collection/facebook/config` | GET | Get config (without secrets) |
| `POST /api/collection/facebook/run` | POST | Trigger Facebook collection |
| `POST /api/collection/schedule/start` | POST | Start scheduled collection |
| `POST /api/collection/schedule/stop` | POST | Stop scheduled collection |
| `GET /api/collection/schedule/status` | GET | Get schedule status |

### Example API Calls

```bash
# Check Facebook status
curl http://localhost:5001/api/collection/facebook/status

# Run one-time collection
curl -X POST http://localhost:5001/api/collection/facebook/run \
  -H "Content-Type: application/json" \
  -d '{"days_back": 7}'

# Start scheduled collection
curl -X POST http://localhost:5001/api/collection/schedule/start \
  -H "Content-Type: application/json" \
  -d '{"interval_hours": 6}'
```

## TikTok Business API Integration

### Setup

1. Register app at [developers.tiktok.com](https://developers.tiktok.com)
2. Get Client Key and Client Secret
3. Generate Access Token with appropriate scopes:
   - `user.info.basic` - Basic user info
   - `video.list` - List videos
   - `video.comment` - Read comments

### Configuration

```bash
# Copy example config
cd config
cp tiktok_config.json.example tiktok_config.json

# Edit with your credentials
nano tiktok_config.json
```

Required config fields:
- `client_key` - Your TikTok App Client Key
- `client_secret` - Your TikTok App Client Secret
- `access_token` - Access Token
- `hashtags` - List of hashtags to monitor (without #)
- `brand_keywords` - Brand keywords to detect

### TikTok Features

| Feature | Description |
|---------|-------------|
| Hashtag Tracking | Search videos by hashtag |
| Video Comments | Collect comments from videos |
| User Mentions | Monitor user profiles for brand mentions |
| Rate Limiting | Automatic backoff and retry handling |

### API Endpoints

| Endpoint | Method | Description |
|----------|--------|-------------|
| `GET /api/collection/tiktok/status` | GET | Check TikTok integration status |
| `GET /api/collection/tiktok/config` | GET | Get config (without secrets) |
| `POST /api/collection/tiktok/run` | POST | Trigger TikTok collection |
| `POST /api/collection/tiktok/hashtag/search` | POST | Search videos by hashtag |
| `POST /api/collection/tiktok/video/comments` | POST | Get comments for a video |
| `POST /api/collection/tiktok/user/videos` | POST | Get recent videos from user |
| `POST /api/collection/tiktok/test` | POST | Test TikTok API connection |

### Example TikTok API Calls

```bash
# Check TikTok status
curl http://localhost:5001/api/collection/tiktok/status

# Search hashtag
curl -X POST http://localhost:5001/api/collection/tiktok/hashtag/search \
  -H "Content-Type: application/json" \
  -d '{"hashtag": "BatDongSan", "limit": 50}'

# Run one-time collection
curl -X POST http://localhost:5001/api/collection/tiktok/run \
  -H "Content-Type: application/json" \
  -d '{"hashtags": ["AZVIDI", "PhuLong"], "keywords": ["AZVIDI", "Phú Long"]}'

# Test connection
curl -X POST http://localhost:5001/api/collection/tiktok/test
```

## Zalo OA Integration

Zalo is Vietnam's most popular messaging app with 70M+ users. The Zalo OA (Official Account) integration enables:

- Direct message monitoring from customers via OA chat
- Article/post comment tracking on OA content
- User profile enrichment for customer insights
- Automated response capabilities (optional)

### Setup

1. Create Zalo Official Account at [oa.zalo.me](https://oa.zalo.me)
2. Complete OA verification (business documents required)
3. Go to **Settings > API & Webhooks**
4. Generate **OA Access Token**
5. Copy `oa_id` and `access_token`

### Configuration

```bash
# Copy example config
cd config
cp zalo_config.json.example zalo_config.json

# Edit with your credentials
nano zalo_config.json
```

Required config fields:
- `oa_id` - Your Zalo Official Account ID
- `oa_access_token` - OA Access Token from settings
- `brand_keywords` - Brand keywords to detect in messages

Optional config fields:
- `refresh_token` - Token refresh
- `group_ids` - Group IDs to monitor (if OA is in groups)
- `auto_response` - Auto-response settings

### Zalo Features

| Feature | Description |
|---------|-------------|
| Direct Messages | Monitor customer messages sent to OA |
| Article Comments | Track comments on OA articles/posts |
| User Profiles | Enrich customer data from Zalo profiles |
| Group Messages | Monitor group chats (if OA is a member) |
| Auto-Response | Send automated replies (optional) |

### API Endpoints

| Endpoint | Method | Description |
|----------|--------|-------------|
| `GET /api/collection/zalo/status` | GET | Check Zalo integration status |
| `GET /api/collection/zalo/config` | GET | Get config (without secrets) |
| `POST /api/collection/zalo/config` | POST | Update Zalo configuration |
| `GET /api/collection/zalo/keywords` | GET | Get configured keywords |
| `POST /api/collection/zalo/keywords` | POST | Set keywords for collection |
| `POST /api/collection/zalo/run` | POST | Trigger Zalo collection |
| `POST /api/collection/zalo/test` | POST | Test Zalo API connection |
| `GET /api/collection/zalo/messages` | GET | Get recent OA messages |
| `GET /api/collection/zalo/articles` | GET | Get OA articles |
| `GET /api/collection/zalo/user/<id>` | GET | Get Zalo user profile |

### Example Zalo API Calls

```bash
# Check Zalo status
curl http://localhost:5001/api/collection/zalo/status

# Configure Zalo OA
curl -X POST http://localhost:5001/api/collection/zalo/config \
  -H "Content-Type: application/json" \
  -d '{"oa_id": "YOUR_OA_ID", "oa_access_token": "YOUR_TOKEN", "brand_keywords": ["AZVIDI", "Phú Long"]}'

# Run one-time collection
curl -X POST http://localhost:5001/api/collection/zalo/run \
  -H "Content-Type: application/json" \
  -d '{"message_limit": 100, "include_articles": true}'

# Get recent messages
curl "http://localhost:5001/api/collection/zalo/messages?limit=50"

# Test connection
curl -X POST http://localhost:5001/api/collection/zalo/test
```

### Zalo Rate Limits

| Endpoint | Calls/Minute |
|----------|-------------|
| Messages | ~500 |
| User Info | ~1000 |
| Articles | ~60 |
| Default | ~100 |

The collector handles automatic rate limiting with backoff.

## Alert System

### Overview

The alert system monitors brand mentions and triggers notifications based on configurable rules.

### Alert Types

| Type | Description |
|------|-------------|
| **Threshold** | Alert when mentions exceed or drop below a threshold |
| **Sentiment Spike** | Alert on sudden sentiment changes (anomaly detection) |
| **Competitor Move** | Alert when competitor mentions surge |
| **Health Drop** | Alert when brand health score falls below threshold |
| **Volume Surge** | Alert when mention volume spikes above normal |
| **Keyword Match** | Alert when specific keywords appear in mentions |

### Quick Setup

```bash
# Initialize default alert rules
python backend/scheduled_alert_checker.py --init

# Run a single alert check
python backend/scheduled_alert_checker.py --run

# Start scheduled alert checking (every 15 minutes)
python backend/scheduled_alert_checker.py --start --interval 15
```

### Alert Rules API

| Endpoint | Method | Description |
|----------|--------|-------------|
| `GET /api/alerts/rules` | GET | List all alert rules |
| `POST /api/alerts/rules` | POST | Create new alert rule |
| `GET /api/alerts/rules/<id>` | GET | Get specific rule |
| `PATCH /api/alerts/rules/<id>` | PATCH | Update rule |
| `DELETE /api/alerts/rules/<id>` | DELETE | Delete rule |
| `POST /api/alerts/rules/default` | POST | Create default rules |
| `POST /api/alerts/check` | POST | Run alert check manually |
| `GET /api/alerts` | GET | List alerts |
| `GET /api/alerts/<id>` | GET | Get specific alert |
| `POST /api/alerts/<id>/acknowledge` | POST | Acknowledge alert |
| `POST /api/alerts/<id>/dismiss` | POST | Dismiss alert |
| `POST /api/alerts/<id>/send` | POST | Send notification for alert |

### Example: Create Alert Rule

```bash
# Create threshold alert
curl -X POST http://localhost:5001/api/alerts/rules \
  -H "Content-Type: application/json" \
  -d '{
    "name": "AZVIDI High Mentions",
    "description": "Alert when AZVIDI mentions exceed 50 in 24h",
    "alert_type": "threshold",
    "entity_name": "AZVIDI",
    "conditions": {"threshold": 50, "comparison": "above", "time_window": 24},
    "severity": "medium",
    "cooldown_minutes": 60,
    "notification_channels": ["email", "telegram"]
  }'

# Create sentiment spike alert
curl -X POST http://localhost:5001/api/alerts/rules \
  -H "Content-Type: application/json" \
  -d '{
    "name": "Negative Sentiment Spike",
    "description": "Alert on sudden negative sentiment",
    "alert_type": "sentiment_spike",
    "entity_name": null,
    "conditions": {"threshold": 2.0, "direction": "negative", "time_window": 7},
    "severity": "high",
    "notification_channels": ["email", "telegram"]
  }'
```

## Notifications

### Email Setup

```bash
curl -X POST http://localhost:5001/api/notifications/config/email \
  -H "Content-Type: application/json" \
  -d '{
    "smtp_host": "smtp.gmail.com",
    "smtp_port": 587,
    "smtp_user": "your-email@gmail.com",
    "smtp_password": "your-app-password",
    "from_email": "alerts@azvidi.com",
    "recipients": ["team@azvidi.com"]
  }'
```

### Telegram Setup

1. Create a bot via [@BotFather](https://t.me/botfather)
2. Get your bot token
3. Get your chat ID (send a message to the bot, then visit `https://api.telegram.org/bot<YOUR_TOKEN>/getUpdates`)
4. Configure:

```bash
curl -X POST http://localhost:5001/api/notifications/config/telegram \
  -H "Content-Type: application/json" \
  -d '{
    "bot_token": "YOUR_BOT_TOKEN",
    "chat_ids": ["YOUR_CHAT_ID"]
  }'
```

### Test Notification

```bash
curl -X POST http://localhost:5001/api/notifications/test \
  -H "Content-Type: application/json" \
  -d '{
    "channel": "telegram",
    "subject": "Test Alert",
    "message": "This is a test notification from Social Listening"
  }'
```

### Notification Endpoints

| Endpoint | Method | Description |
|----------|--------|-------------|
| `GET /api/notifications/config/<channel>` | GET | Get channel config |
| `POST /api/notifications/config/<channel>` | POST | Configure channel |
| `GET /api/notifications/history` | GET | Get notification history |
| `POST /api/notifications/test` | POST | Send test notification |

## Project Structure

```
social-listening/
├── backend/
│   ├── app.py                 # Flask API server
│   ├── collector.py           # Base collector + sample data
│   ├── sentiment_ai.py        # PhoBERT/ViBERT sentiment analyzer
│   ├── analytics.py           # Advanced analytics module
│   ├── alerts.py              # Alert engine and rule management
│   ├── notifications.py       # Email/Telegram/Webhook notifications
│   ├── facebook_collector.py  # Facebook Graph API integration
│   ├── tiktok_collector.py    # TikTok Business API integration
│   ├── scheduled_collector.py # Scheduled collection manager
│   ├── scheduled_alert_checker.py # Scheduled alert checking
│   └── requirements.txt       # Python dependencies
├── frontend/
│   └── index.html            # Dashboard UI
├── config/
│   ├── facebook_config.json.example
│   ├── tiktok_config.json.example
│   ├── notification_config.json.example
│   ├── facebook_config.json   # (Created by user)
│   ├── tiktok_config.json     # (Created by user)
│   └── notification_config.json # (Created by user)
├── docs/
│   ├── facebook-api-setup.md  # Detailed Facebook setup guide
│   └── CLIENT_ONBOARDING.md   # Client onboarding doc
└── data/
    └── social_listening.db   # SQLite database
```

## Rate Limits

### Facebook Graph API

| Endpoint | Calls/Hour |
|----------|------------|
| Default | ~200 |
| Page Posts | ~100 |
| Comments | ~100 |
| Search | ~50 |

### TikTok Business API

| Endpoint | Calls/Hour |
|----------|------------|
| Default | ~100 |
| Hashtag | ~50 |
| Video | ~100 |
| Comments | ~100 |
| User | ~50 |

The collectors handle automatic rate limiting and backoff.

## Adding More Platforms

To add YouTube or other collectors:

1. Create `youtube_collector.py` or other platform collector
2. Inherit from `SocialCollector` base class
3. Implement `collect()` method
4. Add config in `config/`
5. Import in `scheduled_collector.py`

## Documentation

- [Facebook API Setup Guide](docs/facebook-api-setup.md)
- [Client Onboarding](docs/CLIENT_ONBOARDING.md)

## Support

For issues with:
- **Facebook API**: Check Graph API Explorer and App Settings
- **TikTok API**: Check TikTok Developer Portal
- **Sentiment Analysis**: Model is trained for Vietnamese real estate context
- **Rate Limits**: Reduce collection frequency or use multiple apps