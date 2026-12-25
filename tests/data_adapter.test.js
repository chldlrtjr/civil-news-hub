// 수집한 자료(번들)를 화면 값으로 바꾸는 static/data_adapter.js: 없는 값을 지어내지 않고, 한 건이 이상해도 나머지는 보여요
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const SRC = fs.readFileSync(path.join(__dirname, '../static/data_adapter.js'), 'utf8');
function load(raw) {
  const window = { CNH_STATIC_DATA: raw };
  vm.runInNewContext(SRC, { window, console: { warn() {} } });
  return window.CivilData.getInitialData();
}
const plain = (v) => JSON.parse(JSON.stringify(v));
const contest = (over) => plain(load({ contests: { contests: [{ id: 'wevity-1', title: 'A', deadline_date: '2027-01-08', ...over }] } }).CONTESTS[0]);

test('공고에 없는 참가대상·모집 인원·정원은 지어내지 않고 비워 둬요', () => {
  assert.equal(contest({}).targetText, '');
  assert.equal(contest({ id: 'campus-1', category: '전북대', source: 'campus', target: '' }).targetText, '');
  const d = load({ albas: { jobs: [{ id: 'a1', title: '알바' }] }, swuniv: { programs: [{ id: 's1', title: '캠프' }] } });
  assert.deepEqual([d.ALBA[0].person, d.ALBA[0].time, d.SW[0].seats, d.SW[0].when], ['', '', '', '']);
});

test('SW 프로그램: 신청 기간을 활동 기간으로 부르지 않고, 모르는 칸(-)은 비워 둬요', () => {
  const [sw] = load({ swuniv: { programs: [{ id: 's1', title: '캠프', activity_period: '-', apply_period: '2026.12.01 ~ 12.30', capacity: '-', location: '-' }] } }).SW;
  assert.deepEqual([sw.when, sw.apply, sw.seats, sw.location], ['', '2026.12.01 ~ 12.30', '', '']);
});

test('참가대상은 출처와 상관없이 원문 전체를 보여 줘요 (앞 두 낱말만 남아 자격이 넓어 보였어요)', () => {
  assert.equal(contest({ target: '중앙대학교 K-MOOC 강좌를 이수한 누구나' }).targetText, '중앙대학교 K-MOOC 강좌를 이수한 누구나');
  assert.equal(contest({ target: '일반인, 대학생, 청소년, 기타' }).targetText, '일반인, 대학생, 청소년, 기타');
});

test('시작일이 공지일인 교내 공모전과 공고일인 채용은 "접수 기간"이라고 부르지 않아요', () => {
  assert.equal(contest({ id: 'campus-1', source: 'campus' }).periodName, '공지일 ~ 마감');  // 본문 접수 기간은 12.4 부터인데 공지일 12.8 을 보여 줬어요
  assert.equal(contest({ source: 'wevity' }).periodName, '접수 기간');
  assert.equal(load({ jobs: { jobs: [{ id: 'j1', title: '토목직' }] } }).JOBS[0].periodName, '공고 기간');
});

test('총 상금은 공고가 총액이라고 적은 것만, 아니면 적힌 글 그대로', () => {
  const shown = (prize) => { const c = contest({ id: 'campus-1', source: 'campus', prize }); return [c.award, c.prize]; };
  assert.deepEqual(shown('우수상 6명·각 20만원 (공동교육혁신센터장 상장 및 상금)'), ['우수상 6명·각 20만원 (공동교육혁신센터장 상장 및 상금)', 0]);
  assert.deepEqual(shown('총 상금 425만원 / 총 9점 (대상 2,000,000원, 최우수상 1,000,000원)'), ['대상', 425]);
  assert.deepEqual(shown('총 상금 2,000,000원 및 교육혁신본부장상 (우수상 각 200,000원)'), ['교육혁신본부장상', 200]);
  assert.deepEqual(shown('총 상금 1억 2,000만원 · 총장상'), ['총장상', 12000]);
  assert.deepEqual(shown('총 상금 1억 5천만원'), ['총 상금 1억 5천만원', 0]);  // 읽을 수 없는 표기는 '총 10,000만 원'으로 줄이지 않고 그대로
  assert.deepEqual(shown('총 20점 시상 및 채용 우대'), ['총 20점 시상 및 채용 우대', 0]);
  assert.deepEqual(shown(''), ['', 0]);
});

test('요약이 없는 기사는 제목을 요약처럼 되풀이하지 않아요', () => {
  const news = (snippet) => load({ news: { articles: [{ id: 'n1', title: '다리 놓는다', snippet }] } }).NEWS[0].lede;
  assert.equal(news(''), '');
  assert.equal(news('전주시가 새 다리를 놓는 공사를 시작했다.'), '전주시가 새 다리를 놓는 공사를 시작했다.');
});

test('포스터 크기를 화면에 넘겨요 (모르면 0)', () => {
  assert.equal(contest({ image: 'https://www.jbnu.ac.kr/a', image_bytes: 14051517 }).imageBytes, 14051517);
  assert.equal(contest({ image: 'https://www.jbnu.ac.kr/a' }).imageBytes, 0);
});

test('이상한 기록 하나가 있어도 그것만 빼고 나머지는 보여요', () => {
  const d = load({
    news: { articles: [null, { id: 'n2', title: '뉴스' }] }, contests: { contests: [{ id: 'c1', prize: 5 }, { id: 'c2', title: 'B' }] },
    jobs: { jobs: [null, { id: 'j2', title: '채용' }] }, albas: { jobs: [{ id: 'a1', dday: 3 }, { id: 'a2', title: '알바' }] }, swuniv: { programs: [null, { id: 's2', title: '캠프' }] },
  });
  assert.deepEqual(plain([d.NEWS, d.CONTESTS, d.JOBS, d.ALBA, d.SW].map((l) => l.map((x) => x.id))), [['n2'], ['c2'], ['j2'], ['a2'], ['s2']]);
});

test('뉴스가 비어도 공모전·채용은 보이고, 모두 비면 자료 없음(null)', () => {
  assert.equal(load({ news: {}, contests: { contests: [{ id: 'c1', title: 'A' }] } })?.CONTESTS.length, 1);
  assert.equal(load({ news: {}, contests: {}, jobs: {}, albas: {}, swuniv: {} }), null);
  assert.equal(load(undefined), null);
});
