"""
运行方式：python test_api.py
测试 Coze API 调用是否正常，与 Flask 无关
"""
import threading
import queue
import json
import os
import requests
from dotenv import load_dotenv

load_dotenv()

TOKEN = os.environ.get('COZE_API_TOKEN', '')
BOT_ID = os.environ.get('COZE_BOT_ID', '')


def test_token():
    print('=== 1. 检查 Token / Bot ID ===')
    print(f'Token: {TOKEN[:20]}...' if TOKEN else 'Token: 空！请检查 .env')
    print(f'Bot ID: {BOT_ID}' if BOT_ID else 'Bot ID: 空！请检查 .env')
    assert TOKEN, '缺少 COZE_API_TOKEN'
    assert BOT_ID, '缺少 COZE_BOT_ID'
    print('OK\n')


def test_coze_direct():
    print('=== 2. 直接调用 Coze API（无 Flask）===')
    headers = {'Authorization': f'Bearer {TOKEN}', 'Content-Type': 'application/json'}
    payload = {
        'bot_id': BOT_ID,
        'user_id': 'test_user',
        'stream': True,
        'auto_save_history': False,
        'additional_messages': [{'role': 'user', 'content': 'hi', 'content_type': 'text'}],
    }

    dq = queue.Queue()

    def fetch():
        try:
            with requests.post(
                'https://api.coze.com/v3/chat',
                headers=headers,
                json=payload,
                stream=True,
                timeout=30,
            ) as resp:
                print(f'HTTP 状态码: {resp.status_code}')
                if resp.status_code != 200:
                    print(f'错误响应: {resp.text[:200]}')
                    dq.put(('error', f'HTTP {resp.status_code}'))
                    return
                for chunk in resp.iter_content(chunk_size=None):
                    if chunk:
                        dq.put(('data', chunk))
            dq.put(('end', None))
        except Exception as e:
            dq.put(('error', str(e)))

    threading.Thread(target=fetch, daemon=True).start()

    buf = ''
    current_event = None
    deltas = []

    while True:
        try:
            kind, chunk = dq.get(timeout=30)
        except queue.Empty:
            print('FAIL: 超时，30 秒内没有收到数据')
            return

        if kind == 'error':
            print(f'FAIL: {chunk}')
            return

        if kind == 'end':
            break

        buf += chunk.decode('utf-8', errors='replace')
        while '\n' in buf:
            line, buf = buf.split('\n', 1)
            line = line.strip()
            if line.startswith('event:'):
                current_event = line[6:].strip()
                continue
            if not line.startswith('data:'):
                continue
            data_str = line[5:].strip()
            if '[DONE]' in data_str:
                break
            try:
                d = json.loads(data_str)
            except json.JSONDecodeError:
                continue
            if (current_event == 'conversation.message.delta'
                    and d.get('role') == 'assistant'
                    and d.get('type') == 'answer'
                    and d.get('content')):
                deltas.append(d['content'])
                print(f'  delta #{len(deltas)}: {repr(d["content"][:30])}')
            if current_event == 'conversation.chat.completed':
                break

    if deltas:
        full = ''.join(deltas)
        print(f'完整回复: {full[:100]}')
        print('OK\n')
    else:
        print('FAIL: 没有收到任何 delta 内容\n')


if __name__ == '__main__':
    try:
        test_token()
        test_coze_direct()
        print('=== 全部测试完成 ===')
    except AssertionError as e:
        print(f'FAIL: {e}')
