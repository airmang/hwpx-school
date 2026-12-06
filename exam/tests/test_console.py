"""exam_kit CLI는 Windows 콘솔(cp949)에서 못 쓰는 글자가 든 결과를 찍어도 끝나지 않는다."""
import os
import subprocess
import sys


def test_cp949_콘솔에서도_대시를_찍고_끝_코드_0():
    env = {**os.environ, "PYTHONIOENCODING": "cp949", "PYTHONUTF8": "0"}
    r = subprocess.run([sys.executable, "-c", "import exam_kit; print('확인 필요 — 형광펜')"],
                       capture_output=True, env=env)
    assert r.returncode == 0, r.stderr.decode("cp949", "replace")
    assert r.stdout.decode("cp949").strip() == "확인 필요 ? 형광펜"
