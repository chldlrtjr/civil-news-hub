import os
import socket
import sys
import unittest
from datetime import date
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import contestkorea_contest_scraper as ck  # noqa: E402

TODAY = date(2026, 12, 10)


def row(sn, title, period, state="접수중", dday="D-5", host="국토교통부"):
    return f"""<li><div class="title"><a href="view.php?int_gbn=1&Txt_bcode=031410001&str_no={sn}">
      <span class="category">아이디어•건축•창업</span><span class="txt">{title}</span></a></div>
      <ul class="host"><li class="icon_1"><strong>주최</strong> . {host}</li></ul>
      <div class="date"><div class="date-detail"><span class="step-1"><em>접수</em>
        {period}    </span></div></div>
      <div class="d-day orange"><span class="day" style='color:#ff0000'>{dday}</span>
        <span class="condition" style="background-color:#ff0000">{state}</span></div></li>"""


def page(*rows):
    return '<div class="list_style_2"><ul>' + "".join(rows) + "</ul></div>"


class ResolvePeriodTest(unittest.TestCase):
    def test_same_year(self):
        self.assertEqual(ck.resolve_period("11.27~12.11", TODAY), (date(2026, 11, 27), date(2026, 12, 11)))

    def test_deadline_in_next_year(self):
        self.assertEqual(ck.resolve_period("12.02~01.04", TODAY), (date(2026, 12, 2), date(2027, 1, 4)))

    def test_recently_closed_stays_this_year(self):
        self.assertEqual(ck.resolve_period("11.02~11.29", TODAY)[1], date(2026, 11, 29))

    def test_bad_text(self):
        self.assertIsNone(ck.resolve_period("상시", TODAY))
        self.assertIsNone(ck.resolve_period("02.30~03.01", TODAY))


class ParseTest(unittest.TestCase):
    def test_open_and_imminent_kept(self):
        items, read = ck.parse_list_page(page(row(1, "재난·안전 아이디어 공모전", "11.27~12.11", "마감임박", "D-1"),
                                              row(2, "AI 해커톤", "12.02~01.04", "접수중", "D-25")), "031410001", TODAY)
        self.assertEqual(read, 2)
        self.assertEqual([c["id"] for c in items], ["contestkorea-1", "contestkorea-2"])
        c = items[1]
        self.assertEqual((c["deadline_date"], c["start_date"], c["period"]), ("2027-01-04", "2026-12-02", "2026.12.02 ~ 01.04 마감"))
        self.assertEqual(c["link"], "https://www.contestkorea.com/sub/view.php?int_gbn=1&Txt_bcode=031410001&str_no=2")
        self.assertEqual((c["organizer"], c["status"]), ("국토교통부", "접수중"))

    def test_closed_upcoming_and_mismatched_dday_dropped(self):
        items, read = ck.parse_list_page(page(row(1, "마감", "10.01~11.02", "마감", ""),
                                              row(2, "접수예정", "12.14~01.24", "접수예정", "D-4"),
                                              row(3, "연도 추정이 틀림", "12.01~12.20", "접수중", "D-375")), "031410001", TODAY)
        self.assertEqual((items, read), ([], 3))

    def test_structure_change(self):
        self.assertIsNone(ck.parse_list_page("<html>점검 중</html>", "031410001", TODAY))
        with self.assertRaises(ck.ContestKoreaFetchError):
            ck.parse_list_page(page(row(1, "제목", "상시 접수")), "031410001", TODAY)


class FetchTest(unittest.TestCase):
    def test_filters_and_tags_source(self):
        html = page(row(1, "도로 안전 아이디어 공모전", "12.01~12.20", dday="D-10"), row(2, "AI 해커톤", "12.01~12.20", dday="D-10", host="데이콘"))
        with mock.patch.object(ck, "_get", side_effect=lambda code, p: html if p == 1 else page()), \
                mock.patch.object(ck, "datetime") as dt:
            dt.now.return_value.date.return_value = TODAY
            civil = ck.fetch_civil_contests()
            it = ck.fetch_it_contests()
        self.assertEqual([(c["id"], c["source"]) for c in civil], [("contestkorea-1", "contestkorea")])
        self.assertEqual([(c["id"], c["source"], c["track"]) for c in it], [("contestkorea-2", "contestkorea_it", "it")])

    def test_idea_contests_any_field(self):
        html = page(row(1, "사랑의열매 배분사업 아이디어 공모전", "12.01~12.20", dday="D-10"), row(2, "굿즈 창업 꿈나무 모집!", "12.01~12.20", dday="D-10"))
        with mock.patch.object(ck, "_get", side_effect=lambda code, p: html if p == 1 else page()), \
                mock.patch.object(ck, "datetime") as dt:
            dt.now.return_value.date.return_value = TODAY
            idea = ck.fetch_idea_contests()
        self.assertEqual([(c["id"], c["source"], c["track"]) for c in idea], [("contestkorea-1", "contestkorea_idea", "idea")])

    def test_category_without_any_open_contest_raises(self):
        # 분야 전체에 접수 중인 것이 하나도 없는 날은 없어요: 상태 글자가 바뀐 것
        html = page(row(1, "도로 안전 아이디어 공모전", "12.01~12.20", "모집중", "D-10"))
        with mock.patch.object(ck, "_get", side_effect=lambda code, p: html if p == 1 else page()), mock.patch.object(ck, "datetime") as dt:
            dt.now.return_value.date.return_value = TODAY
            with self.assertRaises(ck.ContestKoreaFetchError):
                ck.fetch_civil_contests()

    def test_any_page_failure_raises(self):
        with mock.patch.object(ck.safe_http, "fetch", return_value=mock.Mock(status_code=503, text="")), \
                mock.patch.dict(ck._pages, clear=True), self.assertRaises(ck.ContestKoreaFetchError):
            ck.fetch_civil_contests()

    def test_dns_hiccup_retried_once(self):
        ok = mock.Mock(status_code=200, text=page())
        err = socket.gaierror(-5, "No address associated with hostname")
        with mock.patch.object(ck.safe_http, "fetch", side_effect=[err, ok]) as f, mock.patch.object(ck.time, "sleep"), \
                mock.patch.dict(ck._pages, clear=True):
            self.assertEqual(ck._get("031410001", 1), page())
        self.assertEqual(f.call_count, 2)

    def test_missing_list_is_not_cached(self):
        r = mock.Mock(status_code=200, text="<html>점검 중</html>")
        with mock.patch.object(ck.safe_http, "fetch", return_value=r), mock.patch.object(ck.time, "sleep"), \
                mock.patch.dict(ck._pages, clear=True):
            with self.assertRaises(ck.ContestKoreaFetchError):
                ck.fetch_civil_contests()
            self.assertEqual(ck._pages, {})


if __name__ == "__main__":
    unittest.main()
