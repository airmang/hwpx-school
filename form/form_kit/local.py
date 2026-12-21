"""등록된 서식에 옮길 문구와 명단만 로컬 모델에 맡긴다.

모델에는 메모와 허용한 칸 이름만 보낸다. 모델의 응답에 파일 이름이나 실행
명령을 맡기지 않는다. 메모에 실제로 있는 값도 엉뚱한 칸에 들어갈 수 있어
검토한 뒤 별도 파일에 저장한다.
"""
from __future__ import annotations

import copy
import hashlib
import json
import os
import re
import secrets
import tempfile
from pathlib import Path
from typing import Any

from hwpx import HwpxDocument
from hwpx.tools.package_validator import validate_editor_open_safety

from . import _drop_repeat, _line_above, fill, load_kit, open_form, rows, slots
from .derive import derive, inputs


def _unique(pairs: list[tuple[str, Any]]) -> dict:
    if len(dict(pairs)) != len(pairs):
        raise ValueError("같은 칸 이름이 여러 번 들어왔습니다.")
    return dict(pairs)


def _writable(name: str) -> bool:
    # 부서·문서 뒤의 명(名)은 서명(署名)이 아니다. 모호한 '부 서명',
    # '간부서명'과 실제 서명 칸은 계속 보호하고, 띄어 쓴 직인도 막는다.
    if re.fullmatch(r"(?:(?:소속|근무|담당|신청|작성|요청|관련|수신|제출|소관|주관) *)?(?:부서명|문서명)(?:칭)?",
                    name.strip()):
        return True
    compact = "".join(name.split())
    return not any(token in compact for token in ("서명", "날인", "직인"))


def _header(name: str) -> bool:
    # 보호된 원본 열도 다른 칸의 별칭으로 연결하지 않는다.
    return ">" not in name and _writable(name)


def _values(obj: Any, fields: Any, memo: str, *, row: bool = False) -> dict:
    if not isinstance(obj, dict) or obj.keys() - set(fields.labels if fields else ()):
        raise ValueError("양식에 없는 칸 또는 쓸 수 없는 칸이 있습니다.")
    # 빈 서식에서만 빈 문자열을 생략한다. 명단의 빈 행은 다음 사람을 당기지 않고 거절한다.
    data = {k: v for k, v in obj.items() if v != ""}
    if not data and not row:
        return {}
    if not data:
        raise ValueError("명단에 빈 행이 있습니다.")
    result = fields.parse(json.dumps(data), memo)
    if not result["ok"]:
        raise ValueError(result["error"]["code"])
    return result["values"]


class FormRequest:
    """등록된 빈 양식 한 개의 고정 칸과 명단을 다룬다. 원본과 저장 위치는 호스트가 고른다."""

    def __init__(self, kit_dir: str | Path, form: str) -> None:
        self.kit_dir = Path(kit_dir).resolve()
        spec = load_kit(self.kit_dir)["서식"].get(form)
        if not spec or not spec.get("파일"):
            raise ValueError("학교의 빈 양식이 필요합니다.")
        try:
            from hwpx_automation.office.compact import LocalFields
        except ImportError as exc:
            raise RuntimeError("로컬 서식 입력 기능이 있는 python-hwpx-automation이 필요합니다.") from exc

        self.name = form
        self.path = self.kit_dir / spec["파일"]
        self._source = self._snapshot()
        with open_form(self.path) as doc:
            self._holders = tuple(slots(doc)["자리표시"])
            plain = doc.text.plain()
            self._above = {k: _line_above(plain, k) for k in self._holders}
        self._all = tuple(dict.fromkeys([*spec.get("칸", {}), *self._holders]))
        labels = tuple(k for k in self._all if _writable(k))
        self.fields = LocalFields(labels) if labels else None
        self.tables = {}
        for k, v in spec.get("명단", {}).items():
            columns = tuple(c for c in v["머리"] if _writable(c))
            if columns and _writable(k):
                self.tables[k] = LocalFields(columns)
        if self.tables.keys() & set(labels):
            raise ValueError("칸과 명단 이름이 겹칩니다. 서식을 확인해 주세요.")

    def _check_values(self, values: dict, tables: dict) -> str | None:
        # fill은 서식과 겹친 앞부분을 뺀다. 승인한 값을 몰래 줄이지 않는다.
        for name, above in self._above.items():
            value = values.get(name, "")
            if _drop_repeat(value, above) != value:
                return f"‘{name}’ 앞부분이 서식에 이미 있습니다. 겹치는 문구를 빼고 다시 검토해 주세요."
        return None

    def _snapshot(self) -> tuple[bytes, bytes]:
        return tuple(hashlib.sha256(p.read_bytes()).digest() for p in (self.path, self.kit_dir / "kit.json"))

    def _fresh(self) -> None:
        if self._snapshot() != self._source:
            raise ValueError("양식이나 칸 정보가 바뀌었습니다. 새로 열어 주세요.")

    def prompt(self, memo: str) -> str:
        """표가 있으면 표 이름과 일반 칸을 같은 층에 둬 중첩을 줄인다."""
        if not self.tables and self.fields:
            return self.fields.prompt(memo)
        labels = self.fields.labels if self.fields else ()
        schema = {k: v.labels for k, v in self.tables.items()}
        return (
            "학교 서식에 옮길 값만 JSON 객체 하나로 답하세요. "
            "일반 칸은 이름과 문자열, 명단은 명단 이름과 행 배열입니다. "
            '형식 {"칸이름":"값","명단이름":[{"열이름":"값"}]}. '
            "일반 칸과 명단 이름을 그대로 쓰세요. 다른 키는 쓰지 마세요. "
            "행 순서와 사람별 값을 지키세요. 모르는 칸과 열은 생략하고 번호를 만들어 내지 마세요. "
            "값은 메모에서 조사와 따옴표를 빼고 그대로 복사하세요. 숫자도 문자열로 쓰고 단위와 공백을 유지하세요.\n"
            + "일반 칸 " + json.dumps(labels, ensure_ascii=False) + "\n"
            + "명단과 열 " + json.dumps(schema, ensure_ascii=False) + "\n"
            + "메모 " + memo
        )

    def parse(self, reply: str, memo: str) -> dict:
        """응답 전체를 확인하고 교사가 살펴볼 초안을 만든다. 저장하지 않는다."""
        try:
            obj = json.loads(reply, object_pairs_hook=_unique)
        except (TypeError, ValueError, RecursionError) as exc:
            raise ValueError("한 번씩만 쓴 칸과 명단이 필요합니다.") from exc
        if not isinstance(obj, dict) or not obj:
            raise ValueError("칸과 명단을 한 묶음으로 주세요.")
        values = _values({k: v for k, v in obj.items() if k not in self.tables}, self.fields, memo)
        tables = {}
        for k, fields in self.tables.items():
            if k not in obj:
                continue
            if not isinstance(obj[k], list) or not obj[k]:
                raise ValueError("명단에는 한 행 이상 필요합니다.")
            tables[k] = [_values(item, fields, memo, row=True) for item in obj[k]]
        if not values and not tables:
            raise ValueError("채울 값이 없습니다.")
        if reason := self._check_values(values, tables):
            raise ValueError(reason)
        return {"서식": self.name, "값": values, "명단": tables}

    def save_draft(self, reply: str, memo: str, *, reviewed: dict, output: str | Path) -> dict:
        """검토 때와 같은 값만 새 파일에 쓴다. 원본과 기존 파일은 보존한다."""
        return self._save(self.parse(reply, memo), reviewed, output)

    def _save(self, data: dict, reviewed: dict, output: str | Path, *, visible: dict | None = None) -> dict:
        if reviewed != data:
            raise ValueError("검토한 내용과 다릅니다. 바뀐 값을 확인해 주세요.")
        self._fresh()
        target = Path(output)
        if target.suffix.lower() != ".hwpx" or target.exists() or target.is_symlink():
            raise ValueError("새 한글 파일 이름을 골라 주세요.")
        target.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=target.parent) as folder:
            staged = Path(folder) / "draft.hwpx"
            result = fill(data, self.kit_dir, staged)
            if not result["ok"] or not validate_editor_open_safety(staged).ok:
                raise ValueError("저장본을 확인할 수 없습니다.")
            expected = data["값"] if visible is None else visible
            actual = _visible(staged)
            # 값이 나타나는지만 확인하면 같은 표의 다른 칸에 들어가도 통과한다.
            # 임시 표시본의 정확한 위치에 검토한 문구를 넣어 전체 글과 대조한다.
            values = {**result.get("따라채움", {}), **expected}
            if values:
                tokens = {name: secrets.token_hex(16) for name in values}
                pattern = Path(folder) / "positions.hwpx"
                marked = {"서식": self.name, "값": tokens, "명단": data["명단"]}
                if not fill(marked, self.kit_dir, pattern)["ok"]:
                    raise ValueError("양식의 입력 위치를 확인할 수 없습니다.")
                template = _visible(pattern)
                for name, token in tokens.items():
                    if token not in template:
                        raise ValueError("저장본의 입력 칸이 보이지 않습니다.")
                    template = template.replace(token, values[name])
                if template != actual:
                    raise ValueError("저장본의 입력 위치나 문구가 검토한 내용과 다릅니다.")
            if data["명단"]:
                # 이름이 어딘가에 남아도 행이 서로 바뀌면 안 된다. 견본 자체의 체크 칸은 그대로 둔다.
                restored = rows(
                    staged, self.kit_dir, self.name, preserve_whitespace=True, preserve_blank_rows=True,
                )
                if not restored["ok"]:
                    raise ValueError("저장본의 명단 표를 읽을 수 없습니다.")
                for name, records in data["명단"].items():
                    found = restored["명단"].get(name, [])
                    if len(found) < len(records) or any(
                        found[i].get(key) != value
                        for i, record in enumerate(records) for key, value in record.items()
                    ):
                        raise ValueError("저장본의 명단 순서나 칸 내용이 달라졌습니다.")
            self._fresh()
            os.link(staged, target)
        return {**result, "output": str(target), "reviewRequired": True}

    def propose_record(self, record: dict):
        """기존 fill 자료를 모델 없이 검토한다. 킷에서 따라 채운 실제 문구를 미리 보여 준다.

        고정 문구와 겹친 앞부분은 fill과 같이 한 번만 보여 준다. 남는 값이 없으면 보류한다.
        서명란, 이름표 경로, 알 수 없는 이름은 허용하지 않는다. 학교급처럼
        직접 쓰지 않는 값을 받고 해당 문서의 어떤 칸에도 반영되지 않는 경우도 거절한다.
        """
        from hwpx_automation.office.compact import LocalTask

        self._fresh()
        if (not isinstance(record, dict) or set(record) - {"서식", "값", "명단"}
                or record.get("서식") != self.name):
            raise ValueError("등록한 서식과 자료의 서식 이름을 확인해 주세요.")
        raw = record.get("값", {})
        if not isinstance(raw, dict) or not all(isinstance(v, str) for v in raw.values()):
            raise ValueError("칸마다 문자열이 필요합니다.")
        labels = self.fields.labels if self.fields else ()
        kit = load_kit(self.kit_dir)
        rules = kit.get("따라채움", [])
        defaults = kit["서식"][self.name].get("기본값", {})
        if raw.keys() - set(labels) - set(inputs(rules)) or not all(_writable(k) for k in raw):
            raise ValueError("자료에 사용할 수 없는 칸이 있습니다.")
        supplied = {k: v for k, v in raw.items() if v.strip()}
        holders = set(self._holders)

        def project(values):
            computed = derive(rules, values, defaults)
            shown = values.copy()
            for key in holders & values.keys():
                trimmed = _drop_repeat(values[key], self._above[key])
                if trimmed.strip():
                    shown[key] = trimmed
                # 값 전체가 서식과 겹치면 원래 값을 남겨 _check_values에서 보류한다.
            return {
                k: v for k, v in {**computed, **shown}.items()
                if k in labels and (k in values or k in holders) and v.strip()
            }

        visible = project(supplied)
        for extra in supplied.keys() - set(labels):
            if project({k: v for k, v in supplied.items() if k != extra}) == visible:
                raise ValueError("어느 칸에도 반영되지 않은 입력이 있습니다.")
        tables = record.get("명단", {})
        if not isinstance(tables, dict) or tables.keys() - self.tables.keys():
            raise ValueError("등록된 명단별로 행을 구분해 주세요.")

        def write(values, rows_data, output):
            # 원래의 입력으로 작성해야 따라채움·빈칸 표시가 유지된다.
            data = {"서식": self.name, "값": supplied, "명단": rows_data}
            return self._save(data, data, output, visible=values)

        return LocalTask(
            labels, tables={name: group.labels for name, group in self.tables.items()},
            title=self.name, writer=write, accept_header=_header, check_values=self._check_values,
        ).propose(visible, tables=tables)

    def local_task(
        self, *, required: tuple[str, ...] = (), required_columns: dict[str, tuple[str, ...]] | None = None,
    ):
        """공통 API의 입력·검토·사본 저장을 이 킷의 작성기로 연결한다.

        서식과 허용된 칸은 호스트가 고른다. 명단이 있으면 propose의 tables에
        넘겨 값과 행 순서를 유지한다. 구조화한 자료의 값과 서명란은 모델에 보내지 않는다. 자유 메모는 모델에 전송한다.
        """
        from hwpx_automation.office.compact import LocalTask

        self._fresh()
        labels = self.fields.labels if self.fields else ()
        tables = {name: group.labels for name, group in self.tables.items()}
        keys = set(labels).union(*tables.values())
        aliases = load_kit(self.kit_dir).get("별칭", {})
        return LocalTask(
            labels, tables=tables,
            aliases={k: v for k, v in aliases.items() if k in keys},
            required=required,
            required_columns=required_columns,
            title=self.name,
            writer=self._write_local, accept_header=_header, check_values=self._check_values,
        )

    def _write_local(self, values: dict, tables: dict, target: Path) -> dict:
        data = {"서식": self.name, "값": values, "명단": tables}
        return self._save(data, data, target)

    def editor(self, source: str | Path, *, previous: dict[str, str] | None = None):
        """기존 문서를 같은 양식에 연결한다. 명단과 고정 문구가 다른 문서는 따로 확인한다.

        한 문단에 여러 값이 있어 경계가 모호하면, 호스트가 검토한 기존 본문·셀의
        전체 값으로 대조할 수 있다. 대조 전용인 서명 등은 계속 편집 대상에서 뺀다.
        """
        from hwpx_automation.office.compact import LocalSlotEdit

        if not self.fields:
            raise ValueError("수정할 일반 칸이 없습니다.")
        self._fresh()
        tokens = {k: secrets.token_hex(12) for k in self._all}
        with tempfile.TemporaryDirectory(dir=Path(source).resolve().parent) as folder:
            marked = Path(folder) / "marked.hwpx"
            result = fill({"서식": self.name, "값": tokens}, self.kit_dir, marked)
            if not result["ok"]:
                raise ValueError("서식과 칸을 먼저 확인해 주세요.")
            with HwpxDocument.open(marked) as doc:
                text = "\n".join(b.text for b in doc.text.iter_blocks())
            visible = {k: v for k, v in tokens.items() if v in text}
            editable = tuple(k for k in self.fields.labels if k in visible)
            if previous is not None and not isinstance(previous, dict):
                raise TypeError("기존 칸마다 검토한 값이 필요합니다.")
            job = LocalSlotEdit(str(source), str(marked), visible, editable=editable, previous=previous, accept_header=_header)
            self._fresh()
            return job

    def reopen(self, source: str | Path, reviewed: dict, *, table: str | None = None, row: int | None = None):
        """다시 연 초안의 일반 칸이나 지정한 명단 한 행을 고친다.

        reviewed는 작성할 때 호스트가 보관한 parse 결과다. 원본 문서와 대조해서
        일치할 때만 연결한다. table과 row(1부터 시작)는 호스트에서 함께 고른다.
        모델에는 기존 값이나 다른 사람의 행을 넘기지 않는다.
        """
        from hwpx_automation.office.compact import LocalSlotEdit

        self._fresh()
        if not isinstance(reviewed, dict) or set(reviewed) != {"서식", "값", "명단"}:
            raise ValueError("검토했던 입력 자료가 필요합니다.")
        if reviewed["서식"] != self.name or not isinstance(reviewed["명단"], dict):
            raise ValueError("검토한 서식과 다릅니다.")
        if not isinstance(reviewed["값"], dict) or reviewed["값"].keys() & reviewed["명단"].keys():
            raise ValueError("일반 칸과 명단을 구분해 주세요.")
        combined = {**reviewed["값"], **reviewed["명단"]}
        path = Path(source).resolve()
        digest = hashlib.sha256(path.read_bytes()).digest()
        # 보관한 값도 원문에 있는지 확인한다. 원문은 모델로 보내지 않는다.
        with HwpxDocument.open(path) as doc:
            checked = self.parse(json.dumps(combined), doc.text.plain())
        if checked != reviewed:
            raise ValueError("저장했던 칸 정보와 다릅니다.")
        if table is None and row is None:
            target = checked["값"]
        else:
            records = checked["명단"].get(table, [])
            if type(row) is not int or row < 1 or row > len(records):
                raise ValueError("검토한 명단에서 수정할 행을 골라 주세요.")
            target = records[row - 1]
        if not target:
            raise ValueError("수정할 기존 값이 없습니다.")
        previous = target.copy()
        with tempfile.TemporaryDirectory(dir=path.parent) as folder:
            baseline = Path(folder) / "before.hwpx"
            marked = Path(folder) / "marked.hwpx"
            if not fill(checked, self.kit_dir, baseline)["ok"] or _contents(baseline) != _contents(path):
                raise ValueError("문서의 글이나 표가 검토했던 자료와 달라졌습니다.")
            markers = {k: secrets.token_hex(12) for k in target}
            target.update(markers)
            if not fill(checked, self.kit_dir, marked)["ok"]:
                raise ValueError("기존 칸을 확인하지 못했습니다.")
            job = LocalSlotEdit(str(path), str(marked), markers, previous=previous, accept_header=_header)
            self._fresh()
            if hashlib.sha256(path.read_bytes()).digest() != digest:
                raise ValueError("문서가 바뀌었습니다. 새로 열어 주세요.")
            return job


class RosterRequest:
    """정해 둔 명단은 그대로 두고 일반 칸만 모델에 묻는다.

    rows는 호스트가 열 이름과 순서를 확인한 자료다. 빈 칸은 생략하되 빈 행은 거절한다.
    메모에는 명단을 다시 적지 않는다. 명단 파일 경로나 내용은 prompt에 들어가지 않는다.
    """

    def __init__(self, form: FormRequest, rows: dict[str, list[dict[str, str]]]) -> None:
        if not isinstance(rows, dict) or not rows or rows.keys() - form.tables.keys():
            raise ValueError("서식에 있는 명단 이름을 골라 주세요.")
        self.form = form
        self._rows: dict[str, list[dict[str, str]]] = {}
        for name, entries in rows.items():
            if not isinstance(entries, list) or not entries:
                raise ValueError("명단에 한 행 이상 필요합니다.")
            checked = []
            for record in entries:
                if not isinstance(record, dict) or not all(isinstance(v, str) for v in record.values()):
                    raise ValueError("열 이름과 문자열 값으로 된 행이 필요합니다.")
                source = "\n".join(record.values())
                checked.append(_values(record, form.tables[name], source, row=True))
            self._rows[name] = checked

    def prompt(self, memo: str) -> str:
        """일반 칸 이름과 메모만 보낸다. 일반 칸을 안 쓰면 호출 없이 빈 객체를 parse에 준다."""
        if not self.form.fields:
            raise ValueError("일반 칸이 없습니다. 명단만 검토해 주세요.")
        return self.form.fields.prompt(memo)

    def parse(self, reply: str, memo: str) -> dict:
        """검토용 사본을 돌려준다. 명단에만 있는 값은 일반 칸의 근거로 쓰지 않는다."""
        try:
            obj = json.loads(reply, object_pairs_hook=_unique)
        except (TypeError, ValueError, RecursionError) as exc:
            raise ValueError("일반 칸만 한 번씩 적어 주세요.") from exc
        values = _values(obj, self.form.fields, memo)
        if reason := self.form._check_values(values, self._rows):
            raise ValueError(reason)
        return {"서식": self.form.name, "값": values, "명단": copy.deepcopy(self._rows)}

    def save_draft(self, reply: str, memo: str, *, reviewed: dict, output: str | Path) -> dict:
        return self.form._save(self.parse(reply, memo), reviewed, output)


def _visible(path: Path) -> str:
    """머리말과 글상자까지 포함하되 숨은 설명은 제외한다. 셀 경계는 보존한다."""
    parts: list[str] = []
    previous = None
    with HwpxDocument.open(path) as doc:
        for p in doc.text.iter_paragraphs():
            if p.where == "hidden_comment":
                continue
            location = (p.where, p.row, p.col)
            if previous != location:
                parts.append(f"\0{location}\0")
                previous = location
            parts.append(p.paragraph.text)
    return "\n".join(parts)


def _contents(path: Path):
    with HwpxDocument.open(path) as doc:
        return ([(b.id, b.text) for b in doc.text.iter_blocks()],
                [(p.where, p.paragraph.text) for p in doc.text.iter_paragraphs()],
                [(t.row_count, t.column_count) for t in doc.tables.with_nested])
