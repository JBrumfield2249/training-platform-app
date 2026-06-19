from flask import Flask, request, jsonify, g, send_from_directory
from flask_cors import CORS
from werkzeug.security import generate_password_hash, check_password_hash
import sqlite3
import os
import secrets
import datetime
import json

APP_DIR = os.path.dirname(os.path.abspath(__file__))
FRONTEND_DIR = os.path.abspath(os.path.join(APP_DIR, '..', 'frontend'))
DB_PATH = os.path.join(APP_DIR, 'training.db')

app = Flask(__name__, static_folder=FRONTEND_DIR, static_url_path='')
app.config['SECRET_KEY'] = os.getenv('SECRET_KEY', 'change-me-in-production')
CORS(app)


def get_db():
    if 'db' not in g:
        g.db = sqlite3.connect(DB_PATH)
        g.db.row_factory = sqlite3.Row
    return g.db


@app.teardown_appcontext
def close_db(error):
    db = g.pop('db', None)
    if db is not None:
        db.close()


def init_db():
    db = sqlite3.connect(DB_PATH)
    cur = db.cursor()

    cur.executescript('''
    CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        email TEXT UNIQUE NOT NULL,
        password_hash TEXT NOT NULL,
        role TEXT NOT NULL CHECK(role IN ('Operator','Analyst','Instructor')),
        active INTEGER NOT NULL DEFAULT 1,
        created_at TEXT NOT NULL
    );

    CREATE TABLE IF NOT EXISTS sessions (
        token TEXT PRIMARY KEY,
        user_id INTEGER NOT NULL,
        created_at TEXT NOT NULL,
        FOREIGN KEY(user_id) REFERENCES users(id)
    );

    CREATE TABLE IF NOT EXISTS progress (
        user_id INTEGER PRIMARY KEY,
        completion INTEGER NOT NULL DEFAULT 0,
        latest_score INTEGER,
        cert_status TEXT DEFAULT 'Not taken',
        scenario_complete INTEGER NOT NULL DEFAULT 0,
        weak_area TEXT DEFAULT 'None',
        updated_at TEXT,
        FOREIGN KEY(user_id) REFERENCES users(id)
    );

    CREATE TABLE IF NOT EXISTS quiz_attempts (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL,
        score INTEGER NOT NULL,
        passed INTEGER NOT NULL,
        role TEXT NOT NULL,
        answers_json TEXT NOT NULL,
        created_at TEXT NOT NULL,
        FOREIGN KEY(user_id) REFERENCES users(id)
    );

    CREATE TABLE IF NOT EXISTS scenarios (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        description TEXT NOT NULL,
        role_focus TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'Active'
    );

    CREATE TABLE IF NOT EXISTS scenario_runs (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL,
        scenario_id INTEGER NOT NULL,
        success_score INTEGER NOT NULL,
        completed_at TEXT NOT NULL,
        FOREIGN KEY(user_id) REFERENCES users(id),
        FOREIGN KEY(scenario_id) REFERENCES scenarios(id)
    );
    ''')

    users = [
        ('Olivia Operator', 'operator@example.com', 'Operator123!', 'Operator'),
        ('Avery Analyst', 'analyst@example.com', 'Analyst123!', 'Analyst'),
        ('Indigo Instructor', 'instructor@example.com', 'Instructor123!', 'Instructor'),
    ]

    now = datetime.datetime.utcnow().isoformat()

    for name, email, pwd, role in users:
        cur.execute('SELECT id FROM users WHERE email=?', (email,))
        if not cur.fetchone():
            cur.execute(
                'INSERT INTO users (name,email,password_hash,role,created_at) VALUES (?,?,?,?,?)',
                (name, email, generate_password_hash(pwd), role, now)
            )

    scenario_seed = [
        ('Transit Robbery Spike', 'A rapid rise in robbery incidents at a transfer node.', 'Operator'),
        ('Housing Burglary Escalation', 'Repeat burglary/trespass pattern in a housing corridor.', 'Analyst'),
        ('Cross-Team Command Coordination', 'Operator and analyst coordinate during multi-hotspot surge.', 'Instructor')
    ]

    for name, desc, role_focus in scenario_seed:
        cur.execute('SELECT id FROM scenarios WHERE name=?', (name,))
        if not cur.fetchone():
            cur.execute(
                'INSERT INTO scenarios (name,description,role_focus) VALUES (?,?,?)',
                (name, desc, role_focus)
            )

    cur.execute('SELECT id FROM users')
    user_ids = [r[0] for r in cur.fetchall()]

    for uid in user_ids:
        cur.execute('INSERT OR IGNORE INTO progress (user_id, updated_at) VALUES (?,?)', (uid, now))

    db.commit()
    db.close()


def api_error(message, status=400):
    return jsonify({'error': message}), status


def auth_user():
    auth = request.headers.get('Authorization', '')
    if not auth.startswith('Bearer '):
        return None

    token = auth.split(' ', 1)[1].strip()
    db = get_db()

    row = db.execute(
        '''
        SELECT u.id, u.name, u.email, u.role
        FROM sessions s
        JOIN users u ON u.id = s.user_id
        WHERE s.token = ? AND u.active = 1
        ''',
        (token,)
    ).fetchone()

    return row


def require_auth(roles=None):
    user = auth_user()
    if not user:
        return None, api_error('Unauthorized', 401)

    if roles and user['role'] not in roles:
        return None, api_error('Forbidden', 403)

    return user, None


@app.get('/api/health')
def health():
    return {'status': 'ok'}


@app.post('/api/login')
def login():
    data = request.get_json(force=True, silent=True) or {}
    email = (data.get('email') or '').strip().lower()
    password = data.get('password') or ''

    if not email or not password:
        return api_error('Email and password are required')

    db = get_db()
    user = db.execute(
        'SELECT * FROM users WHERE email=? AND active=1',
        (email,)
    ).fetchone()

    if not user or not check_password_hash(user['password_hash'], password):
        return api_error('Invalid credentials', 401)

    token = secrets.token_urlsafe(24)

    db.execute(
        'INSERT INTO sessions (token,user_id,created_at) VALUES (?,?,?)',
        (token, user['id'], datetime.datetime.utcnow().isoformat())
    )
    db.commit()

    return {
        'token': token,
        'user': {
            'id': user['id'],
            'name': user['name'],
            'email': user['email'],
            'role': user['role']
        }
    }


@app.post('/api/logout')
def logout():
    user, err = require_auth()
    if err:
        return err

    token = request.headers.get('Authorization', '').split(' ', 1)[1]
    db = get_db()
    db.execute('DELETE FROM sessions WHERE token=?', (token,))
    db.commit()

    return {'status': 'logged_out'}


@app.get('/api/me')
def me():
    user, err = require_auth()
    if err:
        return err

    db = get_db()
    prog = db.execute('SELECT * FROM progress WHERE user_id=?', (user['id'],)).fetchone()
    latest = db.execute(
        'SELECT score, passed, created_at FROM quiz_attempts WHERE user_id=? ORDER BY id DESC LIMIT 1',
        (user['id'],)
    ).fetchone()

    return {
        'user': dict(user),
        'progress': dict(prog) if prog else None,
        'latest_attempt': dict(latest) if latest else None
    }


@app.get('/api/scenarios')
def scenarios():
    user, err = require_auth()
    if err:
        return err

    db = get_db()
    rows = db.execute('SELECT * FROM scenarios ORDER BY id').fetchall()
    return {'scenarios': [dict(r) for r in rows]}


@app.post('/api/scenario-complete')
def scenario_complete():
    user, err = require_auth()
    if err:
        return err

    data = request.get_json(force=True, silent=True) or {}
    scenario_id = int(data.get('scenario_id', 0))
    success_score = int(data.get('success_score', 0))

    db = get_db()
    sc = db.execute('SELECT id FROM scenarios WHERE id=?', (scenario_id,)).fetchone()
    if not sc:
        return api_error('Scenario not found', 404)

    now = datetime.datetime.utcnow().isoformat()

    db.execute(
        'INSERT INTO scenario_runs (user_id, scenario_id, success_score, completed_at) VALUES (?,?,?,?)',
        (user['id'], scenario_id, success_score, now)
    )

    db.execute(
        'UPDATE progress SET scenario_complete=1, completion=CASE WHEN completion < 100 THEN 100 ELSE completion END, updated_at=? WHERE user_id=?',
        (now, user['id'])
    )

    db.commit()
    return {'status': 'recorded'}


ANSWER_KEY = {
    'q1': 'B',
    'q2': 'B',
    'q3': 'B',
    'q4': 'C',
    'q5': 'B',
    'q6': 'C',
    'q7': 'B',
    'q8': 'B',
    'q9': 'B'
}

ROLE_PASS = {
    'Operator': 80,
    'Analyst': 85,
    'Instructor': 80
}

WEAK_MAP = {
    'q3': 'Trend recognition',
    'q4': 'Operational response',
    'q7': 'Score interpretation',
    'q8': 'Pattern validation'
}


@app.post('/api/test/submit')
def submit_test():
    user, err = require_auth()
    if err:
        return err

    data = request.get_json(force=True, silent=True) or {}
    answers = data.get('answers') or {}

    total = len(ANSWER_KEY)
    correct = 0
    weak_areas = []

    for q, right in ANSWER_KEY.items():
        if str(answers.get(q, '')).upper() == right:
            correct += 1
        elif q in WEAK_MAP:
            weak_areas.append(WEAK_MAP[q])

    pct = round((correct / total) * 100)
    needed = ROLE_PASS.get(user['role'], 80)
    passed = 1 if pct >= needed else 0
    weak_area = weak_areas[0] if weak_areas else 'None'
    now = datetime.datetime.utcnow().isoformat()

    db = get_db()

    db.execute(
        'INSERT INTO quiz_attempts (user_id, score, passed, role, answers_json, created_at) VALUES (?,?,?,?,?,?)',
        (user['id'], pct, passed, user['role'], json.dumps(answers), now)
    )

    db.execute(
        'UPDATE progress SET latest_score=?, cert_status=?, completion=?, weak_area=?, updated_at=? WHERE user_id=?',
        (pct, 'Pass' if passed else 'Needs retraining', (70 if passed else 35), weak_area, now, user['id'])
    )

    prog = db.execute('SELECT scenario_complete FROM progress WHERE user_id=?', (user['id'],)).fetchone()
    if prog and prog['scenario_complete']:
        db.execute('UPDATE progress SET completion=100 WHERE user_id=?', (user['id'],))

    db.commit()

    final = db.execute(
        'SELECT completion FROM progress WHERE user_id=?',
        (user['id'],)
    ).fetchone()['completion']

    return {
        'score': pct,
        'passed': bool(passed),
        'required': needed,
        'weak_area': weak_area,
        'completion': final
    }


@app.get('/api/leaderboard')
def leaderboard():
    user, err = require_auth(['Instructor'])
    if err:
        return err

    db = get_db()
    rows = db.execute('''
        SELECT
            u.name,
            u.role,
            COALESCE(p.latest_score,0) score,
            COALESCE(p.cert_status,'Not taken') cert_status,
            COALESCE(p.weak_area,'None') weak_area,
            COALESCE(p.scenario_complete,0) scenario_complete,
            COALESCE((SELECT AVG(success_score) FROM scenario_runs sr WHERE sr.user_id=u.id),0) scenario_avg
        FROM users u
        LEFT JOIN progress p ON p.user_id=u.id
        WHERE u.active=1
        ORDER BY score DESC, scenario_avg DESC, u.name ASC
    ''').fetchall()

    result = []
    for r in rows:
        rr = dict(r)
        rr['rollout_readiness'] = (
            'Ready'
            if rr['cert_status'] == 'Pass' and rr['scenario_complete']
            else ('Conditional' if rr['cert_status'] == 'Pass' else 'Not Ready')
        )
        result.append(rr)

    return {'leaderboard': result}


@app.get('/api/admin/overview')
def admin_overview():
    user, err = require_auth(['Instructor'])
    if err:
        return err

    db = get_db()
    total = db.execute('SELECT COUNT(*) c FROM users WHERE active=1').fetchone()['c']
    avg_score = db.execute('SELECT ROUND(AVG(latest_score),0) a FROM progress').fetchone()['a'] or 0
    pass_count = db.execute("SELECT COUNT(*) c FROM progress WHERE cert_status='Pass'").fetchone()['c']
    scenario_success = db.execute('SELECT ROUND(AVG(success_score),0) a FROM scenario_runs').fetchone()['a'] or 0
    readiness = db.execute("SELECT COUNT(*) c FROM progress WHERE cert_status='Pass' AND scenario_complete=1").fetchone()['c']

    return {
        'trainees': total,
        'average_score': avg_score,
        'pass_rate': round((pass_count / total) * 100) if total else 0,
        'scenario_success': scenario_success,
        'readiness_rate': round((readiness / total) * 100) if total else 0
    }


@app.get('/')
def root():
    return send_from_directory(FRONTEND_DIR, 'index.html')


@app.get('/<path:path>')
def static_proxy(path):
    full = os.path.join(FRONTEND_DIR, path)
    if os.path.exists(full):
        return send_from_directory(FRONTEND_DIR, path)
    return send_from_directory(FRONTEND_DIR, 'index.html')


if __name__ == '__main__':
    init_db()
    app.run(host='0.0.0.0', port=int(os.getenv('PORT', '8000')), debug=False)

python backend/app.py
