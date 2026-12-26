import os
import sys
import tempfile
import unittest
from datetime import date, datetime, timedelta, timezone
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import contest_scraper  # noqa: E402
import it_contest_scraper as it  # noqa: E402
import jbnu_contest_scraper as jbnu  # noqa: E402
import wevity_contest_scraper as wevity  # noqa: E402

KST = timezone(timedelta(hours=9))


class FixedDatetime(datetime):
    now_value = datetime(2026, 10, 27, 19, 1, tzinfo=KST)

    @classmethod
    def now(cls, tz=None):
        return cls.now_value


class DdayTest(unittest.TestCase):
    def dday(self, d, t="18:00"):
        with mock.patch.object(contest_scraper, "datetime", FixedDatetime):
            return contest_scraper.calculate_contest_dday(d, t)

    def test_counts_calendar_days_not_24h_blocks(self):
        # 10/27 19:01 기준 10/29 18:00 마감은 47시간 남았어도 달력상 D-2
        self.assertEqual(self.dday("2026-10-29")["text"], "D-2")
        self.assertEqual(self.dday("2026-10-28")["text"], "D-1")

    def test_same_day_before_and_after_deadline(self):
        self.assertEqual(self.dday("2026-10-27", "23:59")["text"], "오늘마감")
        self.assertTrue(self.dday("2026-10-27", "18:00")["is_closed"])

    def test_unparseable_date_is_hidden(self):
        self.assertTrue(self.dday("2026-13-40")["is_closed"])
        self.assertTrue(self.dday("곧 마감")["is_closed"])


class ExtractDeadlineTest(unittest.TestCase):
    posted = date(2026, 10, 23)

    def test_until_with_korean_date_and_time(self):
        text = "나 . 공모기간 : 2026 년 11 월 4 일 수요일 오전 10 시까지 다 . 응모자격"
        self.assertEqual(jbnu.extract_deadline(text, self.posted), (date(2026, 11, 4), "10:00"))

    def test_range_after_keyword_uses_end_date(self):
        text = "다 . ( 공모기간 )2026.10. 21.( 수 )~11. 20.( 금 ) 라 . ( 참가자격 )"
        self.assertEqual(jbnu.extract_deadline(text, self.posted), (date(2026, 11, 20), "23:59"))

    def test_bracket_label_period(self):
        text = "ㅇ ( 기간 ) 2026.10.7.( 수 ) ~ 10.30.( 금 ) ㅇ ( 참가자격 ) 청년"
        self.assertEqual(jbnu.extract_deadline(text, date(2026, 10, 13)), (date(2026, 10, 30), "23:59"))

    def test_picks_application_deadline_not_event_or_award_date(self):
        text = ("대회일시 : 2026. 11. 07.( 토 ) 14:00 ~ 16:00 ※ 신청기간 : ~ 2026. 11. 04.( 수 ) 23:59 까지 "
                "3 . 시 상 식 : 2026. 11. 20.( 금 ) 09:30")
        self.assertEqual(jbnu.extract_deadline(text, self.posted), (date(2026, 11, 4), "23:59"))

    def test_ignores_unlabeled_support_period(self):
        text = "□ 지원 기간 ㅇ 1차년도: 협약체결일 ~ 2027년 2월 28일 □ 접수기간: 공고일~ 11월 10일(화)까지"
        self.assertEqual(jbnu.extract_deadline(text, date(2026, 10, 28))[0], date(2026, 11, 10))

    def test_title_tilde(self):
        found = jbnu.extract_deadline("", date(2026, 10, 21), title="Idea Camp 참여자 모집(~10.29. 목)")
        self.assertEqual(found[0], date(2026, 10, 29))

    def test_no_deadline(self):
        text = "기후에너지환경부에서 「제13회 대학생 물환경 정책·기술 공모전」을 개최합니다."
        self.assertIsNone(jbnu.extract_deadline(text, self.posted))

    def test_month_day_rolls_into_next_year(self):
        found = jbnu.extract_deadline("접수 마감: 1월 15일", date(2026, 12, 20))
        self.assertEqual(found[0], date(2027, 1, 15))


WEVITY_HTML = """
<ul class="list">
  <li class="top"><div class="tit">공모전명</div><div class="organ">주최사</div><div class="day">현재현황</div></li>
  <li><div class="tit"><a href="?c=find&amp;s=1&amp;mode=ing&amp;gub=1&amp;cidx=24&amp;gbn=view&amp;gp=1&amp;ix=111976">
      2026 유휴공간 활성화 아이디어 공모전 <span class="stat new">신규</span></a>
      <div class="sub-tit">분야 : 건축/건설/인테리어, 기획/아이디어</div></div>
    <div class="organ">문화정원</div><div class="day">D-12 <span class="dday ing">접수중</span></div></li>
  <li><div class="tit"><a href="?c=find&amp;ix=222">오늘 마감 공모전</a></div>
    <div class="organ">A</div><div class="day">D-day <span class="dday ing">접수중</span></div></li>
  <li><div class="tit"><a href="?c=find&amp;ix=333">마감된 공모전</a></div>
    <div class="organ">B</div><div class="day">마감 <span class="dday end">마감</span></div></li>
  <li><div class="tit"><a href="?c=find&amp;ix=444">마감 일주일 전 공모전</a></div>
    <div class="organ">C</div><div class="day">D-3 <span class="dday soon">마감임박</span></div></li>
  <li><div class="tit"><a href="?c=find&amp;ix=555">접수 시작 전 공모전</a></div>
    <div class="organ">D</div><div class="day">D-20 <span class="dday ready">접수예정</span></div></li>
</ul>
"""


class WevityParseTest(unittest.TestCase):
    def test_parse_list_page(self):
        today = datetime(2026, 10, 28, 9, 0, tzinfo=KST)
        items = wevity.parse_list_page(WEVITY_HTML, today, 24)
        self.assertEqual([c["id"] for c in items], ["wevity-111976", "wevity-222", "wevity-444"])
        first = items[0]
        self.assertEqual(first["title"], "2026 유휴공간 활성화 아이디어 공모전")
        self.assertEqual(first["organizer"], "문화정원")
        self.assertEqual(first["deadline_date"], "2026-11-08")  # D-12 는 올림한 값이라 실제 마감은 11일 뒤
        self.assertEqual(first["fields"], ["건축/건설/인테리어", "기획/아이디어"])
        self.assertEqual(items[1]["deadline_date"], "2026-10-28")

    def test_civil_filter(self):
        def civil(title, organizer=""):
            return wevity.is_civil({"title": title, "organizer": organizer})

        self.assertTrue(civil("용산국제업무지구 AI 스마트도시 아이디어 공모", "서울특별시"))
        self.assertTrue(civil("[한국도로공사] AI 활용 아이디어 공모전", "한국도로공사"))
        self.assertTrue(civil("위험현장 사고조사 아이디어 공모전", "국토안전관리원"))
        self.assertFalse(civil("[의정부도시공사] AI 혁신 아이디어 공모전", "의정부도시공사"))  # '도시공사' ≠ '시공'
        self.assertFalse(civil("2026 해양 창업아이디어 공모전", "부산항만공사"))  # 주최기관명 일부 일치만으로는 불인정
        self.assertFalse(civil("2026 제43회 골든스케일디자인어워드", "사단법인 한국실내건축가협회"))
        self.assertFalse(civil("초량천~산복도로 스토리텔링 공모전", "부산 동구"))

    def test_civil_filter_construction_tech(self):
        """토목 취업에 도움되는 건설기술·안전·플랜트 공모전은 포함"""
        def civil(title, organizer=""):
            return wevity.is_civil({"title": title, "organizer": organizer})

        self.assertTrue(civil("2026 대한건축사협회 대학(원)생 모듈러건축 공모전", "대한건축사협회"))
        self.assertTrue(civil("SK에코플랜트 2026 콘테크 미트업 데이 공모전", "SK에코플랜트"))
        self.assertTrue(civil("디지털 트윈 기반 시설물 관리 아이디어 공모전", "OO시"))
        self.assertTrue(civil("추락사고 예방 콘텐츠 공모전", "고용노동부"))
        self.assertTrue(civil("플랜트 엔지니어링 아이디어 경진대회", "OO협회"))
        self.assertTrue(civil("공간정보 활용 경진대회", "한국국토정보공사"))
        self.assertTrue(civil("대학생 아이디어 공모전", "포스코이앤씨"))
        # 상하수도도 토목 전공 분야: 제목에 토목 단어가 없어서 놓쳤던 논문 공모전 (~2027.1.15, 대학생·대학원생)
        self.assertTrue(civil("제2회 WATER KOREA 대학(원)생 논문 공모전"))
        self.assertTrue(civil("대학생 논문 공모전", "한국상하수도협회"))

    def test_civil_filter_excludes_pure_design(self):
        """건축/건설 분야라도 순수 건축·공간 디자인 공모전은 제외"""
        def civil(title, organizer=""):
            return wevity.is_civil({"title": title, "organizer": organizer})

        self.assertFalse(civil("제14회 한옥디자인 국제 공모전", "사단법인 한옥건축학회"))
        self.assertFalse(civil("양천구 건축공간디자인상 공모", "양천구"))
        self.assertFalse(civil("제21회 2026년 한국공간디자인 전국공모전", "한국공간디자인협회"))
        self.assertFalse(civil("2026 에어-비트 시티 건축디자인 공모전", "에어-비트 시티 미래전략위원회"))
        self.assertFalse(civil("제1회 스마트시티 디자인어워드", "OO시"))  # 디자인 어워드는 토목 키워드가 있어도 제외

    def test_idea_filter(self):
        for title in ("상주시 대표축제 대국민 아이디어 공모전", "제6회 전국 장애-비장애 대학(원)생 창업경진대회", "2027 창업 경진대회 참가팀 모집",
                      "1004섬 분재정원 새 이름 공모전", "양동시장 브랜드슬로건 공모전", "2026 AI 플레이 콘텐츠 제작 공모전"):
            self.assertTrue(wevity.is_idea({"title": title}), title)
        for title in ("공모전 준비 중이라면? AI 교정 서비스 [교정의 신]과 함께!", "2027 대구핫페스티벌 시민기획단 핫메이커스 모집",
                      "한국AI융합사회복지평생교육협회 자원봉사자(경기북부) 모집", "AI와 신학 논문 공모전", "한중일 사진 공모전",
                      "2026 여성정책 숏폼 공모전", "뉴테이크 AI 영상 공모전", "2027 Beyond Your Imagination AI 숏폼 콘테스트",
                      "NEXMUSE AI Music Video Contest 2027", "제 1회 에임무비 AI 영화 공모전", "제1회 착한전국꽃배달 AI CM송 SNS 홍보 공모전",
                      "2026 부산형 앵커 대학생 AI 홍보 콘텐츠 공모전", "제8회 CHAIR 디자인 공모전"):
            self.assertFalse(wevity.is_idea({"title": title}), title)

    def test_missing_list_means_layout_changed(self):
        self.assertIsNone(wevity.parse_list_page("<html><body>점검중</body></html>", datetime.now(KST), 24))

    def test_list_without_a_readable_row_means_layout_changed(self):
        # 목록 자리는 그대로인데 상태 글자나 줄 이름만 바뀌면 조용히 0건이 됐어요
        now = datetime(2026, 10, 28, 9, 0, tzinfo=KST)
        renamed = WEVITY_HTML
        for old in ("접수중", "마감임박", "접수예정", ">마감<"):
            renamed = renamed.replace(old, old.replace("접수", "모집").replace("마감", "종료"))
        self.assertIsNone(wevity.parse_list_page(renamed, now, 24))
        self.assertIsNone(wevity.parse_list_page(WEVITY_HTML.replace('class="tit"', 'class="subject"'), now, 24))
        closed_only = WEVITY_HTML.replace("접수중", "마감").replace("마감임박", "마감").replace("접수예정", "마감")
        self.assertEqual(wevity.parse_list_page(closed_only, now, 24), [])  # 모두 마감된 쪽은 정상

    def test_one_category_failing_fails_whole_fetch(self):
        # 일부만 저장하면 그 분야 공모전이 한 시간 동안 사라졌다 돌아와요 → 실패로 보고 이전 회차 항목을 쓰게
        ok = mock.Mock(text=WEVITY_HTML, raise_for_status=lambda: None)
        calls = []

        def fake_get(url, **kw):
            calls.append(url)
            if "cidx=2" in url:
                raise TimeoutError("timeout")
            return ok
        with mock.patch.object(wevity.requests, "get", side_effect=fake_get), mock.patch.dict(wevity._list_pages, clear=True):
            with self.assertRaises(wevity.WevityFetchError):
                wevity.fetch_wevity([(1, "A", 1), (2, "B", 1)], lambda c: True, "테스트")
        self.assertEqual(len(calls), 2)

    def test_same_list_page_fetched_once_per_run(self):
        # 토목용·IT용이 같은 분야(과학/공학 등)를 함께 보므로 한 실행에서 같은 쪽은 한 번만 받아요
        ok = mock.Mock(text=WEVITY_HTML, raise_for_status=lambda: None)
        with mock.patch.object(wevity.requests, "get", return_value=ok) as get, mock.patch.dict(wevity._list_pages, clear=True), \
                mock.patch.object(wevity, "load_detail_cache", return_value={}), mock.patch.object(wevity, "save_detail_cache"), \
                mock.patch.object(wevity, "enrich_with_details", return_value=[]):
            a = wevity.fetch_wevity([(22, "과학/공학", 1)], lambda c: True, "토목")
            b = wevity.fetch_wevity([(22, "과학/공학", 1)], lambda c: True, "IT", source="wevity_it")
        self.assertEqual(get.call_count, 1)
        self.assertEqual([c["id"] for c in a], [c["id"] for c in b])

    def test_broken_list_page_is_not_reused(self):
        # 점검 페이지(목록 없음)는 캐시하지 않아 IT 수집 때 다시 받아요
        bad = mock.Mock(text="<html><body>점검중</body></html>", raise_for_status=lambda: None)
        with mock.patch.object(wevity.requests, "get", return_value=bad) as get, mock.patch.dict(wevity._list_pages, clear=True):
            for label in ("토목", "IT"):
                with self.assertRaises(wevity.WevityFetchError):
                    wevity.fetch_wevity([(22, "과학/공학", 1)], lambda c: True, label)
            self.assertEqual(get.call_count, 2)
            self.assertEqual(wevity._list_pages, {})


DEVEVENT_MD = """
## `26년 12월`
- __[2026 HAI(하이)! - Hecto AI x Wallet Service Challenge](https://daker.ai/public/hackathons/hai)__
  - 분류: `온라인`, `무료`, `대회`, `AI`, `블록체인`
  - 주최: 헥토(Hecto)
  - 접수: 10. 26(월) 10:00 ~ 01. 05(화)

- __[AWSKRUG 세미나](https://www.meetup.com/awskrug/events/1/)__
  - 분류: `오프라인(서울 성동구)`, `무료`, `세미나`, `AI`
  - 주최: AWSKRUG
  - 접수: 12. 01(화) ~ 12. 03(목) 19:00
- __[Hello World AI 해커톤](https://hackon.kr/e/1)__
  - 분류: `오프라인(서울 강남구)`, `무료`, `모임`, `AI`
  - 주최: HACK:ON
  - 일시: 12. 12(토) 13:00
- __[쿵야 IP 로블록스 게임 콘텐츠 제작 공모전](https://www.wevity.com/?c=find&s=1&gbn=view&ix=110895)__
  - 분류: `온라인`, `무료`, `대회`, `기술일반`
  - 주최: 넷마블엠엔비
  - 접수: 09. 11(금) ~ 12. 20(일)
- __[항만 AI 기술 공모전](https://www.wevity.com/?c=find&s=1&gbn=view&ix=777)__
  - 분류: `온라인`, `무료`, `대회`, `AI`
  - 주최: 해양수산부
  - 접수: 09. 30(수) ~ 12. 02(수) 10:00
"""


class DevEventParseTest(unittest.TestCase):
    def test_parses_contests_and_hackathons_only(self):
        items = it.parse_devevent_readme(DEVEVENT_MD)
        self.assertEqual([c["title"] for c in items],
                         ["2026 HAI(하이)! - Hecto AI x Wallet Service Challenge", "Hello World AI 해커톤", "항만 AI 기술 공모전"])
        hai, hackon, port = items
        # 12월 섹션의 1월 마감은 다음 해, 접수 시각이 없으면 23:59
        self.assertEqual((hai["deadline_date"], hai["deadline_time"]), ("2027-01-05", "23:59"))
        self.assertEqual(hai["organizer"], "헥토(Hecto)")
        self.assertEqual(hai["track"], "it")
        self.assertNotIn("무료", hai["fields"])
        # 접수 기간 없이 행사 일시만 있으면 행사 시작 시각이 마감
        self.assertEqual((hackon["deadline_date"], hackon["deadline_time"]), ("2026-12-12", "13:00"))
        # 위비티 공고 링크는 위비티 id로 묶여 중복 제거된다
        self.assertEqual(port["id"], "wevity-777")
        self.assertEqual(port["deadline_time"], "10:00")

    def test_missing_sections_means_format_changed(self):
        self.assertIsNone(it.parse_devevent_readme("# 점검 중"))
        # 달 제목은 있는데 행사 줄을 하나도 못 읽음 (줄 앞 기호가 바뀐 경우)
        self.assertIsNone(it.parse_devevent_readme(DEVEVENT_MD.replace("- __[", "* **[")))

    def test_it_filter(self):
        def keep(title):
            return it.is_it({"title": title})

        self.assertTrue(keep("현대자동차그룹 차량용 앱 개발 공모전"))
        self.assertTrue(keep("2026 사회보장 데이터를 활용한 AI 혁신 아이디어 경진대회"))
        self.assertTrue(keep("2026 동남 버그바운티 대회"))
        self.assertFalse(keep("선샤인 TIME TRAVEL 숏폼 영상 공모전"))
        self.assertFalse(keep("2026 AI 플레이 콘텐츠 제작 공모전"))
        self.assertFalse(keep("2026 대경권 캠퍼스 IR 챔피언십 (창업 공모전)"))
        self.assertFalse(keep("공모전 준비 중이라면? AI 교정 서비스 [교정의 신]과 함께!"))


class JbnuDetailCacheTest(unittest.TestCase):
    """공지 상세: 하루 한 번만 받고, 받기가 실패하면 예전 본문으로 (카드가 한 시간 동안 사라지지 않게)"""

    def setUp(self):
        self.cache = {}
        p = mock.patch.object(jbnu, "_detail_cache", self.cache)
        p.start()
        self.addCleanup(p.stop)

    def test_same_day_uses_cache(self):
        read = mock.Mock(return_value=("본문", "http://p/1"))
        self.assertEqual(jbnu.fetch_jbnu_post_detail("1", read), ("본문", "http://p/1"))
        self.assertEqual(jbnu.fetch_jbnu_post_detail("1", read), ("본문", "http://p/1"))
        self.assertEqual(read.call_count, 1)

    def test_failure_falls_back_to_previous_body(self):
        self.cache["2"] = {"fetched": "2026-01-01", "body": "예전 본문", "poster": ""}
        self.assertEqual(jbnu.fetch_jbnu_post_detail("2", mock.Mock(side_effect=TimeoutError("t"))), ("예전 본문", ""))
        self.assertEqual(jbnu.fetch_jbnu_post_detail("3", mock.Mock(side_effect=TimeoutError("t"))), ("", ""))

    def test_empty_page_does_not_overwrite_good_cache(self):
        # 200 으로 온 점검 페이지(본문·포스터 없음)로 어제 받은 정상 본문을 지우지 않아요
        self.cache["4"] = {"fetched": "2026-01-01", "body": "정상 본문", "poster": "http://p/4"}
        self.assertEqual(jbnu.fetch_jbnu_post_detail("4", mock.Mock(return_value=("", ""))), ("정상 본문", "http://p/4"))
        self.assertEqual(self.cache["4"]["fetched"], "2026-01-01")  # 다음 회차에 다시 받아요

    def test_poster_size_is_asked_once_a_day_and_again_when_unknown(self):
        jbnu.fetch_jbnu_post_detail("1", mock.Mock(return_value=("본문", "http://p/1")))
        with mock.patch.object(jbnu.safe_http, "size", side_effect=[TimeoutError("t"), 3212224]) as ask:
            self.assertEqual([jbnu.poster_bytes("1", "http://p/1") for _ in range(3)], [0, 3212224, 3212224])
        self.assertEqual(ask.call_count, 2)

    def test_save_drops_old_entries(self):
        import json
        import tempfile
        self.cache.update({"old": {"fetched": "2020-01-01", "body": "", "poster": ""}})
        jbnu.fetch_jbnu_post_detail("new", mock.Mock(return_value=("b", "")))
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "c.json")
            with mock.patch.object(jbnu, "DETAIL_CACHE", path):
                jbnu.save_detail_cache()
            with open(path, encoding="utf-8") as f:
                self.assertEqual(list(json.load(f)), ["new"])


class JbnuPosterFindTest(unittest.TestCase):
    """공지 상세 HTML 에서 포스터 그림 고르기"""

    def read(self, html):
        with mock.patch.object(jbnu.safe_http, "fetch", return_value=mock.Mock(content=html.encode())):
            return jbnu._read_post_detail("1")

    def test_image_inside_post_body_is_the_poster_whatever_its_style(self):
        # 요즘 글은 본문 안에 <figure><img style="width:px;height:px;"> 로 들어와요 (2026-12 리디자인·취업성공수기·DB보험금융 공모전을 놓친 이유)
        body, poster = self.read('<img src="/common/file.do?file=banner" style="visibility: hidden"><div class="com-post-content-01"><figure>'
                                 '<img src="/common/file.do?file=poster" style="width:px;height:px;"></figure></div>')
        self.assertEqual((body, poster), ("", "https://www.jbnu.ac.kr/common/file.do?file=poster"))

    def test_image_outside_body_needs_the_poster_style(self):
        other = '<div class="com-post-content-01">글</div><img src="/common/file.do?file=x" style="{}">'
        self.assertEqual(self.read(other.format("width:20px"))[1], "")
        self.assertEqual(self.read(other.format("max-width:100%"))[1], "https://www.jbnu.ac.kr/common/file.do?file=x")

    def test_image_on_another_site_is_ignored(self):
        self.assertEqual(self.read('<div class="com-post-content-01"><img src="https://evil.example/common/file.do?file=x"></div>')[1], "")


class JbnuCarryOverTest(unittest.TestCase):
    """게시판 첫 쪽에서 밀려난 공모전은 마감 때까지 이어서 실어요"""

    def fetch(self, found, previous):
        end = (datetime.now(jbnu.KST) + timedelta(days=9)).date()
        with mock.patch.object(jbnu, "scrape_jbnu_board", side_effect=[(found, 1), ([], 1)]), \
                mock.patch.object(jbnu, "fetch_jbnu_post_detail", return_value=(f"접수 마감 {end:%Y. %m. %d.}까지", "")), \
                mock.patch.object(jbnu, "VERIFIED_JBNU_FACTS", {}), mock.patch.object(jbnu, "save_detail_cache"), \
                mock.patch.object(jbnu.contest_poster_reader, "load_cache", return_value={}), \
                mock.patch.object(jbnu.contest_poster_reader, "save_cache"), \
                mock.patch.object(jbnu.contest_poster_reader, "load_api_key", return_value=""):
            return [c["id"] for c in jbnu.fetch_jbnu_contest_notices(previous=previous)]

    def card(self, cid, title, days):
        end = (datetime.now(jbnu.KST) + timedelta(days=days)).date().isoformat()
        return {"id": cid, "source": "campus", "title": title, "status": "접수중", "link": "https://www.jbnu.ac.kr/x",
                "period": "", "deadline_date": end, "deadline_time": "23:59", "category": "전북대"}

    def test_open_contest_off_the_first_page_is_kept_and_ended_one_is_not(self):
        found = [{"pst_id": "300", "title": "새 공모전", "date": datetime.now(jbnu.KST).strftime("%Y-%m-%d"), "writer": "", "menu": 2377}]
        self.assertEqual(self.fetch(found, [self.card("campus-200", "밀려난 수기 공모전", 5), self.card("campus-100", "끝난 공모전", -1)]),
                         ["campus-300", "campus-200"])

    def test_title_rules_apply_to_carried_ones_too(self):
        # 제외 단어를 새로 넣으면 이미 실린 글도 다음 회차에 빠져야 해요
        found = [{"pst_id": "300", "title": "새 공모전", "date": datetime.now(jbnu.KST).strftime("%Y-%m-%d"), "writer": "", "menu": 2377}]
        self.assertEqual(self.fetch(found, [self.card("campus-200", "수기 공모전 설명회", 5), self.card("campus-201", "졸업 인증 안내", 5)]), ["campus-300"])

    def test_repost_replaces_the_carried_one(self):
        found = [{"pst_id": "300", "title": "(교육혁신본부) 리디자인 공모전 (기간연장)", "date": datetime.now(jbnu.KST).strftime("%Y-%m-%d"), "writer": "", "menu": 2377}]
        self.assertEqual(self.fetch(found, [self.card("campus-200", "(교육혁신본부) 리디자인 공모전", 5)]), ["campus-300"])

    def test_collector_passes_last_campus_items(self):
        # contest_scraper 가 지난 회차의 전북대 항목만 넘겨요
        previous = [{"id": "campus-1", "source": "campus"}, {"id": "wevity-1", "source": "wevity"}]
        with mock.patch.object(contest_scraper, "load_previous_contests", return_value=previous), \
                mock.patch.object(jbnu, "scrape_jbnu_board", side_effect=AssertionError("테스트가 진짜 게시판을 부르면 안 돼요")), \
                mock.patch.object(jbnu, "fetch_jbnu_contest_notices", return_value=[]) as fetch:
            dict((k, f) for k, _, f in contest_scraper.SOURCES)["campus"]()
        self.assertEqual([c["id"] for c in fetch.call_args.kwargs["previous"]], ["campus-1"])


class JbnuFactsTest(unittest.TestCase):
    def test_contests_the_search_cannot_reach_are_registered(self):
        # 원문 포스터를 눈으로 확인한 두 건: 게시판 2쪽으로 밀린 J-ABLE 수기, 접수라는 말이 포스터에 없는 DB보험금융
        facts = jbnu.VERIFIED_JBNU_FACTS
        self.assertEqual([(facts[i]["deadline_date"], facts[i]["id"]) for i in ("220380", "220621")],
                         [("2026-12-31", "campus-220380"), ("2027-02-28", "campus-220621")])
        for i in ("220380", "220621"):
            self.assertEqual(jbnu.contest_validator.validate_contest(facts[i], datetime(2026, 12, 25, 18, tzinfo=jbnu.KST)), (True, "VALID"))


class DuplicateTitleTest(unittest.TestCase):
    def test_long_title_containing_another_is_duplicate(self):
        seen = {contest_scraper.normalize_title("현대자동차그룹 차량용 앱 개발 공모전")}
        longer = contest_scraper.normalize_title("현대자동차그룹 차량용 앱 개발 공모전 (Code your App into Pleos App Market)")
        self.assertTrue(contest_scraper.is_duplicate_title(longer, seen))
        self.assertFalse(contest_scraper.is_duplicate_title(contest_scraper.normalize_title("AI 공모전 2"), {"ai공모전"}))


class SourceFallbackTest(unittest.TestCase):
    def test_failed_source_keeps_previous_items(self):
        previous = [
            {"id": "wevity-1", "source": "wevity", "title": "이전 위비티"},
            {"id": "fc-ex", "title": "예전 수동 항목 (source 없음)"},
            {"id": "campus-1", "source": "campus", "title": "이전 전북대"},
        ]

        def boom():
            raise wevity.WevityFetchError("timeout")

        sources = [
            ("manual", "수동 등록", lambda: [{"id": "fc-new", "title": "새 수동"}]),
            ("campus", "전북대 공지", lambda: [{"id": "campus-2", "source": "campus", "title": "새 전북대"}]),
            ("wevity", "위비티", boom),
        ]
        with mock.patch.object(contest_scraper, "SOURCES", sources), \
                mock.patch.object(contest_scraper, "load_previous_contests", return_value=previous):
            raw, failed = contest_scraper.collect_raw_contests()

        self.assertEqual(failed, ["위비티"])
        self.assertEqual([c["id"] for c in raw], ["fc-new", "campus-2", "wevity-1"])
        self.assertEqual(raw[0]["source"], "manual")


class SuddenZeroTest(unittest.TestCase):
    """접수 중인 것이 여러 건이던 곳이 갑자기 0건이면 사이트 구조가 바뀐 것으로 보고 예전 값을 둬요"""

    def collect(self, open_count, ended_count=0, source="wevity"):
        day = lambda n: (datetime.now(KST) + timedelta(days=n)).date().isoformat()  # noqa: E731
        previous = [{"id": f"wevity-{i}", "source": source, "title": f"열린 {i}", "deadline_date": day(5)} for i in range(open_count)]
        previous += [{"id": f"wevity-9{i}", "source": source, "title": f"끝난 {i}", "deadline_date": day(-1)} for i in range(ended_count)]
        with mock.patch.object(contest_scraper, "SOURCES", [(source, "위비티", lambda: [])]), \
                mock.patch.object(contest_scraper.fail_alert, "report"), \
                mock.patch.object(contest_scraper, "load_previous_contests", return_value=previous):
            raw, failed = contest_scraper.collect_raw_contests()
        return len(raw), failed

    def test_three_open_ones_vanishing_is_a_failure(self):
        self.assertEqual(self.collect(3), (3, ["위비티"]))

    def test_few_or_ended_ones_may_vanish(self):
        self.assertEqual(self.collect(2), (0, []))
        self.assertEqual(self.collect(1, ended_count=5), (0, []))
        with mock.patch.object(contest_scraper, "SOURCES", [("wevity", "위비티", lambda: [])]), \
                mock.patch.object(contest_scraper, "load_previous_contests", return_value=[{"source": "wevity", "deadline_date": None}] * 5):
            self.assertEqual(contest_scraper.collect_raw_contests(), ([], []))  # 언제 끝나는지 모르는 것은 끝났을 수도 있어요

    def test_hand_registered_ones_may_all_be_taken_down(self):
        self.assertEqual(self.collect(4, source="manual"), (0, []))


class EligibilityTest(unittest.TestCase):
    """학생이 낼 수 없는 공모전은 뺀다 (문장은 2026-12-25 위비티 원문에서 그대로)"""

    def detail(self, target, body):
        info = f'<li><span class="tit">응모대상</span> {target} </li><li><span class="tit">접수기간</span> 2026-12-01 ~ 2027-01-08</li>'
        return wevity.parse_detail(f'<ul class="cd-info-list">{info}</ul><div id="viewContents">{body}</div>', date(2026, 12, 25))

    def test_students_cannot_enter(self):
        for target, body in (("기타", "■ 참가 대상 : 서울대학교 학생"),
                             ("기타", "■ 참가 자격 - AI 온이음 참여 고등학생 - 팀원 전원이 AI 온이음 참여 학생이어야 합니다."),
                             ("기타", "□ 참가 자격은 건설엔지니어링업 등록자로서 도시계획 분야 엔지니어링사업자 또는 기술사사무소 등록자이다."),
                             ("기타", "■ 참가 대상 - 전국 중·고등학교 선생님 누구나"), ("청소년, 기타", "")):
            self.assertIs(self.detail(target, body)["students"], False, body)

    def test_students_can_enter(self):
        for target, body in (("대학생, 기타", ""), ("제한없음", ""), ("일반인, 기타", ""),
                             ("기타", "- 국내외 대학에 재학 중인 학·석·박사 과정 학생"), ("기타", "대한민국 국민이면 누구나"),
                             ("기타", "■ 공모 자격 : 중앙대학교 K-MOOC 강좌를 이수한 누구나")):
            self.assertIs(self.detail(target, body)["students"], True, body)

    def test_contests_for_other_majors_only(self):
        # 토목공학과가 낼 수 없는 것 (응모대상 칸은 '대학생'·'제한없음'인데 본문에만 전공이 적혀 있어요. 문장은 위비티 원문)
        for target, body in (("일반인, 대학생", "■ 응모 대상 : 건축 및 도시 관련 계획 창작물 ▸응모 자격 : 국내외 대학교의 건축·도시 계획 등 관련학과 재학생 ▸주 제 : 건축"),
                             ("대학생", "■ 참가 자격 - 건축관련학과에 재학 또는 휴학 중인 대학생 또는 대학원생 - 1팀 2인 이내"),
                             ("대학생", "■ 참가 자격 - 건축 전공자 1인 1작품"),
                             ("제한없음", "■ 지원 자격 전국 건축 관련 대학(원) 재학생 및 2027년 졸업예정자(건축학, 건축공학, 실내건축, 도시설계 등) · 개인 또는 팀"),
                             ("일반인, 대학생", "■ 지원 자격 - 계획부문 학생부 2년제 대학 이상 건축, 실내건축 및 디자인 관련학과 대학원생(휴학생 포함) - 계획부문 일반부 재학생이거나 휴학생이 아닌 일반인"),
                             ("대학생", "■ 참가자격 본 공모는 건축 전공 학생을 대상으로 하는 국제 공개 공모로서"),
                             ("기타", "■ 참가자격 - 건축, 도시, 조경 및 실내건축 관련 분야의 전공자(재학생 포함)라면 누구나 참여 가능")):
            self.assertIs(self.detail(target, body)["students"], False, body)

    def test_contests_a_civil_student_can_enter(self):
        for target, body in (("대학생, 기타", "■ 참가 자격: 국내 대학(원)생 (전공 무관)"), ("제한없음", "■ 참가 자격 - 전국 누구나 참여 가능 - 전공 및 전문 경력 제한 없음"),
                             ("대학생", "■ 참가 자격 - 토목·건축 관련 학과 재학생"), ("대학생", "■ 지원자격 - 이공계 관련 학과 학부생 및 대학원생"),
                             ("일반인, 대학생", "■ 지원 자격 - 산림, 조경, 건축 등 관련분야 대학(원)생 및 일반인(순수 아마추어)"),
                             ("대학생", "■ 지원 자격 - 전국 대학생 누구나 / 4인 1팀 (학교 ·학과 연합 허용, 전학년 대상)"),
                             ("대학생", "■ 참가 자격 - 전국 대학생 ■ 심사위원 : 건축 관련 학과 교수")):
            d = self.detail(target, body)
            self.assertEqual((d["students"], d["target"]), (True, target), body)

    def test_team_needs_one_architecture_major(self):
        # 건축 전공자가 팀에 한 명 있거나 대표면 토목공학과도 낼 수 있어요: 남기고 그 조건을 보여 줘요 (문장은 위비티 원문)
        for body, need in (("■ 참가 자격 - 전국 대학교 재학생 및 휴학생 (개인 혹은 4인 이내 팀 단위 / 건축 관련 전공자 1인 이상 포함 필수)", "건축 관련 전공자 1인 이상 포함 필수"),
                           ("■ 응시대상: 대학생, 대학원생 ■ 참가자격: 전국 건축 관련 학과 대학(원) 재학생•휴학생. 개인 또는 최대 3인 이하 팀. 다학제 협업 권장하되 최소 1인은 건축 관련 전공자. 졸업생 지원 불가", "최소 1인은 건축 관련 전공자"),
                           ("■ 참가 자격 - 국내/외 대학(원)생 건축 관련 학과 재학생 또는 휴학생 * 개인 또는 3인 이내 팀 단위 참가 가능 (팀 구성 시 구성원 중 건축 관련 학과 1명 이상 필수)", "건축 관련 학과 1명 이상 필수"),
                           ("■ 참가자격 - 국내 대학(대학원) 재(휴)학생으로 개인 혹은 팀 모두 가능 - 단일 참가자 또는 팀구성의 대표는 건축 전공자로 지정", "대표는 건축 전공자")):
            d = self.detail("대학생", body)
            self.assertEqual((d["students"], d["target"]), (True, f"대학생 ({need})"), body)

    def test_unknown_eligibility_is_kept(self):
        # 칸이 비었거나 '기타'뿐이고 본문(포스터 그림)에도 자격이 없으면 못 낸다고 단정하지 않고, 화면은 '원문에서 확인'
        for target, body, shown in (("기타", "", ""), ("", "", ""), ("기타", "■ 시상 : 최우수상 1명 100만원", ""), ("기타", "■ 참가자격: 제한 없음", "제한 없음"),
                                    ("기타", "■ 참가 대상 - 전국 대학교 학생", ""), ("", "■ 응모자격 : 창업에 관심 있는 누구나", "창업에 관심 있는 누구나")):
            d = self.detail(target, body)
            self.assertEqual((d["students"], d["target"]), (True, shown), body)
        self.assertIs(self.detail("기타", "■ 참가 대상 : 전국 고등학생 누구나 ■ 접수: 누구나 쉽게")["students"], False)

    def test_condition_is_shown_instead_of_etc(self):
        self.assertEqual(self.detail("기타", "<p>■ 공모 자격 : 중앙대학교 K-MOOC 강좌를 이수한 누구나</p><p>■ 모집 기간 : ~12. 31.</p>")["target"],
                         "중앙대학교 K-MOOC 강좌를 이수한 누구나")

    def test_cached_detail_without_eligibility_is_read_again(self):
        # 예전 규칙으로 읽어 둔 상세는 같은 날이어도 다시 읽어야 바로 걸러져요
        item = {"id": "wevity-1", "title": "t", "deadline_date": "2026-11-29", "period": "", "target": "", "link": "https://www.wevity.com/?ix=1"}
        cache = {"wevity-1": {"fetched": "2026-12-25", "detail": {"end_date": "2026-11-29", "target": "기타", "students": True}}}
        wevity.enrich_with_details([item], cache, date(2026, 12, 25), get_html=lambda url: WEVITY_DETAIL)
        self.assertEqual(cache["wevity-1"]["detail"]["target"], "대전광역시 소재 대학 재학생 및 휴학생(2~5인 팀 구성)")

    def test_ineligible_contest_is_not_saved(self):
        end = (datetime.now(KST) + timedelta(days=9)).date()
        raw = [{"id": f"wevity-{i}", "source": "wevity_idea", "track": "idea", "title": f"{n} 아이디어 공모전", "organizer": "", "status": "접수중", "link": "https://example.com/1",
                "period": "", "deadline_date": end.isoformat(), "deadline_time": "23:59", **extra} for i, (n, extra) in enumerate((("선생님", {"students": False}), ("축제", {})))]
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(contest_scraper, "collect_raw_contests", return_value=(raw, [])), \
                mock.patch.object(contest_scraper, "DATA_DIR", tmp), mock.patch.object(contest_scraper, "CONTESTS_JSON_PATH", os.path.join(tmp, "contests.json")):
            data, _ = contest_scraper.scrape_civil_contests()
        self.assertEqual([c["id"] for c in data["contests"]], ["wevity-1"])

    def test_rail_land_proposal_for_local_governments_is_off(self):
        # 응모 대상이 지방자치단체·민간 개발 제안자라 학생이 낼 수 없어요
        self.assertNotIn("fc-rail-idle2026", [c["id"] for c in contest_scraper.contest_notice_parser.get_manual_contests()])


class DeadlineTimeTest(unittest.TestCase):
    """위비티 본문에 적힌 마감 시각을 읽어서 마지막 날 저녁까지 남아 있지 않게"""

    def test_time_right_after_the_deadline_day(self):
        for text in ("접수: 2026. 12. 9(수) ~ 2027. 1. 8(금) 18:00까지", "~ 1월 8일(금) 오후 6시까지 제출", "2027년 1월 8일 당일 18시 마감", "기한 1/8(금) 18:00"):
            self.assertEqual(wevity.find_deadline_time(text, "2027-01-08"), "18:00", text)
        self.assertEqual(wevity.find_deadline_time("1월 8일(금) 24시까지", "2027-01-08"), "23:59")

    def test_words_for_the_half_of_the_day(self):
        for text, want in (("밤 12시까지", "23:59"), ("밤 11시까지", "23:00"), ("낮 2시까지", "14:00"), ("낮 12시까지", "12:00"), ("오전 10시까지", "10:00"),
                           ("6시까지", ""), ("5:00까지", ""), ("오전 12시까지", ""), ("6시까지, 온라인은 1월 8일 18:00까지", "18:00")):
            self.assertEqual(wevity.find_deadline_time(f"접수 1월 8일(금) {text}", "2027-01-08"), want, text)

    def test_another_event_on_the_closing_day_is_not_the_deadline(self):
        for text in ("■ 본선 발표: 2027.01.08(금) 10:00", "시상식 1월 8일 14:00까지", "■ 사전 모임\n1월 8일(금) 15:00\n장소: 온라인"):
            self.assertEqual(wevity.find_deadline_time(text, "2027-01-08"), "", text)

    def test_unclear_time_is_left_unknown(self):
        # 다른 날의 시각, 서로 다른 두 시각, 시작 시각, 0시(그날의 시작인지 끝인지 모름)
        for text in ("설명회 1월 5일 14:00", "1월 8일 17:00까지 신청, 1월 8일 18:00까지 제출", "1월 8일 10:00 ~ 1월 9일", "1월 8일 00:00까지", ""):
            self.assertEqual(wevity.find_deadline_time(text, "2027-01-08"), "", text)

    def test_time_reaches_the_card(self):
        item = {"id": "wevity-1", "title": "t", "deadline_date": "2027-01-08", "deadline_time": "23:59", "period": "", "target": ""}
        wevity.apply_detail(item, {"start_date": "2026-12-09", "end_date": "2027-01-08", "deadline_time": "18:00"})
        self.assertEqual((item["deadline_time"], item["period"]), ("18:00", "2026.12.09 ~ 01.08 (18:00 마감)"))


class VideoContestTest(unittest.TestCase):
    def test_video_contests_are_dropped_from_it(self):
        for title in ("2026 SCENE AI·실사 숏드라마 공모전", "제 1회 에임무비 AI 영화 공모전", "무신사 스튜디오 대학생 AI 브랜드 필름 공모전", "NEXMUSE AI Music Video Contest 2027"):
            self.assertFalse(it.is_it({"title": title}), title)
        self.assertTrue(it.is_it({"title": "Video Understanding AI Challenge"}))  # 영상 인식 기술 대회는 남긴다

    def test_video_contests_without_hint_in_title_are_banned(self):
        for title in ("봄날엔 4주년 기념 [봄날엔 Ai런 맛 어때?] 공모전", "ZENprep Global AI Marketing Challenge"):
            ok, reason = contest_scraper.contest_validator.validate_contest({"title": title})
            self.assertFalse(ok)
            self.assertIn("영상", reason)


class IdeaCategoryTest(unittest.TestCase):
    def test_idea_gets_own_category_and_overlap_stays_civil(self):
        end = (datetime.now(timezone(timedelta(hours=9))) + timedelta(days=9)).date()

        def card(cid, title, source, **extra):
            return {"id": cid, "source": source, "title": title, "organizer": "", "status": "접수중", "link": "https://example.com/1",
                    "description": "분야: 건축/건설/인테리어", "period": f"~ {end:%Y.%m.%d} 마감", "deadline_date": end.isoformat(), "deadline_time": "23:59", **extra}

        raw = [card("wevity-1", "도로 안전 아이디어 공모전", "wevity"),
               card("wevity-1", "도로 안전 아이디어 공모전", "wevity_idea", track="idea"),
               card("wevity-2", "대표축제 아이디어 공모전", "wevity_idea", track="idea")]
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(contest_scraper, "collect_raw_contests", return_value=(raw, [])), \
                mock.patch.object(contest_scraper, "DATA_DIR", tmp), \
                mock.patch.object(contest_scraper, "CONTESTS_JSON_PATH", os.path.join(tmp, "contests.json")):
            data, _ = contest_scraper.scrape_civil_contests()
        self.assertEqual({c["id"]: c["category"] for c in data["contests"]}, {"wevity-1": "토목", "wevity-2": "아이디어·AI"})

    def test_failed_source_keeps_previous_items(self):
        keys = [k for k, _, _ in contest_scraper.SOURCES]
        self.assertEqual([contest_scraper.source_of({"source": k}) for k in keys], keys)

    def test_architecture_contests(self):
        for title in ("2026 한국여성건축가협회 학생공모전 (IMAGINING NEW ARCHITECTURE + AI)", "전국건축작품자랑 공모전 2026-2027", "제14회 한옥디자인 국제 공모전",
                      "2027 대한민국 건축대전", "대한민국 건축문화대상", "실내건축 디자인 대회"):
            self.assertTrue(wevity.is_architecture({"title": title}), title)
        for title in ("2027년 부동산경매 낙찰가 맞추기 전국경연대회", "전주한옥마을 이야기 공모전", "아름다운 건축 사진 공모전", "건축 영상 공모전", "건축 상담 봉사 모집", "건축학과 대상 특강"):
            self.assertFalse(wevity.is_architecture({"title": title, "organizer": "자산관리건축건설학부"}), title)

    def test_architecture_gets_own_category_before_idea(self):
        end = (datetime.now(timezone(timedelta(hours=9))) + timedelta(days=9)).date()

        def card(cid, title, source, **extra):
            return {"id": cid, "source": source, "title": title, "organizer": "", "status": "접수중", "link": "https://example.com/1",
                    "description": "분야: 건축/건설/인테리어", "period": f"~ {end:%Y.%m.%d} 마감", "deadline_date": end.isoformat(), "deadline_time": "23:59", **extra}

        fetched = {"wevity": [card("wevity-1", "건축물 내진 설계 공모전", "wevity")],
                   "wevity_arch": [card("wevity-1", "건축물 내진 설계 공모전", "wevity_arch", track="arch"), card("wevity-2", "여성건축가협회 AI 공모전", "wevity_arch", track="arch"),
                                   card("wevity-3", "전국건축작품자랑 공모전 2026-2027", "wevity_arch", track="arch", deadline_source="wevity_detail"),
                                   card("wevity-4", "제1회 건축 설계 경진대회", "wevity_arch", track="arch"), card("wevity-5", "제2회 건축 설계 경진대회", "wevity_arch", track="arch")],
                   # 사전 등록 마감을 마감일로 적은 사이트: 날짜가 달라도 같은 공모전이고, 상세에서 확인한 날짜를 써요
                   "contestkorea_idea": [card("contestkorea-3", "2026-2027 전국건축작품자랑 공모전", "contestkorea_idea", track="idea", deadline_date=(end - timedelta(days=5)).isoformat())],
                   "wevity_idea": [card("wevity-2", "여성건축가협회 AI 공모전", "wevity_idea", track="idea")]}
        sources = [(k, n, lambda k=k: fetched.get(k, [])) for k, n, _ in contest_scraper.SOURCES]
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(contest_scraper, "SOURCES", sources), \
                mock.patch.object(contest_scraper, "DATA_DIR", tmp), \
                mock.patch.object(contest_scraper, "CONTESTS_JSON_PATH", os.path.join(tmp, "contests.json")):
            data, failed = contest_scraper.scrape_civil_contests()
        self.assertEqual(failed, [])
        self.assertEqual({c["id"]: c["category"] for c in data["contests"]}, {"wevity-1": "토목", "wevity-2": "건축", "wevity-3": "건축", "wevity-4": "건축", "wevity-5": "건축"})
        self.assertEqual({c["deadline_date"] for c in data["contests"]}, {end.isoformat()})


class JbnuBoardTitleFilterTest(unittest.TestCase):
    def test_only_contest_like_titles_become_candidates(self):
        # 본문에 '공모'가 들어 있어 검색에 걸린 장학금·졸업·모집 공지는 후보에서 빠져요 (2026-11-25 실제 노출 사례)
        titles = ["AI 바이브 코딩 챌린지 공모전", "2026학년도 AI Agent 활용 문제해결 경진대회 운영 안내",
                  "2027학년도 1학기 국가장학금 1차 신청 및 '신입생 전액 장학금' 안내",
                  "2026학년도 전기 졸업자격인증 신청 안내", "제27기 학생홍보대사 모집 안내"]
        rows = "".join(f'<tr><td class="td-title"><a class="title" onclick="pf_DetailMove(\'{i}\')">{t}</a></td></tr>'
                       for i, t in enumerate(titles))
        resp = mock.MagicMock()
        resp.__enter__.return_value.read.return_value = f"<table><tbody>{rows}</tbody></table>".encode()
        with mock.patch.object(jbnu.urllib.request, "urlopen", return_value=resp):
            found, _ = jbnu.scrape_jbnu_board("https://x", 1, ["공모"], max_pages=1)
        self.assertEqual([f["title"] for f in found], titles[:2])

    def test_table_without_title_links_is_failure(self):
        # 표는 있는데 제목 칸을 못 찾으면(구조 변경) 읽은 것으로 세지 않아요
        resp = mock.MagicMock()
        resp.__enter__.return_value.read.return_value = '<table><tbody><tr><td class="subject">공모전</td></tr></tbody></table>'.encode()
        with mock.patch.object(jbnu.urllib.request, "urlopen", return_value=resp):
            self.assertEqual(jbnu.scrape_jbnu_board("https://x", 1, ["공모"], max_pages=1), ([], 0))

    def test_search_without_any_contest_title_is_failure(self):
        # '공모전'으로 찾았는데 공모전 제목이 하나도 없으면 글자가 깨진 것
        with mock.patch.object(jbnu, "scrape_jbnu_board", return_value=([], 3)), self.assertRaises(jbnu.JbnuFetchError):
            jbnu.fetch_jbnu_contest_notices()

    def test_maintenance_page_without_board_table_is_failure(self):
        # 200으로 온 점검 페이지를 성공으로 세면 전북대 공모전이 조용히 0건이 돼요 → JbnuFetchError 로 이전 항목 유지
        resp = mock.MagicMock()
        resp.__enter__.return_value.read.return_value = "<html><body>시스템 점검 중</body></html>".encode()
        with mock.patch.object(jbnu.urllib.request, "urlopen", return_value=resp):
            found, ok = jbnu.scrape_jbnu_board("https://x", 1, ["공모"], max_pages=1)
            self.assertEqual((found, ok), ([], 0))
            with self.assertRaises(jbnu.JbnuFetchError):
                jbnu.fetch_jbnu_contest_notices()


if __name__ == "__main__":
    unittest.main()


class ResultDateTest(unittest.TestCase):
    def test_find_result_date_picks_latest_announcement(self):
        posted = date(2026, 11, 1)
        text = "접수: 11. 20.(금)까지 ○ 1차 결과 발표 : 2026. 12. 1. ○ 최종 수상자 발표 : 2026. 12. 7.(월) 18:00 ○ 시상식 12. 20."
        self.assertEqual(jbnu.find_result_date(text, posted), "2026-12-07")

    def test_find_result_date_ignores_deadline_and_ceremony(self):
        posted = date(2026, 11, 1)
        self.assertEqual(jbnu.find_result_date("접수 마감 11. 20. / 시상식 12. 20.", posted), "")
        self.assertEqual(jbnu.find_result_date("", posted), "")

    def test_find_result_date_short_dates_roll_year(self):
        posted = date(2026, 11, 25)
        self.assertEqual(jbnu.find_result_date("합격자 발표: 1월 5일", posted), "2027-01-05")

    def test_make_card_carries_result_date(self):
        item = {"pst_id": "1", "title": "공모전", "date": "2026-11-01", "menu": 2377}
        card = jbnu.make_card(item, "결과 발표: 2026. 12. 7.", "", date(2026, 11, 20), "18:00")
        self.assertEqual(card["result_date"], "2026-12-07")

    def test_find_result_date_stops_at_separator_or_next_keyword(self):
        posted = date(2026, 11, 1)
        self.assertEqual(jbnu.find_result_date("결과 발표: 개별 통보 ○ 시상식: 12. 20.", posted), "")
        self.assertEqual(jbnu.find_result_date("결과 안내: 추후 공지 / 접수 마감 11. 30.", posted), "")
        self.assertEqual(jbnu.find_result_date("최종 공고일로부터 3일 이내 제출, 11. 25.까지", posted), "")

    def test_make_card_drops_result_date_not_after_deadline(self):
        item = {"pst_id": "1", "title": "공모전", "date": "2026-11-01", "menu": 2377}
        card = jbnu.make_card(item, "결과 발표: 2026. 11. 10.", "", date(2026, 11, 20), "18:00")
        self.assertEqual(card["result_date"], "")

    def test_find_result_date_poster_line_layout(self):
        posted = date(2026, 11, 1)
        self.assertEqual(jbnu.find_result_date("운영 일정\n결과 발표\n2027. 1. 15.(금) 예정\n세부 내용", posted), "2027-01-15")
        self.assertEqual(jbnu.find_result_date("입상자 발표회: 2026. 11. 5.(목) 16:00", posted), "")
        self.assertEqual(jbnu.find_result_date("최종 발표\n및 심사\n11/27", posted), "")


WEVITY_DETAIL = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures", "wevity_detail.html"), encoding="utf-8").read()


class MoreSourceInfoTest(unittest.TestCase):
    """위비티 상세·데브이벤트 접수 시작일 수집 + 출처 간 교차 검증"""

    def test_devevent_keeps_apply_start_date(self):
        hai = it.parse_devevent_readme(DEVEVENT_MD)[0]
        self.assertEqual(hai["start_date"], "2026-10-26")
        self.assertEqual(hai["period"], "2026.10.26 ~ 01.05 마감")
        hackon = it.parse_devevent_readme(DEVEVENT_MD)[1]
        self.assertEqual(hackon["start_date"], "")  # 접수 기간 없이 행사 일시만

    def test_parse_wevity_detail(self):
        d = wevity.parse_detail(WEVITY_DETAIL, date(2026, 11, 19))
        self.assertEqual((d["start_date"], d["end_date"]), ("2026-11-02", "2026-11-29"))
        # 응모대상 칸은 '기타'뿐이라 본문의 참가대상 줄을 써요
        self.assertEqual((d["target"], d["students"]), ("대전광역시 소재 대학 재학생 및 휴학생(2~5인 팀 구성)", True))
        self.assertEqual(d["deadline_time"], "23:59")
        self.assertEqual((d["prize_total"], d["prize_first"]), ("1천만원이하", "50만원"))
        self.assertTrue(d["homepage"].startswith("https://www.djtc.kr/"))
        self.assertEqual(d["result_date"], "")  # '발표평가 및 시상'은 결과 발표가 아님
        self.assertIsNone(wevity.parse_detail("<html>점검중</html>", date(2026, 11, 19)))

    def test_apply_detail_cross_checks_list_deadline(self):
        item = {"id": "wevity-1", "title": "t", "deadline_date": "2026-11-28", "period": "~ 2026.11.28 마감", "target": ""}
        detail = {"start_date": "2026-11-02", "end_date": "2026-11-29", "target": "대학생", "prize_total": "1천만원이하",
                  "prize_first": "50만원", "homepage": "https://x.kr", "result_date": ""}
        msg = wevity.apply_detail(item, detail)
        self.assertIn("2026-11-28", msg)
        self.assertEqual((item["deadline_date"], item["start_date"]), ("2026-11-29", "2026-11-02"))
        self.assertEqual(item["period"], "2026.11.02 ~ 11.29 마감")
        self.assertEqual((item["target"], item["prize_first"], item["deadline_source"]), ("대학생", "50만원", "wevity_detail"))
        same = {"id": "wevity-2", "title": "t", "deadline_date": "2026-11-29", "period": "", "target": ""}
        self.assertEqual(wevity.apply_detail(same, detail), "")

    def test_enrich_uses_cache_and_caps_fetches(self):
        today = date(2026, 11, 19)
        items = [{"id": f"wevity-{i}", "title": "t", "deadline_date": "2026-11-29", "period": "", "target": "",
                  "link": f"https://www.wevity.com/?ix={i}"} for i in range(4)]
        cache = {"wevity-0": {"fetched": "2026-11-19", "rule": wevity.TARGET_RULE, "detail": {"start_date": "2026-11-01", "end_date": "2026-11-29",
                 "target": "", "students": True, "prize_total": "", "prize_first": "", "homepage": "", "result_date": ""}}}
        fetched = []
        def fake_get(url):
            fetched.append(url)
            return WEVITY_DETAIL
        wevity.enrich_with_details(items, cache, today, get_html=fake_get, max_fetch=2)
        self.assertEqual(len(fetched), 2)                      # 캐시 1건은 다시 안 받고, 새 3건 중 2건까지만
        self.assertEqual(items[0]["start_date"], "2026-11-01")  # 캐시 사용
        self.assertEqual(items[1]["start_date"], "2026-11-02")  # 새로 받은 상세
        self.assertNotIn("start_date", items[3])               # 이번 회차 한도 초과 → 다음 회차에
        self.assertIn("wevity-1", cache)

    def test_merge_duplicates_cross_checks_sources(self):
        dev = {"id": "wevity-9", "source": "devevent", "title": "항만 AI 기술 공모전", "deadline_date": "2026-12-03",
               "start_date": "2026-09-30", "period": "2026.09.30 ~ 12.03 마감", "target": ""}
        wev = {"id": "wevity-9", "source": "wevity", "title": "항만 AI 기술 공모전", "deadline_date": "2026-12-02",
               "deadline_source": "wevity_detail", "start_date": "", "period": "~ 2026.12.02 마감", "target": "대학생"}
        kept, notes = contest_scraper.merge_duplicates([dev, wev])
        self.assertEqual(len(kept), 1)
        self.assertEqual(kept[0]["deadline_date"], "2026-12-02")   # 상세 페이지로 확인한 마감일 우선
        self.assertEqual(kept[0]["start_date"], "2026-09-30")      # 빈 칸은 다른 출처로 채움
        self.assertEqual(kept[0]["target"], "대학생")
        self.assertEqual(len(notes), 1)
        self.assertIn("2026-12-03", notes[0])
        same = dict(dev, deadline_date="2026-12-02")
        self.assertEqual(contest_scraper.merge_duplicates([same, wev])[1], [])

    def test_merging_keeps_the_known_closing_time(self):
        def merged(a, b):
            base = {"title": "대학생 PR 아이디어 공모전", "deadline_date": "2027-01-05", "deadline_time": "23:59", "start_date": "2026-11-02", "period": "2026.11.02 ~ 01.05 마감"}
            [c], _ = contest_scraper.merge_duplicates([{**base, "id": "1", **a}, {**base, "id": "2", **b}])
            return c["deadline_time"], c["period"]
        dev, wev = {"source": "devevent"}, {"source": "wevity_idea", "deadline_time": "17:59", "period": "2026.11.02 ~ 01.05 (17:59 마감)"}
        for pair in ((dev, wev), (wev, dev)):
            self.assertEqual(merged(*pair), ("17:59", "2026.11.02 ~ 01.05 (17:59 마감)"))
        # 사람이 등록한 시각은 그대로
        hand = {"source": "manual", "period": "2026.11.02 ~ 01.05 (23:59 마감)"}
        self.assertEqual(merged(hand, wev), ("23:59", "2026.11.02 ~ 01.05 (23:59 마감)"))

    def test_slightly_different_titles_are_the_same_contest(self):
        def merged(a, b, end="2026-12-27"):
            cards = [{"id": i, "source": s, "title": t, "deadline_date": d} for i, s, t, d in (("wevity-1", "wevity", a, "2026-12-27"), ("ck-2", "contestkorea", b, end))]
            return len(contest_scraper.merge_duplicates(cards)[0])
        jst = ("2026 JST공유대학(원) 드림업(Dream Up) 기업분석 & 창업아이디어 경진대회", "2026학년도 JST공유대학 드림업(Dream-Up) 기업분석 & 창업아이디어 경진대회")
        self.assertEqual(merged(*jst), 1)
        self.assertEqual(merged(*jst, end="2026-12-28"), 2)  # 마감일이 다르면 다른 공모전
        self.assertEqual(merged("AI Co-Scientist Challenge Korea Track 1", "AI Co-Scientist Challenge Korea Track 2"), 2)

    def test_only_notes_in_brackets_may_differ(self):
        def left(*cards):
            return [c["title"] for c in contest_scraper.merge_duplicates(
                [{"id": f"{s}-{i}", "source": s, "deadline_date": "2027-01-08", "title": t, **x} for i, (s, t, x) in enumerate(cards)])[0]]
        # 2026-10~12월에 실제로 두 번 실렸던 같은 공모전
        for a, b in (("AI 활용 전력설비 정비 및 안전지원 서비스 아이디어 공모전 (한전KPS)", "한전KPS AI 활용 전력설비 정비 및 안전지원 서비스 아이디어 공모전"),
                     ("[한국체육산업개발] 공공데이터 활용 경진대회", "[한국체육산업개발(주)] 공공데이터 활용 경진대회")):
            self.assertEqual(left(("devevent", a, {}), ("wevity_it", b, {})), [a])
        # 이름이 비슷한 다른 공모전은 둘 다 남아요 (하나로 합쳐지면 한쪽이 사라져요)
        school = "제5회 전국 교량모형 아이디어 경진대회 "
        for a, b in (("전북대학교 창업 아이디어 경진대회", "충북대학교 창업 아이디어 경진대회"), (school + "고등부", school + "대학부"), (school + "(고등부)", school + "(대학부)")):
            self.assertEqual(left(("wevity", a, {}), ("contestkorea", b, {})), [a, b])
        self.assertEqual(len(left(("devevent", "지역 문제 해결 해커톤 대회 (서울)", {}), ("devevent", "지역 문제 해결 해커톤 대회 (부산)", {}))), 2)
        # 교내 게시판은 같은 공지를 문구만 바꿔 다시 올려요 (2026-11 실제 글)
        repost = "[SW중심대학사업단] 2026년 SW융합 포트폴리오 공모전 안내 "
        self.assertEqual(len(left(("campus", repost + "(접수기한: ~11.15.(일))", {}), ("campus", repost + "(~11.15.까지 접수)", {}), ("campus", repost, {}))), 1)
        self.assertEqual(jbnu.repost_key("(교육혁신본부) 학습지원 리디자인 공모전 재안내"), jbnu.repost_key("학습지원 리디자인 공모전 안내"))
        # 학생이 못 내는 부문에 전체 공모전이 딸려 빠지지 않게
        self.assertEqual(left(("wevity", school + "고등부", {"students": False}), ("contestkorea", school, {})), [school + "고등부", school])

    def test_ineligible_mark_survives_merging(self):
        base = {"title": "중·고등학교 선생님 아이디어 공모전", "deadline_date": "2027-02-05"}
        for marked in (0, 1):
            pair = [{**base, "id": "ck-1", "source": "contestkorea_idea"}, {**base, "id": "wevity-1", "source": "wevity_idea"}]
            pair[marked]["students"] = False
            self.assertIs(contest_scraper.merge_duplicates(pair)[0][0].get("students"), False)
            pair[0] = {**pair[0], "title": pair[0]["title"] + " 참가자 모집"}  # 제목 끝말만 달라도 같은 공모전
            [c] = contest_scraper.merge_duplicates(pair)[0]
            self.assertIs(c.get("students"), False)

    def test_midnight_is_not_a_known_closing_time(self):
        # 데브이벤트가 시각을 모를 때 넣는 00:00 이 '(00:00 마감)'으로 보이면 하루 일찍 끝난 것처럼 보여요
        base = {"title": "대학생 PR 아이디어 공모전", "deadline_date": "2027-01-05", "start_date": "2026-11-02"}
        [c], _ = contest_scraper.merge_duplicates([{**base, "id": "1", "source": "wevity", "deadline_time": "23:59"}, {**base, "id": "2", "source": "devevent", "deadline_time": "00:00"}])
        self.assertEqual((c["deadline_time"], c["period"]), ("23:59", "2026.11.02 ~ 01.05 마감"))

    def test_hand_registered_deadline_wins_over_wevity_detail(self):
        # 위비티가 준 날짜가 틀려서 사람이 주최 측 누리집을 보고 등록한 경우 (2026-12 창업경진대회: 신청 1.8 18:00, 위비티 1.10)
        hand = {"id": "wevity-9", "source": "manual", "title": "창업경진대회", "deadline_date": "2027-01-08", "deadline_time": "18:00",
                "start_date": "2026-12-09", "period": "2026.12.09 ~ 01.08 (18:00 마감)"}
        wev = {"id": "wevity-9", "source": "wevity_idea", "title": "창업경진대회", "deadline_date": "2027-01-10", "deadline_time": "23:59",
               "deadline_source": "wevity_detail", "start_date": "2026-12-14", "period": "2026.12.14 ~ 01.10 마감"}
        [c], _ = contest_scraper.merge_duplicates([hand, wev])
        self.assertEqual((c["deadline_date"], c["deadline_time"], c["period"]), ("2027-01-08", "18:00", "2026.12.09 ~ 01.08 (18:00 마감)"))

    def test_closed_hand_registered_contest_is_not_revived_by_other_sources(self):
        # 신청은 어제 끝났는데 위비티는 내일(작품 제출일)까지라고 해요: 사람이 적은 마감을 따라 빠져야 해요
        day = lambda n: (datetime.now(jbnu.KST) + timedelta(days=n)).date().isoformat()  # noqa: E731
        def card(source, cid, deadline, **extra):
            return {"id": cid, "source": source, "title": "전국 대학생 창업경진대회", "organizer": "", "status": "접수중", "link": "https://example.com/1",
                    "period": "", "deadline_date": deadline, "deadline_time": "23:59", "track": "idea", **extra}

        def run(manual, others):
            sources = [("manual", "수동 등록", contest_scraper.contest_notice_parser.get_manual_contests), ("wevity_idea", "위비티 아이디어", lambda: others)]
            with tempfile.TemporaryDirectory() as tmp, mock.patch.object(contest_scraper, "SOURCES", sources), \
                    mock.patch.object(contest_scraper.contest_notice_parser, "MANUAL_CONTESTS", manual), \
                    mock.patch.object(contest_scraper, "extract_external_contest_image", return_value=""), \
                    mock.patch.object(contest_scraper, "DATA_DIR", tmp), \
                    mock.patch.object(contest_scraper, "CONTESTS_JSON_PATH", os.path.join(tmp, "contests.json")):
                return [c["id"] for c in contest_scraper.scrape_civil_contests()[0]["contests"]]

        others = [card("wevity_idea", "wevity-9", day(1), deadline_source="wevity_detail"), card("wevity_idea", "ck-5", day(1))]
        self.assertEqual(run([card("manual", "wevity-9", day(-1))], [dict(c) for c in others]), [])
        # 오래전에 끝난 등록은 다음 회차 공모전을 막지 않아요
        self.assertEqual(run([card("manual", "fc-old", day(-60))], [dict(others[0])]), ["wevity-9"])

    def test_startup_contest_is_registered_with_the_official_deadline(self):
        # 공식 신청 포털: 참가자 개별 신청 2026.12.9 ~ 2027.1.8 18:00. id 는 위비티와 같게 둬서 이미 저장한 사람의 책갈피가 이어져요
        [c] = [c for c in contest_scraper.contest_notice_parser.MANUAL_CONTESTS if c["id"] == "wevity-112862"]
        self.assertEqual((c["deadline_date"], c["deadline_time"], c["track"]), ("2027-01-08", "18:00", "idea"))
        self.assertTrue(c["link"].startswith("https://inclusive-startup.ai.studio"))


class FuzzyResultDateTest(unittest.TestCase):
    """'11월 말' '12월 중'처럼 날짜 없이 적힌 발표 시기도 글자 그대로 남김 (계산용 대략 날짜 + 표시용 글자)"""

    def test_fuzzy_month_phrases_from_real_posters(self):
        p = date(2026, 11, 1)
        self.assertEqual(jbnu.find_result_info("결과 발표 / 시상 : 11월 말\n시상 내역", p), ("2026-11-30", "11월 말"))
        self.assertEqual(jbnu.find_result_info("결과발표. 2026. 12월 중 * 수상 결과 발표 일정은 변경", p), ("2026-12-20", "12월 중"))
        self.assertEqual(jbnu.find_result_info("수상발표 및 시상\n'26. 11월 말 / 12월 중\n(일정 추후 확정)", p), ("2026-11-30", "11월 말"))
        self.assertEqual(jbnu.find_result_info("합격자 발표: 1월 초", date(2026, 11, 25)), ("2027-01-10", "1월 초"))
        self.assertEqual(jbnu.find_result_info("최종 결과 안내: 12월 하순", p), ("2026-12-31", "12월 하순"))

    def test_exact_date_has_no_label_and_none_is_empty(self):
        p = date(2026, 11, 1)
        self.assertEqual(jbnu.find_result_info("최종 수상자 발표 : 2026. 12. 7.(월)", p), ("2026-12-07", ""))
        self.assertEqual(jbnu.find_result_info("결과 발표: 개별 통보", p), ("", ""))

    def test_make_card_carries_result_label(self):
        item = {"pst_id": "1", "title": "공모전", "date": "2026-11-01", "menu": 2377}
        card = jbnu.make_card(item, "결과 발표: 12월 중", "", date(2026, 11, 20), "18:00")
        self.assertEqual((card["result_date"], card["result_label"]), ("2026-12-20", "12월 중"))
