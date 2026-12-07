// hwpx-school 브라우저 엔진 — Pyodide로 파이썬 엔진을 선생님 브라우저 안에서 돌린다(서버 없음).
// 메시지: {id, cmd: "make", text} → {id, ok, 말, 파일: [{이름, 알림, bytes}]}
//         {id, cmd: "catalog"}     → {id, catalog}
import { loadPyodide } from "./pyodide/pyodide.mjs";

const base = new URL(".", import.meta.url);
let ready = null;

async function start() {
  const py = await loadPyodide({ indexURL: new URL("pyodide/", base).href });
  const packages = await (await fetch(new URL("packages.json", base))).json();
  await py.loadPackage(packages, { messageCallback: () => {} });
  const zip = await (await fetch(new URL("py.zip", base))).arrayBuffer();
  py.unpackArchive(zip, "zip", { extractDir: "/hwpx-school" });
  py.runPython(`import sys; sys.path.insert(0, "/hwpx-school/site")\nimport hwpx_school_web`);
  return py;
}

const SCHOOL = "/hwpx-school/school";

function snapshot(py, kit) {
  // 그 킷 폴더의 파일 전부 — 화면 쪽이 브라우저 저장소에 그대로 넣는다.
  const files = {};
  const dir = `${SCHOOL}/${kit}`;
  if (!py.FS.analyzePath(dir).exists) return files;
  for (const n of py.FS.readdir(dir)) {
    if (n === "." || n === "..") continue;
    files[`${kit}/${n}`] = py.FS.readFile(`${dir}/${n}`);
  }
  return files;
}

function callPy(py, fn, ...args) {
  py.globals.set("_hs_args", py.toPy(args));
  return JSON.parse(py.runPython(`hwpx_school_web.${fn}(*_hs_args)`));
}

function school(py, msg) {
  const { cmd, kit, form } = msg;
  if (cmd === "school-load") {
    for (const [rel, bytes] of Object.entries(msg.files || {})) {
      const path = `${SCHOOL}/${rel}`;
      py.FS.mkdirTree(path.slice(0, path.lastIndexOf("/")));
      py.FS.writeFile(path, bytes);
    }
    return { ok: true };
  }
  if (cmd === "school-list") return { list: callPy(py, "school_list") };
  if (cmd === "register") {
    py.FS.mkdirTree("/hwpx-school/upload");
    const ext = (msg.name.match(/\.(hwpx?|HWPX?)$/) || [".hwpx"])[0].toLowerCase();
    const path = `/hwpx-school/upload/양식${ext}`;
    py.FS.writeFile(path, msg.bytes);
    const res = callPy(py, "register_school", path, kit, form);
    py.FS.unlink(path);
    return res;
  }
  if (cmd === "school-save") {
    const res = callPy(py, "save_school", kit, form, JSON.stringify(msg.choice));
    if (res.확인용) {
      res.bytes = py.FS.readFile(res.확인용);
      py.FS.unlink(res.확인용);
    }
    return { ...res, files: snapshot(py, kit) };
  }
  if (cmd === "school-remove") {
    callPy(py, "remove_school", kit, form);
    return { ok: true, files: snapshot(py, kit), kit };
  }
  return { ok: false };
}

self.onmessage = async (e) => {
  const { id, cmd, text } = e.data || {};
  try {
    ready ||= start();
    const py = await ready;
    if (cmd === "catalog") {
      const out = py.runPython("import json, hwpx_school_web as w; json.dumps(w.catalog(), ensure_ascii=False)");
      self.postMessage({ id, catalog: JSON.parse(out) });
      return;
    }
    if (cmd?.startsWith("school") || cmd === "register") {
      self.postMessage({ id, ...school(py, e.data) });
      return;
    }
    if (cmd === "warm") {
      self.postMessage({ id, ok: true });
      return;
    }
    py.globals.set("_hs_text", text || "");
    const res = JSON.parse(py.runPython("hwpx_school_web.make(_hs_text)"));
    const files = (res.파일 || []).map((f) => ({ 이름: f.이름, 알림: f.알림, bytes: py.FS.readFile(f.경로) }));
    for (const f of res.파일 || []) py.FS.unlink(f.경로);
    self.postMessage({ id, ok: res.ok, 말: res.말, 파일: files }, files.map((f) => f.bytes.buffer));
  } catch (err) {
    console.error(err);
    self.postMessage({ id, ok: false, 말: "한/글 파일을 만드는 중에 문제가 생겼습니다. 페이지를 새로 고친 뒤 다시 눌러 주세요.", 오류: String(err) });
  }
};
