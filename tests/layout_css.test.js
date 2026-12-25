// index.html 의 화면 틀 규칙 가운데 지우면 휴대폰 화면이 깨지는 것
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

const css = fs.readFileSync(path.join(__dirname, '..', 'index.html'), 'utf8');
const rule = (sel) => [...css.matchAll(new RegExp('(?:^|})\\s*' + sel.replace(/[.#]/g, '\\$&') + '\\{([^}]*)\\}', 'gm'))].map((m) => m[1]).join(';');

test('정렬 고르기 칸(.sel)은 숨김 글자(.sr)의 기준 칸이에요 (없으면 칩이 길 때 문서가 옆으로 넓어져 아래 메뉴가 화면 밖으로 나가요)', () => {
  assert.match(rule('.sr'), /position:absolute/);
  assert.match(rule('.sel'), /position:relative/);
});
