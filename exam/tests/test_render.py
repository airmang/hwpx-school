from pathlib import Path

import pymupdf
import pytest

from _kits import kit_dir
from exam_kit.kit import load_kit
from exam_kit.prepare import prepare_document
from exam_kit.render import render, side_by_side

킷_디렉터리 = kit_dir()


@pytest.fixture
def 준비된_양식(양식_hwpx, tmp_path):
    kit = load_kit(킷_디렉터리)
    doc, _ = prepare_document(양식_hwpx, kit)
    p = tmp_path / "prepared.hwpx"
    doc.save(str(p))
    return p


def test_준비된_양식_렌더(준비된_양식, 오라클, tmp_path):
    r = render(준비된_양식, tmp_path / "r", oracle=오라클)
    assert r.page_count >= 1 and r.pdf.exists() and len(r.pages) == r.page_count and r.seconds < 120
    assert pymupdf.open(str(r.pdf)).page_count == r.page_count


def test_side_by_side(준비된_양식, 양식_hwpx, 오라클, tmp_path):
    a = render(양식_hwpx, tmp_path / "a", oracle=오라클)
    b = render(준비된_양식, tmp_path / "b", oracle=오라클)
    pngs = side_by_side(a.pdf, b.pdf, tmp_path / "sbs")
    assert len(pngs) == max(a.page_count, b.page_count)

    composite = pymupdf.Pixmap(str(pngs[0]))
    left = pymupdf.open(str(a.pdf))[0].get_pixmap(dpi=80)
    right = pymupdf.open(str(b.pdf))[0].get_pixmap(dpi=80)
    assert composite.width == left.width + right.width + 20
    assert composite.height == max(left.height, right.height)

    # 쪽 수가 달라도 모든 쪽이 같은 폭 — 없는 쪽은 빈 칸(예전엔 오른쪽 문서가 왼쪽 자리로 밀려왔다, Task 27 fix 1)
    assert all(pymupdf.Pixmap(str(p)).width == composite.width for p in pngs)


class _가짜_오라클:
    """automation 오라클 흉내 — 실패_횟수만큼 None. 거부·멈춤을 주면 실패할 때 MacHancomOracle처럼 last_refusal·last_hang을 남긴다."""

    def __init__(self, 실패_횟수: int, *, 거부: str | None = None, 멈춤: str | None = None):
        self.남은_실패, self.호출 = 실패_횟수, 0
        self.거부, self.멈춤 = 거부, 멈춤
        self.last_refusal = self.last_hang = None

    def render_pdf(self, src: str, out: str):
        self.호출 += 1
        self.last_refusal = self.last_hang = None  # automation 오라클도 부를 때마다 지운다
        if self.남은_실패 > 0:
            self.남은_실패 -= 1
            self.last_refusal, self.last_hang = self.거부, self.멈춤
            return None
        doc = pymupdf.open()
        doc.new_page()
        doc.save(out)
        return out

    def refresh_document(self, path: str) -> bool:
        self.호출 += 1
        self.last_refusal = self.last_hang = None
        if self.남은_실패 > 0:
            self.남은_실패 -= 1
            self.last_refusal, self.last_hang = self.거부, self.멈춤
            return False
        return True


def test_렌더_실패는_한_번_더_하되_한컴을_따로_띄우지_않는다(tmp_path):
    """한컴은 automation 오라클이 띄운다 — 이 엔진은 앱 띄우기(옛 launch_hancom)를 하지 않는다. 거부·멈춤이 아닌 렌더 실패는
    잠금 안에서 한 번만 더 한다(렌더 워커의 HANCOM_RENDER_FAILED = 다시 할 수 있음)."""
    from exam_kit import render as R

    assert not hasattr(R, "launch_hancom")
    src = _합성_hwpx(tmp_path)
    o = _가짜_오라클(1)
    r = render(src, tmp_path / "r", oracle=o)
    assert r.page_count == 1 and o.호출 == 2

    o2 = _가짜_오라클(2)
    with pytest.raises(R.RenderUnavailable, match="렌더 실패"):
        render(src, tmp_path / "r2", oracle=o2)
    assert o2.호출 == 2  # 다시 하기는 한 번뿐


@pytest.mark.parametrize("알림", [{"거부": "파일을 열 수 없습니다"}, {"거부": ""}, {"멈춤": "Hancom Office HWP (pid 1) stayed busy"}])
def test_거부와_멈춤은_다시_하지_않는다(tmp_path, 알림):
    """automation 오라클이 거부(last_refusal)·멈춤(last_hang)을 알리면 같은 바이트로 다시 해도 같다 — 렌더도 줄 캐시 저장도
    한 번으로 끝내고 그 사유를 RenderUnavailable에 싣는다(렌더 워커의 HANCOM_REFUSED·HANCOM_HUNG = 다시 하지 않음)."""
    from exam_kit.fit import hancom_lines
    from exam_kit.render import RenderUnavailable

    src = _합성_hwpx(tmp_path)
    o = _가짜_오라클(2, **알림)
    사유 = "거부했다" if "거부" in 알림 else "멈춘 것 같다"
    with pytest.raises(RenderUnavailable, match=사유):
        render(src, tmp_path / "r", oracle=o)
    assert o.호출 == 1

    o2 = _가짜_오라클(2, **알림)
    with pytest.raises(RenderUnavailable, match=사유):
        hancom_lines(src, tmp_path / "줄", oracle=o2)
    assert o2.호출 == 1 and len(list((tmp_path / "줄").iterdir())) == 1  # 두 번째 사본도 만들지 않는다


def _색_pdf(path: Path, n: int, 색: tuple[float, float, float]) -> Path:
    """쪽마다 전면을 한 색으로 칠한 합성 PDF(A4 비율 200×300pt)."""
    doc = pymupdf.open()
    for _ in range(n):
        page = doc.new_page(width=200, height=300)
        page.draw_rect(page.rect, color=색, fill=색)
    doc.save(str(path))
    return path


def test_side_by_side_쪽_수가_다르면_없는_쪽은_빈_칸(tmp_path):
    """왼쪽 2쪽 · 오른쪽 4쪽: p3·p4도 폭이 같고, 오른쪽 문서는 오른쪽 자리에 · 왼쪽 자리는 흰 칸."""
    a = _색_pdf(tmp_path / "a.pdf", 2, (1, 0, 0))
    b = _색_pdf(tmp_path / "b.pdf", 4, (0, 0, 1))
    pngs = side_by_side(a, b, tmp_path / "sbs")
    assert len(pngs) == 4
    ims = [pymupdf.Pixmap(str(p)) for p in pngs]
    w = ims[0].width
    assert all(im.width == w for im in ims)
    half = pymupdf.open(str(a))[0].get_pixmap(dpi=80).width
    left, right = (half // 2, 50), (half + 20 + half // 2, 50)
    assert ims[0].pixel(*left) == (255, 0, 0) and ims[0].pixel(*right) == (0, 0, 255)
    assert ims[3].pixel(*left) == (255, 255, 255) and ims[3].pixel(*right) == (0, 0, 255)
    rev = [pymupdf.Pixmap(str(p)) for p in side_by_side(b, a, tmp_path / "rev")]  # 반대: 오른쪽이 짧다
    assert rev[3].width == rev[0].width and rev[3].pixel(*right) == (255, 255, 255)


# ---- 한컴 공용 잠금(Task 33, hwpx-school#19) — automation 공개 hancom_desktop_lock -------------------------------


def _합성_hwpx(tmp_path: Path) -> Path:
    import zipfile

    src = tmp_path / "x.hwpx"  # 꾸러미 검사(check_package)를 지나는 최소 hwpx
    with zipfile.ZipFile(src, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr(zipfile.ZipInfo("mimetype"), "application/hwp+zip", compress_type=zipfile.ZIP_STORED)
        z.writestr("Contents/header.xml", '<hh:head xmlns:hh="h"/>')
        z.writestr("Contents/section0.xml", '<hs:sec xmlns:hs="s"/>')
    return src


def _다른_스레드가_잡나() -> bool:
    """다른 스레드가 공개 잠금을 지금(wait=0) 잡을 수 있나 — 이 프로세스의 누군가 쥐고 있으면 False."""
    import threading

    from hwpx_automation.office.rendering import HancomBusy, hancom_desktop_lock

    잡음 = []

    def 시도():
        try:
            with hancom_desktop_lock(wait=0):
                잡음.append(True)
        except HancomBusy:
            잡음.append(False)

    t = threading.Thread(target=시도)
    t.start()
    t.join(10)
    return 잡음 == [True]


_쥐는_코드 = (
    "import sys, time\n"
    "from hwpx_automation.office.rendering import hancom_desktop_lock\n"
    "with hancom_desktop_lock(wait=float(sys.argv[2])):\n"
    "    print('held', flush=True)\n"
    "    time.sleep(float(sys.argv[1]))\n"
)


def _다른_프로세스(hold: float, wait: float = 10.0):
    """하위 파이썬 프로세스가 공개 잠금을 hold초 쥔다 — 잡을 때까지 기다렸다 Popen을 돌려준다. conftest가 돌린 테스트 잠금
    폴더(LOCALAPPDATA)를 TMPDIR·TEMP·TMP로도 넘겨, macOS·Windows 어느 쪽이든 같은 잠금 파일을 쓴다."""
    import os
    import subprocess
    import sys

    folder = os.environ["LOCALAPPDATA"]
    env = dict(os.environ, LOCALAPPDATA=folder, TMPDIR=folder, TEMP=folder, TMP=folder, PYTHONUTF8="1")
    p = subprocess.Popen([sys.executable, "-c", _쥐는_코드, str(hold), str(wait)], stdout=subprocess.PIPE,
                         stderr=subprocess.PIPE, text=True, encoding="utf-8", env=env)
    line = p.stdout.readline()
    if line.strip() != "held":
        p.wait(30)
        pytest.fail(f"하위 프로세스가 잠금을 못 잡았다: {line!r} {p.stderr.read()}")
    return p


def test_사설_잠금을_쓰지_않는다():
    """(래칫) 엔진은 automation 공개 잠금·공개 렌더 길만 쓴다 — 사설 경로 함수, 직접 flock·msvcrt 잠금, 한컴 앱 직접 띄우기가
    render.py·fit.py에 다시 들어오면 실패한다."""
    import exam_kit

    root = Path(exam_kit.__file__).parent
    금지 = ("_gui_lock_path", "mac_session", "import fcntl", "import msvcrt", "osascript", '"open"', "launch_hancom", "import subprocess")
    for name in ("render.py", "fit.py"):
        글 = (root / name).read_text(encoding="utf-8")
        assert [w for w in 금지 if w in 글] == [], name
    assert "hancom_desktop_lock" in (root / "render.py").read_text(encoding="utf-8")


def test_잠금은_automation_공개_잠금이다():
    """hancom_lock은 공개 hancom_desktop_lock을 쥔다 — 쥔 동안 다른 스레드는 못 잡고, 같은 스레드의 공개 잠금(WindowsComOracle이
    렌더하며 잡는 것)은 그대로 들어가며(교착 없음), 자기 중첩도 바로 들어간다. 나가면 놓는다."""
    import time

    import exam_kit.render as r
    from hwpx_automation.office.rendering import hancom_desktop_lock

    with r.hancom_lock(wait=1):
        assert not _다른_스레드가_잡나()
        t0 = time.monotonic()
        with hancom_desktop_lock(wait=0), r.hancom_lock(wait=0):
            pass
        assert time.monotonic() - t0 < 0.5
        assert not _다른_스레드가_잡나()  # 안쪽을 나와도 바깥이 쥐고 있다
    assert _다른_스레드가_잡나()


def test_다른_프로세스가_쥐면_기다렸다_들어간다():
    import time

    import exam_kit.render as r

    p = _다른_프로세스(1.5)
    t0 = time.monotonic()
    with r.hancom_lock(wait=20):
        waited = time.monotonic() - t0
    p.wait(30)
    assert p.returncode == 0 and waited >= 1.0  # 앞 프로세스가 놓을 때까지 기다렸다


def test_기한을_넘기면_HancomBusy():
    """다른 프로세스가 기한 넘게 쥐면 이 엔진의 HancomBusy(RenderUnavailable) — 원인은 automation HancomBusy."""
    import exam_kit.render as r
    from hwpx_automation.office.rendering import HancomBusy as 공개_바쁨

    p = _다른_프로세스(3.0)
    try:
        with pytest.raises(r.HancomBusy, match="0.3초 넘게") as 잡힘:
            with r.hancom_lock(wait=0.3):
                pytest.fail("기한 안에 들어오면 안 된다")
        assert isinstance(잡힘.value, r.RenderUnavailable) and isinstance(잡힘.value.__cause__, 공개_바쁨)
    finally:
        p.wait(30)


def test_예외로_나가도_잠금을_놓는다():
    """잠금 안에서 난 오류는 바꾸지 않고 올리고(HancomBusy로 옮기지 않는다), 잠금은 놓는다 — 다른 스레드도 다른 프로세스도 곧장 잡는다."""
    import exam_kit.render as r
    from hwpx_automation.office.rendering import HancomBusy as 공개_바쁨

    with pytest.raises(ValueError, match="안에서"):
        with r.hancom_lock(wait=1):
            raise ValueError("안에서 난 오류")
    with pytest.raises(공개_바쁨):  # 안에서 난 automation 바쁨도 그대로(잡을 때의 바쁨만 옮긴다)
        with r.hancom_lock(wait=1):
            raise 공개_바쁨("안쪽")
    assert _다른_스레드가_잡나()
    _다른_프로세스(0.0, wait=0.0).wait(30)  # wait=0으로 바로 잡는다(못 잡으면 _다른_프로세스가 실패)


def test_렌더와_줄_캐시_저장은_잠금_안에서(tmp_path):
    """render()의 render_pdf, fit.hancom_lines의 refresh_document는 공개 잠금을 쥔 채로 부른다 — 부르는 동안 다른 쪽은 못 잡는다.
    끝나면 놓는다."""
    import exam_kit.render as r
    from exam_kit.fit import hancom_lines

    seen = []
    from hwpx import HwpxDocument

    src = tmp_path / "x.hwpx"  # 줄 캐시 읽기(read_lines)가 공개 열기로 여는 온전한 꾸러미 — 최소 꾸러미는 container.xml이 없다
    from datetime import datetime, timezone

    HwpxDocument.new(seed=7, now=datetime(2026, 1, 1, tzinfo=timezone.utc)).save(str(src))  # 같은 입력이면 같은 바이트

    class 가짜:
        def render_pdf(self, s, out):
            seen.append(("렌더", not _다른_스레드가_잡나()))
            d = pymupdf.open()
            d.new_page()
            d.save(out)
            return out

        def refresh_document(self, path):
            seen.append(("저장", not _다른_스레드가_잡나()))
            return True

    r.render(src, tmp_path / "out", oracle=가짜())
    hancom_lines(src, tmp_path / "줄", oracle=가짜())
    assert seen == [("렌더", True), ("저장", True)]
    assert _다른_스레드가_잡나()  # 끝나면 놓는다


# ---- 렌더 오라클 고르기(Windows COM · macOS 한글 앱) ----------------------------------------------


def test_오라클은_닿는_실한컴을_고른다(monkeypatch):
    """automation 공개 resolve_oracle대로 Windows COM이 닿으면 그것, 아니면 macOS 한글 앱 — 둘 다 없으면 RenderUnavailable.
    (available을 바꿔 끼우므로 한컴을 찾거나 띄우지 않는다.)"""
    from hwpx_automation.office.rendering import oracle as O

    import exam_kit.render as r

    monkeypatch.delenv("HWPX_ORACLE_STRUCTURAL_ONLY", raising=False)
    닿음 = {"win": True, "mac": True}
    monkeypatch.setattr(O.WindowsComOracle, "available", lambda self: 닿음["win"])
    monkeypatch.setattr(O.MacHancomOracle, "available", lambda self: 닿음["mac"])
    o = r._oracle()
    assert isinstance(o, O.WindowsComOracle) and o.timeout == 300.0
    닿음["win"] = False
    assert isinstance(r._oracle(), O.MacHancomOracle)
    닿음["mac"] = False
    with pytest.raises(r.RenderUnavailable, match="Windows: 한글 COM"):
        r._oracle()
    넘김 = object()
    assert r._oracle(넘김) is 넘김  # 넘겨받은 오라클은 그대로


def test_구조_전용이면_오라클을_고르지_않는다(monkeypatch):
    """HWPX_ORACLE_STRUCTURAL_ONLY=1이면 automation 공개 정책대로 한컴을 찾지 않는다 — RenderUnavailable."""
    from hwpx_automation.office.rendering import oracle as O

    import exam_kit.render as r

    monkeypatch.setenv("HWPX_ORACLE_STRUCTURAL_ONLY", "1")
    monkeypatch.setattr(O.WindowsComOracle, "available", lambda self: pytest.fail("구조 전용인데 한컴을 찾았다"))
    with pytest.raises(r.RenderUnavailable):
        r._oracle()


def test_저장을_못_하는_오라클이면_줄_캐시를_재지_않는다(tmp_path):
    from exam_kit.fit import hancom_lines
    from exam_kit.render import RenderUnavailable

    class 렌더만:
        def render_pdf(self, s, out):
            return None

    with pytest.raises(RenderUnavailable, match="refresh_document"):
        hancom_lines(_합성_hwpx(tmp_path), tmp_path / "줄", oracle=렌더만())
