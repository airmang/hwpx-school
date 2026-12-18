"""가명 표식의 꼴 — 실명 대신 문서에 적힌 말. 이 꼴은 여기서만 정하고, 이름을 읽는 곳(compare·renew)이 가져다 쓴다.

- 대괄호 꼴 `[학생1]`·`[교사2]`·`[학생이름1]`·`[학번3]`: 문서에 나올 리 없는 모양이라 그대로 가명으로 본다.
- 글자 꼴 `학생A`·`교사B`·`보호자C`: `pseudonymize`가 붙이는 꼴(`가명규칙.json`의 역할 + A, B …). '피해학생A'처럼
  앞에 한글이 붙은 말은 서류가 사람을 부르는 말이라 가명으로 보지 않는다.

가명은 실명이 아니다 — 가려서 보일 것도 없고, 한 글자(번호)만 다르면 오타가 아니라 다른 사람이다.
"""

from __future__ import annotations

import re

BRACKET = r"\[[가-힣]+\d+\]"
LETTER = r"(?<![가-힣])(?:학생|교사|보호자)[A-Z]{1,2}(?![A-Za-z])"
ALIAS = f"(?:{BRACKET}|{LETTER})"
ALIAS_RE = re.compile(ALIAS)
# 이름이 올 자리 — 실명(한글 두~네 자)이나 가명
NAME = rf"(?:{ALIAS}|[가-힣]{{2,4}})"
NAME_END = rf"(?:{ALIAS}|[가-힣]{{2,4}}(?![가-힣]))"  # 뒤에 한글이 더 붙지 않는 이름. 가명은 조사가 붙어도 된다([교사1]은)
# 숫자를 찾을 때 대괄호 가명의 번호([학생12]의 12)는 건너뛰게 하는 앞 조건
NOT_ALIAS_NO = r"(?<![가-힣](?=\d+\]))"


def is_alias(word: str) -> bool:
    return ALIAS_RE.fullmatch(word) is not None


def without(text: str) -> str:
    """가명을 뺀 글 — 가명의 번호를 문서의 숫자로 세지 않으려고."""
    return ALIAS_RE.sub("", text)
