"""학교 원안지(지필 시험지) hwpx — 학교 무관 엔진: 킷·규칙 검사·파이프라인. 학교마다 다른 것은 킷(저장소 밖)에.

조판 자체는 python-hwpx-automation의 ``hwpx_automation.office.exam``이 한다.
"""

__version__ = "0.1.0"


def _console_never_crashes() -> None:
    """Windows 콘솔(cp949)이 못 쓰는 글자(— 등)를 ?로 바꿔 찍는다 — 조판을 다 하고 결과를 찍다 UnicodeEncodeError로 끝 코드 1이
    나지 않게. UTF-8 콘솔은 그대로다."""
    import sys

    for s in (sys.stdout, sys.stderr):
        if hasattr(s, "reconfigure") and (getattr(s, "encoding", None) or "").lower().replace("-", "") != "utf8":
            try:
                s.reconfigure(errors="replace")
            except (ValueError, OSError):
                pass


_console_never_crashes()

HP = "http://www.hancom.co.kr/hwpml/2011/paragraph"
HH = "http://www.hancom.co.kr/hwpml/2011/head"
HC = "http://www.hancom.co.kr/hwpml/2011/core"
NS = {"hp": HP, "hh": HH, "hc": HC}


def q(prefix: str, tag: str) -> str:
    """lxml용 정규화 태그 — ``q("hp", "tbl") == "{…/paragraph}tbl"``."""
    return f"{{{NS[prefix]}}}{tag}"
