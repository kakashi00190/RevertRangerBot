import asyncio
import logging
from datetime import datetime
from aiogram import Bot, Dispatcher, types
from aiogram.filters import Command
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
from aiogram import F
import config
from db import Database
from utils import check_rate_limit, extract_tags_from_text, format_leaderboard, format_user_stats, detect_urls, remove_urls

# Configure logging
logging.basicConfig(level=logging.INFO)

# Initialize bot and dispatcher
bot = Bot(token=config.TELEGRAM_BOT_TOKEN)
dp = Dispatcher()
db = Database()

@dp.message(Command("start"))
async def cmd_start(message: types.Message):
    """Handle /start command"""
    user_id = message.from_user.id
    username = message.from_user.username
    
    # Extract referral code if present
    referral_code = None
    if message.text and len(message.text.split()) > 1:
        referral_code = message.text.split()[1]
    
    # Check if user exists
    user = await db.get_user(user_id)
    
    if not user:
        # Create new user
        success = await db.create_user(user_id, username, referral_code)
        if success:
            await message.reply(config.WELCOME_MESSAGE)
        else:
            await message.reply("Error creating user account.")
    elif user['status'] == 'BANNED':
        # User is banned, show request approval button
        keyboard = InlineKeyboardMarkup(
            inline_keyboard=[[
                InlineKeyboardButton(text="Request Approval", callback_data=f"request_approval:{user_id}")
            ]]
        )
        await message.reply(config.BAN_MESSAGE, reply_markup=keyboard)
    else:
        # Existing active user
        await message.reply("Welcome back! " + config.WELCOME_MESSAGE)

@dp.message(Command("help"))
async def cmd_help(message: types.Message):
    """Handle /help command"""
    user_id = message.from_user.id
    help_text = config.HELP_MESSAGE
    
    # Add admin commands if user is admin
    if user_id in config.ADMIN_USER_IDS:
        help_text += """

🔴 **Admin Commands:**
/active - Show active users list
/banned - Show banned users list  
/approve <user_id> - Manually approve user
/ban <user_id> - Manually ban user
/promote <user_id> - Promote user to admin
/demote <user_id> - Demote admin to user
/admins - List all admins
/stats - Platform statistics

📬 **Admin Features:**
• Automatic approval request notifications
• Inline approval/rejection buttons
• User activity monitoring alerts
• Enhanced points system management
"""
    
    await message.reply(help_text)

@dp.message(Command("my_stats"))
async def cmd_my_stats(message: types.Message):
    """Handle /my_stats command"""
    user_id = message.from_user.id
    user = await db.get_user(user_id)
    
    if not user:
        await message.reply("You need to /start first!")
        return
    
    stats_message = format_user_stats(user)
    await message.reply(stats_message)

@dp.message(Command("leaderboard"))
async def cmd_leaderboard(message: types.Message):
    """Handle /leaderboard command"""
    users = await db.get_leaderboard(20)
    leaderboard_message = format_leaderboard(users)
    await message.reply(leaderboard_message)

@dp.message(Command("referral"))
async def cmd_referral(message: types.Message):
    """Handle /referral command"""
    user_id = message.from_user.id
    user = await db.get_user(user_id)
    
    if not user:
        await message.reply("You need to /start first!")
        return
    
    referral_code = user['referral_code']
    bot_username = (await bot.get_me()).username
    referral_link = f"https://t.me/{bot_username}?start={referral_code}"
    
    message_text = f"🔗 **Your Referral Code**: `{referral_code}`\n"
    message_text += f"🔗 **Your Referral Link**: {referral_link}\n\n"
    message_text += f"Share this link to earn {config.DEFAULT_REFERRAL_REWARD} points for each new user!"
    
    await message.reply(message_text)

@dp.message(Command("active"))
async def cmd_active(message: types.Message):
    """Handle /active command (admin only)"""
    user_id = message.from_user.id
    is_admin = user_id in config.ADMIN_USER_IDS or await db.is_admin(user_id)
    
    if not is_admin:
        await message.reply("❌ Admin command only.")
        return
    
    active_users = await db.get_active_users()
    count = len(active_users)
    
    message_text = f"👥 Active Users: {count}\n\n"
    for user in active_users[:20]:  # Show first 20
        username = user.get('username')
        display_name = f"@{username}" if username else f"User {user['user_id']}"
        last_post = user.get('last_post_time', 'Never')
        message_text += f"{display_name} (ID: {user['user_id']}) - Last: {last_post}\n"
    
    if count > 20:
        message_text += f"\n... and {count - 20} more users"
    
    await message.reply(message_text)

@dp.message(Command("stats"))
async def cmd_stats(message: types.Message):
    """Handle /stats command (admin only)"""
    user_id = message.from_user.id
    is_admin = user_id in config.ADMIN_USER_IDS or await db.is_admin(user_id)
    
    if not is_admin:
        await message.reply("❌ Admin command only.")
        return
    
    stats = await db.get_stats()
    admins = await db.get_all_admins()
    
    message_text = "📊 **Platform Statistics**\n\n"
    message_text += f"👥 Active Users: {stats['active_users']}\n"
    message_text += f"🚫 Banned Users: {stats['banned_users']}\n"
    message_text += f"📸 Total Media: {stats['total_media']}\n"
    message_text += f"📸 Media Today: {stats['media_today']}\n"
    message_text += f"⏳ Pending Approvals: {stats['pending_approvals']}\n\n"
    message_text += f"👑 Total Admins: {len(admins)}\n"
    
    await message.reply(message_text)

# Handle text messages (block links)
@dp.message(F.text)
async def handle_text_message(message: types.Message):
    """Handle text messages and block those containing only links"""
    user_id = message.from_user.id
    text = message.text or ""
    
    # Check if message contains URLs
    if detect_urls(text):
        # Remove URLs from text
        cleaned_text = remove_urls(text)
        
        # If message becomes empty or very short after removing URLs, reject it
        if len(cleaned_text.strip()) < 10:
            await message.reply("❌ Sharing links is not allowed. Please share media content instead.")
            return
        else:
            await message.reply("⚠️ Links are not allowed and have been filtered from your message.")
            return
    
    # If it's a regular text message without URLs, let user know this is a media-sharing bot
    if not text.startswith('/'):  # Don't respond to commands
        await message.reply("📸 This bot is for sharing media! Please send photos, videos, or documents instead of text messages.")

# Handle media uploads (photos, videos, documents)
@dp.message(F.photo | F.video | F.document)
async def handle_media(message: types.Message):
    """Handle media uploads"""
    user_id = message.from_user.id
    username = message.from_user.username
    
    # Check if user exists and is active
    user = await db.get_user(user_id)
    if not user:
        await message.reply("Please /start first!")
        return
    
    if user['status'] != 'ACTIVE':
        keyboard = InlineKeyboardMarkup(
            inline_keyboard=[[
                InlineKeyboardButton(text="Request Approval", callback_data=f"request_approval:{user_id}")
            ]]
        )
        await message.reply(config.BAN_MESSAGE, reply_markup=keyboard)
        return
    
    # Check rate limit
    if not check_rate_limit(user_id):
        await message.reply(
            config.RATE_LIMIT_MESSAGE.format(
                limit=config.RATE_LIMIT_COUNT,
                window=config.RATE_LIMIT_WINDOW_SECONDS
            )
        )
        return
    
    # Determine media type and file_id
    if message.photo:
        media_type = "photo"
        file_id = message.photo[-1].file_id  # Get largest photo
    elif message.video:
        media_type = "video"
        file_id = message.video.file_id
    elif message.document:
        media_type = "document"
        file_id = message.document.file_id
    else:
        await message.reply("Unsupported media type.")
        return
    
    # Extract caption and tags, remove any URLs
    caption = message.caption or ""
    
    # Remove URLs from caption
    if detect_urls(caption):
        caption = remove_urls(caption)
        if not caption.strip():  # If caption becomes empty after removing URLs
            caption = ""
    
    tags = extract_tags_from_text(caption)
    
    # Add media to database
    media_id = await db.add_media(file_id, user_id, media_type, caption, tags)
    
    if media_id is None:
        await message.reply(config.DUPLICATE_CONTENT_MESSAGE)
        return
    
    # Update user activity
    await db.update_user_activity(user_id)
    
    # Confirm upload
    tag_text = f" with tags: {tags}" if tags else ""
    success_msg = f"✅ Media uploaded successfully{tag_text}! It will be shared after digest delay."
    
    # If we removed URLs, let user know
    if detect_urls(message.caption or ""):
        success_msg += "\n\n⚠️ Note: Links were removed from your caption."
    
    await message.reply(success_msg)

@dp.message(Command("promote"))
async def cmd_promote(message: types.Message):
    """Handle /promote command (admin only)"""
    user_id = message.from_user.id
    is_admin = user_id in config.ADMIN_USER_IDS or await db.is_admin(user_id)
    
    if not is_admin:
        await message.reply("❌ Admin command only.")
        return
    
    # Parse command arguments
    args = message.text.split()
    if len(args) != 2:
        await message.reply("Usage: /promote <user_id>")
        return
    
    try:
        target_user_id = int(args[1])
    except ValueError:
        await message.reply("❌ Invalid user ID. Must be a number.")
        return
    
    # Check if user exists and promote
    success = await db.promote_admin(target_user_id)
    if success:
        # Get user info
        target_user = await db.get_user(target_user_id)
        username = target_user.get('username', f'User {target_user_id}') if target_user else f'User {target_user_id}'
        
        await message.reply(f"✅ Successfully promoted {username} (ID: {target_user_id}) to admin!")
        
        # Notify the promoted user
        try:
            await bot.send_message(
                target_user_id,
                "🎉 Congratulations! You have been promoted to admin. Use /help to see your new admin commands."
            )
        except:
            pass  # User may have blocked the bot
    else:
        await message.reply("❌ User not found or promotion failed.")

@dp.message(Command("demote"))
async def cmd_demote(message: types.Message):
    """Handle /demote command (admin only)"""
    user_id = message.from_user.id
    is_admin = user_id in config.ADMIN_USER_IDS or await db.is_admin(user_id)
    
    if not is_admin:
        await message.reply("❌ Admin command only.")
        return
    
    # Parse command arguments
    args = message.text.split()
    if len(args) != 2:
        await message.reply("Usage: /demote <user_id>")
        return
    
    try:
        target_user_id = int(args[1])
    except ValueError:
        await message.reply("❌ Invalid user ID. Must be a number.")
        return
    
    # Prevent self-demotion of main admin
    if target_user_id == user_id and user_id in config.ADMIN_USER_IDS:
        await message.reply("❌ Cannot demote yourself as main admin.")
        return
    
    # Get user info before demotion
    target_user = await db.get_user(target_user_id)
    username = target_user.get('username', f'User {target_user_id}') if target_user else f'User {target_user_id}'
    
    # Demote user
    success = await db.demote_admin(target_user_id)
    if success:
        await message.reply(f"✅ Successfully demoted {username} (ID: {target_user_id}) from admin.")
        
        # Notify the demoted user
        try:
            await bot.send_message(
                target_user_id,
                "📉 You have been demoted from admin status. You can still use regular user commands."
            )
        except:
            pass  # User may have blocked the bot
    else:
        await message.reply("❌ Demotion failed.")

@dp.message(Command("admins"))
async def cmd_admins(message: types.Message):
    """Handle /admins command (admin only)"""
    user_id = message.from_user.id
    is_admin = user_id in config.ADMIN_USER_IDS or await db.is_admin(user_id)
    
    if not is_admin:
        await message.reply("❌ Admin command only.")
        return
    
    # Get all admins
    db_admins = await db.get_all_admins()
    
    message_text = "👑 **Admin List**\n\n"
    
    # Add config admins
    for admin_id in config.ADMIN_USER_IDS:
        admin_user = await db.get_user(admin_id)
        username = admin_user.get('username') if admin_user else None
        display_name = f"@{username}" if username else f"User {admin_id}"
        message_text += f"🔹 {display_name} (ID: {admin_id}) - Main Admin\n"
    
    # Add promoted admins
    for admin in db_admins:
        admin_id = admin['user_id']
        if admin_id not in config.ADMIN_USER_IDS:  # Don't duplicate main admins
            username = admin.get('username')
            display_name = f"@{username}" if username else f"User {admin_id}"
            message_text += f"🔸 {display_name} (ID: {admin_id}) - Promoted Admin\n"
    
    if len(config.ADMIN_USER_IDS) == 0 and len(db_admins) == 0:
        message_text += "No admins found."
    
    await message.reply(message_text)

@dp.callback_query(F.data.startswith("request_approval:"))
async def handle_approval_request(callback: types.CallbackQuery):
    """Handle approval request button"""
    user_id = int(callback.data.split(":")[1])
    
    # Create approval request
    request_id = await db.create_approval_request(user_id)
    
    if request_id:
        await callback.message.edit_text("✅ Approval request submitted. An admin will review it soon.")
        
        # Notify admins
        user = await db.get_user(user_id)
        username = user.get('username', 'Unknown') if user else 'Unknown'
        last_post = user.get('last_post_time', 'Never') if user else 'Never'
        
        admin_message = f"📩 **Approval Request**\n\n"
        admin_message += f"👤 User: @{username} (ID: {user_id})\n"
        admin_message += f"📅 Last post: {last_post}\n"
        admin_message += f"🔥 Streak: {user.get('streak', 0) if user else 0}\n"
        
        admin_keyboard = InlineKeyboardMarkup(
            inline_keyboard=[[
                InlineKeyboardButton(text="Approve ✅", callback_data=f"approve:{user_id}"),
                InlineKeyboardButton(text="Reject ❌", callback_data=f"reject:{user_id}")
            ]]
        )
        
        for admin_id in config.ADMIN_USER_IDS:
            try:
                await bot.send_message(admin_id, admin_message, reply_markup=admin_keyboard)
            except Exception as e:
                logging.error(f"Failed to notify admin {admin_id}: {e}")
    else:
        await callback.message.edit_text("❌ Error submitting approval request.")

@dp.callback_query(F.data.startswith("approve:"))
async def handle_approve(callback: types.CallbackQuery):
    """Handle admin approval"""
    if callback.from_user.id not in config.ADMIN_USER_IDS:
        await callback.answer("❌ Admin only.")
        return
    
    user_id = int(callback.data.split(":")[1])
    admin_id = callback.from_user.id
    
    # Approve user
    await db.approve_user(user_id, admin_id)
    
    # Update message
    await callback.message.edit_text("✅ User approved!")
    
    # Notify user
    try:
        await bot.send_message(
            user_id,
            "✅ **Approved!** You can now post media again. Follow the rules: post media or get banned."
        )
    except Exception as e:
        logging.error(f"Failed to notify approved user {user_id}: {e}")

@dp.callback_query(F.data.startswith("reject:"))
async def handle_reject(callback: types.CallbackQuery):
    """Handle admin rejection"""
    if callback.from_user.id not in config.ADMIN_USER_IDS:
        await callback.answer("❌ Admin only.")
        return
    
    user_id = int(callback.data.split(":")[1])
    
    # Update message
    await callback.message.edit_text("❌ User rejected.")
    
    # Notify user
    try:
        await bot.send_message(
            user_id,
            "❌ Your approval request was rejected. Contact an admin for more information."
        )
    except Exception as e:
        logging.error(f"Failed to notify rejected user {user_id}: {e}")

async def main():
    """Main function to start the bot"""
    # Initialize database
    await db.init_db()
    
    # Start polling
    logging.info("Starting MediaVaultBot...")
    await dp.start_polling(bot)

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logging.info("Bot stopped.")