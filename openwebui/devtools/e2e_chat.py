"""e2e_chat.py "<prompt>" [model] [tool_id] — 화면과 같은 방식(대화방+메시지 id)으로 보내고, 서버가 저장한 결과를 기다려 본다."""
import owui, json, sys, time, uuid, re
t = open('tok').read()
import os, requests
args = [a for a in sys.argv[1:] if not a.startswith('--file=')]
attach = [a.split('=', 1)[1] for a in sys.argv[1:] if a.startswith('--file=')]
prompt = args[0]; model = args[1] if len(args) > 1 else 'school-docs-local'
tool = args[2] if len(args) > 2 else 'school_local'
files = []
for fp in attach:
    with open(fp, 'rb') as fh:
        rr = requests.post(owui.URL + '/api/v1/files/?process=false', headers={'Authorization': 'Bearer ' + t},
                           files={'file': (os.path.basename(fp), fh)}, timeout=120)
    rr.raise_for_status(); fid = rr.json()['id']
    files.append({'type': 'file', 'id': fid, 'name': os.path.basename(fp), 'file': {'id': fid}})
uid_u, uid_a = str(uuid.uuid4()), str(uuid.uuid4())
now = int(time.time())
umsg = {'id': uid_u, 'parentId': None, 'childrenIds': [uid_a], 'role': 'user', 'content': prompt, 'timestamp': now, 'models': [model], 'files': files}
amsg = {'id': uid_a, 'parentId': uid_u, 'childrenIds': [], 'role': 'assistant', 'content': '', 'model': model, 'modelIdx': 0, 'timestamp': now, 'done': False}
chat = owui.api(t, '/api/v1/chats/new', {'chat': {'title': '[시험] ' + prompt[:30], 'models': [model],
        'messages': [umsg, amsg], 'history': {'messages': {uid_u: umsg, uid_a: amsg}, 'currentId': uid_a}}})
cid = chat['id']
t0 = time.time()
r = owui.api(t, '/api/chat/completions', {'model': model, 'stream': True, 'chat_id': cid, 'id': uid_a, 'session_id': 'e2e-' + uid_a[:8],
        'tool_ids': [tool] if tool != '-' else [], 'features': {}, 'params': {}, 'background_tasks': {},
        'files': files, 'messages': [{'role': 'user', 'content': prompt}]}, timeout=60)
deadline = t0 + 1500
m = {}
while time.time() < deadline:
    time.sleep(3)
    c = owui.api(t, f'/api/v1/chats/{cid}')
    m = c['chat']['history']['messages'].get(uid_a, {})
    if m.get('done'):
        break
dt = round(time.time() - t0, 1)
calls = [(o.get('name'), len(o.get('arguments') or '')) for o in (m.get('output') or []) if o.get('type') == 'function_call']
res = [json.dumps(o.get('output'), ensure_ascii=False)[:300] for o in (m.get('output') or []) if o.get('type') == 'function_call_output']
content = m.get('content') or ''
out = {'chat_id': cid, 'seconds': dt, 'done': m.get('done'), 'tool_calls': calls,
       'has_download': bool(re.search(r'/api/v1/files/[0-9a-f-]+/content', content)), 'has_preview': '![' in content,
       'content_len': len(content)}
print(json.dumps(out, ensure_ascii=False))
for x in res: print('  result:', x)
print('----- content -----'); print(content[-1800:])
