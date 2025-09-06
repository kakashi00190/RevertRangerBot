# MediaVault Bot

## Overview

MediaVault Bot is a comprehensive Telegram bot system that facilitates media sharing among users in a closed community. Users automatically start receiving media from all active users after joining. The bot includes gamification features, activity monitoring, administrative controls, and a professional web-based admin panel to maintain an engaged community.

The bot operates on an activity-based model where users must post at least 20 media every 48 hours to remain active and continue receiving content from others. This encourages consistent participation and content contribution.

**Complete Features:**
- Telegram Bot with advanced media sharing
- Professional Web Admin Panel
- Real-time statistics and monitoring
- User management with promotion system
- Enhanced points and streak system
- Comprehensive admin controls

## User Preferences

Preferred communication style: Simple, everyday language.

## System Architecture

### Backend Architecture
- **Framework**: Built using aiogram for Telegram Bot API integration
- **Asynchronous Design**: Uses async/await pattern throughout for handling concurrent bot operations
- **Modular Structure**: Separated into distinct modules (bot.py, db.py, utils.py, workers.py, config.py) for maintainability

### Data Storage
- **Primary Database**: SQLite for storing user profiles, media metadata, ban records, and referral data
- **In-Memory Cache**: Redis for rate limiting, temporary data, and worker queue coordination
- **Media Storage**: Leverages Telegram's file storage via file_id references rather than local storage

### Message Processing Pipeline
- **Digest Mode**: Media posts are queued and delivered in batches after a configurable delay (default 5 minutes)
- **Background Workers**: RQ (Redis Queue) workers handle digest delivery and scheduled tasks
- **Rate Limiting**: Redis-based rate limiting prevents spam (30 media per minute default)
- **Deduplication**: Hash-based duplicate detection prevents identical media from being redistributed

### User Management System
- **Activity Monitoring**: Tracks user posting frequency with automated warnings at 48h and 24h before auto-ban
- **Status Management**: Users can be ACTIVE, BANNED, or PENDING approval
- **Referral System**: Users can invite others with unique referral codes for point rewards

### Gamification Features
- **Points System**: Users earn points for activity and referrals
- **Streak Tracking**: Consecutive active days are tracked and displayed
- **Leaderboards**: User rankings based on points and activity

### Administrative Controls
- **Admin Commands**: Special privileges for designated admin users
- **Ban Appeals**: Banned users can request approval through inline keyboard interactions
- **Content Moderation**: Admins can manage user status and content
- **Web Admin Panel**: Professional web interface for comprehensive bot management

### Web Admin Panel Features
- **Real-time Dashboard**: Live statistics, recent users, and media activity
- **User Management**: Search, filter, view details, ban/approve users
- **Admin Management**: Promote/demote admins, view admin privileges
- **Media Monitoring**: Browse all uploaded media with filtering options
- **Settings Overview**: Complete bot configuration and system status
- **Responsive Design**: Works on desktop, tablet, and mobile devices
- **Secure Access**: Password-protected admin authentication

## External Dependencies

### Core Services
- **Telegram Bot API**: Primary interface for bot operations via aiogram library
- **Redis**: Used for rate limiting, caching, and RQ worker queues
- **SQLite**: Local database for persistent data storage

### Python Libraries
- **aiogram**: Modern Telegram Bot API framework with async support
- **aiosqlite**: Asynchronous SQLite database interface
- **redis**: Redis client for caching and queue operations
- **rq**: Redis-based job queue for background task processing

### Configuration Management
- **Environment Variables**: All configuration values are externalized via environment variables
- **Fallback Defaults**: Sensible defaults provided for all configurable parameters

### Deployment Considerations
- **Docker Ready**: Architecture designed for containerized deployment
- **Scalable Workers**: Background job processing can be scaled independently
- **Stateless Design**: Bot instances can be horizontally scaled with shared Redis/SQLite backend