#!/usr/bin/env python3
"""로컬에서 HWPX 초안을 검토하고 사본을 저장합니다."""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

# Keep metadata lookups separate from local file processing.
if __name__ == "__main__":
    os.environ["HWPX_NO_UPDATE_CHECK"] = "1"

from hwpx_automation.office.compact import LocalChat, LocalTask, read_outline

ROOT = Path(__file__).resolve().parent
DEMO = ROOT / "examples"
PRESETS = {key: LocalChat.preset(key) for key in LocalChat.presets()}
PRESETS["strata"] = PRESETS["mistral"]
MEMOS = {key: model.profiles[0] for key, model in PRESETS.items()}
HEADERS = {key: model.profiles[1] for key, model in PRESETS.items()}
MODELS = {key: (model.model, model.api) for key, model in PRESETS.items()}


def distinct(items):
    if len({k for k, _ in items}) != len(items):
        raise ValueError("JSON에 같은 이름이 두 번 있습니다.")
    return dict(items)


def read_json(path):
    data = json.loads(Path(path).read_text(encoding="utf-8-sig"), object_pairs_hook=distinct)
    if not isinstance(data, dict):
        raise TypeError("JSON 객체가 필요합니다.")
    return data


def save_json(path, data):
    # Refuse existing destinations and create a private file on POSIX.
    with open(path, "x", encoding="utf-8", opener=lambda p, flags: os.open(p, flags, 0o600)) as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write("\n")


def review_page(path, job, view=None):
    """Embed a host-approved layout and only the proposed inputs. No source document or memo."""
    if path.suffix.lower() != ".html" or path.exists() or path.is_symlink() or not path.parent.is_dir():
        raise ValueError("검토 화면은 기존 파일과 다른 새 .html 경로가 필요합니다.")
    schema = job.schema()
    form = {k: schema[k] for k in ("fields", "tables", "required", "required_columns")}
    item = view or {}
    content = {
        "schema": form,
        "values": item.get("values", {}),
        "tables": item.get("tables", {}),
        "disagreed": item.get("comparison") in ("one_empty", "selected"),
        "unassigned": len(item.get("unassigned", [])),
        "differences": item.get("reviewDifferences", []),
    }
    # The browser treats inline JSON as raw text. Escape '<' even in a field name.
    payload = json.dumps(content, ensure_ascii=True).replace("<", r"\u003c").replace(">", r"\u003e").replace("&", r"\u0026")
    template = (ROOT / "review.html").read_text(encoding="utf-8")
    token = '<script id="preset" type="application/json">null</script>'
    if template.count(token) != 1:
        raise ValueError("검토 화면 파일을 확인해 주세요.")
    return template.replace(token, token.replace(">null<", ">" + payload + "<"))


def column_plan(job, fields, tables, view=None, *, memo=False):
    """Prepare names alone. Never embed a path, draft value, memo or row count."""
    if not isinstance(fields, dict) or not isinstance(tables, dict) or not (fields or tables):
        raise ValueError("열 이름이 있는 구조화 자료를 선택하세요.")
    layout = job.schema()
    fixed = layout.get("aliases", {})
    proposed = view.get("mapping") if view and view.get("ok") else None
    if view is not None and not proposed and view.get("error", {}).get("code") not in {
        "INVALID_TARGET", "INVALID_REPLY", "INVALID_JSON", "COLLISION",
        "UNVERIFIED", "UNRESOLVED", "INCOMPLETE", "INCOMPLETE_ROW",
    }:
        raise ValueError("원본 열이나 입력값을 확인하세요. 이 자료의 연결표를 만들 수 없습니다.")
    # Obtain a public schema token even if no proposed mapping exists. Identity
    # bindings of the layout itself are discarded, never used as suggestions.
    identity = job.bind_headers(
        {k: k for k in layout["fields"]},
        tables={name: {k: k for k in labels} for name, labels in layout["tables"].items()},
    )
    if proposed and proposed["schema"] != identity["schema"]:
        raise ValueError("양식 구성이 달라졌습니다. 처음부터 다시 확인하세요.")
    if (set(layout["required"]) & layout["tables"].keys()) - tables.keys():
        raise ValueError("자료에 필수 표가 빠져 있습니다.")
    groups = []

    def include(name, keys, labels, needed, hints):
        entries = []
        occupied = set()
        for key in keys:
            choices = [key] if key in labels else [n for n in labels if key in fixed.get(n, [])]
            if len(choices) > 1 or (choices and choices[0] in occupied):
                raise ValueError("원본 열과 양식에 이미 등록된 이름이 겹칩니다.")
            dest = choices[0] if choices else None
            if dest:
                occupied.add(dest)
            entries.append({"label": key, "fixed": dest, "suggested": None if dest else hints.get(key)})
        required = [n for n in labels if n in needed]
        if len(keys) > len(labels) or len(set(required) | occupied) > len(keys):
            raise ValueError("자료의 열 수와 양식의 칸 수, 필수 칸을 확인하세요.")
        if keys:
            groups.append({
                "name": name, "entries": entries, "required": required,
                "choices": [k for k in labels if k not in occupied],
            })

    include(None, list(fields), layout["fields"], [] if memo else layout["required"],
            proposed["fields"] if proposed else {})
    for name, rows in tables.items():
        if (name not in layout["tables"] or not isinstance(rows, list) or not rows
                or not all(isinstance(row, dict) and row for row in rows)):
            raise ValueError("명단의 표 이름과 행 구성을 확인하세요.")
        keys = list(dict.fromkeys(k for row in rows for k in row))
        include(name, keys, layout["tables"][name], layout["required_columns"].get(name, []),
                proposed["tables"][name] if proposed else {})
    return {"schema": identity["schema"], "groups": groups}


def column_page(job, fields, tables, view):
    content = column_plan(job, fields, tables, view)
    payload = json.dumps(content, ensure_ascii=True).replace("<", r"\u003c").replace(">", r"\u003e").replace("&", r"\u0026")
    template = (ROOT / "columns.html").read_text(encoding="utf-8")
    marker = '<script id="columns" type="application/json">null</script>'
    if template.count(marker) != 1:
        raise ValueError("열 연결 화면 파일을 확인하세요.")
    return template.replace(marker, marker.replace(">null<", ">" + payload + "<"))


def save_html(path, page):
    with open(path, "x", encoding="utf-8", opener=lambda p, flags: os.open(p, flags, 0o600)) as f:
        f.write(page)


def show(result):
    print(json.dumps(result, ensure_ascii=False, indent=2))


def only(spec, keys):
    bad = spec.keys() - set(keys)
    if bad:
        raise ValueError("지원하지 않는 키 " + ", ".join(sorted(bad)))


def task(path):
    spec = read_json(path)
    base = path.resolve().parent
    required = spec.get("required", ())
    if "kit" in spec:
        from form_kit.local import FormRequest

        only(spec, ("kit", "form", "required", "required_columns", "source", "reviewed", "previous", "table", "row"))
        reference = FormRequest(base / spec["kit"], spec["form"])
        if not any(k in spec for k in ("source", "reviewed", "previous", "table", "row")):
            return reference.local_task(required=required, required_columns=spec.get("required_columns"))
        if "required_columns" in spec:
            raise ValueError("새 명단을 작성하는 경우에만 required_columns를 지정합니다.")
        src = base / spec["source"]
        if "reviewed" in spec:
            if "previous" in spec:
                raise ValueError("reviewed와 previous는 동시에 지정할 수 없습니다.")
            before = read_json(base / spec["reviewed"])
            if set(before) == {"values", "tables"}:
                before = {"서식": spec["form"], "값": before["values"], "명단": before["tables"]}
            job = reference.reopen(src, before, table=spec.get("table"), row=spec.get("row"))
        else:
            if "table" in spec or "row" in spec:
                raise ValueError("명단 수정에는 검토했던 자료 파일이 필요합니다.")
            previous = read_json(base / spec["previous"]) if "previous" in spec else None
            job = reference.editor(src, previous=previous)
        return LocalTask.slots(job, required=required)
    if "source" in spec:
        only(spec, ("source", "blocks", "prefixes", "required"))
        return LocalTask.edit(base / spec["source"], spec["blocks"], prefixes=spec.get("prefixes"), required=required)
    only(spec, ("title", "fields", "tables", "required", "required_columns", "aliases"))
    return LocalTask(**spec)


def choose_headers(job, data, tables, confirm):
    """Select only unknown names. Approval to save a copy is a separate step."""
    schema = job.schema()
    aliases = schema.get("aliases", {})

    def choose(where, headings, targets):
        links = {}
        for key in headings:
            if key in targets:
                links[key] = key
                continue
            matches = [name for name in targets if key in aliases.get(name, [])]
            if len(matches) == 1:
                links[key] = matches[0]
        for key in headings:
            if key in links:
                continue
            left = [name for name in targets if name not in links.values()]
            if not left:
                raise ValueError("연결할 칸이 남아 있지 않습니다.")
            print(f"{where}  ‘{key}’에 맞는 칸을 고르세요.")
            for i, name in enumerate(left, 1):
                print(f"  {i}. {name}")
            answer = confirm("맞는 칸 번호를 입력하세요. 그냥 엔터를 누르면 중지합니다. ").strip()
            if not answer:
                raise EOFError()
            if not answer.isdecimal() or not 1 <= int(answer) <= len(left):
                raise ValueError("표시된 칸 번호가 필요합니다.")
            links[key] = left[int(answer) - 1]
        return links

    fields = choose("일반 칸", list(data), schema["fields"])
    groups = {}
    for name, rows in (tables or {}).items():
        if (name not in schema["tables"] or not isinstance(rows, list)
                or not all(isinstance(row, dict) for row in rows)):
            raise ValueError("양식에 있는 표 이름과 명단 행을 확인하세요.")
        labels = list(dict.fromkeys(key for row in rows for key in row))
        groups[name] = choose(name, labels, schema["tables"][name])
    return job.bind_headers(fields, tables=groups)


def main(argv=None, *, confirm=input):
    argv = sys.argv[1:] if argv is None else argv
    if argv == ["--list-models"]:
        show([{"model": m.model, "api": m.api} for m in LocalChat.discover()])
        return 0
    if "--window" in argv and "--" not in argv and argv[:1] != ["check"]:
        window = argparse.ArgumentParser(prog="hwpx-local --window")
        window.add_argument("--window", action="store_true")
        window.add_argument("--task", type=Path, help="직접 고른 신뢰할 수 있는 양식 JSON")
        opts = window.parse_args(argv)
        from runpy import run_path
        start = run_path(str(ROOT / "write_window.py"))["run"]
        status = start(task, opts.task)
        if status:
            print("화면이 있는 컴퓨터와 Python의 Tk 설치 여부를 확인해 주세요.", file=sys.stderr)
        return status
    if argv[:1] == ["check"]:
        if __package__:
            from .check_local import run
        else:
            from runpy import run_path
            run = run_path(str(ROOT / "check_local.py"))["run"]
        return run(argv[1:], MODELS, MEMOS, HEADERS)
    parser = argparse.ArgumentParser(description=__doc__, epilog="이 PC의 Mistral은 --model mistral, 문서 작성 창은 hwpx-local --window, 기기 점검은 hwpx-local check --help")
    parser.add_argument("--task", type=Path, help="양식·칸·표 정의 JSON")
    parser.add_argument("--schema", action="store_true", help="이 양식에서 쓸 수 있는 칸과 필수 열 확인")
    parser.add_argument("--outline", type=Path, help="기존 HWPX의 문단·셀 ID를 로컬에서 확인")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--memo", help="가상의 짧은 메모. 민감한 내용은 명령줄에 쓰지 마세요.")
    group.add_argument("--memo-file", type=Path, help="모델에 보낼 UTF-8 메모")
    group.add_argument("--fields", type=Path, help="한 줄씩 칸이름=값 또는 제목 행 없이 이름과 값 두 열의 .tsv")
    group.add_argument("--data", type=Path, help="values와 tables가 들어 있는 JSON")
    parser.add_argument("--select", action="append", metavar="일반칸", help="메모에서 채울 일반 칸 이름만 하나씩 지정합니다. 지정한 칸은 모두 필수입니다")
    parser.add_argument("--rows", action="append", default=[], metavar="표이름=파일.csv", help="구조화한 명단")
    parser.add_argument("--model", choices=("off", "auto", *MODELS), default="off", help="직접 선택할 때만 모델을 호출합니다. strata는 mistral의 별칭입니다")
    parser.add_argument("--model-id", help="--model auto에서 사용할 정확한 이름. --list-models로 확인")
    parser.add_argument("--refresh", action="store_true", help="자동 설정을 다시 측정합니다")
    parser.add_argument("--profile", choices=["lite", "standard", "compare"])
    parser.add_argument("--effort", choices=["low"], help="Mistral의 짧은 추가 추론을 켭니다")
    parser.add_argument("--thinking", action="store_true", help="지원하는 로컬 모델에서 답변 전 연산을 허용합니다. 대기 시간이 늘어날 수 있습니다.")
    parser.add_argument("--pair-columns", action="store_true", help="모르는 열을 직접 연결합니다. 모델 사용 안 함")
    parser.add_argument("--mapping", type=Path, help="검토했던 헤더 연결 JSON")
    parser.add_argument("--save-mapping", type=Path, help="헤더 연결만 새 JSON에 저장")
    parser.add_argument("--save-data", type=Path, help="값과 표를 재검토할 새 JSON에 저장합니다. 실제 내용이 들어갑니다")
    parser.add_argument("--save-columns", type=Path, help="열 이름만 확인하고 연결표를 만들 새 HTML 화면")
    parser.add_argument("--save-review", type=Path, help="입력할 수 있는 모든 칸을 새 HTML에 저장합니다. --schema와 함께 쓰면 빈 양식입니다")
    parser.add_argument("--output", type=Path, help="검토 후 저장할 새 HWPX 경로")
    args = parser.parse_args(argv)
    os.environ.setdefault("HWPX_AUTOMATION_WORKSPACE_ROOTS", os.pathsep.join([str(Path.cwd()), str(ROOT)]))
    try:
        if (args.model_id is not None or args.refresh) and args.model != "auto":
            raise ValueError("--model-id와 --refresh는 --model auto에서만 사용합니다.")
        if args.model == "auto" and args.thinking:
            raise ValueError("자동 설정에서는 --thinking을 사용하지 않습니다.")
        if args.effort and args.model not in ("mistral", "strata"):
            raise ValueError("--effort low는 --model mistral과 함께 지정하세요.")
        if args.save_columns:
            path = args.save_columns
            if (path.suffix.lower() != ".html" or path.exists() or path.is_symlink() or not path.parent.is_dir()):
                raise ValueError("열 연결 화면에는 기존 파일과 다른 새 .html 파일 이름이 필요합니다.")
            if (args.schema or args.outline or args.select or args.save_review or args.save_mapping or args.save_data
                    or args.output or args.memo is not None or args.memo_file or args.mapping or args.pair_columns):
                raise ValueError("--save-columns는 구조화 자료와 양식, 선택한 모델만 함께 지정할 수 있습니다.")
        if (args.schema or args.outline is not None) and (
                args.output or args.save_mapping or args.save_data or args.mapping or args.pair_columns or args.model != "off"
                    or args.fields or args.memo is not None or args.memo_file or args.data or args.rows or args.select
                    or (args.outline is not None and (args.task or args.schema or args.save_review))):
            raise ValueError("확인할 때는 --outline 경로 또는 --schema와 양식만 지정하세요.")
        if args.outline is not None:
            result = read_outline(str(args.outline), max_chars=20000)
            show(result)
            return 0 if result["ok"] else 2
        job = task(args.task or DEMO / "event.json")
        if args.schema:
            show(job.schema())
            if args.save_review:
                save_html(args.save_review, review_page(args.save_review, job))
                print(f"빈 입력 화면을 만들었습니다. 브라우저에서 여세요.  {args.save_review}", file=sys.stderr)
            return 0
        if args.select and args.memo is None and args.memo_file is None:
            raise ValueError("--select는 --memo 또는 --memo-file과 함께 쓰세요.")
        if args.pair_columns and (args.mapping or args.model != "off" or args.memo is not None or args.memo_file):
            raise ValueError("--pair-columns는 모델과 메모, 이전 연결표 없이 구조화 자료에만 사용합니다.")
        if args.thinking and args.model == "off":
            raise ValueError("--thinking에는 --model로 로컬 모델을 선택해야 합니다.")
        model = None
        if args.model == "auto":
            model = LocalChat.auto(args.model_id, refresh=args.refresh)
            print("선택한 모델", model.model, "메모", model.profiles[0], "열", model.profiles[1],
                  model.calibration, file=sys.stderr)
        elif args.model != "off":
            key = "mistral" if args.model == "strata" else args.model
            model = LocalChat.preset(key, thinking=args.thinking, reasoning_effort=args.effort)
        memo_profile, header = model.profiles if model else ("standard", "standard")
        profile = args.profile or (memo_profile if args.memo is not None or args.memo_file is not None else header)
        tables = None
        if args.memo is not None or args.memo_file is not None:
            if model is None:
                raise ValueError("자유 문장을 해석하려면 --model mistral, e2b, e4b 또는 qwen4를 지정하세요.")
            data = args.memo if args.memo is not None else args.memo_file.read_text(encoding="utf-8-sig")
        elif args.fields:
            parser_for_fields = job.tsv_fields if args.fields.suffix.lower() == ".tsv" else job.read_fields
            data = parser_for_fields(args.fields.read_text(encoding="utf-8-sig"))
        elif args.data:
            obj = read_json(args.data)
            only(obj, ("values", "tables"))
            data = obj.get("values", {})
            tables = obj.get("tables", {})
            if not isinstance(data, dict) or not isinstance(tables, dict):
                raise ValueError("values와 tables는 객체여야 합니다.")
        elif args.rows:
            data = {}
        elif args.task is None:
            sample = "alternate.json" if model or args.pair_columns or args.save_columns else "known.json"
            demo = read_json(DEMO / sample)
            data, tables = demo["values"], demo["tables"]
        else:
            raise ValueError("--memo-file, --memo, --fields, --data, --rows 중 하나가 필요합니다.")
        for item in args.rows:
            name, sep, file = item.partition("=")
            if not sep or not name or not file:
                raise ValueError("명단은 --rows 표이름=경로.csv 형식으로 주세요.")
            if tables is None:
                tables = {}
            if name in tables:
                raise ValueError("같은 표를 두 번 지정할 수 없습니다.")
            with Path(file).open("r", encoding="utf-8-sig", newline="") as f:
                tables[name] = job.csv_rows(f.read())
        mapping = read_json(args.mapping) if args.mapping else None
        if args.pair_columns:
            mapping = choose_headers(job, data, tables, confirm)
        plan = job.propose(
            data, tables=tables, model=model, profile=profile, mapping=mapping,
            header_profile=args.profile or header, selected_fields=args.select,
        )
        view = plan.preview()
        if args.save_columns:
            page = column_page(job, data, tables or {}, view)
            print("입력 자료와 양식의 열 이름만 저장합니다. 이름에 민감한 정보가 없는지 확인하세요.")
            if confirm(f"열 연결 화면을 저장하려면 '승인'을 입력하세요.  {args.save_columns}  ").strip() != "승인":
                print("저장하지 않았습니다.")
                return 1
            save_html(args.save_columns, page)
            print("연결 화면을 브라우저에서 여세요. 확인 후 받은 JSON을 같은 자료에 --mapping으로 적용하세요.")
            return 0
        show(view)
        if view.get("autoWarning"):
            print(view["autoWarning"], file=sys.stderr)
        if not plan.ok:
            if not args.pair_columns and isinstance(data, dict) and view["error"]["code"] in (
                    "INVALID_TARGET", "UNRESOLVED", "COLLISION", "UNVERIFIED", "MAPPING_CHANGED"):
                print("모델과 이전 연결표 없이 --pair-columns로 직접 연결할 수 있습니다.", file=sys.stderr)
            if args.save_review:
                print("같은 양식에 --schema --save-review 빈양식.html을 지정하면 직접 입력할 수 있습니다.", file=sys.stderr)
            return 2
        if args.model != "off" and (view["mapping"]["fields"] or view["mapping"]["tables"]):
            print("학생과 보호자, 정원과 신청 인원처럼 뜻이 다른 열이 섞이지 않았는지 확인하세요.", file=sys.stderr)
            print("이름만 확인하려면 --save-columns 열확인.html을 사용하세요.", file=sys.stderr)
            print("열 이름이 잘못 연결됐으면 취소하고 --model 대신 --pair-columns로 직접 고르세요.", file=sys.stderr)
        if view.get("comparison") in ("selected", "one_empty"):
            print("메모를 두 번 해석한 결과가 달랐습니다. 값을 빠뜨렸거나 잘못 연결했는지 확인하세요.", file=sys.stderr)
        if view["unassigned"]:
            print("위 unassigned에 남은 숫자와 인용문을 확인하세요.", file=sys.stderr)
        if not (args.output or args.save_mapping or args.save_data or args.save_review):
            return 0
        if args.save_mapping and not (view["mapping"]["fields"] or view["mapping"]["tables"]):
            raise ValueError("구조화된 입력이 없어 저장할 열 연결이 없습니다.")
        json_paths = [path for path in (args.save_mapping, args.save_data) if path is not None]
        if any(p.suffix.lower() != ".json" or p.exists() or p.is_symlink() or not p.parent.is_dir()
               for p in json_paths) or len({p.resolve() for p in json_paths}) != len(json_paths):
            raise ValueError("연결표와 검토 자료에는 각각 다른 새 .json 파일 이름이 필요합니다.")
        if args.save_review:
            page = review_page(args.save_review, job, view)
            print(f"검토 화면에 이번 값과 표 전체가 들어갑니다. 보관 위치를 확인하세요.  {args.save_review}")
        if args.output:
            print(f"사본 저장 예정  {args.output}")
        if args.save_mapping:
            print(f"연결표 저장 예정  {args.save_mapping}")
        if args.save_data:
            print(f"입력 내용 전체를 평문으로 저장합니다. 보관 위치를 확인하세요.  {args.save_data}")
        if confirm("칸과 값, 빠진 항목, 명단 순서를 확인하고 저장하려면 '승인'을 입력하세요. ").strip() != "승인":
            print("저장하지 않았습니다.")
            return 1
        if args.output:
            receipt = plan.save_copy(args.output, review_id=view["reviewId"])
            show(receipt)
            if not receipt["ok"]:
                return 2
            print("사본을 다시 열어 확인했습니다. 제출 전 한글에서 쪽 나눔과 표 배치를 확인하세요.")
        if args.save_mapping:
            save_json(args.save_mapping, view["mapping"])
        if args.save_data:
            save_json(args.save_data, {"values": view["values"], "tables": view["tables"]})
        if args.save_review:
            save_html(args.save_review, page)
        return 0
    except (EOFError, KeyboardInterrupt):
        print("저장을 취소했습니다.", file=sys.stderr)
        return 1
    except (ImportError, KeyError, OSError, RuntimeError, TypeError, ValueError) as exc:
        print("확인 필요", str(exc), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
