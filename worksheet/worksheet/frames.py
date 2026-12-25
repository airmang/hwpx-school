"""생각틀 — 학생이 생각을 정리하는 표의 모양. 틀의 글과 크기는 `생각틀.json`(데이터)에만 있다.

이 모듈은 데이터를 읽어 `Frame`으로 바꾸고, 펜스가 그 틀에 맞는지만 본다. 그리기 계획은
다른 블록처럼 `worksheet.blocks`가 낸다. 데이터가 잘못되면 import 시점에 바로 터진다.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

FRAMES_FILE = Path(__file__).with_name("생각틀.json")


@dataclass(frozen=True)
class Frame:
    name: str
    use: str                    # 언제 쓰는가 — 안내 문서와 도구가 보여 준다
    head: tuple[str, ...]       # 머리행 글(행 이름 열은 빼고). 없으면 머리행이 없다
    rows: tuple[str, ...]       # 행 이름. 없으면 빈 행(`blank_rows`)만 있다
    blank_rows: int
    lines: tuple[int, ...]      # 행마다 빈칸 높이(답 줄 수). 행이 없는 틀은 한 값
    widths: tuple[int, ...]     # 열 너비 비(행 이름 열 포함)

    @property
    def columns(self) -> int:
        """학생이 쓰는 열 수 — 행 이름 열은 세지 않는다."""
        return len(self.head) or 1


def _읽기(이름: str, 값: dict) -> Frame:
    모르는 = set(값) - {"쓰임", "머리", "행", "빈행", "줄", "너비"}
    머리, 행 = tuple(값.get("머리", ())), tuple(값.get("행", ()))
    if 모르는 or not 값.get("쓰임") or not (머리 or 행):
        raise ValueError(f"생각틀.json 의 '{이름}' 을 읽을 수 없다 — 쓰임과, 머리·행 중 하나가 있어야 한다")
    줄 = 값.get("줄", 1)
    줄들 = tuple(줄) if isinstance(줄, list) else (줄,) * (len(행) or 1)
    열수 = (len(머리) or 1) + (1 if 행 else 0)
    너비 = tuple(값.get("너비", (1,) * 열수))
    if len(줄들) != (len(행) or 1) or len(너비) != 열수 or min(*줄들, *너비, 값.get("빈행", 1)) < 1:
        raise ValueError(f"생각틀.json 의 '{이름}' 은 줄·너비·빈행의 수가 표와 맞지 않는다")
    return Frame(이름, 값["쓰임"], 머리, 행, 값.get("빈행", 1), 줄들, 너비)


def load_frames(path: Path = FRAMES_FILE) -> dict[str, Frame]:
    데이터 = json.loads(Path(path).read_text(encoding="utf-8"))
    return {이름: _읽기(이름, 값) for 이름, 값 in 데이터["틀"].items()}


FRAMES: dict[str, Frame] = load_frames()
