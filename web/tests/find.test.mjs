// node --test web/tests — Gemini 답 글에서 hwpx-school 내용을 찾는 일(변환 페이지·확장 공용 규칙)
import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import vm from "node:vm";
import { findPayloads } from "../src/engine/engine.mjs";

const one = { "hwpx-school": 1, 서식: "동의서", 값: { 본문: "괄호 } 와 { 따옴표 \" 도 글 안에" } };

test("코드 상자와 앞뒤 말 사이에서 찾는다", () => {
  const text = `요약입니다.\n\`\`\`json\n${JSON.stringify(one, null, 2)}\n\`\`\`\n아래 단추를 누르세요 {이건 아님}`;
  const found = findPayloads(text);
  assert.equal(found.length, 1);
  assert.deepEqual(JSON.parse(found[0]), one);
});

test("표시가 없는 JSON과 쓰다 만 JSON은 건너뛴다", () => {
  assert.equal(findPayloads('{"a": 1}').length, 0);
  assert.equal(findPayloads(JSON.stringify(one).slice(0, -3)).length, 0);
});

test("여러 덩어리를 모두 찾는다", () => {
  assert.equal(findPayloads(JSON.stringify(one) + "\n그리고\n" + JSON.stringify(one)).length, 2);
});

test("확장의 content.js도 같은 규칙으로 찾는다", () => {
  // content.js는 모듈이 아니라서 같은 함수를 따로 갖는다 — 둘이 어긋나지 않는지 본다.
  const src = fs.readFileSync(new URL("../src/extension/content.js", import.meta.url), "utf8");
  const body = src.slice(src.indexOf("function payloads"), src.indexOf("function ask"));
  const payloads = vm.runInNewContext(`const MARK = "hwpx-school"; ${body}; payloads`);
  for (const t of [JSON.stringify(one), "x" + JSON.stringify(one) + "{y}", '{"a":1}']) {
    assert.equal(JSON.stringify(payloads(t)), JSON.stringify(findPayloads(t)));
  }
});
