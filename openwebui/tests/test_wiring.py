"""설정·연결 시험(모델·엔진 없이)."""
import importlib.util
import json
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
import guides  # noqa: E402
import langfix  # noqa: E402
import settings  # noqa: E402
import worker  # noqa: E402


def test_settings_from_env(tmp_path, monkeypatch):
    monkeypatch.setenv('HWPX_SCHOOL_HOME', str(tmp_path))
    monkeypatch.delenv('HWPX_LOCAL_DOCS', raising=False)
    assert settings.docs_root() == tmp_path / '만든문서' / '로컬모델'
    assert settings.profile() == {}
    (tmp_path / '학교 정보.json').write_text(json.dumps({'학교명': '○○중학교'}), encoding='utf-8')
    assert settings.profile() == {'학교명': '○○중학교'}
    assert set(settings.catalog()) == {'가정통신문', '회의록', '학교폭력'}   # 저장소 견본 목록
    (tmp_path / 'openwebui_catalog.json').write_text('{"가정통신문": {"forms": {}}}', encoding='utf-8')
    assert set(settings.catalog()) == {'가정통신문'}                       # 학교 양식 목록이 있으면 그것


def test_langfix_without_model_only_reports(monkeypatch):
    monkeypatch.delenv('HWPX_LOCAL_LLM_URL', raising=False)
    md, rep = langfix.clean_markdown('# 계획\n- 윤리准则 정립')
    assert md == '# 계획\n- 윤리准则 정립' and rep['left'] == ['准则'] and rep['fixed_lines'] == 0


def test_every_doc_type_has_a_guide():
    for d in guides.DOCS:
        g = guides.guide(d)
        assert g['ok'] and 300 < len(g['guide']) < 2000, d
    assert not guides.guide('시험지')['ok']


def test_user_dir_stays_inside(tmp_path, monkeypatch):
    monkeypatch.setenv('HWPX_LOCAL_DOCS', str(tmp_path))
    assert worker.user_dir('abc') == (tmp_path / 'abc').resolve()
    for bad in ('', '../x', 'a/b'):
        with pytest.raises(ValueError):
            worker.user_dir(bad)


@pytest.mark.skipif(importlib.util.find_spec('hwpx_school_mcp') is None, reason='mcp 엔진 파이썬에서만')
def test_server_functions_exist():
    from hwpx_school_mcp import server
    for name in ('report_build', 'form_fill', 'gian_body', 'worksheet_build', 'assessment_build', 'compare_documents',
                 'renew_survey', 'renew_document', 'pseudonymize_document', 'restore_real_names', '_pseudonym_dir'):
        assert callable(getattr(server, name)), name


def test_close_blocks():
    md = '## 1번 {2점}\n:::제시문\n글\n:::답칸 (가) | (나)\n:::정답\n(가) 노드\n## 2번 {3점}\n:::서술칸 3줄\n:::정답\n답'
    out, notes = worker.close_blocks(md, 'assessment')
    assert out == ('## 1번 {2점}\n:::제시문\n글\n:::\n:::답칸 (가) | (나)\n:::정답\n(가) 노드\n:::\n'
                   '## 2번 {3점}\n:::서술칸 3줄\n:::정답\n답\n:::') and notes
    ok = '## 1\n:::비교표 cols="a|b"\n:::\n:::답칸 label="x" lines=2\n:::'
    assert worker.close_blocks(ok, 'worksheet') == (ok, [])


def test_canvas_kinds_and_guides():
    """브라우저(hwpx-web Canvas)는 돌릴 수 있는 엔진의 종류만 받고, 안내에는 도구 호출 줄이 없다."""
    engines = {'form', 'report', 'exam', 'worksheet', 'assessment'}
    ks = guides.kinds(engines)
    names = [k['종류'] for k in ks]
    assert '시험지' in names and '기안문' not in names
    assert all(k['설명'] for k in ks)
    for k in names:
        g = guides.guide(k, host='canvas')
        assert g['ok'] and 300 < len(g['guide']) < 2000 and 'make_doc' not in g['guide'], k
        assert guides.doc_spec(k)[0] in engines
    assert [k['종류'] for k in guides.kinds()] == list(guides.DOCS)   # Open WebUI 목록은 그대로
