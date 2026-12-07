// 화면 쪽에서 엔진(worker.mjs)을 부르는 얇은 손잡이. 변환 페이지와 확장의 offscreen 문서가 같이 쓴다.
const MARK = "hwpx-school";

export function createEngine(workerUrl = new URL("./worker.mjs", import.meta.url)) {
  const worker = new Worker(workerUrl, { type: "module" });
  let seq = 0;
  const waiting = new Map();
  worker.onmessage = (e) => {
    const cb = waiting.get(e.data.id);
    if (cb) {
      waiting.delete(e.data.id);
      cb(e.data);
    }
  };
  const call = (msg) => new Promise((resolve) => {
    const id = ++seq;
    waiting.set(id, resolve);
    worker.postMessage({ ...msg, id });
  });
  return {
    warm: () => call({ cmd: "warm" }),
    catalog: () => call({ cmd: "catalog" }).then((r) => r.catalog),
    make: (text) => call({ cmd: "make", text }),
    // 우리 학교 양식: files = {상대경로: Uint8Array} (브라우저에 저장해 둔 것)
    loadSchool: (files) => call({ cmd: "school-load", files }),
    register: (name, bytes, kit, form) => call({ cmd: "register", name, bytes, kit, form }),
    saveSchool: (kit, form, choice) => call({ cmd: "school-save", kit, form, choice }),
    removeSchool: (kit, form) => call({ cmd: "school-remove", kit, form }),
    schoolList: () => call({ cmd: "school-list" }).then((r) => r.list),
  };
}

// 글(Gemini 답 전체든 코드 상자 하나든)에서 hwpx-school JSON 덩어리를 찾는다.
export function findPayloads(text) {
  const found = [];
  const s = String(text || "");
  for (let i = s.indexOf("{"); i >= 0; i = s.indexOf("{", i + 1)) {
    let depth = 0, inStr = false, esc = false;
    for (let j = i; j < s.length; j++) {
      const c = s[j];
      if (inStr) {
        if (esc) esc = false;
        else if (c === "\\") esc = true;
        else if (c === '"') inStr = false;
      } else if (c === '"') inStr = true;
      else if (c === "{") depth++;
      else if (c === "}" && --depth === 0) {
        const chunk = s.slice(i, j + 1);
        try {
          const obj = JSON.parse(chunk);
          if (obj && typeof obj === "object" && MARK in obj) {
            found.push(chunk);
            i = j;
          }
        } catch { /* JSON이 아니면 넘어간다 */ }
        break;
      }
    }
  }
  return found;
}

export function download(bytes, name) {
  const url = URL.createObjectURL(new Blob([bytes], { type: "application/hwp+zip" }));
  const a = Object.assign(document.createElement("a"), { href: url, download: name });
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 60_000);
}
