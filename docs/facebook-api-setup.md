# Facebook Graph API Integration Guide

## Facebook Graph API Integration for Social Listening

Complete setup guide for collecting brand mentions from Facebook Pages.

---

## Prerequisites

1. **Facebook Developer Account**
   - Go to [developers.facebook.com](https://developers.facebook.com)
   - Sign up/Login with your Facebook account

2. **Facebook App**
   - Create a new App (Business type recommended)
   - Note your **App ID** and **App Secret**

3. **Facebook Page Access**
   - You need admin access to at least one Facebook Page
   - Or permission to scrape public pages

---

## Step 1: Create Facebook App

1. Go to [Facebook Developers Console](https://developers.facebook.com/apps)
2. Click "Create App"
3. Select "Business" as app type
4. Fill in:
   - **App Name**: `AZVIDI Social Listening`
   - **App Contact Email**: your email
   - **Business Manager Account**: (optional)

5. After creation, note:
   - **App ID**: Found in Settings > Basic
   - **App Secret**: Click "Show" in Settings > Basic

---

## Step 2: Configure App Permissions

Required permissions for page scraping:

1. **Go to App Review > Permissions and Features**
2. Request these permissions:
   - `pages_read_engagement` - Read Page content
   - `pages_read_user_content` - Read user content on Pages
   - `public_profile` - Basic user info

For production, you'll need:
   - Submit for App Review
   - Provide use case documentation

**For Testing/Development:**
   - Use Test Users or your own admin account
   - No App Review needed for admins

---

## Step 3: Generate Access Tokens

### Option A: Page Access Token (Recommended for this use case)

1. **Using Graph API Explorer:**
   - Go to [Graph API Explorer](https://developers.facebook.com/tools/explorer)
   - Select your App
   - Select "Get Page Access Token" from User or Page dropdown
   - Choose permissions: `pages_read_engagement`, `pages_read_user_content`
   - Generate token

2. **Using System User (Production):**
   - Go to Business Settings > Users > System Users
   - Add new System User
   - Assign Page with required permissions
   - Generate token

### Option B: Long-Lived User Token

```bash
# Exchange short-lived token for long-lived
curl -X GET "https://graph.facebook.com/v19.0/oauth/access_token" \
  -d "grant_type=fb_exchange_token" \
  -d "client_id=YOUR_APP_ID" \
  -d "client_secret=YOUR_APP_SECRET" \
  -d "fb_exchange_token=YOUR_SHORT_LIVED_TOKEN"
```

---

## Step 4: Configure Social Listening

1. **Copy example config:**
```bash
cd social-listening/config
cp facebook_config.json.example facebook_config.json
```

2. **Edit config with your credentials:**
```json
{
    "app_id": "YOUR_APP_ID",
    "app_secret": "YOUR_APP_SECRET",
    "page_access_token": "YOUR_PAGE_ACCESS_TOKEN",
    "pages_to_monitor": [
        "PAGE_ID_1",
        "PAGE_ID_2"
    ],
    "brand_keywords": [
        "AZVIDI",
        "Phú Long",
        "Vạn Xuân Group",
        "Nam Group",
        "Wyndham",
        "Đất Xanh"
    ],
    "collection": {
        "days_back": 7,
        "max_posts_per_page": 50,
        "schedule_hours": 6
    }
}
```

### Finding Page IDs

To find a Facebook Page ID:

```bash
# Using Graph API Explorer
GET https://graph.facebook.com/v19.0/{page-slug}?fields=id,name

# Example:
GET https://graph.facebook.com/v19.0/azvidi?fields=id,name
```

Or check Page URL:
- `https://facebook.com/{page-slug}` → use page-slug or ID
- Settings > Page Info contains the ID

---

## Step 5: Test Integration

```bash
# Test Facebook collection
cd social-listening/backend
python facebook_collector.py --setup  # Create sample config
python facebook_collector.py --collect --pages PAGE_ID --keywords "AZVIDI,Phú Long"
```

---

## API Rate Limits

Facebook Graph API has rate limits:

| Endpoint | Calls/Hour |
|----------|------------|
| Default | ~200 |
| Page Posts | ~100 |
| Comments | ~100 |
| Search | ~50 |

The collector handles:
- Automatic rate limiting
- Exponential backoff
- Token expiration detection

---

## Usage Examples

### One-time Collection

```python
from facebook_collector import FacebookCollector, FacebookAuth

auth = FacebookAuth(
    app_id="YOUR_APP_ID",
    app_secret="YOUR_APP_SECRET",
    page_access_token="YOUR_TOKEN"
)

collector = FacebookCollector(auth)
mentions = collector.collect_and_submit(
    page_ids=["PAGE_ID_1", "PAGE_ID_2"],
    brand_keywords=["AZVIDI", "Phú Long"],
    days_back=7,
    max_posts_per_page=50
)
```

### Scheduled Collection

```python
from scheduled_collector import start_background

# Start collecting every 6 hours
scheduler = start_background(hours=6)

# Later, stop
scheduler.stop_schedule()
```

### CLI Commands

```bash
# Load sample data for testing
python scheduled_collector.py --sample 100

# Run single collection cycle
python scheduled_collector.py --run

# Start scheduled collection (every 6 hours)
python scheduled_collector.py --start --hours 6
```

---

## Troubleshooting

### "No page access token found"
- Ensure `page_access_token` is set in config
- Verify token is valid in Graph API Explorer

### "Rate limited"
- Wait before retrying
- Collector uses automatic backoff
- Reduce `max_posts_per_page`

### "Authentication error: Token expired"
- Generate new token
- Consider using System User for long-lived tokens

### "No pages configured"
- Add page IDs to `pages_to_monitor` in config

### "Application request limit reached"
- Wait 1 hour before retrying
- Reduce collection frequency
- Consider multiple apps for higher limits

---

## Security Best Practices

1. **Never commit tokens to git**
   ```bash
   # Add to .gitignore
   facebook_config.json
   *.secret.json
   ```

2. **Use environment variables for production**
   ```bash
   export FACEBOOK_APP_ID="your_app_id"
   export FACEBOOK_APP_SECRET="your_app_secret"
   export FACEBOOK_PAGE_TOKEN="your_token"
   ```

3. **Rotate tokens regularly**
   - Long-lived tokens last ~60 days
   - Set reminder to refresh before expiry

4. **Use App Secret Proof**
   - Enabled by default in collector
   - Additional security layer for API calls

---

## Next Steps

1. Configure credentials in `facebook_config.json`
2. Run `python scheduled_collector.py --run` to test
3. Set up scheduled collection with `--start`
4. Monitor results in the dashboard

For TikTok and YouTube integration, similar collectors can be implemented using their respective APIs.