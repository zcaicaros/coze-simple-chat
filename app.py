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
    print('[API] api_send called', flush=True)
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
        import threading

        # 第一步：在后台线程里完整拿到 Coze 回复
        result = {'answer': '', 'conv_id': '', 'error': ''}
        done_event = threading.Event()

        def fetch():
            print('[FETCH] thread started', flush=True)
            try:
                current_event = None
                parts = []
                with requests.post(
                    f'{COZE_API_BASE}/v3/chat',
                    headers=headers,
                    json=payload,
                    stream=True,
                    timeout=60,
                ) as resp:
                    print(f'[FETCH] Coze HTTP {resp.status_code}', flush=True)
                    for raw_bytes in resp.iter_lines():
                        if not raw_bytes:
                            continue
                        raw = raw_bytes.decode('utf-8', errors='replace')
                        if raw.startswith('event:'):
                            current_event = raw[6:].strip()
                        elif raw.startswith('data:'):
                            ds = raw[5:].strip()
                            if '[DONE]' in ds:
                                print('[FETCH] got DONE', flush=True)
                                break
                            try:
                                d = json.loads(ds)
                            except json.JSONDecodeError as e:
                                print(f'[FETCH] json error: {e} ds={repr(ds[:60])}', flush=True)
                                continue
                            if not result['conv_id']:
                                result['conv_id'] = d.get('conversation_id', '')
                            role = d.get('role')
                            typ  = d.get('type')
                            cont = d.get('content', '')
                            if (current_event == 'conversation.message.delta'
                                    and role == 'assistant'
                                    and typ == 'answer'
                                    and cont):
                                parts.append(cont)
                            if current_event == 'conversation.chat.completed':
                                break
                result['answer'] = ''.join(parts)
                print(f'[FETCH] done, answer={repr(result["answer"][:40])}', flush=True)
            except Exception as e:
                result['error'] = str(e)
                print(f'[FETCH] error: {e}', flush=True)
            finally:
                done_event.set()

        threading.Thread(target=fetch, daemon=True).start()
        print('[API] waiting for fetch...', flush=True)
        done_event.wait(timeout=60)
        print(f'[API] fetch finished: error={result["error"]!r}, answer_len={len(result["answer"])}', flush=True)

        # 第二步：纯本地操作，把结果流式吐给浏览器
        if result['error']:
            yield f'data: {json.dumps({"type": "error", "content": result["error"]})}\n\n'
            return

        if not result['answer']:
            yield 'data: {"type":"error","content":"no response from bot"}\n\n'
            return

        if result['conv_id']:
            yield f'data: {json.dumps({"type": "conversation_id", "content": result["conv_id"]})}\n\n'

        # 每次吐 5 个字符，模拟打字效果
        answer = result['answer']
        for i in range(0, len(answer), 5):
            yield f'data: {json.dumps({"type": "delta", "content": answer[i:i+5]})}\n\n'

        yield 'data: {"type":"done"}\n\n'

    return Response(
        stream_with_context(generate()),
        mimetype='text/event-stream',
        headers={
            'Cache-Control': 'no-cache',
            'X-Accel-Buffering': 'no',
        },
    )


if __name__ == '__main__':
    app.run(debug=False, host='0.0.0.0', port=5000, threaded=True)
