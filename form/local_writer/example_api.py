"""일반 문서와 학교 양식에 같은 검토·저장 절차를 사용하는 짧은 예제."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

os.environ["HWPX_NO_UPDATE_CHECK"] = "1"

from hwpx_automation.office.compact import LocalChat, LocalTask


def example(school: bool, model: str | None):
    chat = LocalChat.preset(model) if model else None
    if school:
        from form_kit.local import FormRequest

        kit = Path(__file__).parent.parent / "kits" / "가정통신문"
        task = FormRequest(kit, "가정통신문").local_task(required=("제목", "본문"))
        memo = "제목은 ‘독서 모임 안내’, 본문에는 ‘화요일에 읽고 싶은 책을 가져오세요.’라고 적어 주세요."
        values = {"제목": "독서 모임 안내", "본문": "화요일에 읽고 싶은 책을 가져오세요."}
        rows = {}
    else:
        task = LocalTask(
            ("모임명", "장소"),
            title="독서 모임 준비표",
            required=("모임명", "장소", "순서"),
            tables={"순서": ("번호", "활동")},
            required_columns={"순서": ("번호", "활동")},
        )
        memo = "모임명은 ‘책과 친구들’입니다. 장소는 느티홀입니다."
        values = {"모임명": "책과 친구들", "장소": "느티홀"}
        rows = {"순서": task.csv_rows("번호,활동\n01,책 소개\n02,소감 나누기")}
    # 모델을 선택해도 따로 준 명단의 셀 값은 모델에 전달하지 않습니다.
    return task.propose(memo if chat else values, tables=rows, model=chat)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--school", action="store_true", help="가정통신문 예제를 선택합니다.")
    parser.add_argument(
        "--model", choices=("mistral", "e2b", "e4b"), help="생략하면 확인한 값을 직접 넣습니다."
    )
    parser.add_argument("--output", type=Path, help="검토를 마친 뒤 새로 만들 HWPX 경로입니다.")
    args = parser.parse_args()
    draft = example(args.school, args.model)
    view = draft.preview()
    approval = view.pop("reviewId", None)
    print(json.dumps(view, ensure_ascii=False, indent=2))
    if not draft.ok:
        return 2
    if args.output is None:
        return 0
    print("저장할 새 사본", args.output)
    if input("칸과 행을 확인했다면 ‘승인’을 입력하세요. ").strip() != "승인":
        return 1
    receipt = draft.save_copy(args.output, review_id=approval)
    print(json.dumps(receipt, ensure_ascii=False, indent=2))
    return 0 if receipt["ok"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
