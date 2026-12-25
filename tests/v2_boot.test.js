// static/v2_boot.js: 방문 통계에 무엇이 나가는지
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

test('방문 통계로 보내는 주소에서 검색어(#search=)와 로그인 코드(?code=)를 빼요', () => {
  const page = { document: { documentElement: { dataset: {} }, createElement: () => ({}), head: { appendChild() {} } }, localStorage: { getItem: () => null, removeItem() {} }, navigator: {}, location: { hostname: 'x' }, Date };
  page.window = page;
  vm.runInContext(fs.readFileSync(path.join(__dirname, '..', 'static', 'v2_boot.js'), 'utf8'), vm.createContext(page));
  const [cmd, beforeSend] = page.vaq[0];  // 통계 스크립트가 켜질 때 가장 먼저 읽는 줄
  assert.equal(cmd, 'beforeSend');
  const sent = beforeSend({ type: 'pageview', url: 'https://civil-news-hub.vercel.app/?code=abc#search=비밀' });
  assert.equal(sent.url, 'https://civil-news-hub.vercel.app/');
  assert.equal(sent.type, 'pageview');
});
