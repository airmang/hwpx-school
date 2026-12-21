"""로컬 모델에는 학습지와 수행평가의 내용만 묻는다. 파일·도구·원고 표기는 호스트가 맡는다.

지원하는 범위는 짧은 글, 낱말 빈칸, 빈 비교표, 쓰기 칸과 정수 배점 서술형 문항이다.
교사가 발문과 해설, 배점, 학생용 정답 노출 여부를 확인한 뒤에만 사용한다.
"""

from __future__ import annotations

import json
import re


def _record(**contents: dict) -> dict:
    return {
        "type": "object",
        "properties": contents,
        "required": list(contents),
        "additionalProperties": False,
    }


def _list(item: dict) -> dict:
    return {"type": "array", "items": item}


def _unique(entries):
    data = dict(entries)
    if len(entries) != len(data):
        raise ValueError("응답에 중복된 항목이 있습니다.")
    return data


def _line(value: object, *, optional: bool = False) -> str:
    if not isinstance(value, str) or (not optional and not value.strip()):
        raise ValueError("한 줄의 문구가 필요합니다.")
    text = value.strip()
    if (
        len(text.splitlines()) > 1
        or text.startswith(("#", "::", ">", "---", "!", "|"))
        or re.search(
            r"[\x00-\x1f\ud800-\udfff\ufffe\uffff{}]|!\[|\[\[|\x60{3}|://", text
        )
    ):
        raise ValueError("다른 문서 명령이나 그림을 섞지 말고 한 줄로 적어 주세요.")
    return text


def _array(value: object) -> list:
    if not isinstance(value, list) or not value:
        raise ValueError("비어 있지 않은 목록이 필요합니다.")
    return value


def _check(obj: object, schema: dict) -> dict:
    if not isinstance(obj, dict) or set(obj) != set(schema["required"]):
        raise ValueError("응답의 항목 구성을 확인해 주세요.")
    return obj


class LessonRequest:
    """학교 도구에 넘길 원고를 만든다. 응답은 코드로 해석하지 않는다."""

    def __init__(self, doc_type: str) -> None:
        string = {"type": "string"}
        if doc_type == "학습지":
            self._entry = _record(
                유형={
                    "type": "string",
                    "enum": ["소제목", "설명", "빈칸", "비교표", "답칸"],
                },
                문구=string,
            )
            self.schema = _record(제목=string, 학년=string, 활동=_list(self._entry))
            self._rules = (
                "제목, 학년(모르면 빈 문자열), 활동 배열을 쓰세요. 활동마다 유형과 문구만 씁니다. "
                "유형은 소제목, 설명, 빈칸, 비교표, 답칸 중 하나입니다. "
                "빈칸 문장은 정답 대신 ___를 넣으세요. 비교표 문구에는 비교할 대상 이름만 |로 구분하세요. "
                "답칸 문구는 학생이 글을 써야 할 질문입니다. 학생이 직접 채울 답은 보여 주지 마세요. "
                "요청한 활동을 각각 따로 넣고 그 순서를 지키세요."
            )
        elif doc_type == "수행평가_문제지":
            self._entry = _record(발문=string, 배점={"type": "integer"}, 정답=string)
            self.schema = _record(제목=string, 문항=_list(self._entry))
            self._rules = (
                "제목과 문항 배열로 쓰세요. 한 문항마다 발문, 배점, 정답을 씁니다. "
                "요청한 문항 수와 순서를 지키세요. 배점은 해당 문항의 전체 점수인 정수입니다. "
                "발문은 필요한 수치와 조건을 포함한 완결된 질문입니다. 학생에게 답을 묻는다면 "
                "정답 단어나 계산 결과를 발문에 쓰지 마세요. 정답에는 교사용 모범 답안과 풀이를 빠짐없이 쓰세요."
            )
        else:
            raise ValueError("학습지 또는 수행평가_문제지를 선택하세요.")
        self.doc_type = doc_type

    def prompt(self, memo: str) -> str:
        if not isinstance(memo, str) or not memo.strip():
            raise ValueError("수업 내용을 적어 주세요.")
        return (
            "선생님의 " + self.doc_type + " 초안을 한국어 JSON 객체 하나로 만드세요. "
            "모든 문구는 한 줄입니다. 서식 기호와 도구 호출은 쓰지 마세요. "
            + self._rules
            + "\n선생님 요청\n"
            + memo
        )

    def markdown(
        self,
        reply: str,
        *,
        activity_counts: tuple[int, int, int] | None = None,
        points: tuple[int, ...] | None = None,
    ) -> str:
        """호스트가 정한 제한된 문법으로 변환한다. 화면에서 검토할 원고만 돌려준다."""
        if activity_counts is not None and (
            self.doc_type != "학습지"
            or not isinstance(activity_counts, tuple)
            or len(activity_counts) != 3
            or not all(type(v) is int and v >= 0 for v in activity_counts)
        ):
            raise ValueError("학습지의 빈칸·비교표·답칸 수를 차례대로 적어 주세요.")
        if points is not None and (
            self.doc_type != "수행평가_문제지"
            or not isinstance(points, tuple)
            or not points
            or not all(type(v) is int and v > 0 for v in points)
        ):
            raise ValueError("수행평가 문항의 배점을 차례대로 적어 주세요.")
        try:
            obj = json.loads(reply, object_pairs_hook=_unique)
        except (TypeError, ValueError, RecursionError) as exc:
            raise ValueError("응답 형식을 확인해 주세요.") from exc
        data = _check(obj, self.schema)
        title = _line(data["제목"])
        lines = ["---", "title: " + title]
        if self.doc_type == "학습지":
            grade = _line(data["학년"], optional=True)
            if grade:
                lines.append("grade: " + grade)
            lines.append("---")
            blanks = tables = spaces = 0
            for block in _array(data["활동"]):
                entry = _check(block, self._entry)
                kind, value = entry["유형"], _line(entry["문구"])
                # 원고 엔진은 직접 친 밑줄도 빈칸으로 인식한다.
                if (kind != "빈칸" and "__" in value) or re.search(
                    r"(?<!_)__(?!_)", value
                ):
                    raise ValueError("빈칸 유형만 밑줄 세 개로 표시해 주세요.")
                if value.startswith("교과서:"):
                    raise ValueError("교과서 쪽수는 활동 문구와 나눠 주세요.")
                if kind == "소제목":
                    lines.append("## " + value)
                elif kind == "설명":
                    lines.append(value)
                elif kind == "빈칸":
                    if "___" not in value:
                        raise ValueError("낱말을 채울 위치를 확인해 주세요.")
                    blanks += len(re.findall("_{3,}", value))
                    lines.append(re.sub("_{3,}", "[[10]]", value))
                elif kind == "비교표":
                    tables += 1
                    cols = [_line(c) for c in value.split("|")]
                    if len(cols) < 2 or len(set(cols)) != len(cols) or '"' in value:
                        raise ValueError("서로 다른 비교 대상을 둘 이상 적어 주세요.")
                    lines.extend(
                        [':::비교표 cols="' + "|".join(cols) + '" rows="특징"', ":::"]
                    )
                elif kind == "답칸":
                    spaces += 1
                    if '"' in value:
                        raise ValueError("답칸 제목의 큰따옴표를 확인해 주세요.")
                    lines.extend([':::답칸 label="' + value + '" lines=3', ":::"])
                else:
                    raise ValueError("지원하지 않는 학습 활동입니다.")
            if (
                activity_counts is not None
                and (blanks, tables, spaces) != activity_counts
            ):
                raise ValueError(
                    f"빈칸·비교표·답칸의 수가 다릅니다. 받은 수는 {blanks}, {tables}, {spaces}개입니다."
                )
        else:
            items = [_check(v, self._entry) for v in _array(data["문항"])]
            if not all(type(v["배점"]) is int and v["배점"] > 0 for v in items):
                raise ValueError("문항별 배점은 1 이상의 정수로 적어 주세요.")
            received = tuple(item["배점"] for item in items)
            if points is not None and points != received:
                raise ValueError("문항 수나 배점 순서가 요청과 다릅니다.")
            total = sum(received)
            lines.extend([f"score: {total}점", f"total: {total}", "---"])
            for item in items:
                question, key = _line(item["발문"]), _line(item["정답"])
                lines.extend(
                    [
                        "",
                        "## " + question + " {총 " + str(item["배점"]) + "점}",
                        ":::서술칸 3줄",
                        ":::정답",
                        key,
                        ":::",
                    ]
                )
        return "\n".join(lines) + "\n"
