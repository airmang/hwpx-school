"""브라우저 엔진 묶음 만들기 — 변환 페이지(dist/web/site)와 크롬 확장(dist/web/extension, .zip).

서버는 없다. 파이썬 엔진(python-hwpx + form_kit + 견본 킷)을 Pyodide로 선생님 브라우저 안에서 돌린다.
파일과 내용은 선생님 PC 밖으로 나가지 않는다.

    python3 web/build.py                    # 받아서 만들기 (PyPI·npm·Pyodide CDN)
    python3 web/build.py --pyodide-dir DIR  # Pyodide 파일(코어 + 휠)을 이미 받아 둔 폴더에서

크롬 확장은 원격 코드를 받을 수 없으므로(MV3) 런타임 전부를 확장 안에 담는다. 변환 페이지도 같은 묶음을 쓴다.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import shutil
import tarfile
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WEB = ROOT / "web"
OUT = ROOT / "dist" / "web"

PYODIDE = "314.0.8"
# 엔진이 쓰는 Pyodide 기본 패키지(휠은 Pyodide 배포본에 있다). 의존 패키지는 lock 파일에서 따라간다.
PYODIDE_PACKAGES = ["lxml", "pydantic"]
PYODIDE_CORE = ["pyodide.mjs", "pyodide.asm.mjs", "pyodide.asm.wasm", "python_stdlib.zip", "pyodide-lock.json"]
# 순수 파이썬 휠(PyPI). 판은 form/uv.lock과 맞춘다.
PYPI = {"python-hwpx": "7.2.0", "python-hwpx-automation": "8.1.0"}
# 브라우저에 담지 않는 것(크기만 크고 채우기에 쓰지 않음)
SKIP_KITS: set[str] = set()


def _get(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "hwpx-school-build"})
    with urllib.request.urlopen(req, timeout=120) as r:
        return r.read()


def _norm(name: str) -> str:
    return name.lower().replace("_", "-")


def pyodide_files(src: Path | None, dest: Path) -> list[str]:
    """Pyodide 코어와 필요한 휠을 dest에 둔다. 돌려주는 값은 loadPackage에 넘길 이름."""
    dest.mkdir(parents=True, exist_ok=True)
    if src:
        for f in PYODIDE_CORE:
            shutil.copy2(src / f, dest / f)
    else:
        tgz = _get(f"https://registry.npmjs.org/pyodide/-/pyodide-{PYODIDE}.tgz")
        with tarfile.open(fileobj=io.BytesIO(tgz)) as t:
            for f in PYODIDE_CORE:
                (dest / f).write_bytes(t.extractfile(f"package/{f}").read())
    lock = json.loads((dest / "pyodide-lock.json").read_text(encoding="utf-8"))
    pkgs = {_norm(k): v for k, v in lock["packages"].items()}
    need: list[str] = []
    stack = list(PYODIDE_PACKAGES)
    while stack:
        n = _norm(stack.pop())
        if n in need:
            continue
        need.append(n)
        stack += pkgs[n]["depends"]
    for n in need:
        info = pkgs[n]
        f = info["file_name"]
        data = (src / f).read_bytes() if src and (src / f).exists() else _get(
            f"https://cdn.jsdelivr.net/pyodide/v{PYODIDE}/full/{f}")
        if hashlib.sha256(data).hexdigest() != info["sha256"]:
            raise SystemExit(f"휠 체크섬이 다름: {f}")
        (dest / f).write_bytes(data)
    # 필요한 패키지만 남긴 lock (확장 크기·검토를 줄인다)
    lock["packages"] = {k: v for k, v in lock["packages"].items() if _norm(k) in need}
    (dest / "pyodide-lock.json").write_text(json.dumps(lock, ensure_ascii=False), encoding="utf-8")
    return sorted(need)


def _wheel(name: str, version: str) -> bytes:
    meta = json.loads(_get(f"https://pypi.org/pypi/{name}/{version}/json"))
    for f in meta["urls"]:
        if f["packagetype"] == "bdist_wheel" and f["filename"].endswith("py3-none-any.whl"):
            data = _get(f["url"])
            if hashlib.sha256(data).hexdigest() != f["digests"]["sha256"]:
                raise SystemExit(f"휠 체크섬이 다름: {f['filename']}")
            return data
    raise SystemExit(f"순수 파이썬 휠이 없음: {name} {version}")


def python_bundle(dest: Path, wheels_dir: Path | None) -> dict:
    """엔진 파이썬 코드와 견본 킷을 하나의 zip(py.zip)으로. 압축을 풀면 site/(가져오기 경로)와 kits/가 나온다."""
    buf = io.BytesIO()
    kits: dict[str, dict] = {}
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for name, ver in PYPI.items():
            local = None
            if wheels_dir:
                hits = list(wheels_dir.glob(f"{name.replace('-', '_')}-{ver}-*.whl"))
                local = hits[0].read_bytes() if hits else None
            with zipfile.ZipFile(io.BytesIO(local or _wheel(name, ver))) as w:
                for n in w.namelist():
                    if ".dist-info/" in n or n.endswith("/"):
                        continue
                    z.writestr(f"site/{n}", w.read(n))
        for p in sorted((ROOT / "form" / "form_kit").glob("*.py")):
            z.write(p, f"site/form_kit/{p.name}")
        z.write(WEB / "src" / "engine" / "hwpx_school_web.py", "site/hwpx_school_web.py")
        z.write(WEB / "src" / "engine" / "다른이름.json", "site/다른이름.json")
        for kit in sorted((ROOT / "form" / "kits").iterdir()):
            if not kit.is_dir() or kit.name in SKIP_KITS or not (kit / "kit.json").exists():
                continue
            spec = json.loads((kit / "kit.json").read_text(encoding="utf-8"))
            if not spec.get("서식"):
                continue
            for f in sorted(kit.iterdir()):
                if f.is_file():
                    z.write(f, f"kits/{kit.name}/{f.name}")
            kits[kit.name] = spec
    (dest / "py.zip").write_bytes(buf.getvalue())
    return kits


def build(pyodide_dir: Path | None, wheels_dir: Path | None) -> None:
    if OUT.exists():
        shutil.rmtree(OUT)
    engine = OUT / "engine"
    packages = pyodide_files(pyodide_dir, engine / "pyodide")
    python_bundle(engine, wheels_dir)
    for f in (WEB / "src" / "engine").iterdir():
        if f.suffix in (".js", ".mjs"):
            shutil.copy2(f, engine / f.name)
    (engine / "packages.json").write_text(json.dumps(packages), encoding="utf-8")

    site = OUT / "site"
    shutil.copytree(WEB / "src" / "site", site)
    shutil.copytree(engine, site / "engine")

    ext = OUT / "extension"
    shutil.copytree(WEB / "src" / "extension", ext)
    shutil.copytree(engine, ext / "engine")
    manifest = json.loads((ext / "manifest.json").read_text(encoding="utf-8"))
    with zipfile.ZipFile(OUT / f"hwpx-school-chrome-{manifest['version']}.zip", "w", zipfile.ZIP_DEFLATED) as z:
        for p in sorted(ext.rglob("*")):
            if p.is_file():
                z.write(p, p.relative_to(ext).as_posix())
    shutil.rmtree(engine)
    size = sum(p.stat().st_size for p in ext.rglob("*") if p.is_file()) / 1e6
    print(f"만듦: {site}  {ext}  (확장 {size:.1f} MB)")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--pyodide-dir", type=Path, help="Pyodide 코어 파일과 휠을 받아 둔 폴더")
    ap.add_argument("--wheels-dir", type=Path, help="python-hwpx·python-hwpx-automation 휠을 받아 둔 폴더")
    a = ap.parse_args()
    build(a.pyodide_dir, a.wheels_dir)


if __name__ == "__main__":
    main()
