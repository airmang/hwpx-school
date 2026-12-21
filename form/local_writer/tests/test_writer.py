"""The writing tool uses explicit model selection and never publishes unreviewed content."""
from __future__ import annotations

from hashlib import sha256
from pathlib import Path

import pytest
from hwpx import HwpxDocument
from hwpx.tools.package_validator import validate_editor_open_safety

from local_writer import hwpx_local as cli
from local_writer import write_window as ui


@pytest.fixture(autouse=True)
def workspace(tmp_path, monkeypatch):
    monkeypatch.setenv("HWPX_AUTOMATION_WORKSPACE_ROOTS", __import__("os").pathsep.join([str(ui.ROOT), str(tmp_path)]))
    monkeypatch.chdir(tmp_path)


@pytest.mark.parametrize("title", ui.SHEETS)
def test_templates_have_a_stable_explicit_schema(title):
    job = cli.task(ui.SHEETS[title])
    s = job.schema()
    assert s["fields"]
    assert set(s["required"]) <= set(s["fields"]) | s["tables"].keys()


@pytest.mark.parametrize("title", ui.EXAMPLES)
def test_entry_window_uses_review_flow(title, tmp_path, monkeypatch):
    monkeypatch.setattr(ui.LocalChat, "__call__", lambda *_: pytest.fail("unexpected inference"))
    job = cli.task(ui.SHEETS[title])
    before = sha256((ui.ROOT / "samples/event.hwpx").read_bytes()).hexdigest()
    proposal = ui.evaluate(job, None, *ui.sample(title, None))
    preview = proposal.preview()
    assert preview["ok"] and preview["reviewRequired"]
    out = tmp_path / "초안.hwpx"
    assert not out.exists()
    assert not proposal.save_copy(out, review_id="other")["ok"]
    assert not out.exists()
    assert proposal.save_copy(out, review_id=preview["reviewId"])["ok"]
    value = sha256(out.read_bytes()).hexdigest()
    assert validate_editor_open_safety(out).ok
    with HwpxDocument.open(out) as doc:
        text = "\n".join(p.paragraph.text for p in doc.text.iter_paragraphs())
        assert all(x in text for x in preview["values"].values())
    assert not proposal.save_copy(out, review_id=preview["reviewId"])["ok"]
    assert sha256(out.read_bytes()).hexdigest() == value
    assert sha256((ui.ROOT / "samples/event.hwpx").read_bytes()).hexdigest() == before


@pytest.mark.parametrize("model", ["e2b", "e4b"])
def test_config_and_command_line_use_automation_presets(model, monkeypatch, capsys):
    seen = []

    def record(self, *_):
        seen.append((self.model, self.api, self.require_model_id, self.cpu_only))
        return "not JSON"

    monkeypatch.setattr(ui.LocalChat, "__call__", record)
    assert cli.main(["--model", model, "--memo", "행사명만 전달합니다."]) != 0
    expected = ui.LocalChat.preset(model)
    assert seen == [(expected.model, expected.api, True, expected.cpu_only)]
    assert not any(Path.cwd().iterdir())


def test_table_input_preserves_quotes_zeroes_and_order():
    value = '번호\t제목\t장소\n002\t"가, 나"\t교실\n001\t"다\n시"\t'
    assert ui.parse_table(value) == [
        {"번호": "002", "제목": "가, 나", "장소": "교실"},
        {"번호": "001", "제목": "다\n시"},
    ]
    assert ui.parse_table("") == []
    assert ui.parse_table("품목,가격\n문구류,\"3,400원\"") == [{"품목":"문구류","가격":"3,400원"}]
    for bad in ("이름,이름\n나,오", "번호\t제목\n03", "구역,수량\n,\n", "수량\n04,"):
        with pytest.raises(ValueError):
            ui.parse_table(bad)


def test_table_values_are_not_in_prompt_and_stay_in_order(monkeypatch):
    job = cli.task(ui.SHEETS[ui.EVENT])
    seen = []

    def respond(self, prompt, schema):
        assert "보관값" not in prompt and "보관값" not in str(schema)
        seen.append(prompt)
        return '{"공연명":"노래","장소":"한울실"}'

    monkeypatch.setattr(ui.LocalChat, "__call__", respond)
    note = "공연명은 노래, 장소는 한울실입니다."
    csv = {"순서":"번호,곡명\n004,보관값1\n002,보관값2"}
    result = ui.evaluate(job, "e4b", note, csv)
    assert seen
    assert result.preview()["tables"]["순서"] == [
        {"번호":"004","곡명":"보관값1"}, {"번호":"002","곡명":"보관값2"}
    ]
    with pytest.raises(ValueError):
        ui.evaluate(job, "e2b", note, csv, include_rows=True)
    assert len(seen) == 1


@pytest.mark.parametrize("mode,memo,rows", [
    (None, "메모만 입력", {}), (None, "", {}), ("e2b"," ", {}),
    (None, "장소=가람실", {"순서":"번호,곡명\n00"}), (None,"제목=1\n제목=2",{}),
])
def test_no_recorded_answer_on_invalid_desktop_input(mode, memo, rows, monkeypatch):
    monkeypatch.setattr(ui.LocalChat, "__call__", lambda *_: pytest.fail("unexpected inference"))
    with pytest.raises(ValueError):
        ui.evaluate(cli.task(ui.SHEETS[ui.EVENT]), mode, memo, rows)
    assert not any(Path.cwd().iterdir())


def test_no_automatic_model_selection_when_form_names_already_match(monkeypatch):
    monkeypatch.setattr(ui.LocalChat, "__call__", lambda *_: pytest.fail("unexpected inference"))
    assert cli.main(["--model","e2b","--data",str(ui.DEMO/"known.json")]) == 0
    assert cli.main(["--model","e4b","--data",str(ui.DEMO/"known.json")]) == 0


def test_marks_differing_rows_without_confusing_ordinary_fields():
    flags = ui.discrepancy_set({"reviewDifferences": [
        {"field":"모임"}, {"table":"담당","row":2,"field":"이름"},
        {"table":"담당","row":2,"field":"역할"},
    ]})
    assert flags == {"모임", ("담당",2)}


def test_find_source_uses_column_links_and_full_records():
    text = '\ufeff순번,곡,연주자\n01,"가, 나",한결\n02,별빛,\n01,"가, 나",한결\n'
    links = {"번호": "순번", "곡명": "곡"}
    assert ui.source_rows(text, {"번호": "01", "곡명": "가, 나", "연주자": "한결"}, links) == [(2, 2), (4, 4)]
    assert ui.source_rows(text, {"번호": "02", "곡명": "별빛"}, links) == [(3, 3)]
    assert not ui.source_rows(text, {"번호": "01", "곡명": "가, 나"}, links)
    assert not ui.source_rows(text, {"번호": "01", "곡명": "고친 값", "연주자": "한결"}, links)
    assert not ui.source_rows(text, {}, links)


@pytest.mark.parametrize("separator", ["\t", ","])
def test_find_source_tracks_physical_lines_for_escaped_and_wrapped_cells(separator):
    text = '열|번호\n"한 줄\n두 번째 ""줄"""|02\n한 줄|01\n'.replace("|", separator)
    rows = ui.parse_table(text)
    assert ui.source_rows(text, rows[1], {}) == [(4, 4)]
    assert ui.source_rows(text, rows[0], {}) == [(2, 3)]
    assert not ui.source_rows(text, {"번호": "2", "열": rows[0]["열"]}, {})


@pytest.mark.parametrize("bad", ["", "열,열\n아,이", "열\n내용,더", '열\n"내용', "열\r값"])
def test_find_source_skips_ambiguous_or_invalid_csv(bad):
    assert ui.source_rows(bad, {"열": "값"}, {}) == []


def test_removed_machine_specific_choices_are_refused_before_any_model_call(monkeypatch, capsys):
    monkeypatch.setattr(ui.LocalChat, "__call__", lambda *_: pytest.fail("unexpected inference"))
    memo = "연습 자료입니다."
    for args in (["--model", "mistral", "--memo", memo], ["--model", "strata", "--memo", memo],
                 ["--model", "qwen4", "--memo", memo], ["--model", "e4b", "--effort", "low", "--memo", memo],
                 ["check", "--model", "mistral", "--json"]):
        with pytest.raises(SystemExit):
            cli.main(args)
    capsys.readouterr()
    assert set(ui.MODEL_KEYS.values()) == {None, "auto", "e2b", "e4b"}


def test_auto_reads_a_nondefault_local_port_from_the_environment(monkeypatch):
    from local_writer.endpoint import endpoint

    monkeypatch.delenv("HWPX_LOCAL_API", raising=False)
    monkeypatch.delenv("HWPX_LOCAL_PORT", raising=False)
    assert endpoint() == {}
    monkeypatch.setenv("HWPX_LOCAL_PORT", "9001")
    with pytest.raises(ValueError):
        endpoint()
    monkeypatch.setenv("HWPX_LOCAL_API", "openai")
    assert endpoint() == {"api": "openai", "port": 9001}
    seen = []
    chat = ui.LocalChat("served", api="openai", port=9001, _selected=("lite", "standard"), calibration="cached")
    monkeypatch.setattr(ui.LocalChat, "auto", staticmethod(lambda name=None, **kw: seen.append((name, kw)) or chat))
    monkeypatch.setattr(ui.LocalChat, "__call__", lambda *_: "{}")
    assert cli.main(["--model", "auto", "--memo", "연습 자료입니다."]) == 2
    assert seen == [(None, {"refresh": False, "api": "openai", "port": 9001})]
    monkeypatch.setenv("HWPX_LOCAL_API", "elsewhere")
    assert cli.main(["--model", "auto", "--memo", "연습 자료입니다."]) == 2
    assert len(seen) == 1
