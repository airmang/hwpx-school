"""사람 가명의 꼴 — 실명 대신 문서에 적힌 말. 이 꼴은 여기서만 정하고, 이름을 읽는 곳(compare·renew)이 가져다 쓴다.

- 대괄호 꼴 `[학생1]`·`[교사2]`·`[보호자3]`·`[학생이름1]`(성을 뗀 이름).
- 글자 꼴 `학생A`·`교사B`·`보호자AA`: `pseudonymize`가 붙이는 꼴(`가명규칙.json`의 역할 + A, B …). '피해학생A'처럼
  앞에 한글이 붙은 말은 서류가 사람을 부르는 말이라 가명으로 보지 않는다.
역할 말(학생·교사·보호자)로 시작하는 것만 가명이다 — `[붙임1]`은 풀이 괄호이고, `[홍길동1]`은 실명이라 가려 보여야 한다.

가명은 실명이 아니다 — 가려서 보일 것도 없고, 한 글자(번호)만 다르면 오타가 아니라 다른 사람이다.
"""

from __future__ import annotations

import re

ROLE = "학생|교사|보호자"
BRACKET = rf"\[(?:{ROLE}|이름)(?:이름)?\d+\]"
LETTER = rf"(?<![가-힣])(?:{ROLE})[A-Z]+(?![A-Za-z])"
ALIAS = f"(?:{BRACKET}|{LETTER})"
ALIAS_RE = re.compile(ALIAS)
# 이름이 올 자리 — 실명(한글 두~네 자)이나 가명
NAME = rf"(?:{ALIAS}|[가-힣]{{2,4}})"
NAME_END = rf"(?:{ALIAS}|[가-힣]{{2,4}}(?![가-힣]))"  # 뒤에 한글이 더 붙지 않는 이름. 가명은 조사가 붙어도 된다([교사1]은)
# 숫자를 찾을 때 대괄호 표식의 번호([학생12]·[학번12]의 12)는 건너뛰게 하는 앞 조건. 뒤돌아보기는 길이가 정해져야 해서
# 한글 한~여섯 자를 하나씩 적는다.
NOT_ALIAS_NO = "".join(rf"(?<!\[[가-힣]{{{n}}}(?=\d+\]))" for n in range(1, 7))


def is_alias(word: str) -> bool:
    return ALIAS_RE.fullmatch(word) is not None


def without(text: str) -> str:
    """가명을 뺀 글 — 가명의 번호를 문서의 숫자로 세지 않으려고."""
    return ALIAS_RE.sub("", text)
