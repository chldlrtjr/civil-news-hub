import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import fail_alert

TIMEOUT = "HTTPSConnectionPool(host='www.wevity.com', port=443): Read timed out. (read timeout=10)"
LAYOUT = "건축 p1: 목록 영역(ul.list)을 찾지 못함 — 페이지 구조 변경 의심"


class FailAlertTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.state = os.path.join(self.dir.name, ".cron_fail_state")

    def run_once(self, sent_ok=True, step="contest_scraper.py", **errors):
        """한 회차: 판정 → 보낼 게 있고 성공했으면 기록"""
        message = fail_alert.check(self.state, {n: (step, e) for n, e in errors.items()})
        if message and sent_ok:
            fail_alert.mark_sent(self.state)
        return message

    def test_error_kinds(self):
        for e in (TIMEOUT, "전체 시간 한도 10초 초과: https://x", "[Errno -5] No address associated with hostname",
                  "HTTP Error 503: Service Unavailable", "https://x 응답 502",
                  "전북대 공지 게시판 검색 요청이 모두 실패했습니다", "전북대 아르바이트 게시판에 접속하지 못했습니다"):
            self.assertTrue(fail_alert.is_transient(e), e)
        for e in (LAYOUT, f"{TIMEOUT}; {LAYOUT}", "not well-formed (invalid token): line 1, column 0",
                  "https://x 응답 403", "WORK24_API_KEY 없음", "종료 코드 1"):
            self.assertFalse(fail_alert.is_transient(e), e)

    def test_transient_alerts_once_at_limit(self):
        for _ in range(fail_alert.TRANSIENT_RUNS - 1):
            self.assertEqual(self.run_once(위비티=TIMEOUT), "")
        self.assertIn("위비티: 접속 장애", self.run_once(위비티=TIMEOUT))
        self.assertEqual(self.run_once(위비티=TIMEOUT), "")
        self.assertIn("복구: 위비티", self.run_once())
        self.assertEqual(self.run_once(), "")

    def test_hard_alerts_on_second_run(self):
        self.assertEqual(self.run_once(위비티=LAYOUT), "")
        self.assertIn("위비티: 확인 필요", self.run_once(위비티=LAYOUT))

    def test_site_wide_failure_is_alerted_again_every_day(self):
        # push 가 이틀 넘게(62회) 막혀 있는데 알림은 첫날 한 번뿐이었어요
        sent = [i for i in range(1, 63) if self.run_once(step="git push", **{"git push": "3회 연속 실패"})]
        self.assertEqual(sent, [2, 26, 50])
        self.assertEqual([i for i in range(1, 63) if self.run_once(위비티=LAYOUT)], [1, 2])  # 1 은 git push 복구 알림

    def test_daily_repeat_is_retried_when_it_cannot_be_sent(self):
        sent = [i for i in range(1, 60) if self.run_once(sent_ok=i != 26, step="git push", **{"git push": "3회 연속 실패"})]
        self.assertEqual(sent, [2, 26, 27, 51])

    def test_different_sources_are_not_consecutive(self):
        self.run_once(위비티=LAYOUT)
        self.assertEqual(self.run_once(콘테스트코리아=LAYOUT), "")

    def test_unalerted_failure_recovers_quietly(self):
        self.run_once(위비티=LAYOUT)
        self.assertEqual(self.run_once(), "")

    def test_send_failure_retries_next_run(self):
        self.run_once(위비티=LAYOUT)
        self.assertTrue(self.run_once(sent_ok=False, 위비티=LAYOUT))
        self.assertTrue(self.run_once(위비티=LAYOUT))
        self.assertTrue(self.run_once(sent_ok=False))
        self.assertIn("복구", self.run_once())
        self.assertEqual(self.run_once(), "")

    def test_dead_step_is_not_a_recovery(self):
        self.run_once(위비티=LAYOUT)
        self.run_once(위비티=LAYOUT)
        self.assertEqual(self.run_once(**{"contest_scraper.py": "종료 코드 1"}), "")
        self.assertIn("복구: 위비티", self.run_once())

    def test_old_two_line_state_is_ignored(self):
        with open(self.state, "w", encoding="utf-8") as f:
            f.write("\n\n")
        self.assertEqual(self.run_once(), "")

    def test_report_round_trip(self):
        path = os.path.join(self.dir.name, "run")
        with mock.patch.dict(os.environ, {"CNH_FAIL_FILE": path}), mock.patch.object(sys, "argv", ["/a/job_scraper.py"]):
            fail_alert.report("고용24", ValueError("줄\n바꿈\t탭"))
        self.assertEqual(fail_alert.read_records(path), {"고용24": ("job_scraper.py", "줄 바꿈 탭")})

    def test_report_without_env_does_nothing(self):
        with mock.patch.dict(os.environ):
            os.environ.pop("CNH_FAIL_FILE", None)
            fail_alert.report("고용24", "오류")


if __name__ == "__main__":
    unittest.main()
