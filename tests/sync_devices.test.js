// 서버 한 행 + 여러 기기·탭을 가상 시계로 돌려, 어떤 순서로 눌러도 저장·취소를 잃지 않는지 봐요 (static/v2_state.js 를 그대로 실행)
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const root = f => path.join(__dirname, '..', f);
const TRACKER = fs.readFileSync(root('static/tracker_core.js'), 'utf8'), SRC = fs.readFileSync(root('static/v2_state.js'), 'utf8');
const RTT = 300, TOKEN = 'sb-x-auth-token', SESSION = { user: { id: 'u1', user_metadata: {} } };
const copy = v => JSON.parse(JSON.stringify(v));

function world(ids = []) {
  const w = { now: Date.parse('2026-12-25T03:00:00Z'), timers: [], row: { ids: [...ids], tracked: [] }, n: 0 };
  w.later = (f, ms, tab) => { const t = { at: w.now + (ms || 0), n: ++w.n, f, tab }; w.timers.push(t); return t; };
  w.cancel = t => { w.timers = w.timers.filter(x => x !== t); };
  w.run = async ms => {
    const end = w.now + ms;
    for (;;) {
      await new Promise(setImmediate);  // 밀린 약속(Promise)부터 끝내요
      const next = w.timers.filter(t => t.at <= end).sort((a, b) => a.at - b.at || a.n - b.n)[0];
      if (!next) break;
      w.cancel(next); w.now = next.at; next.f();
    }
    w.now = end;
  };
  return w;
}

// 브라우저 하나: 탭들이 localStorage 를 같이 써요
function browser(w, { signedIn = true } = {}) {
  const b = { store: signedIn ? { [TOKEN]: '{}' } : {}, tabs: [], online: true, confirm: true, asked: 0, uploads: 0 };
  b.open = ({ authDown = false } = {}) => {
    const on = {}, tab = { fire: (name, e) => (on[name] || []).forEach(f => f(e)) };
    const listen = (name, f) => { (on[name] = on[name] || []).push(f); };
    const put = (k, v) => {
      if (b.store[k] === v) return;
      if (v === undefined) delete b.store[k]; else b.store[k] = v;
      b.tabs.filter(t => t !== tab).forEach(t => w.later(() => t.fire('storage', { key: k }), 1, t));
    };
    const ask = act => new Promise(done => w.later(() => {
      const reply = b.online ? act() : { data: null, error: { message: 'offline' } };
      w.later(() => done(reply), RTT / 2, tab);
    }, RTT / 2, tab));
    const SB = {
      auth: { storageKey: TOKEN, onAuthStateChange: cb => { tab.auth = cb; }, signOut: async () => { put(TOKEN); tab.auth('SIGNED_OUT', null); return { error: null }; } },
      from: () => ({
        select: () => ({ eq: () => ({ maybeSingle: () => ask(() => ({ data: copy(w.row), error: null })) }) }),
        upsert: row => { const { ids, tracked } = copy(row); b.uploads++; return ask(() => { w.row = { ids, tracked }; return { error: null }; }); },
      }),
    };
    const repeat = (f, ms) => w.later(() => { f(); repeat(f, ms); }, ms, tab);
    const page = {
      supabase: { createClient: () => SB }, console: { warn() {} }, alert() {}, confirm: () => { b.asked++; return b.confirm; }, TextEncoder,
      get localStorage() { if (b.blocked) throw new Error('SecurityError'); return { getItem: k => b.store[k] ?? null, setItem: (k, v) => { if (b.full) throw new Error('QuotaExceededError'); put(k, v); }, removeItem: k => put(k) }; },
      document: { hidden: false, addEventListener: listen }, addEventListener: listen,
      setTimeout: (f, ms) => w.later(f, ms, tab), clearTimeout: t => w.cancel(t), setInterval: repeat,
      Date: class extends Date { constructor(...a) { if (a.length) super(...a); else super(w.now); } static now() { return w.now; } },
      navigator: { userAgent: 'node' }, location: { origin: 'x', pathname: '/', href: 'x', reload() {} },
    };
    page.window = page;
    vm.runInContext(TRACKER + SRC + '\n;this.app = { saved, persistSaved, trackAdd, trackSubmit, cards: () => tracked };', vm.createContext(page));
    const app = page.app;
    tab.add = id => { app.saved.add(id); app.persistSaved(id); };
    tab.drop = id => { app.saved.delete(id); app.persistSaved(id); };
    tab.track = id => app.trackAdd('contest', { id, title: id });
    tab.submit = id => app.trackSubmit(id);
    tab.ids = () => [...app.saved].sort().join(' ');
    tab.cards = () => app.cards().filter(c => !c.deleted).map(c => c.id + (c.submittedAt ? '제출' : '')).sort().join(' ');
    tab.logout = () => tab.fire('click', { target: { closest: () => ({ dataset: { auth: 'logout' } }) } });
    tab.close = () => { w.timers = w.timers.filter(t => t.tab !== tab); b.tabs = b.tabs.filter(t => t !== tab); };
    b.tabs.push(tab);
    tab.auth('INITIAL_SESSION', b.store[TOKEN] && !authDown ? SESSION : null);
    return tab;
  };
  return b;
}

// 1분 뒤: 열린 탭, 계정, 새로 로그인한 기기가 모두 같은 목록이어야 해요
async function settled(w, want, ...tabs) {
  await w.run(60000);
  tabs.forEach(t => assert.equal(t.ids(), want));
  assert.equal([...w.row.ids].sort().join(' '), want);
  const fresh = browser(w).open(); await w.run(2000);
  assert.equal(fresh.ids(), want);
}

async function twoDevices() {
  const w = world(['O']), A = browser(w), B = browser(w), a = A.open(), b = B.open();
  await w.run(15000);
  return { w, A, B, a, b };
}

test('두 기기에서 3초 간격으로 저장해도 둘 다 남아요', async () => {
  const { w, a, b } = await twoDevices();
  a.add('X'); await w.run(3000); b.add('Y');
  await settled(w, 'O X Y', a, b);
});

test('한 기기가 저장하고 곧 다른 기기가 취소해도 둘 다 반영돼요', async () => {
  const { w, a, b } = await twoDevices();
  a.add('X'); await w.run(3000); b.drop('O');
  await settled(w, 'X', a, b);
});

test('한 기기에서 취소한 항목이 다른 기기의 저장으로 되살아나지 않아요', async () => {
  const { w, a, b } = await twoDevices();
  a.drop('O'); await w.run(3000); b.add('Y');
  await settled(w, 'Y', a, b);
});

test('끊긴 기기에서 저장하는 동안 다른 기기가 저장한 것도 남아요', async () => {
  const { w, A, a, b } = await twoDevices();
  A.online = false; a.add('X'); await w.run(5000); b.add('Y'); await w.run(60000); A.online = true;
  await w.run(300000);  // 다시 올리기는 길면 5분 뒤예요
  await settled(w, 'O X Y', a, b);
});

test('끊긴 기기에서 취소하는 동안 다른 기기가 저장한 것도 남아요', async () => {
  const { w, A, a, b } = await twoDevices();
  A.online = false; a.drop('O'); await w.run(5000); b.add('Y'); await w.run(60000); A.online = true;
  await w.run(300000);
  await settled(w, 'Y', a, b);
});

for (const [when, ms] of [['바로', 0], ['0.2초 뒤', 200], ['0.4초 뒤', 400]]) {
  test(`저장하고 ${when} 새로고침해도 남아요`, async () => {
    const w = world(['O']), B = browser(w), tab = B.open(); await w.run(15000);
    tab.add('X'); await w.run(ms); tab.close();
    await settled(w, 'O X', B.open());
  });
}

test('끊긴 채 저장하고 취소한 뒤 닫았다가 열어도 그대로 이어져요', async () => {
  const w = world(['O', 'P']), B = browser(w), tab = B.open(); await w.run(15000);
  B.online = false; tab.add('X'); tab.drop('O'); await w.run(5000); tab.close();
  w.row = { ids: ['O', 'P', 'PHONE'], tracked: [] };  // 그사이 다른 기기에서 저장
  B.online = true;
  await settled(w, 'P PHONE X', B.open());
});

test('열자마자(계정 목록을 받기 전) 취소해도 취소가 남아요', async () => {
  const w = world(['O', 'P']), B = browser(w); B.open(); await w.run(15000); B.tabs[0].close();
  const tab = B.open(); tab.drop('O');
  await settled(w, 'P', tab);
});

test('비로그인 때 모은 목록을 올리기 전에 닫아도 다음에 올라가요', async () => {
  const w = world(['O']), B = browser(w, { signedIn: false }), guest = B.open();
  guest.add('A'); await w.run(1000); guest.close();
  B.store[TOKEN] = '{}'; const first = B.open(); await w.run(RTT + 50); first.close();  // 계정 목록을 받자마자 닫음
  await settled(w, 'A O', B.open());
});

test('로그인한 두 탭에서 번갈아 눌러도 잃지 않아요', async () => {
  const w = world(['O']), B = browser(w), a = B.open(), b = B.open(); await w.run(15000);
  a.add('X'); await w.run(100); b.add('Y'); await w.run(100); a.drop('O');
  await settled(w, 'X Y', a, b);
});

test('새 탭을 여는 사이 저장하고 곧 취소해도, 새 탭이 올리던 저장 때문에 되살아나지 않아요', async () => {
  for (let save = 0; save <= 1200; save += 100) for (let gap = 50; gap <= 900; gap += 50) {
    const w = world(['O']), B = browser(w), a = B.open(); await w.run(5000);
    a.add('X'); await w.run(save); const b = B.open(); await w.run(gap); a.drop('X'); await w.run(60000);
    assert.equal([a.ids(), b.ids(), w.row.ids.join(' ')].join('|'), 'O|O|O', `저장 ${save}ms 뒤 새 탭, 그 ${gap}ms 뒤 취소`);
  }
});

test('누른 것이 없는 기기는 다른 탭이 새 목록을 받아 오는 사이에 열려도 올리지 않아요', async () => {
  // 괜히 올리면 그 순간 다른 기기가 바꾼 것을 덮어요
  for (let gap = 0; gap <= 600; gap += 50) {
    const { w, B, a } = await twoDevices(); a.add('X');
    await w.run(4800 + gap); B.open(); await w.run(30000);  // 원래 탭이 10초마다 받아 오는 때(20초)와 겹치게
    assert.equal(B.uploads, 0, `${gap}ms`);
  }
});

test('비로그인 두 탭에서 저장·취소·도전 기록이 서로를 덮지 않아요', async () => {
  const w = world(), B = browser(w, { signedIn: false }), a = B.open(), b = B.open(); await w.run(1000);
  a.add('O'); a.track('c1'); await w.run(1000);
  b.add('X'); b.submit('c1'); await w.run(1000);
  a.drop('O'); a.track('c2'); await w.run(1000);
  for (const t of [a, b, B.open()]) { assert.equal(t.ids(), 'X'); assert.equal(t.cards(), 'c1제출 c2'); }
  assert.equal(B.store['cnh-saved'], '["X"]');  // 비로그인 목록의 저장 모양은 예전 그대로
});

test('다른 탭에서 로그아웃하면 이 탭 목록도 비고, 계정에 있던 목록은 지워지지 않아요', async () => {
  const w = world(['O', 'P']), B = browser(w), a = B.open(), b = B.open(); await w.run(15000);
  a.logout(); await w.run(5000); b.auth('SIGNED_OUT', null); await w.run(60000);
  assert.equal(a.ids() + b.ids(), '');
  assert.equal(B.store['cnh-saved'], undefined);
  assert.deepEqual(w.row.ids, ['O', 'P']);
});

test('쓰는 중에 사이트 데이터를 지워도 계정에 있던 목록은 지워지지 않아요', async () => {
  const w = world(['O', 'P']), B = browser(w), tab = B.open(); await w.run(15000);
  Object.keys(B.store).forEach(k => delete B.store[k]); tab.fire('storage', { key: null }); await w.run(60000);
  assert.deepEqual(w.row.ids, ['O', 'P']);
});

test('인증 서버가 안 돼 로그인 확인을 못 해도 이 기기 목록을 지우지 않고, 연결되면 올려요', async () => {
  const w = world(['O']), B = browser(w), first = B.open(); await w.run(15000);
  B.online = false; first.add('X'); first.track('c1'); await w.run(1000); first.close();
  const tab = B.open({ authDown: true }); await w.run(60000);
  assert.equal(tab.ids(), 'O X'); assert.equal(tab.cards(), 'c1');
  tab.add('Y'); await w.run(1000);
  B.online = true; tab.auth('TOKEN_REFRESHED', SESSION);
  await settled(w, 'O X Y', tab);
  assert.equal(tab.cards(), 'c1');
});

test('못 올린 변경이 있을 때 로그아웃하면 먼저 물어보고, 취소하면 그대로 둬요', async () => {
  const w = world(['O']), B = browser(w), tab = B.open(); await w.run(15000);
  B.online = false; tab.add('X'); B.confirm = false; tab.logout(); await w.run(5000);
  assert.equal(tab.ids(), 'O X'); assert.ok(B.store[TOKEN]);
  B.confirm = true; tab.logout(); await w.run(5000);
  assert.equal(tab.ids(), ''); assert.equal(B.store['cnh-saved'], undefined);
});

for (const [what, change] of [['저장', t => t.add('X')], ['도전', t => t.track('c1')]]) {
  test(`끊긴 채 ${what}한 것은 다른 탭에서나 새로고침한 뒤에 로그아웃해도 먼저 물어봐요`, async () => {
    const w = world(['O']), B = browser(w), a = B.open(), b = B.open(); await w.run(15000);
    B.online = false; B.confirm = false; change(a); await w.run(5000);
    const kept = a.ids() + '/' + a.cards();
    b.logout(); await w.run(5000);
    assert.equal(B.asked, 1); assert.equal(b.ids() + '/' + b.cards(), kept);
    a.close(); b.close(); const c = B.open(); await w.run(2000); c.logout(); await w.run(5000);
    assert.equal(B.asked, 2); assert.equal(c.ids() + '/' + c.cards(), kept); assert.ok(B.store[TOKEN]);
  });
}

test('저장하자마자 닫고 다시 열어 바로 로그아웃해도 계정에 올라가고, 묻지 않아요', async () => {
  const w = world(['O']), B = browser(w), a = B.open(); await w.run(15000);
  a.add('X'); await w.run(200); a.close();
  const b = B.open(); b.logout(); await w.run(10000);
  assert.deepEqual([...w.row.ids].sort(), ['O', 'X']); assert.equal(b.ids(), ''); assert.equal(B.asked, 0);
});

test('브라우저가 저장소를 막아도 멈추지 않고, 보는 동안은 저장돼요', async () => {
  const w = world(), B = browser(w, { signedIn: false }); B.blocked = true;
  const tab = B.open(); tab.add('X'); tab.track('c1'); await w.run(1000);
  tab.fire('visibilitychange');  // 다른 탭에 갔다 와도
  assert.equal(tab.ids(), 'X'); assert.equal(tab.cards(), 'c1');
});

test('저장 공간이 꽉 차 이 브라우저에 못 적어도, 다른 탭에 갔다 올 때 방금 누른 것이 사라지지 않고 계정에 올라가요', async () => {
  const w = world(['O']), B = browser(w), tab = B.open(); await w.run(15000);
  B.full = true; tab.add('X'); tab.drop('O'); tab.track('c1');
  await w.run(100); tab.fire('visibilitychange');
  assert.equal(tab.ids(), 'X'); assert.equal(tab.cards(), 'c1');
  await settled(w, 'X', tab);
});

test('계정 목록에 표시가 붙은 글자(+id)가 섞여 있어도 취소한 항목이 되살아나지 않아요', async () => {
  const w = world(['O', '+X', '-O']), B = browser(w), tab = B.open(); await w.run(15000);
  assert.equal(tab.ids(), 'O');
  tab.add('X'); await w.run(15000); tab.drop('X'); await w.run(15000); tab.close();
  await settled(w, 'O', B.open());
});

test('다 올리고 나면 이 브라우저 사본에 표시가 남지 않아요', async () => {
  const w = world(['O']), B = browser(w), tab = B.open(); await w.run(15000);
  tab.add('X'); await w.run(15000);
  assert.equal(B.store['cnh-saved'], '["O","X"]');
});

test('이 브라우저에 남기는 항목은 모두 개인정보처리방침 9항 표에 있어요', () => {
  const listed = new Set([...fs.readFileSync(root('privacy.html'), 'utf8').matchAll(/<code>(cnh-[\w-]+)<\/code>/g)].map(m => m[1]));
  const used = new Set();
  for (const f of ['v2_boot.js', 'v2_core.js', 'v2_main.js', 'v2_pages.js', 'v2_state.js', 'v2_exams.js', 'redirect.js'])
    for (const m of fs.readFileSync(root('static/' + f), 'utf8').matchAll(/(?:(?:get|set)Item\(|(?:read|store)List\(|_KEY = |readJSON\(LS, )'(cnh-[\w-]+)'/g)) used.add(m[1]);
  assert.ok(used.size >= 7, [...used].join());
  assert.deepEqual([...used].filter(k => !listed.has(k)), []);
});

test('조작한 링크로 로그인이 풀리지 않게 주소의 로그인 결과(#access_token·error)를 읽지 않아요', () => {
  assert.match(SRC, /detectSessionInUrl: false/);
  // 2.45.4 는 이 값을 꺼도 구글에서 돌아온 ?code= 는 처리해요. 새 판은 그것까지 끄니, 올릴 때는 구글 로그인부터 확인하세요
  assert.match(fs.readFileSync(root('static/vendor/supabase.js'), 'utf8'), /2\.45\.4/);
});
