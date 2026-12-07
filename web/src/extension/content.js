// Gemini 화면: 답 속 코드 상자에 hwpx-school 내용이 있으면 그 아래에 '한/글로 받기' 단추를 붙인다.
(() => {
  const MARK = "hwpx-school";
  const DONE = "hwpxSchool";
  let warmed = false;

  function payloads(text) {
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
          try {
            const obj = JSON.parse(s.slice(i, j + 1));
            if (obj && typeof obj === "object" && MARK in obj) {
              found.push(s.slice(i, j + 1));
              i = j;
            }
          } catch { /* JSON이 아니면 넘어간다 */ }
          break;
        }
      }
    }
    return found;
  }

  function ask(msg) {
    return chrome.runtime.sendMessage({ ...msg, to: "background" });
  }

  function save(b64, name) {
    const bin = atob(b64);
    const bytes = new Uint8Array(bin.length);
    for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
    const url = URL.createObjectURL(new Blob([bytes], { type: "application/hwp+zip" }));
    const a = Object.assign(document.createElement("a"), { href: url, download: name });
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 60_000);
  }

  function addButton(anchor, chunk) {
    const bar = document.createElement("div");
    bar.className = "hwpx-school-bar";
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "hwpx-school-btn";
    btn.textContent = "한/글로 받기";
    const note = document.createElement("div");
    note.className = "hwpx-school-note";
    note.setAttribute("role", "status");
    bar.append(btn, note);
    anchor.after(bar);

    btn.addEventListener("click", async () => {
      btn.disabled = true;
      btn.textContent = "만드는 중…";
      note.textContent = warmed ? "" : "처음 한 번은 10초쯤 걸립니다.";
      try {
        const res = await ask({ cmd: "make", text: chunk });
        const files = res?.파일 || [];
        files.forEach((f) => save(f.b64, f.이름));
        const lines = files.flatMap((f) => (f.알림 || []).map((n) => `${f.이름} — ${n}`));
        note.textContent = files.length
          ? `한/글 파일 ${files.length}개를 내려받았습니다.` + (res.ok ? "" : " " + (res.말 || "")) + (lines.length ? "\n" + lines.join("\n") : "")
          : res?.말 || "파일을 만들지 못했습니다.";
        note.dataset.kind = files.length ? "ok" : "bad";
      } catch {
        note.textContent = "확장 프로그램이 응답하지 않습니다. 이 페이지를 새로 고친 뒤 다시 눌러 주세요.";
        note.dataset.kind = "bad";
      } finally {
        warmed = true;
        btn.disabled = false;
        btn.textContent = "한/글로 받기";
      }
    });
  }

  function scan() {
    for (const pre of document.querySelectorAll("pre")) {
      const text = pre.textContent || "";
      if (!text.includes(MARK)) continue;
      const chunks = payloads(text);
      if (!chunks.length) continue; // 아직 답을 쓰는 중이면 나중에 다시 본다
      const key = chunks.join("\n").length + ":" + chunks[0].slice(0, 80);
      if (pre.dataset[DONE] === key) continue;
      pre.dataset[DONE] = key;
      const holder = pre.closest("code-block") || pre;
      holder.parentElement?.querySelectorAll(":scope > .hwpx-school-bar").forEach((b) => b.remove());
      chunks.forEach((c) => addButton(holder, c));
      if (!warmed) {
        warmed = true;
        ask({ cmd: "warm" }).catch(() => { warmed = false; });
      }
    }
  }

  let timer = null;
  new MutationObserver(() => {
    clearTimeout(timer);
    timer = setTimeout(scan, 600);
  }).observe(document.documentElement, { childList: true, subtree: true, characterData: true });
  scan();
})();
