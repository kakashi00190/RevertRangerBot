import os
from typing import List

# Telegram Bot Configuration
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")

# Rate Limiting Configuration
RATE_LIMIT_COUNT = int(os.getenv("RATE_LIMIT_COUNT", "30"))
RATE_LIMIT_WINDOW_SECONDS = int(os.getenv("RATE_LIMIT_WINDOW_SECONDS", "60"))

# Activity and Ban Configuration
INACTIVITY_DAYS = int(os.getenv("INACTIVITY_DAYS", "2"))
MIN_POSTS_48H = int(os.getenv("MIN_POSTS_48H", "20"))
WARNING_SCHEDULE = [48, 24, 12]  # hours before ban to send warnings

# Digest and Media Configuration
DIGEST_DELAY_SECONDS = int(os.getenv("DIGEST_DELAY_SECONDS", "300"))  # 5 minutes
MAX_UPLOAD_SIZE_MB = int(os.getenv("MAX_UPLOAD_SIZE_MB", "1048576"))  # 1TB in MB

# Admin Configuration
ADMIN_USER_IDS = [8029107425]  # Default admin
admin_ids_str = os.getenv("ADMIN_USER_IDS", "")
if admin_ids_str:
    ADMIN_USER_IDS = [int(x.strip()) for x in admin_ids_str.split(",")]

# Gamification Configuration
DEFAULT_REFERRAL_REWARD = int(os.getenv("DEFAULT_REFERRAL_REWARD", "10"))

# Database Configuration
DATABASE_PATH = os.getenv("DATABASE_PATH", "mediavault.db")

# Redis Configuration
REDIS_HOST = os.getenv("REDIS_HOST", "localhost")
REDIS_PORT = int(os.getenv("REDIS_PORT", "6379"))
REDIS_DB = int(os.getenv("REDIS_DB", "0"))

# Worker Configuration
RQ_QUEUE_NAME = os.getenv("RQ_QUEUE_NAME", "mediavault")

# Digest Configuration
DIGEST_WINDOW_MINUTES = int(os.getenv("DIGEST_WINDOW_MINUTES", "5"))
MAX_ITEMS_PER_DIGEST = int(os.getenv("MAX_ITEMS_PER_DIGEST", "10"))

# Bot Messages
WELCOME_MESSAGE = """👋 Welcome to MediaVault!

You'll now receive media from other users! Stay active — post at least 20 media every 48 hours or you'll be auto-banned.

Commands:
/help - Show help
/my_stats - Your points and streak
/leaderboard - Top users
/referral - Your referral code
"""

BAN_MESSAGE = """🚫 You haven't posted at least 20 media within 48 hours. You are now banned from receiving new media.

Click the button below to request approval from an admin."""

REMINDER_24H_MESSAGE = """🔔 Reminder: you need to post 20 media every 48 hours to stay active. Keep posting to continue receiving media!"""

DUPLICATE_CONTENT_MESSAGE = """⚠️ This content is a duplicate of media already shared. It won't be re-added to the vault."""

RATE_LIMIT_MESSAGE = """⏰ You're posting too fast! Please wait before posting more media. (Limit: {limit} media per {window} seconds)"""

HELP_MESSAGE = """📖 MediaVault Commands:

🔵 **User Commands:**
/start - Start the bot
/help - Show this help
/my_stats - Your points and streak
/leaderboard - Top users by points
/referral - Your referral code and link
/stop - Stop receiving media

🟡 **Media Commands:**
Send any photo, video, or document to share it with all users (after digest delay)

📋 **Activity Rules:**
• Post at least 20 media every 48 hours to stay active
• Links are automatically removed from captions
• Duplicate media is not shared again
"""