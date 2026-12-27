"""엔진 출력이 선생님 말로 옮겨지는지 — 한/글 없이 돈다."""

from pathlib import Path

from hwpx_school_mcp.friendly import LINT_HINTS, build_answer, form_check_answer, lint_answer, stopped

TB = "Traceback (most recent call last):\n  File \"x.py\", line 1, in <module>\n"


def test_lint_errors_become_line_and_hint():
    a = lint_answer(1, "E004 L1 배점 합 30.0 ≠ 만점 31.0\nE005 L13 1번 정답 표기 0개\n오류 2 · 경고 0")
    assert a.상태 == "원고 고칠 곳 있음"
    assert a.고칠_곳[1].startswith("원고 13번째 줄: 1번 정답 표기 0개")
    assert LINT_HINTS["E005"] in a.고칠_곳[1]


def test_lint_clean():
    a = lint_answer(0, "W020 L5 3번 발문이 '.'로 끝나지 않음\n오류 0 · 경고 1")
    assert a.상태 == "문제없음" and len(a.확인할_곳) == 1


def test_missing_front_keys_named_plainly():
    a = lint_answer(1, TB + "ValueError: 필수 키 누락: ['양식', '학년도', '학기']")
    assert a.상태 == "원고 고칠 곳 있음"
    assert "양식, 학년도, 학기" in a.안내
    assert "Traceback" not in a.안내 and "ValueError" not in a.안내


def test_no_hancom():
    a = stopped(TB + "exam_kit.render.RenderUnavailable: 실한컴 오라클을 쓸 수 없다(...)")
    assert a.안내 == "한/글(한컴오피스)을 찾지 못했습니다."
    assert any("다시 해줘" in t for t in a.다음_할_일)


def test_busy_and_open_file():
    assert "다른 작업이 한/글" in stopped("HancomBusy: 다른 작업이 한컴 데스크톱 잠금을 1800초 넘게 쥐고 있다").안내
    assert "열려 있어" in stopped("PermissionError: 앞선 산출물이 다른 프로그램에 열려 있어 바꿀 수 없다").안내


def test_unknown_error_never_leaks():
    a = stopped(TB + "KeyError: 'zzz'")
    assert a.상태 == "멈춤" and "KeyError" not in a.안내 and "KeyError" in a.기술_기록


def test_build_uncaught_exception_with_code_1_is_a_stop_not_lint(tmp_path: Path):
    # 잡히지 않은 예외도 끝 코드 1 — 규칙 오류(1)로 읽으면 '고칠 곳 0군데'라는 엉뚱한 말이 나간다
    a = build_answer(1, TB + "exam_kit.render.RenderUnavailable: 실한컴 오라클을 쓸 수 없다", tmp_path, "x")
    assert a.상태 == "멈춤" and "한/글" in a.안내


def test_build_success_lists_files_pages_and_checks(tmp_path: Path):
    (tmp_path / "x_문항지.hwpx").write_bytes(b"")
    (tmp_path / "x_답표시본.hwpx").write_bytes(b"")
    (tmp_path / "렌더").mkdir()
    for i in (1, 2):
        (tmp_path / "렌더" / f"x_문항지_p{i}.png").write_bytes(b"")
    (tmp_path / "보고.md").write_text("# 보고\n\n## 확인 필요 (1)\n- **최종 렌더에 접힌 답지 줄이 남았다**\n\n## 규칙 검사\n- 없음\n",
                                    encoding="utf-8")
    a = build_answer(0, "쪽수 2 · ...", tmp_path, "x")
    assert a.상태 == "확인할 곳 있음"
    assert set(a.파일) == {"문항지", "정답 표시본", "보고서"}
    assert len(a.쪽_그림) == 2
    assert a.확인할_곳 == ["최종 렌더에 접힌 답지 줄이 남았다"]
    assert "직접 확인" in a.안내


def test_patch_needs_rebuild(tmp_path: Path):
    assert build_answer(3, "다시 조판 필요", tmp_path, "x", patch=True).상태 == "다시 만들어야 함"


def test_patch_that_changed_nothing_is_not_done(tmp_path: Path):
    a = build_answer(4, "달라진 곳 없음 — 파일을 쓰지 않았다", tmp_path, "x", patch=True)
    assert a.상태 == "바뀐 곳 없음" and not a.파일 and "만들지 않았습니다" in a.안내


def test_form_check_lists_unknown_names():
    a = form_check_answer(1, "양식 칸 점검: 고칠 곳 1\n- 글자 자리 '대상': 모르는 칸 이름 {대상}이라 채우지 못하고 양식 글이 남는다", "우리학교")
    assert a.상태 == "확인할 곳 있음" and len(a.확인할_곳) == 1 and "{대상}" in a.확인할_곳[0]
    assert form_check_answer(0, "양식 칸 점검: 고칠 곳 0\n", "우리학교").상태 == "완성"
    assert form_check_answer(1, TB + "KeyError: 'form'", "우리학교").상태 == "멈춤"
