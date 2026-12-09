import json, subprocess, sys, os
S = str(__import__('pathlib').Path(__file__).resolve().parent)
cases = json.load(open(S + '/' + (os.environ.get('SUITE') or 'suite.json')))
only = set(sys.argv[1:])
results = []
for c in cases:
    if only and c['id'] not in only:
        continue
    p = subprocess.run([sys.executable, S + '/e2e_chat.py', c['prompt']] + ['--file=' + (f if f.startswith('/') else S + '/' + f) for f in c.get('files', [])], capture_output=True, text=True, cwd=S, timeout=1700)
    first = p.stdout.split('\n', 1)[0]
    try:
        info = json.loads(first)
    except ValueError:
        info = {'error': (p.stdout + p.stderr)[-500:]}
    info['id'] = c['id']
    info['content'] = p.stdout.split('----- content -----', 1)[-1].strip()
    results.append(info)
    print(json.dumps({k: info.get(k) for k in ('id', 'seconds', 'tool_calls', 'has_download', 'has_preview', 'done')}, ensure_ascii=False), flush=True)
json.dump(results, open(S + '/' + (os.environ.get('SUITE') or 'suite.json').replace('.json', '_results.json'), 'w'), ensure_ascii=False, indent=1)
