from flask import Flask, render_template, request, redirect, url_for, session, jsonify, Response, stream_with_context
import requests
import json
import os
from functools import wraps
from dotenv import load_dotenv

load_dotenv()

app = Flask(__name__)
app.secret_key = os.environ.get('SECRET_KEY', 'dev-secret-key-change-this')

COZE_API_TOKEN = os.environ.get('COZE_API_TOKEN', '')
COZE_BOT_ID = os.environ.get('COZE_BOT_ID', '')
COZE_API_BASE = 'https://api.coze.com'


def get_users():
    """从环境变量读取用户列表，格式：user1:pass1,user2:pass2"""
    users_str = os.environ.get('USERS', 'admin:admin123')
    users = {}
    for pair in users_str.split(','):
        pair = pair.strip()
        if ':' in pair:
            u, p = pair.split(':', 1)
            users[u.strip()] = p.strip()
    return users


def login_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if 'username' not in session:
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated


@app.route('/')
def index():
    if 'username' in session:
        return redirect(url_for('chat'))
    return redirect(url_for('login'))


@app.route('/login', methods=['GET', 'POST'])
def login():
    if 'username' in session:
        return redirect(url_for('chat'))
    error = None
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '')
        if get_users().get(username) == password:
            session.permanent = True
            session['username'] = username
            return redirect(url_for('chat'))
        error = '用户名或密码错误'
    return render_template('login.html', error=error)


@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('login'))


@app.route('/chat')
@login_required
def chat():
    return render_template('chat.html', username=session['username'])


@app.route('/api/send', methods=['POST'])
@login_required
def api_send():
    body = request.get_json()
    message = body.get('message', '').strip()
    conversation_id = body.get('conversation_id')

    if not message:
        return jsonify({'error': '消息不能为空'}), 400

    headers = {
        'Authorization': f'Bearer {COZE_API_TOKEN}',
        'Content-Type': 'application/json',
    }
    payload = {
        'bot_id': COZE_BOT_ID,
        'user_id': session['username'],
        'stream': True,
        'auto_save_history': True,
        'additional_messages': [
            {
                'role': 'user',
                'content': message,
                'content_type': 'text',
            }
        ],
    }
    if conversation_id:
        payload['conversation_id'] = conversation_id

    def generate():
        try:
            with requests.post(
                f'{COZE_API_BASE}/v3/chat',
                headers=headers,
                json=payload,
                stream=True,
                timeout=60,
            ) as resp:
                print(f'[Coze] HTTP {resp.status_code}')
                buf = ''
                for chunk in resp.iter_content(chunk_size=None, decode_unicode=True):
                    if not chunk:
                        continue
                    buf += chunk
                    while '\n' in buf:
                        line, buf = buf.split('\n', 1)
                        line = line.strip()
                        if not line.startswith('data:'):
                            continue
                        data_str = line[5:].strip()
                        print(f'[Coze] data: {data_str[:120]}')
                        if '[DONE]' in data_str:
                            yield 'data: {"type":"done"}\n\n'
                            return
                        try:
                            data = json.loads(data_str)
                        except json.JSONDecodeError:
                            continue
                        # 拿到 conversation_id
                        conv_id = data.get('conversation_id', '')
                        if conv_id and not conversation_id:
                            yield f'data: {json.dumps({"type": "conversation_id", "content": conv_id})}\n\n'
                        # 流式文字内容
                        if (data.get('role') == 'assistant'
                                and data.get('type') == 'answer'
                                and data.get('content')):
                            yield f'data: {json.dumps({"type": "delta", "content": data["content"]})}\n\n'
                        # 对话结束
                        if data.get('status') == 'completed':
                            yield 'data: {"type":"done"}\n\n'
                            return
        except Exception as e:
            print(f'[Coze] ERROR: {e}')
            yield f'data: {json.dumps({"type": "error", "content": str(e)})}\n\n'

    return Response(
        stream_with_context(generate()),
        mimetype='text/event-stream',
        headers={
            'Cache-Control': 'no-cache',
            'X-Accel-Buffering': 'no',
        },
    )


if __name__ == '__main__':
    app.run(debug=True, host='0.0.0.0', port=5000)
