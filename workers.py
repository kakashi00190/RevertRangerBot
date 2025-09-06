import asyncio
import logging
from datetime import datetime, timedelta
from rq import Worker, Queue
import redis
from db import Database
from bot import bot
import config

# Redis connection for RQ
redis_conn = redis.Redis(
    host=config.REDIS_HOST,
    port=config.REDIS_PORT,
    db=config.REDIS_DB
)

# Create RQ queue
queue = Queue(config.RQ_QUEUE_NAME, connection=redis_conn)

db = Database()

async def deliver_digest():
    """Deliver digest of undelivered media to all active users"""
    try:
        # Get undelivered media
        media_items = await db.get_undelivered_media()
        
        if not media_items:
            logging.info("No media to deliver")
            return
        
        # Get active users
        active_users = await db.get_active_users()
        
        if not active_users:
            logging.info("No active users to deliver to")
            return
        
        logging.info(f"Delivering {len(media_items)} media items to {len(active_users)} users")
        
        # Deliver to each user
        delivered_media_ids = []
        
        for media in media_items:
            file_id = media['tg_file_id']
            media_type = media['media_type']
            caption = media.get('caption', '')
            tags = media.get('tags', '')
            uploader_id = media['uploader_id']
            
            # Format caption with tags
            full_caption = caption
            if tags:
                full_caption += f"\n\n🏷️ Tags: {tags}"
            
            # Send to all active users EXCEPT the original uploader
            successful_deliveries = 0
            for user in active_users:
                user_id = user['user_id']
                
                # Skip sending media back to the person who uploaded it
                if user_id == uploader_id:
                    continue
                
                try:
                    if media_type == 'photo':
                        await bot.send_photo(user_id, file_id, caption=full_caption)
                    elif media_type == 'video':
                        await bot.send_video(user_id, file_id, caption=full_caption)
                    elif media_type == 'document':
                        await bot.send_document(user_id, file_id, caption=full_caption)
                    
                    successful_deliveries += 1
                    
                    # Rate limiting to avoid Telegram limits
                    if successful_deliveries % 20 == 0:
                        await asyncio.sleep(1)
                        
                except Exception as e:
                    logging.error(f"Failed to deliver media {media['media_id']} to user {user_id}: {e}")
                    continue
            
            if successful_deliveries > 0:
                delivered_media_ids.append(media['media_id'])
                logging.info(f"Delivered media {media['media_id']} to {successful_deliveries} users (excluding uploader)")
        
        # Mark media as delivered
        if delivered_media_ids:
            await db.mark_media_delivered(delivered_media_ids)
            
    except Exception as e:
        logging.error(f"Error in deliver_digest: {e}")

async def check_inactive_users():
    """Check for inactive users and send warnings/bans"""
    try:
        inactive_users = await db.get_inactive_users()
        now = datetime.now()
        
        for user in inactive_users:
            user_id = user['user_id']
            last_post_time = user.get('last_post_time')
            
            post_count = user.get('post_count', 0)
            joined_at = datetime.fromisoformat(user['joined_at'])
            hours_since_join = (now - joined_at).total_seconds() / 3600
            
            # Only check users who joined more than 48 hours ago
            if hours_since_join < 48:
                continue
                
            if post_count < config.MIN_POSTS_48H:
                # Ban user for not meeting minimum posts requirement
                await db.ban_user(user_id, f"Inactivity - only {post_count} posts in 48 hours (minimum: {config.MIN_POSTS_48H})")
                try:
                    await bot.send_message(user_id, config.BAN_MESSAGE)
                except:
                    pass
                logging.info(f"Banned user {user_id} for inactivity: {post_count} posts in 48h")
                
            elif post_count < config.MIN_POSTS_48H * 0.5:  # Send warning at 50% threshold
                # Send reminder
                try:
                    remaining_posts = config.MIN_POSTS_48H - post_count
                    warning_msg = f"⚠️ Warning: You have {post_count} posts in the last 48h. You need {remaining_posts} more posts to avoid being banned!"
                    await bot.send_message(user_id, warning_msg)
                    logging.info(f"Sent warning to user {user_id}: {post_count}/{config.MIN_POSTS_48H} posts")
                except:
                    pass
                    
    except Exception as e:
        logging.error(f"Error in check_inactive_users: {e}")

def run_digest_worker():
    """Run digest delivery periodically"""
    async def digest_loop():
        await db.init_db()
        while True:
            await deliver_digest()
            await asyncio.sleep(config.DIGEST_DELAY_SECONDS)
    
    asyncio.run(digest_loop())

def run_monitor_worker():
    """Run user activity monitoring periodically"""
    async def monitor_loop():
        await db.init_db()
        while True:
            await check_inactive_users()
            await asyncio.sleep(3600)  # Check every hour
    
    asyncio.run(monitor_loop())

if __name__ == "__main__":
    import sys
    
    if len(sys.argv) < 2:
        print("Usage: python workers.py [digest|monitor]")
        sys.exit(1)
    
    worker_type = sys.argv[1]
    
    if worker_type == "digest":
        logging.info("Starting digest worker...")
        run_digest_worker()
    elif worker_type == "monitor":
        logging.info("Starting monitor worker...")
        run_monitor_worker()
    else:
        print("Unknown worker type. Use 'digest' or 'monitor'")
        sys.exit(1)