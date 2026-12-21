"""The portable device check may work in scratch space only."""
import json

import pytest

from local_writer import check_local
from local_writer import hwpx_local as cli


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("HWPX_AUTOMATION_WORKSPACE_ROOTS", str(tmp_path))
    (tmp_path / "keep.hwpx").write_bytes(b"original")


def test_clean_check_does_not_use_a_model(tmp_path, capsys, monkeypatch):
    monkeypatch.setattr(cli.LocalChat, "__call__", lambda *args: pytest.fail())
    assert cli.main(["check", "--json"]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["passed"] and report["originalUnchanged"] and not report["model"]
    assert [r["result"] for r in report["cases"]] == ["match"] * 3
    assert not any(r["calls"] for r in report["cases"])
    assert list(tmp_path.iterdir()) == [tmp_path / "keep.hwpx"]


def test_no_unchecked_response_is_saved(tmp_path, capsys, monkeypatch):
    calls = []
    original = check_local.contents

    def accessed(path):
        calls.append(path.name)
        return original(path)

    monkeypatch.setattr(check_local, "contents", accessed)
    monkeypatch.setattr(cli.LocalChat, "__call__", lambda *args: "not json")
    assert cli.main(["check", "--model", "e2b", "--json"]) == 1
    report = json.loads(capsys.readouterr().out)
    assert len(calls) == 3
    assert len(report["cases"]) == 10 and report["cpuOnly"] and not report["passed"]
    assert all(r["result"] == "stop" for r in report["cases"][3:])
    assert (tmp_path / "keep.hwpx").read_bytes() == b"original"
    assert list(tmp_path.iterdir()) == [tmp_path / "keep.hwpx"]


def test_absent_model_is_not_reported_as_a_correct_hold(tmp_path, capsys, monkeypatch):
    from hwpx_automation.office.compact._local_input import Stop

    def unavailable(*args):
        raise Stop("MODEL_UNAVAILABLE", "없음")

    monkeypatch.setattr(cli.LocalChat, "__call__", unavailable)
    assert cli.main(["check", "--model", "e4b", "--json"]) == 2
    report = json.loads(capsys.readouterr().out)
    assert report["error"] == "없음" and not report["passed"] and report["cpuOnly"] is True
    assert len(report["cases"]) == 3
    assert list(tmp_path.iterdir()) == [tmp_path / "keep.hwpx"]


@pytest.mark.parametrize("option", ["--output", "--task", "--data", "--save-data"])
def test_self_check_rejects_custom_paths(option):
    with pytest.raises(SystemExit):
        cli.main(["check", option, "keep.hwpx"])
