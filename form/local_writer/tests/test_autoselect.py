"""Selection only runs when explicitly requested and never requires a real server."""
import json

import pytest

from local_writer import hwpx_local as cli
from local_writer import write_window as ui


@pytest.fixture
def fake(monkeypatch, tmp_path):
    seen = []
    chat = cli.LocalChat("other:4b", _selected=("lite", "standard"), memo_matches=1, calibration="cached")

    def choose(name=None, **kwargs):
        seen.append((name, kwargs))
        return chat

    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("HWPX_AUTOMATION_WORKSPACE_ROOTS", raising=False)
    monkeypatch.setattr(cli.LocalChat, "auto", staticmethod(choose))
    monkeypatch.setattr(cli.LocalChat, "discover", staticmethod(lambda: (chat,)))
    monkeypatch.setattr(cli.LocalChat, "__call__", lambda *a: '{"공연명":"봄 음악회","장소":"솔마루"}')
    return seen


def test_no_probe_on_discovery_and_direct_inputs(fake, capsys):
    assert cli.main(["--list-models"]) == 0
    assert json.loads(capsys.readouterr().out) == [{"model": "other:4b", "api": "ollama"}]
    assert cli.main([]) == 0
    assert not fake


def test_auto_memo_profile_and_warning(fake, capsys):
    args = ["--model", "auto", "--model-id", "other:4b", "--refresh", "--memo", "봄 음악회 장소는 솔마루"]
    assert cli.main(args) == 0
    assert fake == [("other:4b", {"refresh": True})]
    view = json.loads(capsys.readouterr().out)
    assert view["autoWarning"] and view["autoModel"]["memoMatches"] == 1


def test_check_reports_which_profile_was_used(fake, capsys):
    assert cli.main(["check", "--model", "auto", "--model-id", "other:4b", "--json"]) == 1
    summary = json.loads(capsys.readouterr().out)
    assert summary["profiles"] == ["lite", "standard"] and summary["model"] == "other:4b"
    assert summary["calibration"] == "cached" and fake


def test_window_selects_auto_explicitly(fake):
    assert ui.MODEL_KEYS[ui.OFF] is None
    job = cli.task(ui.SHEETS[ui.EVENT])
    view = ui.evaluate(job, "auto", "봄 음악회 장소는 솔마루", {}).preview()
    assert view["autoModel"]["model"] == "other:4b" and len(fake) == 1


def test_no_silent_fallback(fake, monkeypatch, capsys):
    def missing(*args, **kwargs):
        raise ValueError("모델 없음")

    monkeypatch.setattr(cli.LocalChat, "auto", staticmethod(missing))
    assert cli.main(["--model", "auto", "--memo", "확인"]) == 2
    assert "모델 없음" in capsys.readouterr().err
    assert cli.main(["check", "--model", "auto", "--json"]) == 2
    assert not json.loads(capsys.readouterr().out)["passed"]
    assert cli.main(["--model-id", "other:4b"]) == 2
    assert not fake
