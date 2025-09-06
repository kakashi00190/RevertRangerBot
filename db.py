import aiosqlite
import hashlib
import base64
from datetime import datetime, timedelta
from typing import List, Optional, Dict, Any
import config

class Database:
    def __init__(self, db_path: str = config.DATABASE_PATH):
        self.db_path = db_path

    async def init_db(self):
        """Initialize database with required tables"""
        async with aiosqlite.connect(self.db_path) as db:
            # Users table
            await db.execute("""
                CREATE TABLE IF NOT EXISTS users (
                    user_id INTEGER PRIMARY KEY,
                    username TEXT,
                    status TEXT DEFAULT 'ACTIVE',
                    joined_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    last_post_time TIMESTAMP,
                    points INTEGER DEFAULT 0,
                    streak INTEGER DEFAULT 0,
                    streak_last_date DATE,
                    referral_code TEXT UNIQUE,
                    referred_by INTEGER,
                    digest_mode BOOLEAN DEFAULT TRUE,
                    is_admin BOOLEAN DEFAULT FALSE
                )
            """)

            # Media table
            await db.execute("""
                CREATE TABLE IF NOT EXISTS media (
                    media_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    tg_file_id TEXT,
                    uploader_id INTEGER,
                    media_type TEXT,
                    caption TEXT,
                    tags TEXT,
                    timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    media_hash TEXT UNIQUE,
                    delivered BOOLEAN DEFAULT 0
                )
            """)

            # Bans table
            await db.execute("""
                CREATE TABLE IF NOT EXISTS bans (
                    ban_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER,
                    ban_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    reason TEXT
                )
            """)

            # Approval requests table
            await db.execute("""
                CREATE TABLE IF NOT EXISTS approval_requests (
                    request_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER,
                    requested_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    status TEXT DEFAULT 'PENDING',
                    admin_id INTEGER,
                    response_at TIMESTAMP,
                    note TEXT
                )
            """)

            # Scheduled posts table
            await db.execute("""
                CREATE TABLE IF NOT EXISTS scheduled_posts (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER,
                    tg_file_id TEXT,
                    media_type TEXT,
                    caption TEXT,
                    tags TEXT,
                    schedule_time TIMESTAMP,
                    status TEXT DEFAULT 'PENDING'
                )
            """)

            # Referrals table
            await db.execute("""
                CREATE TABLE IF NOT EXISTS referrals (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    referrer_id INTEGER,
                    referred_id INTEGER,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    reward_given BOOLEAN DEFAULT 0
                )
            """)

            # Create indexes
            await db.execute("CREATE INDEX IF NOT EXISTS idx_media_timestamp ON media(timestamp)")
            await db.execute("CREATE INDEX IF NOT EXISTS idx_media_delivered ON media(delivered)")
            await db.execute("CREATE INDEX IF NOT EXISTS idx_users_status ON users(status)")
            await db.execute("CREATE INDEX IF NOT EXISTS idx_users_last_post ON users(last_post_time)")

            await db.commit()

    def generate_referral_code(self, user_id: int) -> str:
        """Generate a unique referral code for user"""
        return base64.b32encode(str(user_id).encode()).decode().strip('=')

    def generate_media_hash(self, file_id: str, media_type: str) -> str:
        """Generate hash for media deduplication"""
        return hashlib.sha256(f"{file_id}:{media_type}".encode()).hexdigest()

    async def create_user(self, user_id: int, username: Optional[str] = None, referral_code: Optional[str] = None) -> bool:
        """Create a new user"""
        async with aiosqlite.connect(self.db_path) as db:
            try:
                ref_code = self.generate_referral_code(user_id)
                
                # Handle referral
                referred_by = None
                if referral_code:
                    cursor = await db.execute(
                        "SELECT user_id FROM users WHERE referral_code = ?",
                        (referral_code,)
                    )
                    referrer = await cursor.fetchone()
                    if referrer:
                        referred_by = referrer[0]

                await db.execute("""
                    INSERT INTO users (user_id, username, referral_code, referred_by)
                    VALUES (?, ?, ?, ?)
                """, (user_id, username, ref_code, referred_by))

                # Create referral record if referred
                if referred_by:
                    await db.execute("""
                        INSERT INTO referrals (referrer_id, referred_id)
                        VALUES (?, ?)
                    """, (referred_by, user_id))
                    
                    # Award referral points
                    await db.execute("""
                        UPDATE users SET points = points + ?
                        WHERE user_id = ?
                    """, (config.DEFAULT_REFERRAL_REWARD, referred_by))

                await db.commit()
                return True
            except aiosqlite.IntegrityError:
                return False

    async def get_user(self, user_id: int) -> Optional[Dict[str, Any]]:
        """Get user by ID"""
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            cursor = await db.execute(
                "SELECT * FROM users WHERE user_id = ?",
                (user_id,)
            )
            row = await cursor.fetchone()
            return dict(row) if row else None

    async def update_user_activity(self, user_id: int) -> bool:
        """Update user's last post time, handle streaks, and award points"""
        async with aiosqlite.connect(self.db_path) as db:
            now = datetime.now()
            today = now.date()
            
            # Get current user data
            cursor = await db.execute(
                "SELECT streak, streak_last_date, points FROM users WHERE user_id = ?",
                (user_id,)
            )
            user_data = await cursor.fetchone()
            
            if not user_data:
                return False
            
            current_streak, last_date_str, current_points = user_data
            
            # Handle streak logic
            new_streak = current_streak or 0
            points_to_add = 1  # Base points for media upload
            
            if last_date_str:
                last_date = datetime.strptime(last_date_str, "%Y-%m-%d").date()
                if today == last_date + timedelta(days=1):
                    new_streak += 1
                elif today > last_date + timedelta(days=1):
                    new_streak = 1
                # Same day posts don't change streak but still get points
            else:
                new_streak = 1
            
            # Award streak bonus points
            if new_streak > current_streak:  # New day streak
                points_to_add += 2  # Daily bonus
                if new_streak % 7 == 0:  # Weekly streak bonus
                    points_to_add += 5
                if new_streak % 30 == 0:  # Monthly streak bonus
                    points_to_add += 20

            new_points = (current_points or 0) + points_to_add

            await db.execute("""
                UPDATE users 
                SET last_post_time = ?, streak = ?, streak_last_date = ?, points = ?
                WHERE user_id = ?
            """, (now, new_streak, today, new_points, user_id))
            
            await db.commit()
            return True

    async def add_media(self, file_id: str, uploader_id: int, media_type: str, 
                       caption: Optional[str] = None, tags: Optional[str] = None) -> Optional[int]:
        """Add new media to database"""
        async with aiosqlite.connect(self.db_path) as db:
            media_hash = self.generate_media_hash(file_id, media_type)
            
            try:
                cursor = await db.execute("""
                    INSERT INTO media (tg_file_id, uploader_id, media_type, caption, tags, media_hash)
                    VALUES (?, ?, ?, ?, ?, ?)
                """, (file_id, uploader_id, media_type, caption, tags, media_hash))
                
                await db.commit()
                return cursor.lastrowid or 0
            except aiosqlite.IntegrityError:
                # Duplicate media
                return None

    async def get_undelivered_media(self) -> List[Dict[str, Any]]:
        """Get media ready for delivery (past digest delay)"""
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            cutoff_time = datetime.now() - timedelta(seconds=config.DIGEST_DELAY_SECONDS)
            
            cursor = await db.execute("""
                SELECT * FROM media 
                WHERE delivered = 0 AND timestamp <= ?
                ORDER BY timestamp ASC
                LIMIT ?
            """, (cutoff_time, config.MAX_ITEMS_PER_DIGEST))
            
            rows = await cursor.fetchall()
            return [dict(row) for row in rows]

    async def mark_media_delivered(self, media_ids: List[int]):
        """Mark media as delivered"""
        async with aiosqlite.connect(self.db_path) as db:
            placeholders = ','.join('?' * len(media_ids))
            await db.execute(f"""
                UPDATE media SET delivered = 1 
                WHERE media_id IN ({placeholders})
            """, media_ids)
            await db.commit()

    async def get_active_users(self) -> List[Dict[str, Any]]:
        """Get all active users"""
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            cursor = await db.execute(
                "SELECT * FROM users WHERE status = 'ACTIVE'"
            )
            rows = await cursor.fetchall()
            return [dict(row) for row in rows]

    async def get_inactive_users(self) -> List[Dict[str, Any]]:
        """Get users who need activity warnings based on 20 posts in 48h requirement"""
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            now = datetime.now()
            
            # Check for users with less than 20 posts in last 48 hours
            cutoff_time = now - timedelta(hours=48)
            
            cursor = await db.execute("""
                SELECT u.*, COUNT(m.media_id) as post_count
                FROM users u
                LEFT JOIN media m ON u.user_id = m.uploader_id 
                    AND m.timestamp >= ?
                WHERE u.status = 'ACTIVE'
                GROUP BY u.user_id
                HAVING post_count < ?
            """, (cutoff_time, config.MIN_POSTS_48H))
            
            rows = await cursor.fetchall()
            return [dict(row) for row in rows]

    async def ban_user(self, user_id: int, reason: str = "Inactivity"):
        """Ban a user"""
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute(
                "UPDATE users SET status = 'BANNED' WHERE user_id = ?",
                (user_id,)
            )
            await db.execute(
                "INSERT INTO bans (user_id, reason) VALUES (?, ?)",
                (user_id, reason)
            )
            await db.commit()

    async def create_approval_request(self, user_id: int) -> Optional[int]:
        """Create approval request"""
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute("""
                INSERT INTO approval_requests (user_id)
                VALUES (?)
            """, (user_id,))
            await db.commit()
            return cursor.lastrowid or 0

    async def approve_user(self, user_id: int, admin_id: int):
        """Approve banned user"""
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute(
                "UPDATE users SET status = 'ACTIVE', last_post_time = ? WHERE user_id = ?",
                (datetime.now(), user_id)
            )
            await db.execute("""
                UPDATE approval_requests 
                SET status = 'APPROVED', admin_id = ?, response_at = ?
                WHERE user_id = ? AND status = 'PENDING'
            """, (admin_id, datetime.now(), user_id))
            await db.commit()

    async def promote_admin(self, user_id: int) -> bool:
        """Promote user to admin"""
        async with aiosqlite.connect(self.db_path) as db:
            # Check if user exists
            cursor = await db.execute(
                "SELECT user_id FROM users WHERE user_id = ?",
                (user_id,)
            )
            if not await cursor.fetchone():
                return False
            
            await db.execute(
                "UPDATE users SET is_admin = TRUE WHERE user_id = ?",
                (user_id,)
            )
            await db.commit()
            return True

    async def demote_admin(self, user_id: int) -> bool:
        """Demote admin to regular user"""
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute(
                "UPDATE users SET is_admin = FALSE WHERE user_id = ?",
                (user_id,)
            )
            await db.commit()
            return True

    async def is_admin(self, user_id: int) -> bool:
        """Check if user is admin"""
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute(
                "SELECT is_admin FROM users WHERE user_id = ?",
                (user_id,)
            )
            result = await cursor.fetchone()
            return bool(result[0]) if result else False

    async def get_all_admins(self) -> List[Dict[str, Any]]:
        """Get all admin users"""
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            cursor = await db.execute(
                "SELECT user_id, username FROM users WHERE is_admin = TRUE"
            )
            rows = await cursor.fetchall()
            return [dict(row) for row in rows]

    async def get_leaderboard(self, limit: int = 20) -> List[Dict[str, Any]]:
        """Get top users by points"""
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            cursor = await db.execute("""
                SELECT user_id, username, points, streak
                FROM users 
                WHERE status = 'ACTIVE' AND points > 0
                ORDER BY points DESC, streak DESC
                LIMIT ?
            """, (limit,))
            
            rows = await cursor.fetchall()
            return [dict(row) for row in rows]

    async def get_stats(self) -> Dict[str, Any]:
        """Get platform statistics"""
        async with aiosqlite.connect(self.db_path) as db:
            # Active users
            cursor = await db.execute("SELECT COUNT(*) FROM users WHERE status = 'ACTIVE'")
            result = await cursor.fetchone()
            active_users = result[0] if result else 0
            
            # Banned users
            cursor = await db.execute("SELECT COUNT(*) FROM users WHERE status = 'BANNED'")
            result = await cursor.fetchone()
            banned_users = result[0] if result else 0
            
            # Total media
            cursor = await db.execute("SELECT COUNT(*) FROM media")
            result = await cursor.fetchone()
            total_media = result[0] if result else 0
            
            # Pending approvals
            cursor = await db.execute("SELECT COUNT(*) FROM approval_requests WHERE status = 'PENDING'")
            result = await cursor.fetchone()
            pending_approvals = result[0] if result else 0
            
            # Media today
            today = datetime.now().date()
            cursor = await db.execute(
                "SELECT COUNT(*) FROM media WHERE DATE(timestamp) = ?",
                (today,)
            )
            result = await cursor.fetchone()
            media_today = result[0] if result else 0
            
            return {
                'active_users': active_users,
                'banned_users': banned_users,
                'total_media': total_media,
                'pending_approvals': pending_approvals,
                'media_today': media_today
            }