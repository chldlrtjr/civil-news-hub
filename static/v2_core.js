/* v2 홈 계산: 일정·마감 임박·관심 분야 새 소식·화면 선택 (화면 없음, node --test 로 검증). 날짜는 모두 'YYYY-MM-DD' 문자열. */
(function () {
  const Tr = typeof module !== 'undefined' && module.exports ? require('./tracker_core.js') : window.CNHTracker;

  const daysBetween = (fromISO, toISO) => Math.round((Date.parse(toISO + 'T00:00:00Z') - Date.parse(fromISO + 'T00:00:00Z')) / 86400000);
  const ddayLabel = (date, today) => { const d = daysBetween(today, date); return d === 0 ? 'D-DAY' : 'D-' + d; };
  const dateLabel = (date) => date.slice(5, 7) + '.' + date.slice(8, 10);
  // '상시모집' 같은 글자는 문자열 비교로 미래 날짜처럼 보여서 D-NaN 이 돼요: 날짜 모양만 받아요
  const isDate = (s) => /^\d{4}-\d{2}-\d{2}$/.test(s || '');
  const upcoming = (d, today) => isDate(d) && d >= today;

  // 종류마다 다른 필드 이름을 일정 한 줄 모양으로 맞춰요
  const FIELDS = {
    contest: (x) => [x.title, x.org, x.deadline],
    job: (x) => [x.role, x.co, x.deadline],
    alba: (x) => [x.title, x.where, x.deadline_date],
  };
  function row(kind, x, date, what, today) {
    const [title, org] = FIELDS[kind](x);
    return { id: String(x.id), kind, title: title || '', org: org || '', date, what, label: what === 'result' ? dateLabel(date) : ddayLabel(date, today) };
  }
  const byDate = (a, b) => (a.date < b.date ? -1 : a.date > b.date ? 1 : a.title < b.title ? -1 : a.title > b.title ? 1 : 0);

  function scheduleItems(src, today) {
    const out = [];
    const seen = new Set();
    const pools = [['contest', src.contests || []], ['job', src.jobs || []], ['alba', src.albas || []]];
    const byId = new Map();
    for (const [, list] of pools) for (const x of list) if (!byId.has(String(x.id))) byId.set(String(x.id), x);
    // index.html 처럼 마감 연장·발표일 공개를 최신 수집 데이터로 반영한 뒤 계산 (저장은 하지 않아요)
    for (const c of Tr.visible(src.tracked || []).map((c0) => Tr.refreshFromSource(c0, byId.get(String(c0.id))))) {
      seen.add(String(c.id));
      const stage = Tr.stageOf(c, today);
      const [date, what] = stage === 'review' ? [c.resultDate, 'result'] : stage === 'todo' || stage === 'submitted' ? [c.deadline, 'deadline'] : [];
      if (upcoming(date, today)) out.push({ id: String(c.id), kind: c.kind, title: c.title || '', org: c.org || '', date, what, label: what === 'result' ? dateLabel(date) : ddayLabel(date, today) });
    }
    for (const id of src.saved || []) {
      if (seen.has(String(id))) continue;
      for (const [kind, list] of pools) {
        const x = list.find((y) => String(y.id) === String(id));
        if (!x) continue;
        const date = FIELDS[kind](x)[2];
        if (upcoming(date, today)) { out.push(row(kind, x, date, 'deadline', today)); seen.add(String(id)); }
        break;
      }
    }
    return out.sort(byDate);
  }

  function urgentFallback(src, today, n = 3) {
    const rows = [];
    for (const [kind, list] of [['contest', src.contests || []], ['job', src.jobs || []]]) {
      for (const x of list) { const date = FIELDS[kind](x)[2]; if (upcoming(date, today)) rows.push(row(kind, x, date, 'deadline', today)); }
    }
    return rows.sort(byDate).slice(0, n);
  }

  // 데이터마다 분류가 달라서 관심 분야를 세 묶음으로 골라요 (뉴스 cat · 공모전 category · 채용 grp)
  const INTEREST_GROUPS = [
    { key: 'news', title: '뉴스 분야', options: [['general', '토목 종합'], ['road', '도로·교량·철도'], ['water', '수자원·하천·항만'], ['tunnel', '터널·지반·안전'], ['smart', '스마트건설·정책']] },
    { key: 'contests', title: '공모전 종류', options: [['토목', '토목'], ['건축', '건축'], ['전북대', '전북대'], ['컴퓨터공학', '컴퓨터공학'], ['아이디어·AI', '아이디어·AI']] },
    { key: 'jobs', title: '채용 기관', options: [['public', '공기업·공공기관'], ['major', '건설·민간기업'], ['design', '설계·엔지니어링']] },
  ];
  const hasInterests = (it) => !!it && ['news', 'contests', 'jobs'].some((k) => Array.isArray(it[k]) && it[k].length > 0);

  // 날짜 내림차순, 날짜 없는 건 맨 뒤 (정렬은 안정적이라 같은 날짜는 원래 순서 유지)
  const newestFirst = (list, dateOf) => list.slice().sort((a, b) => { const x = dateOf(a), y = dateOf(b); return x === y ? 0 : !x ? 1 : !y ? -1 : x < y ? 1 : -1; });

  // 공고에는 수집 시각이 없어서 "아직 홈에 띄운 적 없는 항목"을 새 소식으로 봐요
  function freshItems(src, interests, seen, today, n = 3) {
    const it = interests || {};
    const skip = new Set(seen || []);
    const want = (k, v) => Array.isArray(it[k]) && it[k].includes(v);
    const queues = [
      (src.news || []).filter((x) => want('news', x.cat)).map((x) => ({ id: String(x.id), kind: 'news', title: x.title || '', meta: x.src || '', badge: '새 기사' })),
      newestFirst((src.contests || []).filter((x) => want('contests', x.category) && !(isDate(x.deadline) && x.deadline < today)), (x) => x.startDate || '')
        .map((x) => ({ id: String(x.id), kind: 'contest', title: x.title || '', meta: isDate(x.deadline) ? ddayLabel(x.deadline, today) : x.org || '', badge: '새 공고' })),
      newestFirst((src.jobs || []).filter((x) => want('jobs', x.grp)), (x) => Tr.startFromPeriod(x.period))
        .map((x) => ({ id: String(x.id), kind: 'job', title: x.role || '', meta: x.co || '', badge: '새 공고' })),
    ].map((q) => q.filter((x) => !skip.has(x.id)));
    const out = [];
    while (out.length < n && queues.some((q) => q.length)) for (const q of queues) if (q.length && out.length < n) out.push(q.shift());
    return out;
  }

  const rememberSeen = (seen, ids, cap = 500) => { const add = new Set(ids); return [...(seen || []).filter((x) => !add.has(x)), ...ids].slice(-cap); };

  // 저장값이 막혀 있거나 깨졌거나 형식이 다르면 기본값으로
  function readJSON(storage, key, fallback) {
    try {
      const v = JSON.parse(storage.getItem(key));
      if (v === null || typeof v !== 'object' || Array.isArray(v) !== Array.isArray(fallback)) return fallback;
      return v;
    } catch (e) { return fallback; }
  }

  // index.html isPhoneDevice() 와 같은 규칙: 태블릿은 PC, 스마트폰은 모바일, 그 밖엔 창 너비 600px 이하만 모바일
  function isPhone({ ua = '', platform = '', maxTouchPoints = 0, width = 0 }) {
    if (/iPad/i.test(ua) || (platform === 'MacIntel' && maxTouchPoints > 1)) return false;
    if (/Android/i.test(ua) && !/Mobile/i.test(ua)) return false;
    if (/iPhone|iPod/i.test(ua) || (/Android/i.test(ua) && /Mobile/i.test(ua)) || /BlackBerry|IEMobile|Opera Mini/i.test(ua)) return true;
    return width <= 600;
  }

  // PC 사이드 달력: 'YYYY-MM' 한 달을 일요일 시작 주 단위로, 그 달이 아닌 칸은 ''
  const pad = (n) => String(n).padStart(2, '0');
  const weekdayOf = (date) => '일월화수목금토'[new Date(date + 'T00:00:00Z').getUTCDay()];
  function shiftMonth(ym, delta) {
    const d = new Date(Date.UTC(+ym.slice(0, 4), +ym.slice(5, 7) - 1 + delta, 1));
    return d.getUTCFullYear() + '-' + pad(d.getUTCMonth() + 1);
  }
  function monthGrid(ym) {
    const y = +ym.slice(0, 4), m = +ym.slice(5, 7);
    const first = new Date(Date.UTC(y, m - 1, 1)).getUTCDay();
    const days = new Date(Date.UTC(y, m, 0)).getUTCDate();
    const cells = [...Array(first).fill(''), ...Array.from({ length: days }, (_, i) => ym + '-' + pad(i + 1))];
    while (cells.length % 7) cells.push('');
    const weeks = [];
    for (let i = 0; i < cells.length; i += 7) weeks.push(cells.slice(i, i + 7));
    return weeks;
  }

  // ---- 탭 목록: 지난 공고는 빼고 마감이 가까운 순. 마감이 날짜가 아니면(상시) 맨 뒤 ----
  const isOpen = (deadline, today) => !isDate(deadline) || deadline >= today;
  const ddayOf = (deadline, today) => (!isDate(deadline) ? '상시' : deadline < today ? '마감' : ddayLabel(deadline, today));
  const soonest = (dateOf) => (a, b) => {
    const x = dateOf(a), y = dateOf(b), dx = isDate(x), dy = isDate(y);
    return dx !== dy ? (dx ? -1 : 1) : !dx || x === y ? 0 : x < y ? -1 : 1;
  };
  function contestList(list, { cat = 'all', sort = 'deadline' } = {}, today) {
    const open = (list || []).filter((x) => isOpen(x.deadline, today) && (cat === 'all' || x.category === cat));
    return sort === 'new' ? newestFirst(open, (x) => x.startDate || '') : open.slice().sort(soonest((x) => x.deadline));
  }
  // 학생에게 맞는 공고: 채용 형태·제목에 신입·인턴·채용형·체험형·경력무관이 있고, 제목이 기간제·일용직·촉탁·계약직·PJT·특수직(K-water 비정규 기술직)·공무직·위촉·대체인력·'경력 N년'이 아닌 것.
  // 경력직·경력사원은 제목에 신입·인턴·채용형·체험형이 함께 있으면('[신입/경력직]') 남겨요. 채용 형태는 원래 값(career, data_adapter 가 비면 '')으로 봐서 화면용 기본값 '경력무관'은 세지 않아요
  const lvlMatch = (x, lvl) => (lvl === '전체' ? true : (x.lvl || '').includes(lvl));
  function jobList(list, { lvl = '전체', org = 'all' } = {}, today) {
    return (list || []).filter((x) => isOpen(x.deadline, today) && lvlMatch(x, lvl) && (org === 'all' || x.grp === org))
      .sort(soonest((x) => x.deadline));
  }
  const albaList = (list, today) => (list || []).filter((x) => isOpen(x.deadline_date, today)).sort(soonest((x) => x.deadline_date));
  const newsList = (list, cat = 'all') => (list || []).filter((x) => cat === 'all' || x.cat === cat);
  const countBy = (list, key) => (list || []).reduce((m, x) => { const k = key(x); m[k] = (m[k] || 0) + 1; return m; }, {});

  // 검색: 제목과 출처(기관·언론사)에서 찾아요. 공고는 지금 지원할 수 있는 것만
  function searchAll(src, q, today) {
    const needle = String(q || '').trim().toLowerCase();
    if (!needle) return null;
    const hit = (...fields) => fields.some((f) => String(f || '').toLowerCase().includes(needle));
    return {
      news: (src.news || []).filter((x) => hit(x.title, x.src)),
      contests: contestList(src.contests, {}, today).filter((x) => hit(x.title, x.org)),
      jobs: jobList(src.jobs, {}, today).filter((x) => hit(x.role, x.co)),
      albas: albaList(src.albas, today).filter((x) => hit(x.title, x.where)),
      exams: examList(src.exams, today).filter((x) => hit(x.title, x.org)),
      sw: albaList(src.sw, today).filter((x) => hit(x.title, x.kind)),
    };
  }

  // 북마크 id → 종류와 항목. Set 순서가 저장한 순서라 뒤집어서 최근 것부터
  function savedList(savedIds, src) {
    const pools = [['news', src.news], ['contest', src.contests], ['job', src.jobs], ['alba', src.albas], ['sw', src.sw]];
    const out = [];
    for (const id of [...(savedIds || [])].reverse()) {
      for (const [kind, list] of pools) {
        const item = (list || []).find((y) => String(y.id) === String(id));
        if (item) { out.push({ kind, item }); break; }
      }
    }
    return out;
  }

  // 뉴스 'N분 전'은 수집할 때 계산해 번들에 굳어 있어서, 기사 시각(iso)으로 지금 기준으로 다시 계산 (scraper.format_relative_time 과 같은 규칙)
  function relTime(iso, now) {
    const t = Date.parse(iso || '');
    if (isNaN(t)) return '';
    const sec = Math.floor((now - t) / 1000), min = Math.floor(sec / 60), hr = Math.floor(min / 60), day = Math.floor(hr / 24);
    if (sec < 0) return '방금 전';
    if (sec < 60) return sec + '초 전';
    if (min < 60) return min + '분 전';
    if (hr < 24) return hr + '시간 전';
    if (day === 1) return '어제';
    if (day < 7) return day + '일 전';
    return new Date(t + 9 * 3600000).toISOString().slice(0, 10).replace(/-/g, '.');
  }

  // 시험·공채 일정(static/v2_exams.js): 확정은 date(접수 기간이면 end 까지), 발표 전 예정은 month('YYYY-MM')만
  // 지난 일정은 숨기고 가까운 순. 예정은 그 달 어느 날일지 몰라 그 달 맨 앞에 둬요
  const isMonth = (s) => /^\d{4}-\d{2}$/.test(s || '');
  const examKey = (x) => (isDate(x.date) ? x.date : isMonth(x.month) ? x.month + '-00' : '');
  // 접수 기간 글에 마감일이 이미 적혀 있는지: 공모전 기간은 끝 날짜에 연도가 없어서('… ~ 01.08') 월·일로도 봐요
  const periodSaysDeadline = (period, date) => !!period && (!isDate(date) || period.includes(date.replace(/-/g, '.'))
    || (period.includes('~') && period.split('~').pop().includes(date.slice(5).replace('-', '.'))));
  const examOpen = (x, today) => (isDate(x.date) ? (isDate(x.end) ? x.end : x.date) >= today : isMonth(x.month) && x.month >= today.slice(0, 7));
  const examList = (list, today) => (list || []).filter((x) => examOpen(x, today)).sort((a, b) => (examKey(a) < examKey(b) ? -1 : examKey(a) > examKey(b) ? 1 : 0));
  function examLabel(x, today) {
    if (isDate(x.date)) return x.date < today ? '진행 중' : ddayLabel(x.date, today);
    // 지난 달은 목록에서 빠지니 12달 안이면 달만으로도 어느 해인지 분명해요. 더 멀면 연도까지
    const y = +x.month.slice(0, 4), m = +x.month.slice(5, 7), ahead = (y - +today.slice(0, 4)) * 12 + m - +today.slice(5, 7);
    return (ahead < 12 ? '' : y + '년 ') + m + '월쯤';
  }

  // 마감일 캘린더에 넣기: 공모전·채용 마감을 하루 종일 일정으로 (.ics 파일 / Google 캘린더 링크). 오늘 마감까지, 날짜가 없거나 지났으면 null
  // 달력에 실제로 있는 날짜만 (2026-02-30 같은 수집 오류에서 날짜 계산이 예외를 내면 상세 화면이 통째로 깨져요)
  const realDate = (d) => isDate(d) && new Date(Date.parse(d + 'T00:00:00Z') || 0).toISOString().slice(0, 10) === d;
  // 시험·공채(exam)는 확정 날짜(date)만: 예정(month)은 날짜가 없어 null
  const CAL_DATE = { contest: (x) => x.deadline, job: (x) => x.deadline, exam: (x) => x.date };
  function calEvent(kind, item, today) {
    const date = CAL_DATE[kind] && CAL_DATE[kind](item);
    // 시험 접수 기간(date~end)은 끝날까지 버튼이 보이고, 캘린더에도 끝날까지 여러 날 일정으로
    const endDate = kind === 'exam' && realDate(item.end) && item.end > date ? item.end : date;
    if (!realDate(date) || endDate < today) return null;
    const job = kind === 'job', org = (job ? item.co : item.org) || '';
    // 링크·ID 에 줄바꿈이 섞이면 .ics 에 줄이 끼어들어요: 공백·제어문자 없는 http(s) 주소만, ID 는 그런 글자를 - 로
    const raw = String(item.link || '').trim(), link = /^https?:\/\/[^\s\x00-\x1f\x7f]+$/i.test(raw) ? raw : '';
    return {
      uid: `${kind}-${String(item.id).replace(/[\s\x00-\x1f\x7f]+/g, '-')}@civil-news-hub.vercel.app`, date, endDate, link,
      title: kind === 'exam' ? '[시험·공채] ' + (item.title || '') : '[마감] ' + (job ? `${item.role || ''}${org ? ` (${org})` : ''}` : item.title || ''),
      details: [org, link, '토목 뉴스 브리핑에서 추가'].filter(Boolean).join('\n'),
    };
  }
  // 하루 종일 일정의 끝 날짜(다음 날, 'YYYYMMDD'): UTC로 더해 시간대 때문에 날짜가 밀리지 않게
  const calNextDay = (date) => new Date(Date.parse(date + 'T00:00:00Z') + 86400000).toISOString().slice(0, 10).replace(/-/g, '');
  const calDay = (date) => date.replace(/-/g, '');
  // RFC 5545: 글자 값의 \ ; , 줄바꿈 이스케이프, 75바이트(UTF-8) 넘는 줄은 CRLF+공백으로 접기(글자 단위라 한글이 안 깨짐)
  const icsText = (s) => s.replace(/\\/g, '\\\\').replace(/;/g, '\\;').replace(/,/g, '\\,').replace(/\r\n?|\n/g, '\\n')
    .replace(/[\x00-\x08\x0b\x0c\x0e-\x1f\x7f\x85\u2028\u2029]/g, ' ');  // 탭 밖의 제어문자·유니코드 줄 구분자는 공백 (일부 달력 앱이 파일을 거부해요)
  const utf8Len = (ch) => { const c = ch.codePointAt(0); return c < 0x80 ? 1 : c < 0x800 ? 2 : c < 0x10000 ? 3 : 4; };
  function icsFold(line) {
    const out = []; let cur = '', size = 0, max = 75;
    for (const ch of line) {
      const b = utf8Len(ch);
      if (size + b > max) { out.push(cur); cur = ''; size = 0; max = 74; }
      cur += ch; size += b;
    }
    out.push(cur);
    return out.join('\r\n ');
  }
  function calIcs(ev, stamp) {
    // 알림: 마감 3일 전·1일 전 오전 9시 (일정 시작 = 마감일 0시 기준)
    const alarm = (trigger) => ['BEGIN:VALARM', 'ACTION:DISPLAY', 'DESCRIPTION:' + icsText(ev.title), 'TRIGGER:' + trigger, 'END:VALARM'];
    const lines = ['BEGIN:VCALENDAR', 'VERSION:2.0', 'PRODID:-//civil-news-hub//ko', 'CALSCALE:GREGORIAN', 'METHOD:PUBLISH',
      'BEGIN:VEVENT', 'UID:' + ev.uid, 'DTSTAMP:' + stamp, 'DTSTART;VALUE=DATE:' + calDay(ev.date), 'DTEND;VALUE=DATE:' + calNextDay(ev.endDate || ev.date),
      'SUMMARY:' + icsText(ev.title), 'DESCRIPTION:' + icsText(ev.details), ...(ev.link ? ['URL:' + ev.link] : []),
      ...alarm('-PT63H'), ...alarm('-PT15H'), 'END:VEVENT', 'END:VCALENDAR'];
    return lines.map(icsFold).join('\r\n') + '\r\n';
  }
  // 앱 속 브라우저(카카오톡·인스타 등)는 파일 내려받기와 구글 로그인을 막아요. v2_state.js 로그인 버튼과 같은 규칙
  const inAppBrowser = (ua) => (/KAKAOTALK/i.test(ua) ? 'kakao' : /; wv\)|FBAN|FBAV|Instagram|NAVER\(inapp|Line\//i.test(ua) ? 'other' : '');
  const calGoogleUrl = (ev) => 'https://calendar.google.com/calendar/render?action=TEMPLATE&text=' + encodeURIComponent(ev.title)
    + '&dates=' + calDay(ev.date) + '/' + calNextDay(ev.endDate || ev.date) + '&details=' + encodeURIComponent(ev.details);

  // 로그인 연령: 출생연도 기준 19세가 되는 해부터 (청소년 보호법 제2조 제1호와 같은 연 나이 셈법)
  function loginAllowed(birthYear, thisYear) {
    const y = Number(birthYear);
    return Number.isInteger(y) && y >= 1900 && y <= thisYear && thisYear - y >= 19;
  }

  const API = { loginAllowed, relTime, ddayLabel, dateLabel, scheduleItems, urgentFallback, INTEREST_GROUPS, hasInterests, freshItems, rememberSeen, readJSON, isPhone, monthGrid, shiftMonth, weekdayOf,
    isDate, periodSaysDeadline, ddayOf, contestList, jobList, examList, examLabel, albaList, newsList, countBy, searchAll, savedList,
    calEvent, calNextDay, calIcs, calGoogleUrl, inAppBrowser };
  if (typeof module !== 'undefined' && module.exports) module.exports = API;
  else window.CNHv2 = API;
})();
