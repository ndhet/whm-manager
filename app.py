from flask import Flask, request, jsonify, render_template, session, redirect, url_for
from flask_cors import CORS
from functools import wraps
import requests
import json
import os
import secrets
import hashlib
import urllib3

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

app = Flask(__name__)
app.secret_key = secrets.token_hex(32)
CORS(app)

DB_FILE = 'db.json'
AUTH_FILE = 'auth.json'


# =============================================
#  Authentication Helpers
# =============================================

def hash_password(password):
    """SHA-256 hash with salt for password storage."""
    salt = secrets.token_hex(16)
    hashed = hashlib.sha256((salt + password).encode()).hexdigest()
    return f"{salt}:{hashed}"


def verify_password(stored, password):
    """Verify a password against a stored salt:hash."""
    if ':' not in stored:
        return False
    salt, hashed = stored.split(':', 1)
    return hashlib.sha256((salt + password).encode()).hexdigest() == hashed


def load_auth():
    """Load auth credentials. Creates default admin:admin if not exists."""
    if not os.path.exists(AUTH_FILE):
        default_auth = {
            'username': 'admin',
            'password': hash_password('admin')
        }
        with open(AUTH_FILE, 'w') as f:
            json.dump(default_auth, f, indent=2)
        return default_auth

    with open(AUTH_FILE, 'r') as f:
        return json.load(f)


def save_auth(data):
    with open(AUTH_FILE, 'w') as f:
        json.dump(data, f, indent=2)


def login_required(f):
    """Decorator to protect routes behind authentication."""
    @wraps(f)
    def decorated(*args, **kwargs):
        if not session.get('logged_in'):
            # API routes return JSON error
            if request.path.startswith('/api/'):
                return jsonify({'error': 'Unauthorized', 'login_required': True}), 401
            return redirect(url_for('login_page'))
        return f(*args, **kwargs)
    return decorated


# =============================================
#  Auth Routes
# =============================================

@app.route('/login')
def login_page():
    if session.get('logged_in'):
        return redirect(url_for('index'))
    return render_template('login.html')


@app.route('/api/auth/login', methods=['POST'])
def auth_login():
    body = request.json or {}
    username = body.get('username', '').strip()
    password = body.get('password', '')

    auth = load_auth()

    if username == auth['username'] and verify_password(auth['password'], password):
        session['logged_in'] = True
        session['username'] = username
        session.permanent = True
        return jsonify({'success': True})
    else:
        return jsonify({'error': 'Invalid username or password'}), 401


@app.route('/api/auth/logout', methods=['POST'])
def auth_logout():
    session.clear()
    return jsonify({'success': True})


@app.route('/api/auth/status')
def auth_status():
    if session.get('logged_in'):
        return jsonify({'logged_in': True, 'username': session.get('username')})
    return jsonify({'logged_in': False})


@app.route('/api/auth/change-password', methods=['POST'])
@login_required
def change_password():
    body = request.json or {}
    current = body.get('current_password', '')
    new_pass = body.get('new_password', '')

    if not new_pass or len(new_pass) < 4:
        return jsonify({'error': 'New password must be at least 4 characters'}), 400

    auth = load_auth()

    if not verify_password(auth['password'], current):
        return jsonify({'error': 'Current password is incorrect'}), 401

    auth['password'] = hash_password(new_pass)
    save_auth(auth)

    return jsonify({'success': True, 'message': 'Password updated'})


# =============================================
#  Database Helpers
# =============================================

def load_db():
    if not os.path.exists(DB_FILE):
        with open(DB_FILE, 'w') as f:
            json.dump([], f)

    with open(DB_FILE, 'r') as f:
        return json.load(f)


def save_db(data):
    with open(DB_FILE, 'w') as f:
        json.dump(data, f, indent=2)


def get_host_url(host):
    """Build base URL from host. If host already has a port, use it. Otherwise default to :2087."""
    if ':' in host:
        return f"https://{host}"
    return f"https://{host}:2087"


# =============================================
#  Dashboard & API Routes (Protected)
# =============================================

@app.route('/')
@login_required
def index():
    return render_template('index.html')


@app.route('/api/hosts', methods=['GET'])
@login_required
def get_hosts():
    return jsonify(load_db())


@app.route('/api/hosts', methods=['POST'])
@login_required
def add_host():
    data = load_db()

    max_id = max((x.get('id', 0) for x in data), default=0)

    item = {
        'id': max_id + 1,
        'name': request.json['name'],
        'host': request.json['host'],
        'token': request.json['token']
    }

    data.append(item)
    save_db(data)

    return jsonify({'success': True})


@app.route('/api/hosts/<int:host_id>', methods=['DELETE'])
@login_required
def delete_host(host_id):
    data = load_db()

    data = [x for x in data if x['id'] != host_id]

    save_db(data)

    return jsonify({'success': True})


@app.route('/api/login/whm/<int:host_id>')
@login_required
def login_whm(host_id):
    data = load_db()

    item = next((x for x in data if x['id'] == host_id), None)

    if not item:
        return jsonify({'error': 'Host not found'})

    base_url = get_host_url(item['host'])
    url = f"{base_url}/json-api/create_user_session?api.version=1&user=root&service=whostmgrd"

    headers = {
        'Authorization': f"whm root:{item['token']}"
    }

    try:
        response = requests.get(
            url,
            headers=headers,
            verify=False,
            timeout=30
        )

        result = response.json()

        if result.get('data', {}).get('url'):
            return jsonify({
                'success': True,
                'url': result['data']['url']
            })
        else:
            reason = result.get('metadata', {}).get('reason', 'Unknown error')
            return jsonify({'error': reason})

    except Exception as e:
        return jsonify({'error': str(e)})


@app.route('/api/login/cpanel/<int:host_id>/<username>')
@login_required
def login_cpanel(host_id, username):
    data = load_db()

    item = next((x for x in data if x['id'] == host_id), None)

    if not item:
        return jsonify({'error': 'Host not found'})

    base_url = get_host_url(item['host'])
    url = f"{base_url}/json-api/create_user_session?api.version=1&user={username}&service=cpaneld"

    headers = {
        'Authorization': f"whm root:{item['token']}"
    }

    try:
        response = requests.get(
            url,
            headers=headers,
            verify=False,
            timeout=30
        )

        result = response.json()

        if result.get('data', {}).get('url'):
            return jsonify({
                'success': True,
                'url': result['data']['url']
            })
        else:
            reason = result.get('metadata', {}).get('reason', 'Unknown error')
            return jsonify({'error': reason})

    except Exception as e:
        return jsonify({'error': str(e)})


@app.route('/api/listaccts/<int:host_id>')
@login_required
def list_accounts(host_id):
    data = load_db()

    item = next((x for x in data if x['id'] == host_id), None)

    if not item:
        return jsonify({'error': 'Host not found'})

    base_url = get_host_url(item['host'])
    url = f"{base_url}/json-api/listaccts?api.version=1"

    headers = {
        'Authorization': f"whm root:{item['token']}"
    }

    try:
        response = requests.get(
            url,
            headers=headers,
            verify=False,
            timeout=30
        )

        result = response.json()

        metadata = result.get('metadata', {})
        if metadata.get('result') != 1:
            reason = metadata.get('reason', 'Unknown error')
            return jsonify({'error': reason})

        accounts = result.get('data', {}).get('acct', [])

        # Extract only domain and user
        filtered = [
            {'domain': acct.get('domain', ''), 'user': acct.get('user', '')}
            for acct in accounts
        ]

        return jsonify({
            'success': True,
            'accounts': filtered,
            'total': len(filtered)
        })

    except Exception as e:
        return jsonify({'error': str(e)})


if __name__ == '__main__':
    app.run(host='0.0.0.0', port=3000, debug=True)