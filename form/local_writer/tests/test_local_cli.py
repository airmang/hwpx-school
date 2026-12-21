"""Run the same CLI used by the portable kit. Only synthetic data."""
import json
from pathlib import Path

import pytest
from hwpx import HwpxDocument

from local_writer import hwpx_local as cli

SAMPLES = cli.DEMO


@pytest.fixture(autouse=True)
def workspace(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("HWPX_AUTOMATION_WORKSPACE_ROOTS", raising=False)
    # No chat service is needed for CLI regression.
    def no_network(*args, **kwargs):
        pytest.fail("unexpected model call")
    monkeypatch.setattr(cli.LocalChat, "__call__", no_network)


def decline(_):
    return "취소"


def approve(_):
    return "승인"


def never(_):
    pytest.fail("unexpected approval prompt")


def put(name, data):
    p = Path.cwd() / name
    p.write_text(json.dumps(data, ensure_ascii=False))
    return p


def test_preview_and_negative_confirmation(tmp_path, capsys):
    assert cli.main([], confirm=never) == 0
    view = json.loads(capsys.readouterr().out)
    assert view["ok"] and view["tables"]["순서"][0]["번호"] == "01"
    assert cli.main(["--output", "결과.hwpx", "--save-mapping", "연결.json"], confirm=decline) == 1
    assert not list(tmp_path.iterdir())
    with pytest.raises(SystemExit):
        cli.main(["--memo", "내용", "--data", "x.json"])


def test_schema_has_no_source_values(capsys):
    assert cli.main(["--schema", "--task", str(SAMPLES / "letter.json")], confirm=never) == 0
    view = json.loads(capsys.readouterr().out)
    assert view["required"] == ["제목", "본문"]
    assert set(view) == {"fields", "tables", "required", "required_columns"}
    assert cli.main(["--schema", "--output", "x.hwpx"], confirm=never) == 2


def test_plain_text_and_csv_equal_json(tmp_path, capsys):
    args = ["--fields", str(SAMPLES / "event.txt"), "--rows", "순서=" + str(SAMPLES / "program.csv")]
    assert cli.main([*args, "--output", "행사.hwpx", "--save-mapping", "열.json"], confirm=approve) == 0
    path = tmp_path / "행사.hwpx"
    data = path.read_bytes()
    layout = json.loads(Path("열.json").read_text())
    assert layout["tables"]["순서"]["번호"] == "번호"
    assert "오여름" not in Path("열.json").read_text()
    with HwpxDocument.open(path) as d:
        assert d.tables.with_nested[0].cell(3, 0).text == "03"
        assert "느티홀" in d.text.plain()
        target = next(b for b in d.text.iter_blocks() if b.text.startswith("장소"))
    # Readable outline and an explicit host-selected paragraph. The source is immutable.
    capsys.readouterr()
    assert cli.main(["--outline", str(path)], confirm=never) == 0
    assert target.id in capsys.readouterr().out
    spec = put("edit.json", {"source": path.name, "blocks": {target.id: "장소"}, "prefixes": {target.id: "장소   "}})
    record = put("data.json", {"values": {"장소": "하늘관"}})
    assert cli.main(["--task", str(spec), "--data", str(record), "--output", "수정.hwpx"], confirm=approve) == 0
    with HwpxDocument.open(tmp_path / "수정.hwpx") as d:
        assert "장소   하늘관" in d.text.plain() and "느티홀" not in d.text.plain()
    assert cli.main([*args, "--mapping", "열.json", "--output", "행사.hwpx"], confirm=approve) == 2
    assert path.read_bytes() == data
    assert cli.main(["--save-mapping", "열.json"], confirm=never) == 2


def test_alias_review_then_no_inference(tmp_path, monkeypatch):
    events = []

    def select(chat, prompt, schema):
        events.append(prompt)
        if "오류" in schema["properties"]:
            return '{"오류":false}'
        return json.dumps({"공연 제목": "공연명", "공연장": "장소", "시작 시간": "시작 시각"})

    monkeypatch.setattr(cli.LocalChat, "__call__", select)
    args = ["--data", str(SAMPLES / "alternate.json")]
    assert cli.main([*args, "--model", "e4b", "--profile", "standard", "--save-mapping", "배치.json"], confirm=approve) == 0
    assert len(events) == 2 and all("느티홀" not in p for p in events)
    assert cli.main([*args, "--mapping", "배치.json", "--output", "초안.hwpx"], confirm=approve) == 0
    assert len(events) == 2 and (tmp_path / "초안.hwpx").exists()
    # Adding a column changes the schema. No silent remap even with a model connected.
    schema = cli.read_json(SAMPLES / "event.json")
    schema["fields"].append("조명")
    spec = put("extra.json", schema)
    assert cli.main([*args, "--mapping", "배치.json", "--model", "e2b", "--task", str(spec)], confirm=never) == 2
    assert len(events) == 2


def test_real_public_letter(tmp_path):
    out = tmp_path / "안내.hwpx"
    args = ["--task", str(SAMPLES / "letter.json"), "--data", str(SAMPLES / "letter-data.json"), "--output", str(out)]
    assert cli.main(args, confirm=approve) == 0
    with HwpxDocument.open(out) as doc:
        text = "\n".join(p.paragraph.text for p in doc.text.iter_paragraphs())
        assert "서로 듣고 함께 배우기" in text and "느티홀" in text and "예시중학교" in text


@pytest.mark.parametrize("args", [
    ["--memo", "회의 취소"], ["--data", "absent.json"], ["--rows", "명단"],
    ["--data", "dup.json"], ["--task", "bad.json", "--data", "bad.json"],
    ["--fields", "absent"], ["--save-mapping", "x.hwpx"], ["--schema", "--outline", "x.hwpx"],
    ["--data", str(SAMPLES / "alternate.json")], ["--data", str(SAMPLES / "known.json"), "--rows", "순서=abc"],
])
def test_refuse_without_file(args, tmp_path):
    put("bad.json", {"fields": ["A"], "actions": ["write"]})
    Path("dup.json").write_text('{"values":{"제목":"X","제목":"Y"}}')
    assert cli.main(args, confirm=never) == 2
    assert not list(tmp_path.glob("*.hwpx"))


def test_pair_columns_then_reuse_without_model(tmp_path):
    answers = iter(["1", "1", "1", "승인"])
    args = ["--data", str(SAMPLES / "alternate.json")]
    assert cli.main([*args, "--pair-columns", "--save-mapping", "수동.json"], confirm=lambda _: next(answers)) == 0
    assert not list(tmp_path.glob("*.hwpx"))
    mapping = cli.read_json(Path("수동.json"))
    assert mapping["fields"] == {"공연 제목": "공연명", "공연장": "장소", "시작 시간": "시작 시각", "담당자": "담당자"}
    assert "느티홀" not in Path("수동.json").read_text()
    assert cli.main([*args, "--mapping", "수동.json", "--output", "작은 음악회.hwpx"], confirm=approve) == 0
    with HwpxDocument.open(tmp_path / "작은 음악회.hwpx") as doc:
        assert "바람과 현" in doc.text.plain()
        assert "느티홀" in doc.text.plain()
        assert doc.tables.with_nested[0].cell(1, 0).text == "01"


def test_pair_unknown_table_column_before_review(tmp_path, capsys):
    data = cli.read_json(SAMPLES / "known.json")
    for row in data["tables"]["순서"]:
        row["노래"] = row.pop("곡명")
    src = put("행사.json", data)
    prompts = iter(["1", "취소"])
    args = ["--data", str(src), "--pair-columns", "--output", "새.hwpx", "--save-mapping", "새.json"]
    assert cli.main(args, confirm=lambda _: next(prompts)) == 1
    assert "노래" in capsys.readouterr().out
    assert not (tmp_path / "새.hwpx").exists() and not (tmp_path / "새.json").exists()


@pytest.mark.parametrize(("args", "answer", "code"), [
    ([], "", 1),
    ([], "0", 2),
    ([], "승인", 2),
    ([], "100", 2),
    (["--model", "e2b"], None, 2),
    (["--mapping", "경로.json"], None, 2),
    (["--memo", "가상"], None, 2),
    (["--schema"], None, 2),
])
def test_pair_stop_or_invalid_combination(args, answer, code, tmp_path):
    assert cli.main(["--pair-columns", "--output", "새.hwpx", *args],
                    confirm=never if answer is None else lambda _: answer) == code
    assert not list(tmp_path.iterdir())


def test_store_only_approved_inputs_and_correct(tmp_path, monkeypatch):
    p = tmp_path / "검토자료.json"
    assert cli.main(["--save-data", str(p)], confirm=decline) == 1
    assert not p.exists()
    assert cli.main(["--save-data", str(p), "--save-mapping", str(p)], confirm=never) == 2
    assert cli.main(["--save-data", str(p)], confirm=approve) == 0
    if cli.os.name == "posix":
        assert p.stat().st_mode & 0o077 == 0
    before = p.read_bytes()
    assert cli.main(["--save-data", str(p)], confirm=never) == 2
    data = cli.read_json(p)
    assert set(data) == {"values", "tables"} and data["values"]["장소"] == "느티홀"
    data["values"]["장소"] = "남쪽 마당"
    data["tables"]["순서"][1]["곡명"] = "걷는 길"
    edited = put("검토후.json", data)
    out = tmp_path / "바꾼 결과.hwpx"
    assert cli.main(["--data", str(edited), "--output", str(out)], confirm=approve) == 0
    with HwpxDocument.open(out) as doc:
        assert "남쪽 마당" in doc.text.plain() and "느티홀" not in doc.text.plain()
        assert doc.tables.with_nested[0].cell(2, 1).text == "걷는 길"
    assert p.read_bytes() == before


def test_school_reopen_saved_data_with_matching_source(tmp_path, capsys):
    template = cli.read_json(SAMPLES / "letter.json")
    template["kit"] = str(SAMPLES / template["kit"])
    template.pop("required", None)
    spec = put("새양식.json", template)
    data = put("입력.json", {"values": {"제목": "공연", "본문": "가족을 초대합니다."}})
    assert cli.main(["--task", str(spec), "--data", str(data), "--save-data", "기록.json",
                     "--output", "초안.hwpx"], confirm=approve) == 0
    orig = Path("초안.hwpx").read_bytes()
    edit_spec = put("수정양식.json", {**template, "source": "초안.hwpx", "reviewed": "기록.json"})
    change = put("바꿈.json", {"values": {"제목": "여름 공연"}})
    args = ["--task", str(edit_spec), "--data", str(change), "--output", "검토본.hwpx"]
    assert cli.main(args, confirm=approve) == 0, capsys.readouterr()
    with HwpxDocument.open("검토본.hwpx") as doc:
        assert "여름 공연" in doc.text.plain() and "가족을 초대합니다." in doc.text.plain()
    assert orig == Path("초안.hwpx").read_bytes()
    put("기록.json", {"values": {"제목": "다른 제목", "본문": "가족을 초대합니다."}, "tables": {}})
    args[-1] = "실패.hwpx"
    assert cli.main(args, confirm=never) == 2
    assert not Path("실패.hwpx").exists()


def read_form(path):
    contents = path.read_text(encoding="utf-8")
    head = '<script id="preset" type="application/json">'
    assert contents.count(head) == 1
    return json.loads(contents.split(head, 1)[1].split("</script>", 1)[0])


def test_empty_review_page_does_not_embed_original_or_values(tmp_path, capsys):
    page = tmp_path / "빈양식.html"
    args = ["--schema", "--save-review", str(page)]
    assert cli.main(args, confirm=never) == 0
    printable = json.loads(capsys.readouterr().out)
    assert read_form(page) == {"schema": printable, "values": {}, "tables": {}, "disagreed": False, "unassigned": 0,
                               "differences": []}
    before = page.read_bytes()
    assert cli.main(args, confirm=never) == 2 and page.read_bytes() == before
    edit = tmp_path / "수정양식.html"
    assert cli.main(["--task", str(SAMPLES / "edit.json"), "--schema", "--save-review", str(edit)], confirm=never) == 0
    assert read_form(edit)["values"] == {} and read_form(edit)["schema"]["fields"] == ["장소"]
    assert b"event.hwpx" not in edit.read_bytes()


def test_review_page_approval_and_literal_strings(tmp_path):
    page = tmp_path / "검토자료.html"
    value = '</script><strong>"자료"</strong> & \u2028'
    key = "<!--양식-->"
    task = put("task.json", {"fields": [key]})
    record = put("data.json", {"values": {key: value}})
    args = ["--task", str(task), "--data", str(record), "--save-review", str(page)]
    assert cli.main(args, confirm=decline) == 1 and not page.exists()
    assert cli.main(args, confirm=approve) == 0
    raw = page.read_text(encoding="utf-8")
    assert "</script><strong>" not in raw and key not in raw
    assert read_form(page)["values"] == {key: value}
    assert "reviewId" not in raw
    if cli.os.name == "posix":
        assert page.stat().st_mode & 0o777 == 0o600
    assert cli.main(args, confirm=never) == 2


@pytest.mark.parametrize("args", [
    ["--save-review", "wrong.hwpx"],
    ["--save-review", "no-folder/page.html"],
    ["--outline", str(SAMPLES.parent / "samples/event.hwpx"), "--save-review", "x.html"],
    ["--save-review", "x.html", "--schema", "--data", str(SAMPLES / "known.json")],
])
def test_review_page_refuses_invalid_destination_or_mode(args, tmp_path):
    assert cli.main(args, confirm=never) == 2
    assert not list(tmp_path.iterdir())
