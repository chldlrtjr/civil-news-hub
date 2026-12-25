import os
import stat
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import kakao_notifier


@unittest.skipIf(os.name == "nt", "Windows 는 파일 권한 비트를 쓰지 않아요")
class SaveTokensPermissionTest(unittest.TestCase):
    def test_token_file_stays_owner_only(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "kakao_token.json")
            with open(path + ".tmp", "w") as f:  # 예전에 남은 .tmp (umask 권한)
                f.write("{}")
            os.chmod(path + ".tmp", 0o664)
            old = kakao_notifier.TOKEN_FILE
            kakao_notifier.TOKEN_FILE = path
            try:
                kakao_notifier.save_tokens({"access_token": "x"})
            finally:
                kakao_notifier.TOKEN_FILE = old
            self.assertEqual(stat.S_IMODE(os.stat(path).st_mode), 0o600)


class RefreshFlagTest(unittest.TestCase):
    """갱신 실패는 표시 파일로 남겨요: 카카오가 안 되면 카카오로 알릴 수 없어서 cron_scrape.sh 가 보고 다시 해 보거나 알려요"""

    def test_failure_leaves_a_flag_and_success_clears_it(self):
        with tempfile.TemporaryDirectory() as d:
            flag = os.path.join(d, ".kakao_refresh_failed")
            with mock.patch.multiple(kakao_notifier, TOKEN_FILE=os.path.join(d, "kakao_token.json"), REFRESH_FAILED_FILE=flag,
                                     REST_API_KEY="k", CLIENT_SECRET="s"), mock.patch.object(kakao_notifier.requests, "post") as post:
                post.return_value.json.return_value = {"error": "invalid_grant"}
                self.assertIsNone(kakao_notifier.refresh_access_token({"refresh_token": "r"}))
                self.assertTrue(os.path.exists(flag))
                self.assertIsNone(kakao_notifier.refresh_access_token({}))
                self.assertTrue(os.path.exists(flag))
                post.return_value.json.return_value = {"access_token": "new"}
                self.assertEqual(kakao_notifier.refresh_access_token({"refresh_token": "r"})["access_token"], "new")
                self.assertFalse(os.path.exists(flag))

    def test_missing_token_file_also_leaves_a_flag(self):
        with tempfile.TemporaryDirectory() as d:
            flag = os.path.join(d, ".kakao_refresh_failed")
            with mock.patch.multiple(kakao_notifier, TOKEN_FILE=os.path.join(d, "none.json"), REFRESH_FAILED_FILE=flag), \
                    mock.patch.object(sys, "argv", ["kakao_notifier.py", "--refresh"]):
                with self.assertRaises(SystemExit) as e:
                    kakao_notifier.main()
            self.assertEqual(e.exception.code, 1)
            self.assertTrue(os.path.exists(flag))


if __name__ == "__main__":
    unittest.main()
