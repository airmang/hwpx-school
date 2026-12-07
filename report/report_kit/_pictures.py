"""그림 파일 읽기 — 형식과 가로·세로 픽셀(사진 틀에 비율을 지켜 맞추는 데 쓴다).

외부 라이브러리 없이 PNG·JPEG·GIF·BMP 머리만 읽는다. 휴대전화 사진(JPEG)의 EXIF 방향이
옆으로 누운 것(5~8)이면 가로·세로를 바꿔 돌려준다 — 한/글은 그 방향대로 세워 그린다.
"""

from __future__ import annotations

import struct
from pathlib import Path

# 한/글이 그리는 그림 형식(python-hwpx `media.add_image`가 받는 것 가운데 사진·로고에 쓰는 것).
FORMATS = {"png": "png", "jpg": "jpg", "jpeg": "jpg", "gif": "gif", "bmp": "bmp"}


class PictureError(ValueError):
    """선생님께 그대로 옮길 수 있는 짧은 까닭을 담는다."""


def read_picture(path: Path) -> tuple[bytes, str, int, int]:
    """(바이트, 형식, 가로 px, 세로 px). 읽을 수 없으면 PictureError."""

    if not path.is_file():
        raise PictureError("NOT_FOUND")
    data = path.read_bytes()
    fmt, size = _sniff(data)
    if fmt is None:
        raise PictureError("FORMAT")
    if size is None or size[0] <= 0 or size[1] <= 0:
        raise PictureError("BROKEN")
    return data, fmt, size[0], size[1]


def _sniff(data: bytes) -> tuple[str | None, tuple[int, int] | None]:
    if data.startswith(b"\x89PNG\r\n\x1a\n") and len(data) >= 24:
        return "png", struct.unpack(">II", data[16:24])
    if data[:6] in (b"GIF87a", b"GIF89a") and len(data) >= 10:
        return "gif", struct.unpack("<HH", data[6:10])
    if data.startswith(b"BM") and len(data) >= 26:
        w, h = struct.unpack("<ii", data[18:26])
        return "bmp", (abs(w), abs(h))
    if data.startswith(b"\xff\xd8"):
        return "jpg", _jpeg_size(data)
    return None, None


_SOF = {0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF}


def _jpeg_size(data: bytes) -> tuple[int, int] | None:
    i, n, turned = 2, len(data), False
    while i + 4 <= n:
        if data[i] != 0xFF:
            return None
        marker = data[i + 1]
        if marker in (0xD8, 0x01) or 0xD0 <= marker <= 0xD7:
            i += 2
            continue
        length = struct.unpack(">H", data[i + 2:i + 4])[0]
        if marker == 0xE1 and data[i + 4:i + 10] == b"Exif\x00\x00":
            turned = _exif_orientation(data[i + 10:i + 2 + length]) in (5, 6, 7, 8)
        if marker in _SOF and i + 9 <= n:
            h, w = struct.unpack(">HH", data[i + 5:i + 9])
            return (h, w) if turned else (w, h)
        i += 2 + length
    return None


def _exif_orientation(tiff: bytes) -> int | None:
    if len(tiff) < 8 or tiff[:2] not in (b"II", b"MM"):
        return None
    e = "<" if tiff[:2] == b"II" else ">"
    (ifd,) = struct.unpack(e + "I", tiff[4:8])
    if ifd + 2 > len(tiff):
        return None
    (count,) = struct.unpack(e + "H", tiff[ifd:ifd + 2])
    for k in range(count):
        at = ifd + 2 + 12 * k
        if at + 12 > len(tiff):
            return None
        tag, _typ, _cnt = struct.unpack(e + "HHI", tiff[at:at + 8])
        if tag == 0x0112:
            return struct.unpack(e + "H", tiff[at + 8:at + 10])[0]
    return None


def fit(width_px: int, height_px: int, box_w: int, box_h: int) -> tuple[int, int]:
    """틀(box, HWPUNIT) 안에 비율을 지켜 가장 크게 — 사진이 찌그러지지 않는다."""

    scale = min(box_w / width_px, box_h / height_px)
    return max(1, int(width_px * scale)), max(1, int(height_px * scale))
