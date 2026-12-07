// 확장 뒤편: Gemini 화면(content.js)의 부탁을 엔진이 도는 offscreen 문서로 넘긴다.
const OFFSCREEN = "offscreen.html";
let creating = null;

async function ensureOffscreen() {
  const has = await chrome.offscreen.hasDocument?.();
  if (has) return;
  creating ||= chrome.offscreen.createDocument({
    url: OFFSCREEN,
    reasons: ["WORKERS"],
    justification: "한/글 파일을 만드는 엔진(WebAssembly)을 이 컴퓨터 안에서 돌린다",
  }).finally(() => { creating = null; });
  await creating;
}

chrome.runtime.onMessage.addListener((msg, _sender, reply) => {
  if (msg?.to !== "background") return false;
  (async () => {
    await ensureOffscreen();
    const res = await chrome.runtime.sendMessage({ ...msg, to: "offscreen" });
    reply(res);
  })().catch((err) => reply({ ok: false, 말: "한/글 파일을 만드는 엔진을 켜지 못했습니다. 크롬을 껐다 켠 뒤 다시 눌러 주세요.", 오류: String(err) }));
  return true;
});
