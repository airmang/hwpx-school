"""Open WebUI 관리자 API 도우미(시험용).

토큰: WEBUI_SECRET_KEY(환경변수, 없으면 systemd 사용자 서비스 open-webui 의 환경)로 2시간짜리 토큰을 만든다. 화면에 찍지 않는다.
주소: OWUI_URL(없으면 http://127.0.0.1:8080).
"""
import json
import os
import re
import subprocess
import time
import urllib.error
import urllib.request
import uuid

import jwt

URL = os.environ.get('OWUI_URL', 'http://127.0.0.1:8080').rstrip('/')


def _secret():
    if os.environ.get('WEBUI_SECRET_KEY'):
        return os.environ['WEBUI_SECRET_KEY']
    env = subprocess.run(['systemctl', '--user', 'show', 'open-webui', '-p', 'Environment', '--value'],
                         capture_output=True, text=True).stdout
    m = re.search(r'WEBUI_SECRET_KEY=(\S+)', env)
    if not m:
        raise SystemExit('WEBUI_SECRET_KEY 를 찾지 못했습니다.')
    return m.group(1)


def token(user_id):
    return jwt.encode({'id': user_id, 'exp': int(time.time()) + 7200, 'jti': str(uuid.uuid4())}, _secret(),
                      algorithm='HS256')


def api(tok, path, data=None, method=None, timeout=900):
    req = urllib.request.Request(URL + path, method=method,
                                 data=None if data is None else json.dumps(data, ensure_ascii=False).encode(),
                                 headers={'Authorization': 'Bearer ' + tok, 'Content-Type': 'application/json'})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        raise RuntimeError(f'{e.code} {e.read().decode()[:1500]}') from None
