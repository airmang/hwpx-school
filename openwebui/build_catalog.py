"""form 킷에서 서식별 칸·명단·자리표시 이름을 뽑아 catalog.json 으로 저장한다.

작은 모델에게 줄 작성 안내(guides.py)와 마크다운 → 채움 JSON 변환(md2form.py)이 이 목록을 쓴다.
킷은 선생님 학교 양식(HWPX_SCHOOL_HOME/학교양식/<킷>)이 있으면 그것을, 없으면 저장소 견본(form/kits/<킷>)을 읽는다.

실행(form 엔진의 파이썬으로):
  cd form && uv run python ../openwebui/build_catalog.py            # 저장소 견본 → openwebui/catalog.json
  cd form && uv run python ../openwebui/build_catalog.py --home     # 학교 양식 반영 → HWPX_SCHOOL_HOME/openwebui_catalog.json
"""
import json
import os
import sys
from pathlib import Path

import form_kit

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
HOME = Path(os.environ.get('HWPX_SCHOOL_HOME') or Path.home() / 'hwpx-school').expanduser()
KITS = ('가정통신문', '회의록', '학교폭력')


def kit_dir(kit: str, use_home: bool) -> Path:
    cands = ([HOME / '학교양식' / kit] if use_home else []) + [REPO / 'form' / 'kits' / kit]
    return next(k for k in cands if (k / 'kit.json').exists())


def build(use_home: bool) -> dict:
    out = {}
    for kit in KITS:
        kd = kit_dir(kit, use_home)
        data = form_kit.load_kit(kd)
        forms = {}
        for name, f in data['서식'].items():
            if not f.get('파일'):
                continue  # 견본 없는 서식(조치대장 등)은 뺀다
            slots = form_kit.slots(kd / f['파일'])
            forms[name] = {
                '칸': list((f.get('칸') or {}).keys()),
                '명단': {m: list(v.get('머리') or v.get('열') or []) for m, v in (f.get('명단') or {}).items()},
                '자리': [s for s in slots.get('자리표시', []) if s not in (f.get('칸') or {})],
            }
        out[kit] = {'school_form': kd.parent.name == '학교양식', 'forms': forms}
    return out


if __name__ == '__main__':
    home = '--home' in sys.argv
    target = HOME / 'openwebui_catalog.json' if home else HERE / 'catalog.json'
    target.write_text(json.dumps(build(home), ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    print(target)
