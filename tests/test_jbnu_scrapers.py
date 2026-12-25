import os
import sys
import unittest
from datetime import date, datetime, timedelta
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import jbnu_scraper  # noqa: E402
import swuniv_scraper  # noqa: E402


class AlbaDeadlineTest(unittest.TestCase):
    def test_dday_counts_from_today_not_registration_date(self):
        today = date(2026, 10, 28)
        # 10/27 등록 · D-23 공고의 실제 마감은 11/20 (등록일 기준으로 더하면 11/19가 됨)
        self.assertEqual(jbnu_scraper.deadline_from_dday("D-23", today), "2026-11-20")
        self.assertEqual(jbnu_scraper.deadline_from_dday("D-day", today), "2026-10-28")
        self.assertIsNone(jbnu_scraper.deadline_from_dday("상시모집", today))

    def test_work_date_rolls_into_next_year(self):
        reg = datetime(2026, 12, 20)
        self.assertEqual(jbnu_scraper.infer_work_date(1, 5, reg), datetime(2027, 1, 5))
        self.assertEqual(jbnu_scraper.infer_work_date(12, 24, reg), datetime(2026, 12, 24))


class AlbaWageTest(unittest.TestCase):
    def parse(self, wage, time_="평일", title="알바 구합니다"):
        return jbnu_scraper.parse_wage_and_work_condition("가게", title, wage, time_)

    def test_no_hardcoded_past_posting_text(self):
        r = self.parse("18만원")
        self.assertNotIn("9/15", r["pay_subtext"])
        r = self.parse("20만원", title="페스티벌 스태프")
        self.assertNotIn("2일", r["wage_display"])

    def test_plain_amount_with_specific_date_is_daily(self):
        r = self.parse("80,000", time_="10월31일 (11:30~17:30)")
        self.assertEqual((r["wage_type"], r["sort_wage"]), ("daily", 80000))
        self.assertEqual(self.parse("60,000", time_="오전 7-9시")["wage_type"], "negotiable")

    def test_large_plain_amount_is_monthly(self):
        for raw in ("1,500,000", "2800000"):
            r = self.parse(raw)
            self.assertEqual(r["wage_type"], "monthly")
            self.assertEqual(r["hourly_wage"], 0)

    def test_negotiable_has_no_invented_hourly(self):
        r = self.parse("협의")
        self.assertEqual((r["wage_type"], r["sort_wage"], r["hourly_wage"]), ("negotiable", 0, 0))


class AlbaWeeklyHoursTest(unittest.TestCase):
    def test_parsed_from_explicit_days_and_times(self):
        cases = {
            "월~금 16:00-22:00": 30,
            "월-금 오후 2-7시": 25,
            "평일 1:30~8:30": 35,                     # 오후 표기 없는 1:30~8:30
            "월수금 4:30-8:30": 12,
            "화 목 시간: 3시 50분~7시 30분": 7.3,
            "15:00-20:00 (주4일)": 20,                # 요일 정보가 뒤에 오는 경우
            "주5일 2시20분~6시20분": 20,
            "평일 16:30~20:30 / 토요일 09:00~13:00": 24,   # 요일별 시간 합산
            "월 16:30-21:00 화 15:30-21:00": 10,
            "수요일 22시~04시 금요일 21시~04시": 13,      # 자정 넘김
            "토요일, 일요일 11시30분 - 2시 20분": 5.7,
            "일 - 목 23시 ~ 08시 , 금 - 토 24시 ~ 08시": 61,  # 주를 넘어가는 요일 범위
        }
        for text, expected in cases.items():
            self.assertEqual(jbnu_scraper.parse_weekly_hours(text), expected, text)

    def test_ambiguous_or_incomplete_is_none(self):
        for text in [
            "16:30-20:30",                                   # 요일 없음
            "평일", "토, 일",                                  # 시간 없음
            "4~6시간", "2시간 ~ 4시간",                          # 하루 근무시간 범위
            "A조 : 오후 1시~4시 / B조 : 오후 2시~5시",            # 선택지
            "3시~8시 또는 3시~9시30",
            "주 2~3회", "월,수,금, 토, 일(6시~10시 사이) 주2회 선택",
            "월-금 13:00~18:00 / 09:00~15:00(1시간 휴게포함)",    # 요일 없는 대안 시간
            "10월 31일 토요일 10:30 ~ 16:30",                   # 단발 근무
            "월~일(협의 가능) / 10:30~23:00",                    # 영업시간 (주 84시간 초과)
            "협의", "",
        ]:
            self.assertIsNone(jbnu_scraper.parse_weekly_hours(text), text)

    def test_month_word_is_not_monday(self):
        self.assertIsNone(jbnu_scraper.parse_weekly_hours("월급제 16:00-22:00"))


class AlbaWageRealTextTest(unittest.TestCase):
    """2026-12-25 게시판에 실제로 있던 급여 문구"""

    def shown(self, wage, title="알바 구합니다"):
        r = jbnu_scraper.parse_wage_and_work_condition("가게", title, wage, "평일")
        return r["wage_type"], r["wage_display"], r["sort_wage"]

    def test_yearly_pay_and_honorarium_are_not_hourly(self):
        self.assertEqual(self.shown("연봉 3200~40000"), ("negotiable", "연봉 3200~40000", 0))
        self.assertEqual(self.shown("30,000", "전북대학교병원)) 연구참여자 모집합니다./20분/사례비3만원"), ("negotiable", "사례비 30,000원", 0))
        self.assertEqual(self.shown("건당 5000원")[0], "negotiable")

    def test_meaningless_wage_is_not_shown_as_is_or_made_up(self):
        # '22'·'.'·'0' 만 적힌 공고: 숫자만 덩그러니 보이거나, 공고에 없는 '면접 후 협의'로 바뀌었어요
        for wage in ("22", ".", "-", "0", "111", ""):
            self.assertEqual(self.shown(wage), ("negotiable", "급여 원문 확인", 0), wage)
        self.assertEqual(self.shown("협의")[1], "급여 협의")
        self.assertEqual(self.shown("2.800.000")[1], "2.800.000")
        self.assertEqual(self.shown("350")[1], "350 (단위는 원문 확인)")  # 월 350만원일 듯하지만 공고엔 단위가 없어요

    def test_monthly_range_shows_both_ends(self):
        self.assertEqual(self.shown("월 200~350만원"), ("monthly", "월 2,000,000원 ~ 3,500,000원", 2000000))
        self.assertEqual(self.shown("250만원 ~"), ("monthly", "월 2,500,000원 이상", 2500000))
        self.assertEqual(self.shown("270만원"), ("monthly", "월 2,700,000원", 2700000))

    def test_several_amounts_are_shown_as_written(self):
        self.assertEqual(self.shown("전임,월 180만원 중등 파트 -월 120만원"), ("monthly", "전임,월 180만원 중등 파트 -월 120만원", 1200000))
        self.assertEqual(self.shown("180만원, 220만원"), ("monthly", "월 180만원, 220만원", 1800000))
        self.assertEqual(self.shown("2월까지 15000원 3월부터 17000원"), ("hourly", "2월까지 15000원 3월부터 17000원", 15000))

    def test_hourly_range_and_floor(self):
        self.assertEqual(self.shown("시급 15,000-20,000 협의"), ("hourly", "시급 15,000원 ~ 20,000원", 15000))
        self.assertEqual(self.shown("시급 30,000~35,000"), ("hourly", "시급 30,000원 ~ 35,000원", 30000))
        for raw in ("시급 14000이상 경력제 차등지급", "시급 14,000원~", "14000~추후협의", "시급제 14000원 시작"):
            self.assertEqual(self.shown(raw), ("hourly", "시급 14,000원 이상", 14000), raw)
        for raw in ("시급 11,000원 / (장기근무자 장학보조금 지급 월 10만원)", "11,000", "시급: 11,000원", "시급 [11,000원] (주휴수당 별도 지급)", "시간 당 11,000원"):
            self.assertEqual(self.shown(raw), ("hourly", "시급 11,000원", 11000), raw)


class AlbaUnclearAmountTest(unittest.TestCase):
    """단위 없이 큰 금액만 적힌 글: '100,000'이 '시급 10,000원', 4시간 일의 '40,000'이 '시급 40,000원'으로 보였어요"""

    def test_amount_without_a_unit(self):
        shown = AlbaWageRealTextTest.shown
        for raw in ("100,000", "40,000", "50,000원", "130000"):
            amount = f"{int(raw.strip('원').replace(',', '')):,}원"
            self.assertEqual(shown(self, raw), ("negotiable", f"{amount} (단위는 원문 확인)", 0), raw)
        self.assertEqual(shown(self, "시급 40,000원"), ("hourly", "시급 40,000원", 40000))
        self.assertEqual(shown(self, "30,000"), ("hourly", "시급 30,000원", 30000))
        self.assertEqual(shown(self, "1회 100,000원")[:2], ("negotiable", "1회 100,000원"))


def alba_row(pst_id, title, dday="D-5", wage="시급 11,000원", company="가게"):
    return (f'<tr class="tr-normal"><td class="td-type-01">{company}</td><td><div class="dday">{dday}</div>'
            f'<a href="javascript:;" class="title" onclick="pf_DetailMove(\'{pst_id}\')"><font style="display:inline-block;">{title}</font></a>'
            f'<div class="type-01"><dt>매장</dt><dd>{wage}</dd></div><div class="deadline">2026-12-20</div></td></tr>')


class AlbaBoardTest(unittest.TestCase):
    def scrape(self, pages, **kw):
        """pages: 쪽 번호 → HTML(또는 예외). 반환: 저장된 목록"""
        import tempfile

        def fake(req, timeout=0):
            got = pages.get(int(req.full_url.rsplit("=", 1)[1]), alba_row(999, "지난 글", dday="접수마감"))
            if isinstance(got, Exception):
                raise got
            resp = mock.MagicMock()
            resp.__enter__.return_value.read.return_value = f"<table>{got}</table>".encode()
            return resp
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(jbnu_scraper.urllib.request, "urlopen", side_effect=fake), \
                mock.patch.object(jbnu_scraper, "DATA_DIR", tmp), mock.patch.object(jbnu_scraper, "JBNU_JSON_PATH", os.path.join(tmp, "a.json")):
            return jbnu_scraper.scrape_jbnu_albas(**kw)["jobs"]

    def test_reads_eight_pages(self):
        jobs = self.scrape({p: alba_row(p, f"글 {p}") for p in range(1, 12)})
        self.assertEqual([j["id"] for j in jobs], [str(p) for p in range(1, 9)])

    def test_one_unreadable_page_keeps_the_old_list(self):
        # 한 쪽만 못 읽어도 목록이 조용히 줄어들어요 → 실패로 보고 예전 파일을 둠
        with self.assertRaises(jbnu_scraper.AlbaFetchError):
            self.scrape({1: alba_row(1, "글"), 2: OSError("timeout"), 3: alba_row(3, "글")})
        # 응답은 왔는데 글이 한 줄도 없는 쪽도 마찬가지 (이 게시판은 끝을 넘긴 쪽 번호에도 마지막 쪽 글을 줘요)
        with self.assertRaises(jbnu_scraper.AlbaFetchError):
            self.scrape({1: "", 2: alba_row(2, "글")})

    def test_rows_without_a_readable_deadline(self):
        rows = alba_row(1, "글") + alba_row(2, "글", dday="") + alba_row(3, "글", dday="D-day") + alba_row(4, "글", dday="접수마감")
        self.assertEqual([j["id"] for j in self.scrape({1: rows}, max_pages=1)], ["1", "3"])
        with self.assertRaises(jbnu_scraper.AlbaFetchError):  # 절반 넘게 못 읽으면 글자 깨짐·구조 변경
            self.scrape({1: alba_row(1, "글") + alba_row(2, "글", dday="??") + alba_row(3, "글", dday="??")}, max_pages=1)

    def test_title_letters_and_category(self):
        jobs = self.scrape({1: alba_row(1, "&lt;에코시티&gt; 선생님 &#034;급히&#034; 구합니다") + alba_row(2, "[전주 아세안홀] 전시 현장 안내원")
                            + alba_row(3, "주말 홀서빙 구합니다") + alba_row(4, "레스토랑에서 홀 아르바이트")})
        self.assertEqual(jobs[0]["title"], '<에코시티> 선생님 "급히" 구합니다')
        food = jbnu_scraper.CATEGORY_MAP["외식"]["name"]
        self.assertEqual([j["category_name"] == food for j in jobs], [False, False, True, True])


class AlbaFailureTest(unittest.TestCase):
    def test_unreachable_board_raises_and_keeps_file(self):
        with mock.patch.object(jbnu_scraper.urllib.request, "urlopen", side_effect=OSError("down")), \
                mock.patch.object(jbnu_scraper.os, "replace") as replace:
            with self.assertRaises(jbnu_scraper.AlbaFetchError):
                jbnu_scraper.scrape_jbnu_albas(max_pages=1)
            replace.assert_not_called()

    def test_page_without_rows_raises_and_keeps_file(self):
        # 200으로 온 점검 페이지·구조 변경: 빈 목록으로 덮어쓰지 않고 실패(알림)
        resp = mock.MagicMock()
        resp.__enter__.return_value.read.return_value = "<html><body>시스템 점검 중입니다</body></html>".encode()
        with mock.patch.object(jbnu_scraper.urllib.request, "urlopen", return_value=resp), \
                mock.patch.object(jbnu_scraper.os, "replace") as replace:
            with self.assertRaises(jbnu_scraper.AlbaFetchError):
                jbnu_scraper.scrape_jbnu_albas(max_pages=1)
            replace.assert_not_called()


class SwunivPeriodTest(unittest.TestCase):
    ref = date(2026, 10, 28)

    def period(self, text, ref=None):
        return swuniv_scraper.parse_period_from_string(text, ref=ref or self.ref)

    def test_digits_without_separator_are_not_split(self):
        # '17:00'의 17이 1월 7일로, '27'이 2월 7일로 해석되던 문제
        self.assertIsNone(self.period("-일시: 2026.08.19(수) 13:20 ~ 17:00 -장소"))
        self.assertEqual(self.period("신청기간: 2026. 5. 21.(목) ~ 27.(수)", ref=date(2026, 5, 21)),
                         (date(2026, 5, 21), date(2026, 5, 27)))

    def test_year_inference_after_new_year(self):
        # 12월에 올라온 '~ 1.15' 공고는 다음 해 1월 15일
        end = self.period("모집 (~1.15까지)", ref=date(2026, 12, 10))[1]
        self.assertEqual(end, date(2027, 1, 15))
        self.assertEqual(self.period("12.20 ~ 1.10 동계 캠프")[1], date(2027, 1, 10))

    def test_range_without_years_is_the_one_nearest_to_the_post(self):
        # 1월에 올라온 '12.20 ~ 1.10' 은 이번 겨울 (2028년 1월로 읽어 1년 내내 남았어요)
        self.assertEqual(self.period("12.20 ~ 1.10", ref=date(2027, 1, 3)), (date(2026, 12, 20), date(2027, 1, 10)))
        self.assertEqual(self.period("9.1 ~ 2.28", ref=date(2026, 9, 1)), (date(2026, 9, 1), date(2027, 2, 28)))
        self.assertEqual(self.period("4.27 ~ 12.6", ref=date(2026, 5, 12)), (date(2026, 4, 27), date(2026, 12, 6)))

    def test_two_digit_year(self):
        self.assertEqual(self.period("26.10.27(화) ~ 26.11.08(일)"), (date(2026, 10, 27), date(2026, 11, 8)))

    def test_parse_dday_single_date_uses_inferred_year(self):
        now = datetime(2026, 12, 20, 10, 0, tzinfo=swuniv_scraper.KST)
        self.assertEqual(swuniv_scraper.parse_dday("~ 1/10", now)["deadline_date"], "2027-01-10")

    def test_manual_fact_only_matches_exact_title(self):
        self.assertIn("2026년 외부 경진대회 및 학회 참가 지원 안내", swuniv_scraper.MANUAL_NOTICE_FACTS)
        self.assertNotIn("2027년 외부 경진대회 및 학회 참가 지원 안내", swuniv_scraper.MANUAL_NOTICE_FACTS)


class SwunivDuplicateTest(unittest.TestCase):
    def test_same_program(self):
        self.assertTrue(swuniv_scraper.is_same_program(
            "2026 동계 일본 해외 인턴십 프로그램 참가자 모집", "[모집] 2026 동계 일본 해외 인턴십 프로그램 참가자 모집 안내"))

    def test_different_programs_sharing_generic_words(self):
        self.assertFalse(swuniv_scraper.is_same_program(
            "2026 동계 일본 해외 인턴십 프로그램 참가자 모집", "2026 SW 코딩캠프 프로그램 참가자 모집"))


class SwunivFailureTest(unittest.TestCase):
    def test_both_boards_unreachable_raises(self):
        with mock.patch.object(swuniv_scraper, "safe_fetch", return_value=None), \
                mock.patch.object(swuniv_scraper.os, "replace") as replace:
            with self.assertRaises(swuniv_scraper.SwunivFetchError):
                swuniv_scraper.save_swuniv_programs()
            replace.assert_not_called()

    def test_boards_open_but_without_rows_raise(self):
        with mock.patch.object(swuniv_scraper, "safe_fetch", return_value="<html><body>점검 중</body></html>"), \
                mock.patch.object(swuniv_scraper.os, "replace") as replace:
            with self.assertRaises(swuniv_scraper.SwunivFetchError):
                swuniv_scraper.save_swuniv_programs()
            replace.assert_not_called()

    def test_one_board_unreadable_raises(self):
        # 한 게시판만 실패해도 저장하지 않아요 (그 게시판 항목이 조용히 사라지지 않게)
        def fake(url):
            return None if "gc=Program" in url else "<table><tbody><tr>" + "<td>1</td>" * 5 + "</tr></tbody></table>"
        with mock.patch.object(swuniv_scraper, "safe_fetch", side_effect=fake), \
                mock.patch.object(swuniv_scraper.os, "replace") as replace:
            with self.assertRaises(swuniv_scraper.SwunivFetchError):
                swuniv_scraper.save_swuniv_programs()
            replace.assert_not_called()


class SwunivAlwaysOpenTest(unittest.TestCase):
    """'상시'라는 말이 있어도 끝 날짜가 적혀 있으면 그 날짜를 따라요"""

    def notices(self, body, title="J-Point 장학생 선발 안내"):
        posted = datetime.now(swuniv_scraper.KST).date() - timedelta(days=24)
        board = f'<table><tbody><tr><td>1</td><td><a href="https://swuniv.jbnu.ac.kr/main/jbnusw?gc=605XOAS&do=view&bwrite_id=T1">{title}</a></td><td>a</td><td>b</td><td>{posted:%Y.%m.%d}</td></tr></tbody></table>'
        view = f'<div class="board_view"><div class="content_wrap">{body}</div></div>'
        with mock.patch.object(swuniv_scraper, "safe_fetch", side_effect=lambda u: view if "do=view" in u else board):
            return swuniv_scraper.fetch_swuniv_notices(max_pages=1)

    def test_end_date_wins_over_the_word(self):
        today = datetime.now(swuniv_scraper.KST).date()
        past, future = today - timedelta(days=19), today + timedelta(days=9)
        self.assertEqual(self.notices(f"포인트 신청: 상시 신청 (~{past.month}. {past.day}. 마감) 장학생 신청: {past.month}. 1. ~ {past.month}. {past.day}."), [])
        self.assertEqual(self.notices(f"모집시기 : 상시 운영기간 : {past:%Y. %m. %d.} ~ {past:%Y. %m. %d.}"), [])
        [n] = self.notices(f"상시 모집 (운영기간 {past:%Y. %m. %d.} ~ {future:%Y. %m. %d.})")
        self.assertEqual((n["days_left"], n["deadline_date"]), (9, future.isoformat()))

    def test_other_ranges_in_the_text_are_not_the_deadline(self):
        # '평점 3.0 ~ 4.5'가 4월 5일 마감이 되고, 지난 학기 '인정기간'이 있으면 상시 모집 글이 사라졌어요
        for text in ("평점 3.0 ~ 4.5 이상", "활동 인정기간 2026.3.2 ~ 2026.8.31", "활동 인정 기간: 2026. 3. 2. ~ 2026. 8. 31.", "학점 2.5 ~ 4.5 우대", "Python 버전 3.8 ~ 3.12"):
            [n] = self.notices(f"상시 모집 중입니다. {text}")
            self.assertEqual((n["status"], n["deadline_date"]), ("상시접수", "상시모집"), text)

    def test_unknown_fields_are_not_made_up(self):
        # 그림이 없는 공지에 다른 대회(자율주행 경진대회) 포스터가, 장소에는 '전북대학교 / 온라인'이 붙었어요
        end = datetime.now(swuniv_scraper.KST).date() + timedelta(days=9)
        [n] = self.notices(f"신청기간: ~ {end:%Y. %m. %d.}")
        self.assertEqual((n["thumbnail"], n["location"], n["capacity"], n["activity_period"]), ("", "-", "-", "-"))
        self.assertIn(f"{end:%m.%d}", n["apply_period"])

    def test_really_always_open_stays(self):
        [n] = self.notices("상시 모집 중입니다. 언제든 신청하세요")
        self.assertEqual((n["status"], n["days_left"]), ("상시접수", 999))


class SwunivThumbnailTest(unittest.TestCase):
    def test_relative_image_is_joined_to_page_url(self):
        # 본문 이미지가 '../r/ID' 면 'https://swuniv.jbnu.ac.kr../r/ID' 가 아니라 '/r/ID' 로 (검수 M-4)
        detail = "https://swuniv.jbnu.ac.kr/main/jbnusw?gc=605XOAS&do=view&bwrite_id=T1"
        board = ('<table><tbody><tr><td>1</td><td><a href="' + detail + '">SW 멘토링 상시 모집</a></td>'
                 '<td>a</td><td>b</td><td>2026.11.20</td></tr></tbody></table>')
        view = '<div class="board_view"><div class="content_wrap">안내 <img src="../r/VJOBLsDRSkqw"></div></div>'
        with mock.patch.object(swuniv_scraper, "safe_fetch", side_effect=lambda u: view if "do=view" in u else board):
            notices = swuniv_scraper.fetch_swuniv_notices(max_pages=1)
        self.assertEqual([n["thumbnail"] for n in notices], ["https://swuniv.jbnu.ac.kr/r/VJOBLsDRSkqw"])


if __name__ == "__main__":
    unittest.main()
