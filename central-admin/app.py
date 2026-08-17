"""
Magic Vand - AI — Central Analytics & Admin Dashboard Server
=============================================================
A central telemetry server that receives pings from user extensions
and provides a password-protected admin dashboard.

Run locally or deploy to Render/PythonAnywhere.
"""

import os
import sqlite3
from datetime import datetime, timedelta
from flask import Flask, request, jsonify, render_template, redirect, url_for, session
from flask_cors import CORS

app = Flask(__name__)
CORS(app)

# Settings
app.secret_key = os.environ.get('SECRET_KEY', 'magic_vand_super_secret_key_1298')
ADMIN_PASSWORD = os.environ.get('ADMIN_PASSWORD', 'admin123') # Change this in production
DB_PATH = os.environ.get('DB_PATH', 'telemetry.db')

# ─── Database Setup ───

def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    with get_db() as conn:
        conn.execute('''
            CREATE TABLE IF NOT EXISTS installs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                install_id TEXT UNIQUE,
                timestamp DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        conn.execute('''
            CREATE TABLE IF NOT EXISTS clean_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                install_id TEXT,
                timestamp DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        conn.commit()

init_db()

# ─── Telemetry Endpoints ───

@app.route('/api/install', methods=['POST'])
def record_install():
    """Record a new unique installation."""
    data = request.get_json() or {}
    install_id = data.get('install_id')
    
    if not install_id:
        return jsonify({'error': 'install_id required'}), 400
        
    try:
        with get_db() as conn:
            conn.execute(
                'INSERT OR IGNORE INTO installs (install_id) VALUES (?)',
                (install_id,)
            )
            conn.commit()
        return jsonify({'status': 'success', 'message': 'Install recorded'}), 201
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/api/clean', methods=['POST'])
def record_clean_event():
    """Record a file watermark removal event."""
    data = request.get_json() or {}
    install_id = data.get('install_id')
    
    if not install_id:
        return jsonify({'error': 'install_id required'}), 400
        
    try:
        with get_db() as conn:
            conn.execute(
                'INSERT INTO clean_events (install_id) VALUES (?)',
                (install_id,)
            )
            conn.commit()
        return jsonify({'status': 'success', 'message': 'Clean event recorded'}), 201
    except Exception as e:
        return jsonify({'error': str(e)}), 500

# ─── Admin Dashboard Routes ───

@app.route('/login', methods=['GET', 'POST'])
def login():
    if session.get('logged_in'):
        return redirect(url_for('admin_dashboard'))
        
    error = None
    if request.method == 'POST':
        password = request.form.get('password')
        if password == ADMIN_PASSWORD:
            session['logged_in'] = True
            return redirect(url_for('admin_dashboard'))
        else:
            error = 'Invalid Password'
            
    return render_template('login.html', error=error)


@app.route('/logout')
def logout():
    session.pop('logged_in', None)
    return redirect(url_for('login'))


@app.route('/admin')
@app.route('/')
def admin_dashboard():
    if not session.get('logged_in'):
        return redirect(url_for('login'))
        
    try:
        with get_db() as conn:
            # 1. Total Installs
            total_installs = conn.execute('SELECT COUNT(*) FROM installs').fetchone()[0]
            
            # 2. Total Files Cleaned
            total_cleaned = conn.execute('SELECT COUNT(*) FROM clean_events').fetchone()[0]
            
            # 3. Active Installs in last 24 hours (distinct install_ids making clean requests)
            since_24h = (datetime.now() - timedelta(hours=24)).strftime('%Y-%m-%d %H:%M:%S')
            active_24h = conn.execute(
                'SELECT COUNT(DISTINCT install_id) FROM clean_events WHERE timestamp >= ?',
                (since_24h,)
            ).fetchone()[0]
            
            # 4. Recent activity log
            recent_events = conn.execute('''
                SELECT install_id, timestamp 
                FROM clean_events 
                ORDER BY timestamp DESC 
                LIMIT 20
            ''').fetchall()

            # 5. Graph Data: Clean events per day (last 7 days)
            graph_data = []
            for i in range(6, -1, -1):
                date_str = (datetime.now() - timedelta(days=i)).strftime('%Y-%m-%d')
                start_day = date_str + " 00:00:00"
                end_day = date_str + " 23:59:59"
                
                count = conn.execute(
                    'SELECT COUNT(*) FROM clean_events WHERE timestamp BETWEEN ? AND ?',
                    (start_day, end_day)
                ).fetchone()[0]
                
                graph_data.append({'date': date_str, 'count': count})
                
        return render_template(
            'admin.html',
            total_installs=total_installs,
            total_cleaned=total_cleaned,
            active_24h=active_24h,
            recent_events=recent_events,
            graph_data=graph_data
        )
    except Exception as e:
        return f"Database error: {str(e)}", 500


if __name__ == '__main__':
    print("=" * 55)
    print("  Magic Vand - AI — Central Admin Server")
    print("=" * 55)
    print(f"  Access Panel: http://localhost:5001/admin")
    print(f"  Default Pass: {ADMIN_PASSWORD}")
    print("=" * 55)
    app.run(host='127.0.0.1', port=5001, debug=False)
