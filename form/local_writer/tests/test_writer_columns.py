"""Manual name matching in the desktop implementation and the shared public API."""

from __future__ import annotations

import json
from copy import deepcopy

import pytest

from local_writer import hwpx_local as cli
from local_writer import write_window as ui
from local_writer import writer_columns as columns

FIELDS = {"행사 제목": "공연명", "열리는 곳": "장소"}
TABLES = {"순서": {"순번": "번호", "노래 이름": "곡명"}}
NOTE = "행사 제목=개울 곁\n열리는 곳=산들홀"
ROWS = {"순서": "순번\t노래 이름\n001\t가을\n004\t다시 봄"}


def event():
    job = cli.task(ui.SHEETS[ui.EVENT])
    data, tables = ui.inputs(None, NOTE, ROWS)
    plan = columns.plan_for(job, data, tables)
    return job, plan, job.bind_headers(FIELDS, tables=TABLES)


def test_roundtrip_in_both_directions_works_without_model_or_saved_values(
    tmp_path, monkeypatch
):
    monkeypatch.setattr(
        ui.LocalChat, "__call__", lambda *args: pytest.fail("unexpected model request")
    )
    job, plan, binding = event()
    path = tmp_path / "열이름.json"
    columns.save(job, plan, binding, path)
    assert cli.read_json(path) == binding
    for sample in (plan, binding):
        for value in ("가을", "다시 봄", "개울 곁", "산들홀", "001", "004"):
            assert value not in json.dumps(
                {k: v for k, v in sample.items() if k != "schema"}, ensure_ascii=False
            )
    with pytest.raises(ValueError):
        columns.save(job, plan, binding, path)
    other = tmp_path / "cli.json"
    cli.save_json(other, binding)
    reverse = {"순서": "노래 이름,순번\n달빛,002\n새벽,001"}
    text = "열리는 곳=서쪽 숲\n행사 제목=음악회"
    plan = columns.plan_for(job, *ui.inputs(None, text, reverse))
    current = columns.load(job, plan, other)
    v = ui.evaluate(job, None, text, reverse, mapping=current).preview()
    assert v["ok"] and v["mapping"] == binding
    assert v["values"] == {"장소": "서쪽 숲", "공연명": "음악회"}
    assert v["tables"] == {
        "순서": [{"번호": "002", "곡명": "달빛"}, {"번호": "001", "곡명": "새벽"}]
    }


def test_mapping_cannot_change_target_for_an_exact_name_or_alias():
    job = ui.LocalTask(("글", "위치", "날짜"), aliases={"위치": ("행사장",)})
    plan = columns.plan_for(job, {"글": "예시", "행사장": "모임터"}, {})
    old = job.bind_headers({"글": "글", "행사장": "위치"})
    assert columns.checked(job, plan, old) == old
    for key in ("글", "행사장"):
        edited = deepcopy(old)
        edited["fields"][key] = "날짜"
        with pytest.raises(ValueError):
            columns.checked(job, plan, edited)


@pytest.mark.parametrize(
    "change",
    [
        lambda obj: obj["tables"].pop("순서"),
        lambda obj: obj["fields"].pop("열리는 곳"),
        lambda obj: obj["fields"].update({"열리는 곳": "공연명"}),
        lambda obj: obj["fields"].update({"열리는 곳": "시작 시각"}),
        lambda obj: obj["tables"].update({"비고": {"노래 이름": "곡명"}}),
        lambda obj: obj.update(schema="changed"),
        lambda obj: obj.update(values={"일정": "메모"}),
        lambda obj: obj["fields"].update({"행사 제목": ["공연명"]}),
        lambda obj: obj["tables"]["순서"].update({"순번": ""}),
        lambda obj: obj.update(fields=None),
    ],
)
def test_reject_changed_or_incomplete_names_without_writing_a_file(tmp_path, change):
    job, plan, binding = event()
    change(binding)
    dest = tmp_path / "rejected.json"
    with pytest.raises(ValueError):
        columns.save(job, plan, binding, dest)
    assert not dest.exists()


def test_header_mismatch_does_not_trigger_model_or_apply_stale_names(monkeypatch):
    job, _, _ = event()
    approved = job.bind_headers({}, tables=TABLES)
    memo = "바람길 공연을 새숲홀에서 합니다."
    plan = columns.plan_for(job, *ui.inputs("mistral", memo, ROWS))
    assert columns.checked(job, plan, approved) == approved
    assert memo not in str(plan)
    monkeypatch.setattr(
        ui.LocalChat, "__call__", lambda *args: pytest.fail("unexpected model request")
    )
    changed = {"순서": ROWS["순서"].replace("순번", "등급")}
    draft = ui.evaluate(job, "mistral", memo, changed, mapping=approved)
    assert draft.preview()["error"]["code"] == "MAPPING_CHANGED"
    with pytest.raises(ValueError):
        columns.plan_for(job, memo, {})


def test_no_export_of_protected_or_unselected_names(tmp_path):
    job = ui.LocalTask(("위치",), accept_header=lambda k: k != "보호")
    plan = columns.plan_for(job, {"보호": "저장 불가"}, {})
    with pytest.raises(ValueError):
        columns.save(
            job,
            plan,
            {"fields": {"보호": "위치"}, "tables": {}, "schema": plan["schema"]},
            tmp_path / "denied.json",
        )
    assert not list(tmp_path.iterdir())


def test_duplicate_keys_rejected_on_load(tmp_path):
    job, plan, _ = event()
    p = tmp_path / "duplicate.json"
    p.write_text('{"schema":1,"schema":2}', encoding="utf-8")
    with pytest.raises(ValueError, match="같은 이름"):
        columns.load(job, plan, p)


def test_pasted_fields_preserve_multiline_values_and_original_entry_style():
    data = '공연명\t작은 곡\n장소\t"윗마을\n\n숲속 강당"\n'
    expected = {"공연명": "작은 곡", "장소": "윗마을\n\n숲속 강당"}
    assert ui.inputs(None, data, {}) == (expected, {})
    assert ui.placeholders(data, ("공연명", "시작 시각")) == "시작 시각\t"
    literal = "기호=x=y\tz"
    assert ui.inputs(None, literal, {}) == ({"기호": "x=y\tz"}, {})
    assert ui.placeholders(literal, ("기호", "날짜")) == "날짜="
    with pytest.raises(ValueError):
        ui.inputs(None, "공연명\t한 칸\t다른 칸", {})


def test_cli_accepts_two_field_columns_in_a_tsv(tmp_path, capsys):
    p = tmp_path / "columns.tsv"
    p.write_text('공연명\t봄 음악회\n장소\t"숲속\n두 번째 길"', encoding="utf-8-sig")
    assert cli.main(["--fields", str(p)]) == 0
    v = json.loads(capsys.readouterr().out)
    assert v["ok"] and v["values"] == {
        "공연명": "봄 음악회",
        "장소": "숲속\n두 번째 길",
    }
