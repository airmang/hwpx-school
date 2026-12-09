"""한/글 파일 읽기와 미리보기 — JSON in(stdin) / JSON out(stdout).

실행 파이썬: form 엔진의 파이썬(form/.venv/bin/python) — python-hwpx·python-hwpx-automation 공개 API만 쓴다.
actions
  read     {path, offset, limit}     → 글과 표(마크다운)
  preview  {path, out_dir, pages}    → 쪽 그림(PNG) 경로. 크롬 헤드리스 근사 조판이라 한/글과 줄바꿈·쪽나눔이 다를 수 있다.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path


def read(data: dict) -> dict:
    from hwpx import HwpxDocument
    from hwpx_automation.markdown import to_markdown

    path = Path(data['path']).resolve()
    with HwpxDocument.open(path) as doc:
        text = to_markdown(doc)
    offset = max(0, int(data.get('offset') or 0))
    limit = min(20000, max(100, int(data.get('limit') or 12000)))
    return {'ok': True, 'path': str(path), 'text': text[offset:offset + limit], 'total_characters': len(text),
            'next_offset': offset + limit if offset + limit < len(text) else None}


def preview(data: dict) -> dict:
    src, out = Path(data['path']).resolve(), Path(data['out_dir']).resolve()
    pages = int(data.get('pages') or 2)
    os.environ['HWPX_AUTOMATION_WORKSPACE_ROOTS'] = os.pathsep.join([str(src.parent), str(out.parent)])
    from hwpx_automation.hwpx_ops import HwpxOps

    r = HwpxOps().render_preview(str(src), output_dir=str(out), mode='pages', screenshot='auto', max_pages=pages)
    # 렌더러는 작업 뿌리 기준 상대 경로를 돌려주므로 출력 폴더에서 직접 찾는다
    pngs = [str(p) for p in sorted(out.glob('page-*.png'))][:pages]
    return {'ok': bool(pngs), 'pages': r.get('pageCount'), 'pngs': pngs}


if __name__ == '__main__':
    try:
        req = json.load(sys.stdin)
        fn = {'read': read, 'preview': preview}[req.get('action')]
        print(json.dumps(fn(req), ensure_ascii=False))
    except Exception as exc:  # noqa: BLE001
        print(json.dumps({'ok': False, 'error': type(exc).__name__, 'message': str(exc)}, ensure_ascii=False))
        sys.exit(1)
