"""기기 점검. 내장된 가상 자료로만 임시 사본을 만들고 끝나면 삭제합니다."""
from __future__ import annotations

import argparse
import json
import platform
import sys
import tempfile
import time
from hashlib import sha256
from pathlib import Path

from form_kit.local import FormRequest
from hwpx import HwpxDocument
from hwpx.tools.package_validator import validate_editor_open_safety
from hwpx_automation.office.compact import LocalChat, LocalTask

LABEL = {
    "match": "일치", "wrong": "오답 초안", "stop": "중단", "held": "보류",
    "unexpected": "잘못된 제안", "error": "검사 실패",
}


def contents(path):
    validation = validate_editor_open_safety(path)
    if not (validation.ok and validation.reopen_ok):
        raise ValueError("임시 사본을 다시 열 수 없습니다.")
    with HwpxDocument.open(path) as doc:
        return (
            [(p.where, p.row, p.col, p.paragraph.text) for p in doc.text.iter_paragraphs()],
            [(t.row_count, t.column_count) for t in doc.tables.with_nested],
        )


def exercise(folder, client, memo_profile, header_profile):
    job = LocalTask(("모임명", "장소"), tables={"발표": ("순서", "주제")}, title="독서 모임",
                    required=("모임명", "장소"), required_columns={"발표": ("순서", "주제")})
    fields = {"모임명": "별빛 책방", "장소": "노을관"}
    rows = {"발표": job.csv_rows("순서,주제\n02,시 읽기\n01,인물 탐구")}
    letter = {"제목": "과학 체험", "본문": "색종이를 준비해 주세요."}
    change = {"장소": "한울실"}
    samples = {}
    calls = 0

    def ask(prompt, schema):
        nonlocal calls
        calls += 1
        return client(prompt, schema)

    def case(key, task, data, *, table=None, method="off", reference=None, negative=None):
        nonlocal calls
        calls = 0
        started = time.perf_counter()
        profile = header_profile if method == "columns" else memo_profile
        out = folder / (key + ".hwpx")
        draft = task.propose(data, tables=table, model=ask if method != "off" else None, profile=profile,
                             header_profile=header_profile)
        view = draft.preview()
        reason = view.get("error", {}).get("code", "")
        if reason in {"MODEL_UNAVAILABLE", "MODEL_HTTP", "MODEL_RESPONSE", "MODEL_MISMATCH"}:
            raise ValueError(view["error"]["message"])
        state = "stop"
        if negative is not None:
            if draft.ok:
                state = "unexpected"
            elif reason in negative:
                state = "held"
        elif draft.ok:
            record = view["values"], view["tables"]
            if reference and record != samples[reference][0]:
                state = "wrong"
            else:
                # Fixed public inputs only. No arbitrary model text is published.
                receipt = draft.save_copy(out, review_id=view["reviewId"])
                if receipt["ok"]:
                    samples[key] = record, contents(out)
                    state = "match" if not reference or samples[key] == samples[reference] else "wrong"
                else:
                    reason = receipt["error"]["code"]
        elif method == "off":
            state = "error"
        if method == "off" and (state != "match" or samples[key][0] != (data, table or {})):
            raise ValueError(key + " 문서의 기본 입출력에 실패했습니다. " + reason)
        return {"case": key, "method": method, "profile": profile if method != "off" else None,
                "result": state, "reason": reason, "calls": calls,
                "seconds": round(time.perf_counter() - started, 3)}

    yield case("일반 표", job, fields, table=rows)
    src = folder / "일반 표.hwpx"
    before = sha256(src.read_bytes()).digest()
    edit = LocalTask.edit(src, {"s0p2": "장소"}, prefixes={"s0p2": "장소   "})
    yield case("기존 문서", edit, change)
    form = FormRequest(Path(__file__).resolve().parent.parent / "kits/가정통신문", "가정통신문")
    school = form.local_task(required=("제목", "본문"))
    yield case("학교 양식", school, letter)
    if client:
        yield case("다른 열 이름", job, {"모임 이름": "별빛 책방", "개최 장소": "노을관"},
                   table=rows, method="columns", reference="일반 표")
        note = "모임명은 '별빛 책방', 장소는 노을관입니다."
        yield case("메모와 표", job, note, table=rows, method="mixed", reference="일반 표")
        yield case("메모에서 행 추출", job, note + " 발표는 순서 02에 '시 읽기', 순서 01에 '인물 탐구'입니다.",
                   method="memo", reference="일반 표")
        yield case("학교 메모", school, "제목은 '과학 체험'으로, 본문에는 '색종이를 준비해 주세요.'라고 쓰세요.",
                   method="memo", reference="학교 양식")
        yield case("수정 메모", edit, "장소만 한울실로 바꿔요.", method="memo", reference="기존 문서")
        yield case("변경 취소", edit, "한울실로 바꾸려던 건 취소합니다. 장소는 그대로 두세요.",
                   method="memo", negative={"HOLD"})
        yield case("무관한 열", job, {"모임명": "별빛 책방", "엔진 배기량": "800"},
                   method="columns", negative={"UNRESOLVED", "UNVERIFIED"})
    if sha256(src.read_bytes()).digest() != before:
        raise ValueError("입력으로 사용한 시험 원본이 변경됐습니다.")


def run(argv, models, memos, headers):
    parser = argparse.ArgumentParser(prog="hwpx-local check", description=__doc__)
    parser.add_argument("--model", choices=["off", "auto", *models], default="off")
    parser.add_argument("--model-id", help="자동 설정 대상 모델 이름")
    parser.add_argument("--refresh", action="store_true", help="자동 설정 다시 측정")
    parser.add_argument("--effort", choices=["low"], help="Mistral의 짧은 추가 추론을 켭니다")
    parser.add_argument("--profile", choices=["lite", "standard", "compare"], help="이 실행에서만 두 기본값을 교체")
    parser.add_argument("--json", action="store_true", help="점검표를 JSON으로 출력")
    args = parser.parse_args(argv)
    client = None
    if args.effort and args.model not in ("mistral", "strata"):
        message = "--effort low는 --model mistral과 함께 지정하세요."
        print(json.dumps({"passed": False, "error": message}, ensure_ascii=False) if args.json else message)
        return 2
    if args.model != "auto" and (args.model_id is not None or args.refresh):
        parser.error("--model-id와 --refresh는 --model auto에서만 사용합니다.")
    if args.model == "auto":
        try:
            client = LocalChat.auto(args.model_id, refresh=args.refresh)
        except (ValueError, OSError, RuntimeError) as exc:
            print(json.dumps({"passed": False, "error": str(exc)}, ensure_ascii=False) if args.json else str(exc))
            return 2
        memos = {"auto": client.profiles[0]}
        headers = {"auto": client.profiles[1]}
    elif args.model != "off":
        client = LocalChat.preset("mistral" if args.model == "strata" else args.model, reasoning_effort=args.effort)
    summary = {"model": client.model if client else None, "cpuOnly": client.cpu_only if client else None,
               "reasoningEffort": client.reasoning_effort if client else None,
                   "os": platform.system(), "machine": platform.machine(), "python": platform.python_version(), "cases": []}
    if args.model == "auto":
        summary.update(calibration=client.calibration, profiles=list(client.profiles), memoMatches=client.memo_matches)
    try:
        with tempfile.TemporaryDirectory(prefix="hwpx-check-", dir=Path.cwd()) as root:
            for record in exercise(Path(root), client, args.profile or memos.get(args.model, "standard"),
                                   args.profile or headers.get(args.model, "standard")):
                summary["cases"].append(record)
                if not args.json:
                    print(f'{record["case"]}   {LABEL[record["result"]]}   {record["seconds"]:.2f}초   '
                          f'모델 {record["calls"]}회   {record["reason"]}', flush=True)
        ok = all(r["result"] in ("match", "held") for r in summary["cases"])
        summary.update(originalUnchanged=True, passed=ok)
    except (ImportError, KeyError, OSError, TypeError, ValueError, RuntimeError) as exc:
        if args.json:
            print(json.dumps(dict(summary, passed=False, error=str(exc)), ensure_ascii=False))
        else:
            print("기기 점검을 마치지 못했습니다. " + str(exc), file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(summary, ensure_ascii=False, indent=2))
    else:
        print("시험 원본 보존과 임시 파일 정리를 확인했습니다. 이 예시만으로 전체 문서 정확도를 판단할 수 없습니다.")
    return 0 if ok else 1
