#!/usr/bin/env python3

import os
import asyncio
from datetime import datetime, timedelta
from flask import Flask, render_template, request, redirect, url_for, flash, session, jsonify
from functools import wraps
import hashlib
import json
import secrets
import time
from admin_db import AdminDatabase
import config

app = Flask(__name__)
app.secret_key = os.environ.get('FLASK_SECRET_KEY', 'your-secret-key-change-this')

# Initialize admin database
admin_db = AdminDatabase()

# Secure admin authentication
ADMIN_PASSWORD = os.environ.get('ADMIN_PASSWORD', 'TempPass2024!@#$')
ADMIN_PASSWORD_HASH = hashlib.pbkdf2_hmac('sha256', ADMIN_PASSWORD.encode(), b'mediavault_salt_2024', 100000).hex()

# Security settings
MAX_LOGIN_ATTEMPTS = 5
LOCKOUT_DURATION = 900  # 15 minutes in seconds
SESSION_TIMEOUT = 1800  # 30 minutes in seconds

# In-memory storage for login attempts (use Redis in production)
login_attempts = {}
locked_ips = {}

def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'logged_in' not in session:
            return redirect(url_for('login'))
        
        # Check session timeout
        if 'login_time' in session:
            if time.time() - session['login_time'] > SESSION_TIMEOUT:
                session.clear()
                flash('Session expired. Please log in again.', 'info')
                return redirect(url_for('login'))
        
        # Update last activity
        session['last_activity'] = time.time()
        return f(*args, **kwargs)
    return decorated_function

def check_rate_limit(ip):
    """Check if IP is rate limited"""
    current_time = time.time()
    
    # Clean expired lockouts
    expired_ips = [ip for ip, lock_time in locked_ips.items() if current_time - lock_time > LOCKOUT_DURATION]
    for ip in expired_ips:
        del locked_ips[ip]
        if ip in login_attempts:
            del login_attempts[ip]
    
    # Check if IP is locked
    if ip in locked_ips:
        return False
    
    return True

def record_failed_attempt(ip):
    """Record failed login attempt"""
    current_time = time.time()
    
    if ip not in login_attempts:
        login_attempts[ip] = []
    
    login_attempts[ip].append(current_time)
    
    # Remove attempts older than lockout duration
    login_attempts[ip] = [t for t in login_attempts[ip] if current_time - t < LOCKOUT_DURATION]
    
    # Lock IP if too many attempts
    if len(login_attempts[ip]) >= MAX_LOGIN_ATTEMPTS:
        locked_ips[ip] = current_time
        return True
    
    return False

def run_async(coro):
    """Helper to run async functions in Flask routes"""
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    try:
        return loop.run_until_complete(coro)
    finally:
        loop.close()

@app.route('/login', methods=['GET', 'POST'])
def login():
    client_ip = request.environ.get('REMOTE_ADDR', 'unknown')
    
    # Check rate limiting
    if not check_rate_limit(client_ip):
        flash(f'Too many failed attempts. Try again in {LOCKOUT_DURATION//60} minutes.', 'error')
        return render_template('login.html', locked=True)
    
    if request.method == 'POST':
        password = request.form.get('password', '')
        
        # Hash the provided password
        provided_hash = hashlib.pbkdf2_hmac('sha256', password.encode(), b'mediavault_salt_2024', 100000).hex()
        
        if provided_hash == ADMIN_PASSWORD_HASH:
            # Successful login
            session.clear()  # Clear any existing session data
            session['logged_in'] = True
            session['login_time'] = time.time()
            session['last_activity'] = time.time()
            session['session_token'] = secrets.token_urlsafe(32)
            
            # Clear failed attempts for this IP
            if client_ip in login_attempts:
                del login_attempts[client_ip]
            if client_ip in locked_ips:
                del locked_ips[client_ip]
                
            flash('Successfully logged in!', 'success')
            return redirect(url_for('dashboard'))
        else:
            # Failed login
            is_locked = record_failed_attempt(client_ip)
            remaining_attempts = MAX_LOGIN_ATTEMPTS - len(login_attempts.get(client_ip, []))
            
            if is_locked:
                flash(f'Too many failed attempts. Account locked for {LOCKOUT_DURATION//60} minutes.', 'error')
            else:
                flash(f'Invalid password! {remaining_attempts} attempts remaining.', 'error')
    
    return render_template('login.html')

@app.route('/logout')
def logout():
    session.clear()
    flash('You have been logged out securely.', 'info')
    return redirect(url_for('login'))

@app.route('/forgot-password', methods=['GET', 'POST'])
def forgot_password():
    if request.method == 'POST':
        email = request.form.get('email', '')
        
        # Validate email (basic check)
        if not email or '@' not in email:
            flash('Please enter a valid email address.', 'error')
            return render_template('forgot_password.html')
        
        # For security, only allow admin email
        admin_email = 'devraj4812@gmail.com'
        if email.lower() != admin_email.lower():
            flash('Email sent! If this email is associated with an admin account, you will receive reset instructions.', 'info')
            return render_template('forgot_password.html')
        
        # Generate a secure reset token
        reset_token = secrets.token_urlsafe(32)
        reset_time = time.time()
        
        # Store reset token (in production, use database)
        session['reset_token'] = reset_token
        session['reset_time'] = reset_time
        session['reset_email'] = email
        
        # Display token in console for development (in production, send via email)
        print(f"\n🔑 PASSWORD RESET REQUEST")
        print(f"📧 Email: {email}")
        print(f"🎟️  Token: {reset_token}")
        print(f"⏰ Expires: 15 minutes")
        print(f"🔗 Use at: /reset-password")
        print(f"========================\n")
        
        flash(f'Password reset token has been generated for {email}. Check the server console for your reset token.', 'success')
        
        return redirect(url_for('reset_password'))
    
    return render_template('forgot_password.html')

@app.route('/reset-password', methods=['GET', 'POST'])
def reset_password():
    # Check if we have a valid reset session first
    if ('reset_token' not in session or 
        'reset_time' not in session or 
        time.time() - session['reset_time'] > 900):
        flash('No active reset session or token expired. Please request a new password reset.', 'error')
        return redirect(url_for('forgot_password'))
    
    if request.method == 'POST':
        token = request.form.get('token', '')
        new_password = request.form.get('new_password', '')
        confirm_password = request.form.get('confirm_password', '')
        
        if token != session['reset_token']:
            flash('Invalid reset token. Please check the server console for the correct token.', 'error')
            return render_template('reset_password.html', email=session.get('reset_email', ''))
        
        # Validate password
        if new_password != confirm_password:
            flash('Passwords do not match.', 'error')
            return render_template('reset_password.html', email=session.get('reset_email', ''))
        
        if len(new_password) < 12:
            flash('Password must be at least 12 characters long.', 'error')
            return render_template('reset_password.html', email=session.get('reset_email', ''))
        
        # Validate password strength
        if not any(c.isupper() for c in new_password):
            flash('Password must contain at least one uppercase letter.', 'error')
            return render_template('reset_password.html', email=session.get('reset_email', ''))
        
        if not any(c.islower() for c in new_password):
            flash('Password must contain at least one lowercase letter.', 'error')
            return render_template('reset_password.html', email=session.get('reset_email', ''))
        
        if not any(c.isdigit() for c in new_password):
            flash('Password must contain at least one number.', 'error')
            return render_template('reset_password.html', email=session.get('reset_email', ''))
        
        # Update password in runtime (temporarily stored in global)
        global ADMIN_PASSWORD_HASH
        ADMIN_PASSWORD_HASH = hashlib.pbkdf2_hmac('sha256', new_password.encode(), b'mediavault_salt_2024', 100000).hex()
        
        # Clear reset session
        session.pop('reset_token', None)
        session.pop('reset_time', None)
        session.pop('reset_email', None)
        
        flash('Password reset successful! Your new password is now active. Please log in.', 'success')
        
        print(f"\n✅ PASSWORD UPDATED")
        print(f"📧 Email: {session.get('reset_email', 'N/A')}")
        print(f"🔒 Password has been updated successfully")
        print(f"🎯 New password is now active")
        print(f"========================\n")
        
        return redirect(url_for('login'))
    
    return render_template('reset_password.html', email=session.get('reset_email', ''))

@app.route('/')
@login_required
def dashboard():
    stats = run_async(admin_db.get_comprehensive_stats())
    recent_users = run_async(admin_db.get_recent_users(10))
    recent_media = run_async(admin_db.get_recent_media(10))
    
    return render_template('dashboard.html', 
                         stats=stats, 
                         recent_users=recent_users,
                         recent_media=recent_media)

@app.route('/users')
@login_required
def users():
    filter_type = request.args.get('filter', 'all')
    search = request.args.get('search', '')
    
    users_data = run_async(admin_db.get_users_filtered(filter_type, search))
    
    return render_template('users.html', 
                         users=users_data, 
                         filter_type=filter_type,
                         search=search)

@app.route('/users/<int:user_id>')
@login_required
def user_detail(user_id):
    user_data = run_async(admin_db.get_user_detailed(user_id))
    user_media = run_async(admin_db.get_user_media(user_id, 20))
    
    if not user_data:
        flash('User not found!', 'error')
        return redirect(url_for('users'))
    
    return render_template('user_detail.html', 
                         user=user_data, 
                         media=user_media)

@app.route('/ban_user/<int:user_id>', methods=['POST'])
@login_required
def ban_user(user_id):
    success = run_async(admin_db.ban_user_admin(user_id))
    if success:
        flash(f'User {user_id} has been banned!', 'success')
    else:
        flash('Failed to ban user!', 'error')
    return redirect(url_for('user_detail', user_id=user_id))

@app.route('/approve_user/<int:user_id>', methods=['POST'])
@login_required
def approve_user(user_id):
    success = run_async(admin_db.approve_user_admin(user_id))
    if success:
        flash(f'User {user_id} has been approved!', 'success')
    else:
        flash('Failed to approve user!', 'error')
    return redirect(url_for('user_detail', user_id=user_id))

@app.route('/promote_user/<int:user_id>', methods=['POST'])
@login_required
def promote_user(user_id):
    success = run_async(admin_db.promote_admin(user_id))
    if success:
        flash(f'User {user_id} has been promoted to admin!', 'success')
    else:
        flash('Failed to promote user!', 'error')
    return redirect(url_for('user_detail', user_id=user_id))

@app.route('/demote_user/<int:user_id>', methods=['POST'])
@login_required
def demote_user(user_id):
    success = run_async(admin_db.demote_admin(user_id))
    if success:
        flash(f'User {user_id} has been demoted!', 'success')
    else:
        flash('Failed to demote user!', 'error')
    return redirect(url_for('user_detail', user_id=user_id))

@app.route('/unban_user/<int:user_id>', methods=['POST'])
@login_required
def unban_user(user_id):
    success = run_async(admin_db.unban_user_admin(user_id))
    if success:
        flash(f'User {user_id} has been unbanned!', 'success')
    else:
        flash('Failed to unban user!', 'error')
    return redirect(url_for('user_detail', user_id=user_id))

@app.route('/approvals')
@login_required
def approvals():
    approvals_data = run_async(admin_db.get_pending_approvals())
    return render_template('approvals.html', approvals=approvals_data)

@app.route('/approvals/approve/<int:request_id>', methods=['POST'])
@login_required
def approve_request(request_id):
    admin_id = 1  # You might want to track actual admin user ID
    success = run_async(admin_db.approve_request(request_id, admin_id))
    if success:
        flash('Approval request approved successfully!', 'success')
    else:
        flash('Failed to approve request!', 'error')
    return redirect(url_for('approvals'))

@app.route('/approvals/reject/<int:request_id>', methods=['POST'])
@login_required
def reject_request(request_id):
    admin_id = 1  # You might want to track actual admin user ID
    success = run_async(admin_db.reject_request(request_id, admin_id))
    if success:
        flash('Approval request rejected.', 'info')
    else:
        flash('Failed to reject request!', 'error')
    return redirect(url_for('approvals'))

@app.route('/media')
@login_required
def media():
    filter_type = request.args.get('filter', 'recent')
    page = int(request.args.get('page', 1))
    per_page = 50
    
    media_data = run_async(admin_db.get_media_paginated(filter_type, page, per_page))
    
    return render_template('media.html', 
                         media=media_data['items'],
                         pagination=media_data['pagination'],
                         filter_type=filter_type)

@app.route('/admins')
@login_required
def admins():
    admins_data = run_async(admin_db.get_all_admins_detailed())
    
    return render_template('admins.html', admins=admins_data)

@app.route('/settings')
@login_required
def settings():
    return render_template('settings.html', config=config)

@app.route('/settings/edit')
@login_required
def settings_edit():
    return render_template('settings_edit.html', config=config)

@app.route('/settings/save', methods=['POST'])
@login_required
def settings_save():
    """Save settings to a configuration file"""
    import os
    
    # Create a settings override file
    settings_file = "config_override.py"
    
    settings_content = "# Bot Settings Override\n# Auto-generated from admin panel\n\n"
    
    # Get form data and validate
    settings = {}
    try:
        settings['RATE_LIMIT_COUNT'] = int(request.form.get('RATE_LIMIT_COUNT', config.RATE_LIMIT_COUNT))
        settings['RATE_LIMIT_WINDOW_SECONDS'] = int(request.form.get('RATE_LIMIT_WINDOW_SECONDS', config.RATE_LIMIT_WINDOW_SECONDS))
        settings['INACTIVITY_DAYS'] = int(request.form.get('INACTIVITY_DAYS', config.INACTIVITY_DAYS))
        settings['MIN_POSTS_48H'] = int(request.form.get('MIN_POSTS_48H', config.MIN_POSTS_48H))
        settings['DIGEST_DELAY_SECONDS'] = int(request.form.get('DIGEST_DELAY_SECONDS', config.DIGEST_DELAY_SECONDS))
        settings['MAX_UPLOAD_SIZE_MB'] = int(request.form.get('MAX_UPLOAD_SIZE_MB', config.MAX_UPLOAD_SIZE_MB))
        settings['MAX_ITEMS_PER_DIGEST'] = int(request.form.get('MAX_ITEMS_PER_DIGEST', config.MAX_ITEMS_PER_DIGEST))
        settings['DEFAULT_REFERRAL_REWARD'] = int(request.form.get('DEFAULT_REFERRAL_REWARD', config.DEFAULT_REFERRAL_REWARD))
        
        # Write settings to file
        for key, value in settings.items():
            settings_content += f"{key} = {value}\n"
        
        with open(settings_file, 'w') as f:
            f.write(settings_content)
            
        flash(f'Settings saved successfully! Please restart the bot services for changes to take effect.', 'success')
        
        # Update current config object for immediate display
        for key, value in settings.items():
            setattr(config, key, value)
            
    except ValueError as e:
        flash(f'Invalid setting values provided: {str(e)}', 'error')
    except Exception as e:
        flash(f'Failed to save settings: {str(e)}', 'error')
    
    return redirect(url_for('settings'))

@app.route('/api/stats')
@login_required
def api_stats():
    """API endpoint for real-time stats updates"""
    stats = run_async(admin_db.get_comprehensive_stats())
    return jsonify(stats)

@app.route('/api/activity')
@login_required
def api_activity():
    """API endpoint for recent activity"""
    hours = int(request.args.get('hours', 24))
    activity = run_async(admin_db.get_recent_activity(hours))
    return jsonify(activity)

if __name__ == '__main__':
    # Create tables if they don't exist
    run_async(admin_db.initialize())
    app.run(host='0.0.0.0', port=5000, debug=True)