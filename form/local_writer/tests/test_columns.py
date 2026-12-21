"""단독 열 연결 화면, 로컬 값 보호, 서명 보호, 사용자 저장 확인."""
import json
from pathlib import Path

import pytest

from local_writer import hwpx_local as cli


@pytest.fixture(autouse=True)
def separate(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("HWPX_AUTOMATION_WORKSPACE_ROOTS", raising=False)


def payload(page):
    token = '<script id="columns" type="application/json">'
    return json.loads(page.split(token)[1].split("</script>")[0])


def test_screen_requires_new_path_and_explicit_review(capsys):
    args = ["--data", str(cli.DEMO / "alternate.json"), "--save-columns", "검토.html"]
    assert cli.main(args, confirm=lambda _: "") == 1
    assert not Path("검토.html").exists()
    assert cli.main(args, confirm=lambda _: "승인") == 0
    before = Path("검토.html").read_bytes()
    page = before.decode()
    p = payload(page)
    fields, table = p["groups"]
    assert fields["name"] is None and fields["required"] == ["공연명", "장소"]
    assert fields["entries"][0] == {"label": "공연 제목", "fixed": None, "suggested": None}
    assert table["name"] == "순서"
    assert {r["fixed"] for r in table["entries"]} == {"번호", "곡명", "연주자"}
    assert not table["choices"]
    assert cli.main(args, confirm=lambda _: pytest.fail("overwrite")) == 2
    assert before == Path("검토.html").read_bytes()
    public = page + capsys.readouterr().out
    assert not any(s in public for s in ("오여름", "느티홀", "윤구름", str(cli.DEMO), "바람과 현"))
    assert not any(s in json.dumps(p, ensure_ascii=False) for s in ("느티홀", "오여름", "저녁 산책", "윤구름"))


def test_names_only_even_if_contents_change_or_numbers_grow():
    task = cli.task(cli.DEMO / "event.json")
    info = cli.read_json(cli.DEMO / "known.json")
    a, b = info["values"], info["tables"]
    first = task.propose(a, tables=b)
    alt = dict.fromkeys(a, "비공개예시")
    extra = {"순서": b["순서"] * 3}
    other = task.propose(alt, tables=extra)
    assert first.ok and other.ok
    page = cli.column_page(task, a, b, first.preview())
    assert page == cli.column_page(task, alt, extra, other.preview())
    assert payload(page)["schema"] == first.preview()["mapping"]["schema"]


def test_protected_unknown_input_does_not_offer_overrides():
    source = Path("자료.json")
    cli.save_json(source, {"values": {"보호자 서 명": "아무개"}})
    args = ["--task", str(cli.DEMO / "letter.json"), "--data", str(source), "--save-columns", "연결.html"]
    assert cli.main(args, confirm=lambda _: pytest.fail("forbidden")) == 2
    assert not Path("연결.html").exists()


def test_labels_are_data_and_registered_aliases_cannot_be_changed():
    job = cli.LocalTask(("제목", "장소"), aliases={"장소": ["실시 장소"]})
    label = "</script><em>이름</em>&"
    source = {label: "가상자료", "실시 장소": "확인처"}
    view = job.propose(source).preview()
    html = cli.column_page(job, source, {}, view)
    assert label not in html
    data = payload(html)
    assert data["groups"][0]["choices"] == ["제목"]
    assert data["groups"][0]["entries"][0]["label"] == label
    assert data["groups"][0]["entries"][1]["fixed"] == "장소"
    known = job.bind_headers({label: "제목", "실시 장소": "장소"})
    assert known["schema"] == data["schema"]
    assert job.propose(source, mapping=known).ok
    assert not job.propose({"다른이름": "예시", "실시 장소": "확인처"}, mapping=known).ok


@pytest.mark.parametrize("extra", [
    ["--save-mapping", "저장.json"], ["--memo", "연습"], ["--select", "장소"],
    ["--memo-file", "미사용"], ["--pair-columns"], ["--output", "결과.hwpx"],
    ["--save-data", "결과.json"], ["--save-review", "검토.html"], ["--schema"],
    ["--mapping", "미사용.json"], ["--outline", "원본.hwpx"],
])
def test_reject_mixed_arguments_before_contact(extra, monkeypatch):
    monkeypatch.setattr(cli.LocalChat, "__call__", lambda *_: pytest.fail("unexpected inference"))
    assert cli.main(["--save-columns", "열.html", "--model", "e2b", *extra]) == 2
    assert not list(Path.cwd().iterdir())


@pytest.mark.parametrize("data", [
    {"tables": {"없는표": [{"순번": "1"}]}},
    {"values": {"장소": "빈 칸", "이름1": "가", "이름2": "나", "이름3": "다", "이름4": "라"}},
    {"values": {"공연명": "하나뿐"}},
    {"values": {"공연명": 42, "장소": "내용"}},
    {"values": {"제목": "내용", "공연장": "어딘가"}, "tables": {"순서": []}},
    {"values": {}},
])
def test_bad_layout_fails_without_saving(data):
    cli.save_json(Path("자료.json"), data)
    assert cli.main(["--save-columns", "열.html", "--data", "자료.json"],
                    confirm=lambda _: pytest.fail("unusable")) == 2
    assert not Path("열.html").exists()


def test_proposal_requires_a_separate_review_even_when_complete():
    task = cli.LocalTask(("제목", "회의명", "안건"))
    data = {"논의할 주제": "도서 기증", "회의 제목 이름": "여름 행사"}
    mistaken = task.bind_headers({"논의할 주제": "제목", "회의 제목 이름": "회의명"})
    view = task.propose(data, mapping=mistaken).preview()
    p = payload(cli.column_page(task, data, {}, view))
    assert p["groups"][0]["entries"][0]["suggested"] == "제목"
    assert p["groups"][0]["entries"][0]["fixed"] is None
    assert "도서 기증" not in json.dumps(p, ensure_ascii=False)
    fixed = {"schema": p["schema"], "fields": {"논의할 주제": "안건", "회의 제목 이름": "회의명"}, "tables": {}}
    assert task.propose(data, mapping=fixed).preview()["values"] == {"안건": "도서 기증", "회의명": "여름 행사"}
