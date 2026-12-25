"""공모전 검증기: 해가 바뀌는 순간에 접수 중인 공모전을 버리지 않는다"""
import os
import sys
import unittest
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import contest_validator  # noqa: E402

KST = timezone(timedelta(hours=9))
NEW_YEAR = (2027, 1, 1, 0, 0)


def check(now, **extra):
    c = {"title": "아이디어 공모전", "link": "https://example.com/1", "category": "토목", "status": "접수중",
         "period": "2026.12.14 ~ 01.22 마감", "deadline_date": "2027-01-22", "deadline_time": "23:59", **extra}
    return contest_validator.validate_contest(c, datetime(*now, tzinfo=KST))


class NewYearTest(unittest.TestCase):
    def test_open_contest_survives_new_year(self):
        for now in ((2026, 12, 31, 23, 0), NEW_YEAR, (2027, 1, 5, 9, 0)):
            self.assertEqual(check(now), (True, "VALID"), now)

    def test_ended_contest_is_dropped(self):
        self.assertFalse(check(NEW_YEAR, period="2026.12.01 ~ 12.31 마감", deadline_date="2026-12-31")[0])

    def test_old_year_without_deadline_is_dropped(self):
        self.assertIn("PAST_YEAR_DETECTED", check(NEW_YEAR, period="2026.03.01 접수", deadline_date="")[1])

    def test_always_open_still_checks_the_year(self):
        # '상시접수'는 마감일 검사를 건너뛰어서 연도 검사가 없으면 지난해 것이 계속 남아요
        self.assertIn("PAST_YEAR_DETECTED", check(NEW_YEAR, status="상시접수", period="2026.01.27 ~ 12.31 (상시접수)", deadline_date="2026-12-31")[1])


if __name__ == "__main__":
    unittest.main()
