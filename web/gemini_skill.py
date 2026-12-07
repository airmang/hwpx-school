"""Gemini 스킬에 붙일 서식 목록(web/gemini/서식목록.md)을 견본 킷에서 만든다.

    cd form && uv run python ../web/gemini_skill.py          # 다시 만들기
    cd form && uv run python ../web/gemini_skill.py --check  # 킷이 바뀌었는데 목록을 안 고쳤으면 실패

킷이 바뀌면 이 목록도 바뀌어야 Gemini가 맞는 칸 이름을 쓴다(테스트가 확인한다).
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "web" / "src" / "engine"))
sys.path.insert(0, str(ROOT / "form"))

from hwpx_school_web import catalog  # noqa: E402

OUT = ROOT / "web" / "gemini" / "서식목록.md"


def render() -> str:
    cat = catalog(ROOT / "form" / "kits")
    lines = [
        "# hwpx-school 서식 목록",
        "",
        "한/글 파일용 내용(JSON)의 \"킷\"·\"서식\"·\"값\"의 열쇠·\"명단\"의 열 이름은 **이 목록에 적힌 글자 그대로** 쓴다.",
        "\"값\"에는 칸과 자리표시를 함께 쓸 수 있다. 명단은 한 사람(한 줄)마다 {열 이름: 값}.",
        "이 파일은 저장소의 견본 킷에서 자동으로 만들었다. 손으로 고치지 않는다.",
        "",
    ]
    for kit, info in cat.items():
        lines += [f"## 킷: {kit}", ""]
        if info.get("견본없음"):
            lines += ["(견본 없음: 학교마다 양식이 달라, 선생님이 변환 페이지에 학교 양식을 한 번 등록해야 파일이 나온다. "
                      "내용은 아래 칸 이름 그대로 써 준다.)", ""]
        for form, spec in info["서식"].items():
            lines.append(f"### 서식: {form}")
            if spec["견본없음"] and not info["견본없음"]:
                lines.append("- (견본 없음: 학교 양식을 등록해야 파일이 나온다)")
            if spec["칸"]:
                lines.append("- 칸: " + ", ".join(spec["칸"]))
            extra = [h for h in spec["자리표시"] if h not in spec["칸"]]
            if extra:
                lines.append("- 자리표시: " + ", ".join(extra))
            for name, head in spec["명단"].items():
                lines.append(f"- 명단 \"{name}\" 열: " + ", ".join(head))
            lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    text = render()
    if a.check:
        if OUT.read_text(encoding="utf-8") != text:
            print("web/gemini/서식목록.md가 킷과 다릅니다. gemini_skill.py로 다시 만드세요.")
            return 1
        return 0
    OUT.write_text(text, encoding="utf-8")
    print(f"만듦: {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
