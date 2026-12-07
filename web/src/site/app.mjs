import { createEngine, findPayloads, download } from "./engine/engine.mjs";

const engine = createEngine(new URL("./engine/worker.mjs", import.meta.url));
const say = document.getElementById("say");
const buttons = [document.getElementById("go"), document.getElementById("go2")];
const box = document.getElementById("text");

function show(kind, text, notes = []) {
  say.className = kind;
  say.textContent = text;
  if (notes.length) {
    const ul = document.createElement("ul");
    for (const n of notes) ul.appendChild(Object.assign(document.createElement("li"), { textContent: n }));
    say.appendChild(ul);
  }
}

engine.warm().then(() => {
  if (!say.className) show("", "준비되었습니다.");
});

async function run(text) {
  const chunks = findPayloads(text);
  if (!chunks.length) {
    show("bad", "붙여 넣은 내용에 한/글 파일용 내용이 없습니다. Gemini 답 맨 아래 코드 상자의 복사 단추를 눌렀는지 확인해 주세요.");
    return;
  }
  buttons.forEach((b) => (b.disabled = true));
  show("", "만드는 중입니다…");
  await schoolReady;
  try {
    const notes = [];
    let count = 0;
    const said = [];
    for (const chunk of chunks) {
      const res = await engine.make(chunk);
      for (const f of res.파일 || []) {
        download(f.bytes, f.이름);
        count++;
        for (const n of f.알림 || []) notes.push(`${f.이름} — ${n}`);
      }
      if (!res.ok || !(res.파일 || []).length) said.push(res.말);
    }
    if (count) show("ok", `한/글 파일 ${count}개를 내려받았습니다. 내려받기 폴더를 확인해 주세요.` + (said.length ? " " + said.join(" ") : ""), notes);
    else show("bad", said.join(" ") || "파일을 만들지 못했습니다.");
  } finally {
    buttons.forEach((b) => (b.disabled = false));
  }
}

buttons[0].addEventListener("click", async () => {
  let text = "";
  try {
    text = await navigator.clipboard.readText();
  } catch {
    document.getElementById("manual").open = true;
    box.focus();
    show("bad", "브라우저가 붙여넣기를 막았습니다. 아래 칸을 누르고 Ctrl+V로 붙여 넣은 뒤 아래 단추를 눌러 주세요.");
    return;
  }
  box.value = text;
  run(text);
});
buttons[1].addEventListener("click", () => run(box.value));

// ---------------------------------------------------------------- 우리 학교 양식 등록
// 양식 파일과 짝짓기는 이 브라우저의 IndexedDB에만 둔다(서버 없음). 켤 때마다 엔진에 다시 넣는다.
const DB = "hwpx-school", STORE = "school";

function db() {
  return new Promise((resolve, reject) => {
    const req = indexedDB.open(DB, 1);
    req.onupgradeneeded = () => req.result.createObjectStore(STORE);
    req.onsuccess = () => resolve(req.result);
    req.onerror = () => reject(req.error);
  });
}

async function storeAll() {
  const d = await db();
  return new Promise((resolve) => {
    const out = {};
    const tx = d.transaction(STORE).objectStore(STORE).openCursor();
    tx.onsuccess = () => {
      const c = tx.result;
      if (!c) return resolve(out);
      out[c.key] = c.value;
      c.continue();
    };
  });
}

async function storeKit(kit, files) {
  // 그 킷의 파일을 통째로 바꿔 넣는다.
  const d = await db();
  const old = await storeAll();
  await new Promise((resolve) => {
    const tx = d.transaction(STORE, "readwrite");
    const st = tx.objectStore(STORE);
    for (const k of Object.keys(old)) if (k.startsWith(kit + "/")) st.delete(k);
    for (const [k, v] of Object.entries(files)) st.put(v, k);
    tx.oncomplete = resolve;
  });
}

const say2 = document.getElementById("say2");
const which = document.getElementById("which");
const drop = document.getElementById("drop");
const fileInput = document.getElementById("file");
const mapBox = document.getElementById("map");
const fieldsTable = document.getElementById("fields");
const rosterLine = document.getElementById("rosters");
const savedList = document.getElementById("saved");
let current = null;
const schoolReady = storeAll().then((files) => engine.loadSchool(files)).catch(() => {});

function show2(kind, text) {
  say2.className = kind;
  say2.textContent = text;
}

async function refreshSaved() {
  const list = await engine.schoolList();
  savedList.replaceChildren(...list.map(({ 킷, 서식 }) => {
    const li = Object.assign(document.createElement("li"), { textContent: `등록한 양식: ${킷} — ${서식}` });
    const del = Object.assign(document.createElement("button"), { type: "button", textContent: "지우기" });
    del.onclick = async () => {
      const res = await engine.removeSchool(킷, 서식);
      await storeKit(킷, res.files);
      show2("ok", `${서식} 양식을 지웠습니다. 다음부터는 견본 양식으로 만들어집니다.`);
      refreshSaved();
    };
    li.appendChild(del);
    return li;
  }));
}

(async () => {
  await schoolReady;
  const cat = await engine.catalog();
  which.replaceChildren(new Option("— 고르세요 —", ""));
  for (const [kit, info] of Object.entries(cat)) {
    for (const [form, spec] of Object.entries(info.서식)) which.add(new Option(`${kit} — ${form.replaceAll("_", " ")}${spec.견본없음 ? " (견본 없음: 등록하면 이 양식으로)" : ""}`, `${kit}\t${form}`));
  }
  refreshSaved();
})();

async function upload(file) {
  if (!file) return;
  if (!which.value) {
    show2("bad", "먼저 1번에서 어떤 문서의 양식인지 골라 주세요.");
    return;
  }
  const [kit, form] = which.value.split("\t");
  show2("", "양식을 읽는 중입니다…");
  mapBox.hidden = true;
  const res = await engine.register(file.name, new Uint8Array(await file.arrayBuffer()), kit, form);
  if (!res.ok) return show2("bad", res.말);
  current = res;
  fieldsTable.replaceChildren(...res.칸.map((f) => {
    const tr = document.createElement("tr");
    const sel = document.createElement("select");
    sel.dataset.name = f.이름;
    if (f.자리표시) {
      sel.add(new Option("양식 안의 같은 이름 자리", f.제안, true, true));
    } else {
      sel.add(new Option("이 양식에는 없음(비워 둠)", ""));
      for (const o of res.선택지) sel.add(new Option(o.말, o.길, false, o.길 === f.제안));
    }
    const name = Object.assign(document.createElement("td"), { textContent: f.이름 });
    const cell = document.createElement("td");
    cell.appendChild(sel);
    tr.append(name, cell);
    return tr;
  }));
  const lines = Object.entries(res.명단).map(([r, v]) => Object.keys(v.짝).length
    ? `${r} 표를 찾았습니다(${Object.values(v.짝).join(", ")}).` + (v.못찾은열.length ? ` 없는 열: ${v.못찾은열.join(", ")}` : "")
    : `${r} 표는 찾지 못했습니다 — 그 표는 비워진 채로 나옵니다.`);
  rosterLine.textContent = lines.join(" ");
  mapBox.hidden = false;
  show2("ok", res.말);
}

drop.addEventListener("dragover", (e) => { e.preventDefault(); drop.classList.add("over"); });
drop.addEventListener("dragleave", () => drop.classList.remove("over"));
drop.addEventListener("drop", (e) => { e.preventDefault(); drop.classList.remove("over"); upload(e.dataTransfer.files[0]); });
fileInput.addEventListener("change", () => upload(fileInput.files[0]));

document.getElementById("save").addEventListener("click", async () => {
  if (!current) return;
  const 칸 = {};
  for (const sel of fieldsTable.querySelectorAll("select")) 칸[sel.dataset.name] = sel.value;
  const 명단 = Object.fromEntries(Object.entries(current.명단).map(([r, v]) => [r, v.짝]));
  const res = await engine.saveSchool(current.킷, current.서식, { 칸, 명단 });
  if (!res.ok) return show2("bad", res.말);
  await storeKit(current.킷, res.files);
  download(res.bytes, `확인용_${current.서식}.hwpx`);
  show2("ok", "저장했습니다. 내려받은 확인용 파일을 한/글로 열어, 칸마다 [칸 이름]이 제자리에 들어갔는지 봐 주세요. 다르면 3번에서 고쳐 다시 저장하세요.");
  refreshSaved();
});
