// 만든 묶음(dist/web)을 진짜 크롬(Chromium)으로 시험한다: 변환 페이지, 그리고 가짜 Gemini 화면 위의 확장.
//   python3 web/build.py && node web/tests/e2e.cjs
// Playwright가 필요하다(npm i playwright). 한글 파일 이름을 보려면 LANG=C.UTF-8.
const { chromium } = require("playwright");
const http = require("http");
const fs = require("fs");
const path = require("path");
const os = require("os");

const DIST = path.resolve(__dirname, "../../dist/web");
const types = { ".html": "text/html; charset=utf-8", ".mjs": "text/javascript", ".js": "text/javascript",
  ".wasm": "application/wasm", ".json": "application/json", ".zip": "application/zip", ".whl": "application/zip" };

function serve(root) {
  return new Promise((resolve) => {
    const srv = http.createServer((req, res) => {
      const p = path.join(root, decodeURIComponent(new URL(req.url, "http://x").pathname).replace(/\/$/, "/index.html"));
      if (!p.startsWith(root) || !fs.existsSync(p)) { res.writeHead(404); return res.end(); }
      res.writeHead(200, { "content-type": types[path.extname(p)] || "application/octet-stream" });
      fs.createReadStream(p).pipe(res);
    }).listen(0, "127.0.0.1", () => resolve(srv));
  });
}

const letter = { "hwpx-school": 1, 킷: "가정통신문", 서식: "가정통신문", 파일이름: "현장체험학습 안내",
  값: { 제목: "2학년 현장체험학습 안내", 학교명: "○○중학교", 발행일: "2026. 12. 7.", 본문: "학부모님께\n안내드립니다." } };
const violence = { "hwpx-school": 1, 문서: [
  { 킷: "학교폭력", 서식: "사안접수보고서", 파일이름: "사안접수 보고서", 값: { 사안번호: "2026-01" },
    명단: { 관련학생: [{ 학번: "20101", 성명: "학생A" }, { 학번: "20302", 성명: "학생B" }] } },
  { 킷: "학교폭력", 서식: "자체해결동의서", 값: {} }] };

function check(cond, msg) {
  if (!cond) throw new Error("실패: " + msg);
  console.log("통과:", msg);
}

async function site() {
  const srv = await serve(path.join(DIST, "site"));
  const browser = await chromium.launch();
  try {
    const page = await browser.newPage({ acceptDownloads: true });
    await page.goto(`http://127.0.0.1:${srv.address().port}/`);
    await page.click("summary");
    await page.fill("#text", "요약\n```json\n" + JSON.stringify(letter, null, 2) + "\n```\n끝");
    const [d] = await Promise.all([page.waitForEvent("download", { timeout: 120000 }), page.click("#go2")]);
    const out = path.join(os.tmpdir(), "e2e-site.hwpx");
    await d.saveAs(out);
    check(fs.readFileSync(out).subarray(0, 2).toString() === "PK", "변환 페이지가 .hwpx를 내려받게 한다");
    await page.waitForFunction(() => document.querySelector("#say").className === "ok");
    check((await page.textContent("#say")).includes("1개"), "변환 페이지가 선생님 말로 결과를 알린다");

    // 우리 학교 양식 등록 → 저장 → 새로 고쳐도 남음 → 그 양식으로 만들어짐
    await page.waitForFunction(() => document.querySelectorAll("#which option").length > 5);
    await page.selectOption("#which", "학교폭력\t사안접수보고서");
    await page.setInputFiles("#file", path.resolve(__dirname, "../../form/kits/학교폭력/사안접수보고서.hwpx"));
    await page.waitForSelector("#map:not([hidden])", { timeout: 60000 });
    const guessed = await page.$$eval("#fields select", (s) => s.filter((x) => x.value).length);
    check(guessed >= 10, `양식을 올리면 칸 자리를 짐작한다 (${guessed}칸)`);
    const [sample] = await Promise.all([page.waitForEvent("download"), page.click("#save")]);
    check(sample.suggestedFilename().startsWith("확인용"), "저장하면 확인용 파일을 내려받는다");
    await page.reload();
    await page.waitForFunction(() => document.querySelector("#saved li"), null, { timeout: 60000 });
    check((await page.textContent("#saved")).includes("사안접수보고서"), "등록한 양식이 브라우저에 남는다");
    await page.click("summary");
    await page.fill("#text", JSON.stringify({ "hwpx-school": 1, 서식: "사안접수보고서", 값: { 사안번호: "2026-09" } }));
    await Promise.all([page.waitForEvent("download", { timeout: 120000 }), page.click("#go2")]);
    await page.waitForFunction(() => document.querySelector("#say").className === "ok");
    check((await page.textContent("#say")).includes("우리 학교 양식"), "등록한 양식으로 만들었다고 알린다");
  } finally {
    await browser.close();
    srv.close();
  }
}

async function extension() {
  const ext = path.join(DIST, "extension");
  const ctx = await chromium.launchPersistentContext(fs.mkdtempSync(path.join(os.tmpdir(), "e2e-")), {
    channel: "chromium", acceptDownloads: true,
    args: [`--disable-extensions-except=${ext}`, `--load-extension=${ext}`] });
  try {
    // 진짜 Gemini 대신, 답을 조금씩 써 내려가는 가짜 화면(코드 상자 모양은 Gemini처럼 code-block > pre > code)
    const html = `<!doctype html><meta charset=utf-8><body><message-content id=m><p>답을 쓰는 중</p></message-content><script>
      const full = ${JSON.stringify(JSON.stringify(violence, null, 2))};
      const cb = document.createElement('code-block'), pre = document.createElement('pre'), code = document.createElement('code');
      pre.appendChild(code); cb.appendChild(pre); m.appendChild(cb);
      let i = 0; const t = setInterval(() => { i += 40; code.textContent = full.slice(0, i); if (i >= full.length) clearInterval(t); }, 30);
    </script>`;
    await ctx.route("https://gemini.google.com/**", (r) => r.fulfill({ contentType: "text/html; charset=utf-8", body: html }));
    const page = await ctx.newPage();
    await page.goto("https://gemini.google.com/app");
    await page.waitForSelector(".hwpx-school-btn", { timeout: 30000 });
    check(await page.locator(".hwpx-school-btn").count() === 1, "답을 다 쓴 뒤 '한/글로 받기' 단추가 하나 붙는다");
    const names = [];
    page.on("download", (d) => names.push(d.suggestedFilename()));
    await page.click(".hwpx-school-btn");
    await page.waitForFunction(() => /내려받았|못했|문제|응답/.test(document.querySelector(".hwpx-school-note")?.textContent || ""),
      null, { timeout: 120000 });
    await page.waitForTimeout(1000);
    check(names.length === 2, `문서 두 개가 내려받아진다 (${names.join(", ")})`);
    check((await page.textContent(".hwpx-school-note")).includes("비워 둔 칸"), "비워 둔 칸을 알린다");
  } finally {
    await ctx.close();
  }
}

(async () => {
  await site();
  await extension();
})().catch((e) => {
  console.error(e);
  process.exit(1);
});
