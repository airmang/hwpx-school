"""owui_tool.py·system_prompt.md 를 Open WebUI 에 올린다(도구 school_local + 모델 school-docs-local).

환경변수
  BASE_MODEL      바탕 모델 id(필수, 예: 서버에 올린 로컬 모델 id)
  SCHOOL_ROOT     hwpx-school 저장소 자리(없으면 이 파일 기준 두 단계 위)
  SCHOOL_HOME, DOCS_ROOT, LLM_URL, LLM_MODEL   도구 Valves(비우면 기본값)
모델은 관리자만 보이게(access_grants 비움) 만든다 — 선생님께 열 때는 관리자 화면에서 그룹을 준다.
"""
import os
from pathlib import Path

import owui

L = Path(__file__).resolve().parents[1]
t = open(Path(__file__).with_name('tok')).read()
base = os.environ.get('BASE_MODEL') or exit('BASE_MODEL 을 정해 주세요.')
SYSTEM = (L / 'system_prompt.md').read_text()
tool = {'id': 'school_local', 'name': '학교 문서 (로컬)', 'content': (L / 'owui_tool.py').read_text(),
        'meta': {'description': 'hwpx-school 서식 문서를 작은 로컬 모델이 두 번의 호출로 만든다'}, 'access_grants': []}
try:
    owui.api(t, '/api/v1/tools/id/school_local')
    r = owui.api(t, '/api/v1/tools/id/school_local/update', tool)
    print('tool updated', [s['name'] for s in r.get('specs', [])])
except RuntimeError as e:
    if not str(e).startswith(('401', '404')):
        raise
    r = owui.api(t, '/api/v1/tools/create', tool)
    print('tool created', [s['name'] for s in r.get('specs', [])])
valves = {'school_root': os.environ.get('SCHOOL_ROOT') or str(L.parent), 'school_home': os.environ.get('SCHOOL_HOME', ''),
          'docs_root': os.environ.get('DOCS_ROOT', ''), 'llm_url': os.environ.get('LLM_URL', ''),
          'llm_model': os.environ.get('LLM_MODEL', '')}
owui.api(t, '/api/v1/tools/id/school_local/valves/update', valves)
print('valves', {k: bool(v) for k, v in valves.items()})
model = {'id': 'school-docs-local', 'name': '학교 문서 도우미 · 로컬', 'base_model_id': base,
         'params': {'system': SYSTEM, 'function_calling': 'native', 'temperature': 0.3},
         'meta': {'description': 'hwpx-school 서식(계획서·결과보고서·가정통신문·회의록·기안문·학교폭력 서류·학습지·수행평가)을 학교 서버 안에서 만들고, 올린 문서를 대조·올해로 바꾸기·가명 처리한다.',
                  'capabilities': {'vision': False, 'file_upload': True, 'file_context': False, 'builtin_tools': False,
                                   'web_search': False, 'image_generation': False, 'code_interpreter': False},
                  'toolIds': ['school_local'], 'tags': [{'name': '한글 문서'}],
                  'suggestion_prompts': [
                      {'title': ['계획서', '부서 운영 계획'], 'content': '교육정보부 2027학년도 운영 계획서 만들어줘. 내용은 ○○로 비워도 돼.'},
                      {'title': ['가정통신문', '회신서 포함'], 'content': '4월 15일 2학년 현장체험학습 가정통신문 써줘. 참가 동의 회신서도 붙여줘.'},
                      {'title': ['회의록', '메모로 정리'], 'content': '이 메모로 교과협의회 회의록 만들어줘: '}]},
         'access_grants': [], 'is_active': True}
try:
    owui.api(t, '/api/v1/models/model?id=school-docs-local')
    owui.api(t, '/api/v1/models/model/update', model)
    print('model updated')
except RuntimeError as e:
    if not str(e).startswith(('401', '404')):
        raise
    owui.api(t, '/api/v1/models/create', model)
    print('model created')
owui.api(t, '/api/models?refresh=true')
