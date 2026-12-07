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
