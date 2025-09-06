#!/usr/bin/env python3

import aiosqlite
from datetime import datetime, timedelta
from typing import List, Dict, Any, Optional
import json
import math

class AdminDatabase:
    def __init__(self, db_path: str = "mediavault.db"):
        self.db_path = db_path

    async def initialize(self):
        """Initialize database connection and ensure tables exist"""
        # The main database tables are already created by the bot
        pass

    async def get_comprehensive_stats(self) -> Dict[str, Any]:
        """Get comprehensive bot statistics"""
        async with aiosqlite.connect(self.db_path) as db:
            stats = {}
            
            # User statistics
            cursor = await db.execute("SELECT COUNT(*) FROM users WHERE status = 'ACTIVE'")
            stats['active_users'] = (await cursor.fetchone())[0]
            
            cursor = await db.execute("SELECT COUNT(*) FROM users WHERE status = 'BANNED'")
            stats['banned_users'] = (await cursor.fetchone())[0]
            
            cursor = await db.execute("SELECT COUNT(*) FROM users")
            stats['total_users'] = (await cursor.fetchone())[0]
            
            # Admin count
            cursor = await db.execute("SELECT COUNT(*) FROM users WHERE is_admin = TRUE")
            stats['admin_count'] = (await cursor.fetchone())[0]
            
            # Media statistics
            cursor = await db.execute("SELECT COUNT(*) FROM media")
            stats['total_media'] = (await cursor.fetchone())[0]
            
            # Today's media
            today = datetime.now().date()
            cursor = await db.execute(
                "SELECT COUNT(*) FROM media WHERE DATE(timestamp) = ?",
                (today,)
            )
            stats['media_today'] = (await cursor.fetchone())[0]
            
            # This week's media
            week_ago = today - timedelta(days=7)
            cursor = await db.execute(
                "SELECT COUNT(*) FROM media WHERE DATE(timestamp) >= ?",
                (week_ago,)
            )
            stats['media_this_week'] = (await cursor.fetchone())[0]
            
            # Pending approvals
            cursor = await db.execute(
                "SELECT COUNT(*) FROM approval_requests WHERE status = 'PENDING'"
            )
            stats['pending_approvals'] = (await cursor.fetchone())[0]
            
            # Average points
            cursor = await db.execute(
                "SELECT AVG(points) FROM users WHERE status = 'ACTIVE' AND points > 0"
            )
            result = await cursor.fetchone()
            stats['avg_points'] = round(result[0] if result[0] else 0, 1)
            
            # Top streak
            cursor = await db.execute(
                "SELECT MAX(streak) FROM users WHERE status = 'ACTIVE'"
            )
            result = await cursor.fetchone()
            stats['top_streak'] = result[0] if result[0] else 0
            
            return stats

    async def get_recent_users(self, limit: int = 10) -> List[Dict[str, Any]]:
        """Get recently joined users"""
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            cursor = await db.execute("""
                SELECT user_id, username, status, joined_at, points, streak
                FROM users 
                ORDER BY joined_at DESC 
                LIMIT ?
            """, (limit,))
            
            rows = await cursor.fetchall()
            return [dict(row) for row in rows]

    async def get_recent_media(self, limit: int = 10) -> List[Dict[str, Any]]:
        """Get recently uploaded media"""
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            cursor = await db.execute("""
                SELECT m.media_id, m.uploader_id as user_id, m.media_type, m.timestamp as created_at,
                       u.username
                FROM media m
                LEFT JOIN users u ON m.uploader_id = u.user_id
                ORDER BY m.timestamp DESC 
                LIMIT ?
            """, (limit,))
            
            rows = await cursor.fetchall()
            return [dict(row) for row in rows]

    async def get_users_filtered(self, filter_type: str = 'all', search: str = '') -> List[Dict[str, Any]]:
        """Get users with filtering and search"""
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            
            base_query = """
                SELECT user_id, username, status, joined_at, last_post_time, 
                       points, streak, is_admin
                FROM users
            """
            
            conditions = []
            params = []
            
            if filter_type == 'active':
                conditions.append("status = 'ACTIVE'")
            elif filter_type == 'banned':
                conditions.append("status = 'BANNED'")
            elif filter_type == 'admins':
                conditions.append("is_admin = TRUE")
            
            if search:
                conditions.append("(username LIKE ? OR user_id = ?)")
                params.extend([f"%{search}%", search if search.isdigit() else 0])
            
            if conditions:
                base_query += " WHERE " + " AND ".join(conditions)
            
            base_query += " ORDER BY joined_at DESC LIMIT 1000"
            
            cursor = await db.execute(base_query, params)
            rows = await cursor.fetchall()
            return [dict(row) for row in rows]

    async def get_user_detailed(self, user_id: int) -> Optional[Dict[str, Any]]:
        """Get detailed user information"""
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            cursor = await db.execute("""
                SELECT user_id, username, status, joined_at, last_post_time,
                       points, streak, is_admin, streak_last_date
                FROM users 
                WHERE user_id = ?
            """, (user_id,))
            
            result = await cursor.fetchone()
            if not result:
                return None
            
            user_data = dict(result)
            
            # Get media count
            cursor = await db.execute(
                "SELECT COUNT(*) FROM media WHERE uploader_id = ?",
                (user_id,)
            )
            user_data['media_count'] = (await cursor.fetchone())[0]
            
            # Get referral info
            cursor = await db.execute(
                "SELECT referral_code FROM users WHERE user_id = ?",
                (user_id,)
            )
            ref_data = await cursor.fetchone()
            if ref_data:
                user_data['referral_code'] = ref_data[0]
                
                # Count referrals
                cursor = await db.execute(
                    "SELECT COUNT(*) FROM referrals WHERE referrer_id = ?",
                    (user_id,)
                )
                referral_count = await cursor.fetchone()
                user_data['referrals_count'] = referral_count[0] if referral_count else 0
            else:
                user_data['referral_code'] = None
                user_data['referrals_count'] = 0
            
            return user_data

    async def get_user_media(self, user_id: int, limit: int = 20) -> List[Dict[str, Any]]:
        """Get user's uploaded media"""
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            cursor = await db.execute("""
                SELECT media_id, media_type, tg_file_id as file_id, timestamp as created_at
                FROM media 
                WHERE uploader_id = ?
                ORDER BY timestamp DESC 
                LIMIT ?
            """, (user_id, limit))
            
            rows = await cursor.fetchall()
            return [dict(row) for row in rows]

    async def get_media_paginated(self, filter_type: str = 'recent', page: int = 1, per_page: int = 50) -> Dict[str, Any]:
        """Get paginated media with filtering"""
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            
            # Count total items
            count_query = """
                SELECT COUNT(*) FROM media m
                LEFT JOIN users u ON m.user_id = u.user_id
            """
            
            base_query = """
                SELECT m.media_id, m.uploader_id as user_id, m.media_type, m.tg_file_id as file_id, m.timestamp as created_at,
                       u.username, u.status as user_status
                FROM media m
                LEFT JOIN users u ON m.uploader_id = u.user_id
            """
            
            if filter_type == 'today':
                today = datetime.now().date()
                count_query += f" WHERE DATE(m.timestamp) = '{today}'"
                base_query += f" WHERE DATE(m.timestamp) = '{today}'"
            elif filter_type == 'week':
                week_ago = datetime.now().date() - timedelta(days=7)
                count_query += f" WHERE DATE(m.timestamp) >= '{week_ago}'"
                base_query += f" WHERE DATE(m.timestamp) >= '{week_ago}'"
            
            # Get total count
            cursor = await db.execute(count_query)
            total = (await cursor.fetchone())[0]
            
            # Calculate pagination
            total_pages = math.ceil(total / per_page)
            offset = (page - 1) * per_page
            
            # Get paginated results
            base_query += " ORDER BY m.timestamp DESC LIMIT ? OFFSET ?"
            cursor = await db.execute(base_query, (per_page, offset))
            rows = await cursor.fetchall()
            
            return {
                'items': [dict(row) for row in rows],
                'pagination': {
                    'page': page,
                    'per_page': per_page,
                    'total': total,
                    'total_pages': total_pages,
                    'has_prev': page > 1,
                    'has_next': page < total_pages
                }
            }

    async def get_all_admins_detailed(self) -> List[Dict[str, Any]]:
        """Get all admins with detailed information"""
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            cursor = await db.execute("""
                SELECT user_id, username, joined_at, points, streak, 
                       last_post_time, is_admin
                FROM users 
                WHERE is_admin = TRUE
                ORDER BY joined_at ASC
            """)
            
            rows = await cursor.fetchall()
            return [dict(row) for row in rows]

    async def get_recent_activity(self, hours: int = 24) -> List[Dict[str, Any]]:
        """Get recent bot activity"""
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            since = datetime.now() - timedelta(hours=hours)
            
            # Get recent media uploads
            cursor = await db.execute("""
                SELECT 'media_upload' as activity_type, m.timestamp as timestamp,
                       m.uploader_id as user_id, u.username, m.media_type
                FROM media m
                LEFT JOIN users u ON m.uploader_id = u.user_id
                WHERE m.timestamp >= ?
                ORDER BY m.timestamp DESC
                LIMIT 100
            """, (since,))
            
            activities = [dict(row) for row in await cursor.fetchall()]
            
            # Get recent user joins
            cursor = await db.execute("""
                SELECT 'user_join' as activity_type, joined_at as timestamp,
                       user_id, username, NULL as media_type
                FROM users
                WHERE joined_at >= ?
                ORDER BY joined_at DESC
                LIMIT 50
            """, (since,))
            
            activities.extend([dict(row) for row in await cursor.fetchall()])
            
            # Sort by timestamp
            activities.sort(key=lambda x: x['timestamp'], reverse=True)
            return activities[:100]

    # Helper methods for admin actions
    async def ban_user_admin(self, user_id: int) -> bool:
        """Ban user (admin panel action)"""
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute(
                "UPDATE users SET status = 'BANNED' WHERE user_id = ?",
                (user_id,)
            )
            await db.commit()
            return True

    async def approve_user_admin(self, user_id: int) -> bool:
        """Approve user (admin panel action)"""
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute(
                "UPDATE users SET status = 'ACTIVE', last_post_time = ? WHERE user_id = ?",
                (datetime.now(), user_id)
            )
            await db.commit()
            return True

    async def unban_user_admin(self, user_id: int) -> bool:
        """Unban user (admin panel action)"""
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute(
                "UPDATE users SET status = 'ACTIVE', last_post_time = ? WHERE user_id = ?",
                (datetime.now(), user_id)
            )
            await db.commit()
            return True

    async def promote_admin(self, user_id: int) -> bool:
        """Promote user to admin"""
        async with aiosqlite.connect(self.db_path) as db:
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

    async def get_pending_approvals(self) -> List[Dict[str, Any]]:
        """Get all pending approval requests"""
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            cursor = await db.execute("""
                SELECT ar.request_id, ar.user_id, ar.requested_at, ar.note,
                       u.username, u.status, u.joined_at
                FROM approval_requests ar
                LEFT JOIN users u ON ar.user_id = u.user_id
                WHERE ar.status = 'PENDING'
                ORDER BY ar.requested_at DESC
            """)
            rows = await cursor.fetchall()
            return [dict(row) for row in rows]

    async def approve_request(self, request_id: int, admin_id: int) -> bool:
        """Approve a pending request"""
        async with aiosqlite.connect(self.db_path) as db:
            # Update approval request
            await db.execute("""
                UPDATE approval_requests 
                SET status = 'APPROVED', admin_id = ?, response_at = ?
                WHERE request_id = ?
            """, (admin_id, datetime.now(), request_id))
            
            # Get user_id from request
            cursor = await db.execute(
                "SELECT user_id FROM approval_requests WHERE request_id = ?",
                (request_id,)
            )
            result = await cursor.fetchone()
            
            if result:
                user_id = result[0]
                # Unban the user
                await db.execute(
                    "UPDATE users SET status = 'ACTIVE', last_post_time = ? WHERE user_id = ?",
                    (datetime.now(), user_id)
                )
            
            await db.commit()
            return True

    async def reject_request(self, request_id: int, admin_id: int) -> bool:
        """Reject a pending request"""
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("""
                UPDATE approval_requests 
                SET status = 'REJECTED', admin_id = ?, response_at = ?
                WHERE request_id = ?
            """, (admin_id, datetime.now(), request_id))
            await db.commit()
            return True