// 보이지 않는 확장 페이지. 여기서 엔진(Pyodide)을 돌린다 — Gemini 쪽 페이지에는 엔진을 넣지 않는다.
import { createEngine } from "./engine/engine.mjs";

const engine = createEngine(new URL("./engine/worker.mjs", import.meta.url));

function toBase64(bytes) {
  let s = "";
  for (let i = 0; i < bytes.length; i += 0x8000) s += String.fromCharCode(...bytes.subarray(i, i + 0x8000));
  return btoa(s);
}

chrome.runtime.onMessage.addListener((msg, _sender, reply) => {
  if (msg?.to !== "offscreen") return false;
  (async () => {
    if (msg.cmd === "warm") return reply(await engine.warm());
    const res = await engine.make(msg.text);
    reply({ ...res, 파일: (res.파일 || []).map((f) => ({ 이름: f.이름, 알림: f.알림, b64: toBase64(f.bytes) })) });
  })().catch((err) => reply({ ok: false, 말: "한/글 파일을 만들지 못했습니다.", 오류: String(err) }));
  return true;
});
