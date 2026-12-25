/* 공용 스크립트(북마크·로그인·진행 카드). 예전 사이트(old.html, 2026-11-25 삭제)에서 옮겨 온 것으로, 이제 이 파일이 원본이에요. tests/sync_guard.test.js, sync_devices.test.js로 확인 */
/* ---------- 공용 북마크: 두 화면이 같은 목록을 쓰고, 로그인한 사람은 기기 사이에서도 동기화돼요 ---------- */
const saved = new Set();
const savedListeners = [];
let savedUid = null, savedWriteT = null, savedWriting = false, savedAgain = false, savedRetryMs = 0;
// savedPulled: 로그인 후 첫 불러오기 전엔 저장 금지(다른 기기 기록 보호) / savedDirty: 올릴 변경이 남아 있음
let savedPulled = false, savedDirty = false, savedGen = 0;  // savedGen: 이 탭에서 바꾼 횟수
// 이 브라우저의 북마크·진행 카드가 어느 계정의 사본인지 (비로그인 때 모은 목록이면 없음)
const SYNC_UID_KEY = 'cnh-saved-uid';
const syncedUid = () => { try { return localStorage.getItem(SYNC_UID_KEY); } catch(e){ return null; } };
const readList = k => { try { const v = JSON.parse(localStorage.getItem(k)); return Array.isArray(v) ? v : null; } catch(e){ return null; } };
const unstored = new Set();  // 저장 공간이 막히거나 꽉 차서 못 적은 목록: 이때는 이 탭이 들고 있는 것이 더 새 것이에요
function storeList(k, list){ try { localStorage.setItem(k, JSON.stringify(list)); unstored.delete(k); } catch(e){ unstored.add(k); } }
// savedPend: 계정에 아직 못 올린 추가('+')·취소('-'). 닫았다 열어도 잃지 않게 cnh-saved 끝에 '+id', '-id' 로 함께 적어요 (id 는 늘 영숫자로 시작해요)
// 비로그인 목록에는 없어요: 처음 로그인할 때 목록 전체를 이번에 더한 것으로 봐요
const savedPend = new Map();
function loadSavedLocal(){
  saved.clear(); savedPend.clear();
  (readList('cnh-saved') || []).map(String).forEach(x => { if (/^[+-]/.test(x)) savedPend.set(x.slice(1), x[0]); else saved.add(x); });
}
function storeSavedLocal(){ storeList('cnh-saved', [...saved, ...[...savedPend].map(([id, op]) => op + id)]); }
loadSavedLocal();
/* 마이페이지 진행 카드: 북마크와 같은 경로로 저장 (이 브라우저 + 로그인 시 Supabase 같은 행의 tracked 칸) */
let tracked = readList('cnh-tracked') || [];
function storeTrackedLocal(){ storeList('cnh-tracked', tracked); }
function persistTracked(){
  savedDirty = true; savedGen++;
  storeTrackedLocal(); notifySaved();
  clearTimeout(savedWriteT); savedWriteT = setTimeout(writeSavedRemote, 300);
}
const kstToday = () => new Date(Date.now() + 9 * 3600000).toISOString().slice(0, 10);
function trackUpdate(id, patch){ const now = new Date().toISOString(); tracked = tracked.map(c => c.id === id ? { ...c, ...patch, updatedAt: now } : c); persistTracked(); }
function trackAdd(kind, item){
  const id = String(item.id);
  if (tracked.some(c => c.id === id && !c.deleted)) return;
  tracked = [...tracked.filter(c => c.id !== id), CNHTracker.makeCard(kind, item, kstToday())]; persistTracked();
}
const trackSubmit = id => trackUpdate(id, { submittedAt: kstToday() });
const trackUnsubmit = id => trackUpdate(id, { submittedAt: null });
const trackResult = (id, r) => trackUpdate(id, { result: r, resultAt: kstToday() });
const trackUndoResult = id => trackUpdate(id, { result: null, resultAt: null });
// 삭제는 표시로 남겨요: 다른 기기의 옛 사본이 합쳐질 때 되살아나지 않게
function trackRemove(id){ const now = new Date().toISOString(); tracked = tracked.map(c => c.id === id ? { id, deleted: true, updatedAt: now } : c); persistTracked(); }
function notifySaved(){ savedListeners.forEach(f => { try { f(); } catch(e){} }); }
async function writeSavedRemote(justRead){
  if (!savedUid || !savedPulled) return;
  if (savedWriting){ savedAgain = true; return; }
  clearTimeout(savedWriteT);
  savedWriting = true;
  const uid = savedUid;
  let ok = false;
  try {
    // 다른 기기가 그사이 바꿨을 수 있어요: 방금 받은 게 아니면 계정 목록부터 받아서, 그 위에 이번 변경만 얹어 올려요
    // shortcut: 받고 올리는 사이(0.3초쯤)에 다른 기기가 올리면 덮어요. 없애려면 추가·취소만 보내는 DB 함수가 필요해요
    if (justRead !== true){
      const gen = savedGen;
      const { data, error } = await SB.from('user_saved').select('ids, tracked').eq('user_id', uid).maybeSingle();
      if (error) throw new Error(error.message);
      if (uid === savedUid && applyRemote(data, gen)) notifySaved();
    }
    if (uid === savedUid && savedDirty){
      capSynced();
      const sent = new Map(savedPend), gen = savedGen;
      const { error } = await SB.from('user_saved').upsert({ user_id: uid, ids: [...saved], tracked, updated_at: new Date().toISOString() });
      if (error) throw new Error(error.message);
      if (uid === savedUid){
        sent.forEach((op, id) => { if (savedPend.get(id) === op) savedPend.delete(id); });
        storeSavedLocal();
        if (gen === savedGen) savedDirty = false; else savedAgain = true;  // 올리는 사이 또 누른 변경은 이어서 올려요
      }
    }
    ok = true; savedRetryMs = 0;
  } catch(e){ console.warn('북마크 동기화 실패:', e.message); }
  savedWriting = false;
  if (savedAgain){ savedAgain = false; writeSavedRemote(); }
  // 네트워크가 잠깐 끊겨 실패하면 10초, 20초 ... 최대 5분 뒤 다시 올려요 (안 그러면 다음 저장 전까지 이 탭은 올리지도 받지도 않아요)
  else if (!ok && savedUid){ savedRetryMs = Math.min((savedRetryMs || 5000) * 2, 300000); savedWriteT = setTimeout(writeSavedRemote, savedRetryMs); }
}
// 받은 계정 목록이 기준이고, 이 브라우저가 아직 못 올린 추가·취소만 그 위에 얹어요 (다른 기기에서 취소한 항목은 되살아나지 않아요)
// 진행 카드는 같은 공고면 더 나중에 바꾼 쪽(같으면 더 진행된 쪽)을 남겨요. gen: 읽기 시작할 때의 savedGen. 화면을 다시 그려야 하면 true
function applyRemote(data, gen){
  // '+id' 처럼 표시가 붙은 글자는 버려요: 표시를 모르는 예전 화면이 섞어 올렸을 수 있고, 그대로 두면 취소한 항목이 계속 되살아나요
  const ids = new Set(data && Array.isArray(data.ids) ? data.ids.filter(id => !/^[+-]/.test(id)) : []), cards = data && Array.isArray(data.tracked) ? data.tracked : [];
  const before = [...saved].join('\n'), beforeTracked = tracked;
  saved.clear(); ids.forEach(id => saved.add(id));
  savedPend.forEach((op, id) => { if (op === '+') saved.add(id); else saved.delete(id); });
  const merged = CNHTracker.mergeTracked(tracked, cards);
  if (!CNHTracker.sameTracked(merged, tracked)){ tracked = merged; storeTrackedLocal(); }
  // 합친 결과가 계정과 다르면 올릴 것이 남은 거예요. 읽는 사이에 누른 변경은 같아 보여도 올려요: 다른 탭이 그 전 목록을 올리는 중일 수 있어요
  savedDirty = (gen !== savedGen && savedPend.size > 0) || saved.size !== ids.size || [...saved].some(id => !ids.has(id)) || !CNHTracker.sameTracked(tracked, cards);
  if (!savedDirty) savedPend.clear();
  storeSavedLocal();
  return tracked !== beforeTracked || [...saved].join('\n') !== before;
}
// DB 상한(supabase/schema.sql)을 넘으면 저장이 통째로 거절돼요: 이 브라우저 사본째로 잘라 두어야 불러오기 때 또 올리지 않아요
function capSynced(){
  const t = CNHTracker.capTracked(tracked, kstToday()), ids = CNHTracker.capIds([...saved]);
  if (t === tracked && ids.length === saved.size) return;
  console.warn(`저장 상한을 넘어 진행 카드 ${tracked.length - t.length}개, 북마크 ${saved.size - ids.length}개를 정리했어요`);
  if (t !== tracked){ tracked = t; storeTrackedLocal(); }
  if (ids.length !== saved.size){ saved.clear(); ids.forEach(id => saved.add(id)); storeSavedLocal(); }
  notifySaved();
}
function persistSaved(id){
  if (syncedUid()) savedPend.set(id, saved.has(id) ? '+' : '-');
  savedDirty = true; savedGen++;
  storeSavedLocal(); notifySaved();
  clearTimeout(savedWriteT); savedWriteT = setTimeout(writeSavedRemote, 300);
}
/* 구글 로그인(Supabase): 로그인하면 북마크가 계정에 저장돼 다른 기기에서도 보여요. 비로그인은 이 브라우저에만 저장 */
const SB = window.supabase ? window.supabase.createClient(
  'https://eazksxmhtypedxaycrcg.supabase.co',
  'sb_publishable_UJokd3NMOFJcfWjNjNSXPg_urs5q3kN',  // 공개용 키: 실제 보안은 DB의 RLS(본인 행만 접근)가 맡아요
  // pkce: 로그인 결과를 ?code= 로 받아요. 기본값(#access_token)은 #탭 라우터가 먼저 지워 버려요
  // detectSessionInUrl: 켜 두면 #access_token=1 같은 글자를 붙인 링크만 열어도 로그인이 풀려요.
  // 지금 쓰는 supabase-js 2.45.4 는 꺼도 ?code= 를 처리하지만, 새 판은 그것까지 꺼서 로그인이 안 돼요 (올릴 때 다시 확인)
  { auth: { flowType: 'pkce', detectSessionInUrl: false } }
) : null;
let authUser = null;
const loginKept = () => { try { return !!localStorage.getItem(SB.auth.storageKey); } catch(e){ return false; } };
async function pullSavedRemote(){
  const uid = savedUid;
  if (!uid) return;
  if (savedPulled && (savedWriting || savedDirty)) return;  // 올릴 변경이 먼저: 옛 사본으로 덮지 않게
  const gen = savedGen;
  const { data, error } = await SB.from('user_saved').select('ids, tracked').eq('user_id', uid).maybeSingle();
  if (uid !== savedUid) return;  // 기다리는 사이 로그아웃·계정 전환: 옛 계정 목록을 다시 쓰지 않게
  if (error){ console.warn('북마크 불러오기 실패:', error.message); return; }
  const firstPull = !savedPulled;
  if (!firstPull && (savedWriting || savedDirty || gen !== savedGen)) return;  // 기다리는 사이 누른 변경이 먼저(이미 올렸어도 이 응답은 옛 것)
  savedPulled = true;
  const owner = syncedUid();
  if (firstPull && owner !== uid){
    if (owner){ saved.clear(); savedPend.clear(); tracked = []; storeTrackedLocal(); }  // 다른 계정의 사본은 섞지 않아요
    saved.forEach(id => savedPend.set(id, '+'));  // 비로그인 때 모은 목록은 계정에 합쳐요
    try { localStorage.setItem(SYNC_UID_KEY, uid); } catch(e){}
  }
  const changed = applyRemote(data, gen);
  if (savedDirty) writeSavedRemote(true);
  // 바뀐 게 없으면 다시 그리지 않아요: 주기 불러오기마다 열어 둔 메뉴·스크롤이 초기화되지 않게
  if (firstPull || changed) notifySaved();
}
if (SB){
  SB.auth.onAuthStateChange((event, session) => {
    const u = session ? session.user : null;
    const prev = authUser;
    const changed = (u && u.id) !== (prev && prev.id);
    authUser = u; savedUid = u ? u.id : null;
    if (changed) savedPulled = false;
    // 로그아웃했거나, 계정 사본이 남은 채 로그인이 풀려 있으면(공용 PC·세션 만료) 이 브라우저에서 지워요
    // 로그인 정보가 브라우저에 남아 있으면 풀린 게 아니라 인증 서버에 못 닿은 거라, 지우지 않고 연결되면 이어서 올려요
    if (!u && !loginKept() && (prev || syncedUid())) clearAccountLocal();
    else if (changed) notifySaved();
    if (changed && u) setTimeout(pullSavedRemote, 0);  // 콜백 안에서 바로 DB 호출하면 막힐 수 있어 다음 틱으로
  });
  // 다른 기기에서 바꾼 북마크는 이 탭으로 돌아올 때 가져와요
  // 못 올린 변경이 남아 있으면 불러오기보다 먼저 올려요 (불러오기는 그동안 건너뛰어져요)
  document.addEventListener('visibilitychange', () => { if (!document.hidden) { reloadLocal(); savedDirty && savedPulled ? writeSavedRemote() : pullSavedRemote(); } });
  // 화면을 켜 둔 채로도 다른 기기의 변경이 들어오게 10초마다 확인해요
  // shortcut: 주기 확인이라 최대 10초 늦어요. 즉시 반영이 필요하거나 사용자가 늘면 Supabase Realtime으로
  setInterval(() => { if (!document.hidden) pullSavedRemote(); }, 10000);
}
// 같은 브라우저의 다른 탭이 바꾼 목록을 받아들여요 (안 그러면 이 탭이 들고 있던 옛 목록으로 통째로 덮어써요)
function reloadLocal(){
  if (unstored.size) return;
  const before = [...saved].join('\n'), cards = readList('cnh-tracked');
  loadSavedLocal();
  const merged = cards ? CNHTracker.mergeTracked(tracked, cards) : [];
  if ([...saved].join('\n') === before && CNHTracker.sameTracked(merged, tracked)) return;
  tracked = merged; savedGen++; notifySaved();
}
addEventListener('storage', e => { if (!e.key || /^cnh-(saved|tracked)/.test(e.key)) reloadLocal(); });
addEventListener('pageshow', e => { if (e.persisted) reloadLocal(); });
// 계정 사본은 서버에 남아서 다시 로그인하면 돌아와요
function clearAccountLocal(){
  clearTimeout(savedWriteT);
  saved.clear(); savedPend.clear(); tracked = []; savedDirty = false; savedAgain = false; savedRetryMs = 0;
  ['cnh-saved', 'cnh-tracked', SYNC_UID_KEY].forEach(k => { try { localStorage.removeItem(k); } catch(e){} });
  notifySaved();
}
// 수집한 글자에 섞여 온 이모지도 여기서 빼요 (사이트 이모지 금지 규칙: 모든 데이터 글자가 이 함수를 거쳐요)
const esc = t => String(t || '').replace(/\p{Extended_Pictographic}|\p{Emoji_Modifier}|\p{Regional_Indicator}|[\uFE0F\u20E3\u200D]/gu, '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
function authBoxHtml(){
  if (!SB) return '';
  if (authUser){
    const m = authUser.user_metadata || {};
    return `<div class="cnh-auth"><span><b>${esc(m.full_name || m.name || authUser.email)}</b> 계정에 저장 중이에요</span><button type="button" data-auth="logout">로그아웃</button></div>`;
  }
  return `<div class="cnh-auth"><span>구글로 로그인하면 다른 기기에서도 북마크가 보여요</span><button type="button" data-auth="login">구글 로그인</button></div>`;
}
document.addEventListener('click', async e => {
  const b = e.target.closest('[data-auth]');
  if (!b || !SB) return;
  if (b.dataset.auth === 'delete'){
    if (!confirm('계정을 삭제할까요?\n계정 정보와 이 계정에 저장한 목록·진행 기록, 이 브라우저의 저장 목록이 지워지고 되돌릴 수 없어요.')) return;
    clearTimeout(savedWriteT);
    const { error } = await SB.rpc('delete_my_account');  // DB 함수: 로그인한 본인 계정만 지움 (supabase/schema.sql)
    if (error){ alert('계정을 삭제하지 못했어요. 잠시 후 다시 시도하거나 axisnode0000@gmail.com 으로 알려 주세요.'); return; }
    savedUid = null;
    clearAccountLocal();
    try { localStorage.removeItem(SB.auth.storageKey); } catch(e){}
    alert('계정을 삭제했어요.');
    location.reload();
    return;
  }
  if (b.dataset.auth === 'logout'){
    // 이 기기만 로그아웃해요(전체 로그아웃은 다른 기기 세션까지 지움). 서버 세션이 이미 없으면
    // supabase-js 2.45.4는 에러만 돌려주고 기기 세션을 남기므로 직접 지우고 새로 그려요
    // 로그아웃하면 이 브라우저 사본을 지우므로, 아직 안 올린 변경(저장 직후 300ms 안 등)을 먼저 계정에 올려요
    // 새로고침하기 전이나 다른 탭에서 바꾼 것은 이 탭이 몰라요: 바꾼 게 없어 보여도 늘 계정과 한 번 맞춰 보고, 못 맞추면 물어봐요
    if (savedUid && !savedPulled) await pullSavedRemote();
    for (let i = 0; savedWriting && i < 60; i++) await new Promise(r => setTimeout(r, 50));
    if (savedUid) savedDirty = true;
    if (savedDirty && savedPulled){ clearTimeout(savedWriteT); await writeSavedRemote(); }
    if (savedDirty && !confirm('연결이 안 돼 계정에 다 올라갔는지 확인하지 못했어요. 지금 로그아웃하면 아직 올리지 못한 변경은 사라져요. 그래도 로그아웃할까요?')) return;
    const { error } = await SB.auth.signOut({ scope: 'local' });
    if (error){ clearAccountLocal(); try { localStorage.removeItem(SB.auth.storageKey); } catch(e){} location.reload(); }
    return;
  }
  // 카카오톡 등 인앱 브라우저는 구글이 로그인을 막아요 → 외부 브라우저로 열기
  if (/KAKAOTALK/i.test(navigator.userAgent)){ location.href = 'kakaotalk://web/openExternal?url=' + encodeURIComponent(location.href); return; }
  if (/; wv\)|FBAN|FBAV|Instagram|NAVER\(inapp|Line\//i.test(navigator.userAgent)){
    alert('이 앱 안의 브라우저에서는 구글 로그인이 안 돼요. 메뉴에서 "다른 브라우저로 열기"를 눌러 주세요.'); return;
  }
  if (!ageConfirmed()){ openAgeGate(); return; }
  await googleLogin();
});
const googleLogin = () => SB.auth.signInWithOAuth({ provider: 'google', options: { redirectTo: location.origin + location.pathname } });
/* 로그인 전 출생연도 확인 (v2 전용): 연도는 비교만 하고 저장·전송하지 않고, 이 브라우저에 "확인함"만 남겨요 */
const AGE_KEY = 'cnh-age-ok';
function ageConfirmed(){ try { return localStorage.getItem(AGE_KEY) === '1'; } catch(e){ return false; } }
function openAgeGate(){
  const dlg = document.getElementById('age-gate');
  if (!dlg || !dlg.showModal) return;  // 모달을 못 여는 아주 옛 브라우저는 확인 없이 로그인시키지 않아요
  const sel = document.getElementById('age-year'), msg = document.getElementById('age-msg');
  const thisYear = +kstToday().slice(0, 4);
  if (!dlg.dataset.ready){
    dlg.dataset.ready = '1';
    for (let y = thisYear; y >= 1930; y--) sel.add(new Option(y + '년', y));
    dlg.querySelector('[data-age-cancel]').addEventListener('click', () => dlg.close());
    dlg.querySelector('[data-age-form]').addEventListener('submit', async e => {
      e.preventDefault();
      if (!sel.value){ msg.textContent = '출생연도를 골라 주세요.'; sel.focus(); return; }
      if (!CNHv2.loginAllowed(sel.value, thisYear)){
        msg.textContent = '로그인은 출생연도 기준 19세가 되는 해부터 쓸 수 있어요. 로그인하지 않아도 모든 정보를 보고 이 브라우저에 저장할 수 있어요.';
        return;
      }
      try { localStorage.setItem(AGE_KEY, '1'); } catch(e){}
      dlg.close();
      await googleLogin();
    });
  }
  sel.value = ''; msg.textContent = '';
  dlg.showModal();
}

