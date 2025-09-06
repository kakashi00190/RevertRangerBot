import redis
from datetime import datetime, timedelta
from typing import Optional
import config
import re

# Redis connection
redis_client = redis.Redis(
    host=config.REDIS_HOST,
    port=config.REDIS_PORT,
    db=config.REDIS_DB,
    decode_responses=True
)

def check_rate_limit(user_id: int) -> bool:
    """Check if user is within rate limits"""
    try:
        key = f"rate_limit:{user_id}"
        current_count = redis_client.get(key)
        
        if current_count is None:
            redis_client.setex(key, config.RATE_LIMIT_WINDOW_SECONDS, 1)
            return True
        
        if int(current_count) >= config.RATE_LIMIT_COUNT:
            return False
        
        redis_client.incr(key)
        return True
    except Exception:
        # If Redis is down, allow all requests (fail open)
        return True

def get_rate_limit_remaining(user_id: int) -> int:
    """Get remaining rate limit for user"""
    try:
        key = f"rate_limit:{user_id}"
        current_count = redis_client.get(key)
        
        if current_count is None:
            return config.RATE_LIMIT_COUNT
        
        return max(0, config.RATE_LIMIT_COUNT - int(current_count))
    except Exception:
        # If Redis is down, return max limit
        return config.RATE_LIMIT_COUNT

def detect_urls(text: str) -> bool:
    """Detect if text contains any URLs"""
    if not text:
        return False
    
    # URL pattern - matches http, https, www, and domain patterns
    url_pattern = r'(?i)\b(?:(?:https?://|www\d{0,3}[.]|[a-z0-9.\-]+[.][a-z]{2,4}/)(?:[^\s()<>]+|\(([^\s()<>]+|(\([^\s()<>]+\)))*\))+(?:\(([^\s()<>]+|(\([^\s()<>]+\)))*\)|[^\s`!()\[\]{};:\'".,<>?«»""'']))'
    
    return bool(re.search(url_pattern, text))

def remove_urls(text: str) -> str:
    """Remove all URLs from text"""
    if not text:
        return ""
    
    # URL pattern - matches http, https, www, and domain patterns
    url_pattern = r'(?i)\b(?:(?:https?://|www\d{0,3}[.]|[a-z0-9.\-]+[.][a-z]{2,4}/)(?:[^\s()<>]+|\(([^\s()<>]+|(\([^\s()<>]+\)))*\))+(?:\(([^\s()<>]+|(\([^\s()<>]+\)))*\)|[^\s`!()\[\]{};:\'".,<>?«»""'']))'
    
    # Remove URLs and clean up extra spaces
    cleaned = re.sub(url_pattern, '', text)
    cleaned = ' '.join(cleaned.split())  # Remove extra whitespace
    
    return cleaned.strip()

def extract_tags_from_text(text: str) -> str:
    """Extract hashtags from text"""
    if not text:
        return ""
    
    words = text.split()
    tags = [word[1:] for word in words if word.startswith('#')]
    return ','.join(tags)

def format_leaderboard(users: list) -> str:
    """Format leaderboard message"""
    if not users:
        return "No active users with points found."
    
    message = "🏆 **Top 20 Leaderboard**\n\n"
    for i, user in enumerate(users, 1):
        username = user.get('username')
        user_id = user.get('user_id')
        points = user.get('points', 0)
        streak = user.get('streak', 0)
        
        # Better username display
        if username and username.strip():
            display_name = f"@{username}"
        else:
            display_name = f"User {user_id}"
        
        # Rank emojis
        if i == 1:
            emoji = "🥇"
        elif i == 2:
            emoji = "🥈" 
        elif i == 3:
            emoji = "🥉"
        elif i <= 10:
            emoji = f"🔟"
        else:
            emoji = f"{i}."
        
        message += f"{emoji} {display_name}: **{points}** pts (🔥{streak})\n"
    
    return message

def format_user_stats(user: dict) -> str:
    """Format user statistics message"""
    username = user.get('username', 'Unknown')
    points = user.get('points', 0)
    streak = user.get('streak', 0)
    last_post = user.get('last_post_time')
    
    message = f"📊 **Your Stats**\n\n"
    message += f"👤 Username: @{username}\n"
    message += f"⭐ Points: {points}\n"
    message += f"🔥 Streak: {streak} days\n"
    
    if last_post:
        last_post_dt = datetime.fromisoformat(last_post.replace('Z', '+00:00'))
        time_since = datetime.now() - last_post_dt.replace(tzinfo=None)
        hours_since = int(time_since.total_seconds() / 3600)
        message += f"📅 Last post: {hours_since} hours ago\n"
    else:
        message += f"📅 Last post: Never\n"
    
    return message