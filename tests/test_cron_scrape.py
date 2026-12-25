"""매시 수집(cron_scrape.sh)과 아침 요약(build_digest.sh) 스크립트를 임시 git 저장소에서 진짜로 돌려 봐요 (수집기·curl·sleep 만 가짜).
자료가 사이트에 못 올라갔는데 '정상' 신호가 나가거나, 알림이 조용히 사라지지 않는지."""
import os
import shutil
import subprocess
import sys
import textwrap

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASH = shutil.which("bash")
pytestmark = pytest.mark.skipif(not BASH, reason="bash 필요")
GIT_ENV = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t"}
DATA = ["news", "contests", "jobs", "work24_cache", "jbnu_albas", "swuniv_programs"]

# 수집기는 자료를 새로 쓰거나(FAIL_STEPS 에 있으면) 실패하고, 실패 판정(fail_alert.py)만 진짜로 돌려요
FAKE_PYTHON = r'''#!/bin/bash
name="$(basename "$1")"
case " $FAIL_STEPS " in *" $name "*) echo "가짜 실패"; exit 1 ;; esac
case "$name" in
  fail_alert.py) exec "$REAL_PYTHON" "$@" ;;
  kakao_notifier.py) printf '%s\n' "$*" >> "$KAKAO_LOG"; exit "${KAKAO_EXIT:-0}" ;;
  scraper.py) [ -n "$NEWS" ] && printf '%s' "$NEWS" > data/news.json ;;
  build_data_bundle.py) cat data/news.json > static/cnh_data_bundle.js ;;
  daily_digest.py) printf '%s' "$NEWS" > data/digest.json ;;
esac
exit 0
'''


def git(cwd, *args):
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True, encoding="utf-8",
                          env={**os.environ, **GIT_ENV}).stdout.strip()


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")
    path.chmod(0o755)


class Server:
    def __init__(self, tmp):
        self.tmp, self.dir = tmp, tmp / "server"
        self.origin, self.pc = tmp / "origin.git", tmp / "pc"
        git(tmp, "init", "-q", "--bare", "-b", "main", str(self.origin))
        git(tmp, "clone", "-q", str(self.origin), str(self.pc))
        git(self.pc, "checkout", "-q", "-b", "main")
        for name in ("cron_scrape.sh", "build_digest.sh", "fail_alert.py", "server/deploy_guard.sh"):
            with open(os.path.join(ROOT, name), encoding="utf-8") as f:
                write(self.pc / name, f.read())
        for name in DATA:
            write(self.pc / "data" / f"{name}.json", "[]")
        write(self.pc / "static/cnh_data_bundle.js", "[]")
        write(self.pc / ".gitignore", "venv/\n.env\n*.log\n.cron_fail_state\n.kakao_refresh_failed\n")
        self.push_from_pc("처음")
        git(tmp, "clone", "-q", str(self.origin), str(self.dir))
        write(self.dir / "venv/bin/python3", FAKE_PYTHON)
        write(self.dir / ".env", "HC_PING_URL=http://hc.test/abc\n")
        # 진짜 curl·sleep·df·pkill 대신 쓸 것: 어느 bash 든 BASH_ENV 로 맨 앞에 놓여요
        for name, body in (("curl", 'printf "%s\\n" "${@: -1}" >> "$PING_LOG"'), ("sleep", ":"), ("nice", 'shift 2; exec "$@"'),
                           ("df", 'printf "Filesystem 1048576-blocks Used Available Capacity Mounted\\nx 9 9 %s 9 /\\n" "${FREE_MB:-9000}"'),
                           ("pkill", 'echo "$*" >> "$PKILL_LOG"')):
            write(tmp / "bin" / name, f"#!/bin/bash\n{body}\n")
        write(tmp / "env.sh", f'export PATH="$(cd "{(tmp / "bin").as_posix()}" && pwd):$PATH"\n')
        self.kakao, self.pings, self.pkill = tmp / "kakao.txt", tmp / "pings.txt", tmp / "pkill.txt"

    def push_from_pc(self, msg):
        git(self.pc, "add", "-A")
        git(self.pc, "commit", "-q", "-m", msg)
        git(self.pc, "push", "-q", "origin", "HEAD:main")
        return git(self.pc, "rev-parse", "HEAD")

    def run(self, news="", fail="", script="cron_scrape.sh", **env):
        """한 회차 → 이번 회차의 생존 신호 주소"""
        self.pings.unlink(missing_ok=True)
        r = subprocess.run([BASH, script], cwd=self.dir, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60,
                           env={**os.environ, **GIT_ENV, "BASH_ENV": (self.tmp / "env.sh").as_posix(), "REAL_PYTHON": sys.executable.replace("\\", "/"),
                                "PYTHONUTF8": "1", "NEWS": news, "FAIL_STEPS": fail, "KAKAO_LOG": self.kakao.as_posix(),
                                "PING_LOG": self.pings.as_posix(), "PKILL_LOG": self.pkill.as_posix(), **env})
        assert r.returncode == 0, r.stdout + r.stderr
        return self.text(self.pings).strip()

    def text(self, path):
        return path.read_text(encoding="utf-8") if path.exists() else ""

    def on_site(self, path="static/cnh_data_bundle.js"):
        return git(self.origin, "show", f"main:{path}")


OK, FAIL = "http://hc.test/abc", "http://hc.test/abc/fail"
COLLECTORS = "scraper.py contest_scraper.py job_scraper.py jbnu_scraper.py swuniv_scraper.py"


@pytest.fixture
def server(tmp_path):
    return Server(tmp_path)


def test_new_data_reaches_the_site(server):
    assert server.run(news="[1]") == OK
    assert server.on_site() == "[1]"
    assert server.run() == OK  # 바뀐 게 없어도 정상
    assert server.text(server.pkill) == ""  # 빌린 서버라 다른 사람의 브라우저까지 끄면 안 돼요


def test_locked_index_is_not_reported_as_success(server):
    (server.dir / ".git/index.lock").write_text("")
    assert server.run(news="[1]") == FAIL
    assert server.on_site() == "[]"
    server.run(news="[1]")
    assert "git add" in server.text(server.kakao)


def test_every_collector_failing_is_not_success(server):
    assert server.run(fail=COLLECTORS) == FAIL
    assert server.run(fail="scraper.py") == OK  # 하나만 실패한 것은 카카오 알림 몫


def test_detached_head_still_reaches_the_site(server):
    git(server.dir, "checkout", "-q", "--detach")
    assert server.run(news="[1]") == OK
    assert server.on_site() == "[1]"


def test_commit_left_by_a_failed_push_goes_up_next_time(server):
    away = server.origin.with_name("away.git")
    server.origin.rename(away)
    assert server.run(news="[1]") == FAIL
    away.rename(server.origin)
    assert server.run() == OK  # 새 자료가 없는 회차
    assert server.on_site() == "[1]"


def test_alert_that_cannot_be_sent_turns_the_ping_red(server):
    server.run(fail="job_scraper.py", KAKAO_EXIT="1")
    assert server.run(fail="job_scraper.py", KAKAO_EXIT="1") == FAIL
    assert server.run(fail="job_scraper.py") == OK  # 카카오가 되면 다시 정상


def test_unapproved_code_on_main_does_not_stop_the_data(server):
    write(server.pc / "scraper.py", "print('승인 전 코드')\n")
    write(server.pc / "data/jobs.json", "[]")
    server.push_from_pc("코드")
    assert server.run(news="[1]") == OK
    assert server.on_site() == "[1]"
    assert "승인 전 코드" in server.on_site("scraper.py")  # 올린 코드는 그대로 두고
    assert not (server.dir / "scraper.py").exists()       # 서버는 받지 않아요
    assert server.run(news="[2]") == OK
    assert server.on_site() == "[2]"


def test_low_disk_is_alerted(server):
    server.run(FREE_MB="120")
    server.run(FREE_MB="120")
    assert "디스크" in server.text(server.kakao)


def test_kakao_token_refresh_failure_is_retried_and_alerted(server):
    flag = server.dir / ".kakao_refresh_failed"
    flag.write_text("")
    assert server.run(KAKAO_EXIT="1") == OK
    assert "--refresh" in server.text(server.kakao)  # 매시 다시 해 봐요
    assert server.run(KAKAO_EXIT="1") == FAIL        # 두 번 이어지면 알리고, 카카오로 못 보내니 메일로
    assert "카카오 토큰" in server.text(server.kakao)


def test_morning_digest_goes_up_even_with_unapproved_code_on_main(server):
    server.run(news="[1]", script="build_digest.sh")
    assert server.on_site("data/digest.json") == "[1]"
    write(server.pc / "scraper.py", "print('승인 전 코드')\n")
    git(server.pc, "pull", "-q", "origin", "main")
    server.push_from_pc("코드")
    server.run(news="[2]", script="build_digest.sh")
    assert server.on_site("data/digest.json") == "[2]"
    assert "승인 전 코드" in server.on_site("scraper.py")
    assert not (server.dir / "scraper.py").exists()


def test_emergency_crawl_starts_even_when_telegram_is_down(tmp_path):
    # watchdog.yml: 텔레그램 요청이 실패하면 그 단계가 멈춰서 비상 수집까지 안 돌았어요
    with open(os.path.join(ROOT, ".github/workflows/watchdog.yml"), encoding="utf-8") as f:
        step = f.read().split("run: |\n", 1)[1].split("\n\n", 1)[0]
    write(tmp_path / "step.sh", textwrap.dedent(step))
    log = tmp_path / "gh.txt"
    write(tmp_path / "bin/gh", '#!/bin/bash\n[ "$1" = api ] && echo 2026-01-01T00:00:00Z || echo "$*" >> "$GH_LOG"\n')
    write(tmp_path / "bin/curl", "#!/bin/bash\nexit 28\n")
    write(tmp_path / "env.sh", f'export PATH="$(cd "{(tmp_path / "bin").as_posix()}" && pwd):$PATH"\n')
    r = subprocess.run([BASH, "-e", "step.sh"], cwd=tmp_path, capture_output=True, text=True, encoding="utf-8",
                       env={**os.environ, "BASH_ENV": (tmp_path / "env.sh").as_posix(), "GH_LOG": log.as_posix(), "GITHUB_REPOSITORY": "a/b"})
    assert "workflow run daily_crawl.yml" in (log.read_text(encoding="utf-8") if log.exists() else ""), r.stdout + r.stderr
    assert r.returncode == 0 and "::warning::" in r.stdout
