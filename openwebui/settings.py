"""자리와 설정 — 모두 환경변수로 바꿀 수 있다(Open WebUI 도구의 Valves 가 넘겨준다).

HWPX_SCHOOL_HOME      선생님 자료 자리(학교양식·만든문서). 없으면 ~/hwpx-school — mcp 서버와 같다.
HWPX_LOCAL_DOCS       선생님별 작업 폴더의 뿌리. 없으면 HWPX_SCHOOL_HOME/만든문서/로컬모델
HWPX_LOCAL_LLM_URL    외국어 섞임을 고칠 OpenAI 호환 주소(예: http://127.0.0.1:8090/v1). 없으면 찾기만 하고 알린다.
HWPX_LOCAL_LLM_MODEL  그 모델 이름. 없으면 /models 의 첫 모델.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent


def home() -> Path:
    return Path(os.environ.get('HWPX_SCHOOL_HOME') or Path.home() / 'hwpx-school').expanduser()


def docs_root() -> Path:
    env = os.environ.get('HWPX_LOCAL_DOCS')
    return Path(env).expanduser() if env else home() / '만든문서' / '로컬모델'


def catalog() -> dict:
    """학교 양식을 등록하고 build_catalog.py --home 을 돌렸으면 그 목록, 아니면 저장소 견본 목록."""
    for p in (home() / 'openwebui_catalog.json', HERE / 'catalog.json'):
        if p.exists():
            return json.loads(p.read_text(encoding='utf-8'))
    return {}


def profile() -> dict:
    """학교명·학교장·주소·전화 등 — 가정통신문 머리처럼 서식에 늘 들어가는 값(학교 정보.json, 저장소에는 견본만)."""
    p = home() / '학교 정보.json'
    try:
        return json.loads(p.read_text(encoding='utf-8')) if p.exists() else {}
    except ValueError:
        return {}


def llm() -> tuple[str, str]:
    return (os.environ.get('HWPX_LOCAL_LLM_URL') or '').rstrip('/'), os.environ.get('HWPX_LOCAL_LLM_MODEL') or ''
