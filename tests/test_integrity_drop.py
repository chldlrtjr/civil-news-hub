"""test_contests_integrity.py: 접수 중이던 공모전이 한꺼번에 사라지면 올리지 않는다 (해 바뀜·사이트 구조 변경 고장)"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def contest(i, days):
    end = (datetime.now(timezone(timedelta(hours=9))) + timedelta(days=days)).date().isoformat()
    return {"id": f"c{i}", "title": f"공모전 {i}", "link": "https://example.com/1", "category": "토목", "status": "접수중",
            "period": "", "deadline_date": end, "deadline_time": "23:59"}


def run(before, after, **env):
    """지난 회차(커밋된 것) before, 이번 회차 after 로 검사를 실제로 돌려 (종료 코드, 출력)"""
    def dump(path, contests):
        with open(path, "w", encoding="utf-8") as f:
            json.dump({"contests": contests, "total_count": len(contests), "categories": ["ALL", "토목"]}, f, ensure_ascii=False)

    with tempfile.TemporaryDirectory() as d:
        for f in ("test_contests_integrity.py", "contest_validator.py"):
            shutil.copy(os.path.join(ROOT, f), d)
        os.mkdir(os.path.join(d, "data"))
        path = os.path.join(d, "data", "contests.json")
        dump(path, before)
        git = ["git", "-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "commit.gpgsign=false", "-c", "core.hooksPath=/dev/null"]
        for args in (["init", "-q"], ["add", "data"], ["commit", "-q", "-m", "before"]):
            subprocess.run(git + args, cwd=d, check=True, capture_output=True)
        dump(path, after)
        r = subprocess.run([sys.executable, "test_contests_integrity.py"], cwd=d, capture_output=True,
                           env={**os.environ, "PYTHONIOENCODING": "utf-8", **env})
        return r.returncode, r.stdout.decode("utf-8")


class DropTest(unittest.TestCase):
    def test_open_contests_vanishing_at_once_fails(self):
        before = [contest(i, 10) for i in range(25)]
        code, out = run(before, before[:1])
        self.assertEqual(code, 1, out)
        self.assertIn("25건 중 24건", out)

    def test_many_deadlines_passing_together_is_fine(self):
        # 12월 31일처럼 마감이 몰린 다음 날: 끝난 것은 사라져도 정상
        still_open = [contest(i, 10) for i in range(12)]
        code, out = run(still_open + [contest(100 + i, -1) for i in range(30)], still_open)
        self.assertEqual(code, 0, out)

    def test_same_number_of_new_contests_does_not_hide_the_drop(self):
        code, out = run([contest(i, 10) for i in range(12)], [contest(100 + i, 10) for i in range(12)])
        self.assertEqual(code, 1, out)

    def test_can_be_allowed_by_hand(self):
        before = [contest(i, 10) for i in range(12)]
        self.assertEqual(run(before, before[:1], CNH_ALLOW_DROP="1")[0], 0)


if __name__ == "__main__":
    unittest.main()
