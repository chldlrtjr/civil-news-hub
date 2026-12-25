#!/bin/bash

# Civil News Hub - Auto Scraper + Deploy (매시간 정각 KST 실행)
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"
source server/deploy_guard.sh  # push_data_on_top

LOG_FILE="$SCRIPT_DIR/cron_scrape.log"

# 로그 파일 10MB 초과 시 자동 순환 (무한 증가 방지)
if [ -f "$LOG_FILE" ] && [ "$(stat -f%z "$LOG_FILE" 2>/dev/null || stat -c%s "$LOG_FILE")" -gt 10485760 ]; then
  mv "$LOG_FILE" "${LOG_FILE}.old"
fi

echo "" >> "$LOG_FILE"
echo "=================================================================" >> "$LOG_FILE"
echo "[$(date '+%Y-%m-%d %H:%M:%S %Z')] 🚀 Civil News Hub 자동 크롤링 시작" >> "$LOG_FILE"
echo "=================================================================" >> "$LOG_FILE"

# 단계별 실행: 한 수집기가 실패해도 나머지 단계는 계속 진행 (실패한 수집기의 JSON은 원자적 저장이라 이전 데이터 유지)
# 실패는 CNH_FAIL_FILE 에 모아요: 수집기가 수집원별로 적고(fail_alert.report), 못 적고 죽은 단계는 여기서 적어요
CNH_FAIL_FILE="$(mktemp)"
export CNH_FAIL_FILE
trap 'rm -f "$CNH_FAIL_FILE"' EXIT
run_step() {
  local label="$1" script="$2" code=0 before
  before="$(wc -l < "$CNH_FAIL_FILE")"
  echo "$label ($script)..." >> "$LOG_FILE"
  # 15분 한도: 응답을 아주 느리게 흘리는 사이트에 걸려도 다음 회차·아침 다이제스트를 막지 않게 (보통 전체 2~3분)
  timeout -k 30s 15m nice -n 10 "$SCRIPT_DIR/venv/bin/python3" "$script" >> "$LOG_FILE" 2>&1 || code=$?
  [ "$code" -eq 0 ] && return 0
  echo "  ❌ $script 실패" >> "$LOG_FILE"
  if [ "$code" -ge 124 ] || [ "$(wc -l < "$CNH_FAIL_FILE")" -eq "$before" ]; then
    printf '%s\t%s\t종료 코드 %s\n' "$script" "$script" "$code" >> "$CNH_FAIL_FILE"
  fi
  return 1
}

DATA_OK=1  # 이번 회차 데이터가 사이트에 올라갔거나 바뀐 게 없음 (생존 신호 성공/실패 구분)
STEP_FAILS=0  # 실패한 수집기 수 (디스크가 차면 실패 기록 파일도 못 써서 따로 세요)
run_step "[1/8] 뉴스 수집 중" scraper.py || STEP_FAILS=$((STEP_FAILS + 1))
run_step "[2/8] 공모전 수집 중 (수동 등록·전북대 공지·위비티)" contest_scraper.py || STEP_FAILS=$((STEP_FAILS + 1))
run_step "[3/8] 채용 공고 수집 중" job_scraper.py || STEP_FAILS=$((STEP_FAILS + 1))
run_step "[4/8] 전북대 아르바이트 수집 및 정제 중" jbnu_scraper.py || STEP_FAILS=$((STEP_FAILS + 1))
run_step "[5/8] 전북대 SW사업단 프로그램 수집 중" swuniv_scraper.py || STEP_FAILS=$((STEP_FAILS + 1))
[ "$STEP_FAILS" -ge 5 ] && DATA_OK=0  # 모두 실패한 회차는 정상이 아니에요
run_step "[6/8] 정적 데이터 번들 컴파일 중" build_data_bundle.py || true

# 7. 공모전 데이터 무결성 전수 검증 (GEMINI.md Rule 1-⑦)
# 실패하면 공모전만 지난 회차로 되돌려 번들을 다시 만들고, 뉴스·채용·알바는 그대로 올려요 (공모전 하나로 전부 멈추지 않게)
if ! run_step "[7/8] 공모전 무결성 전수 검증 중" test_contests_integrity.py; then
  echo "  ⛔ 무결성 검증 실패 — 공모전은 지난 회차 그대로 두고 나머지만 올려요" >> "$LOG_FILE"
  git checkout HEAD -- data/contests.json >> "$LOG_FILE" 2>&1
  run_step "  번들 다시 만들기" build_data_bundle.py || git checkout HEAD -- static/cnh_data_bundle.js >> "$LOG_FILE" 2>&1
fi

# 8. GitHub 자동 배포 (data 변경분 commit + push → Vercel 자동 배포)
echo "[8/8] GitHub 자동 배포 중..." >> "$LOG_FILE"
COLLECTED="data/news.json data/contests.json data/jobs.json data/work24_cache.json data/jbnu_albas.json data/swuniv_programs.json static/cnh_data_bundle.js"
COMMIT_MSG="chore: [로컬 자동 수집] $(date '+%Y-%m-%d %H:%M') 토목 뉴스, 공모전, 채용, 알바 및 번들 데이터 업데이트"
if ! { git add $COLLECTED && { git diff --cached --quiet || git commit -m "$COMMIT_MSG"; }; } >> "$LOG_FILE" 2>&1; then
  echo "  ❌ 커밋 실패 — 잠금 파일(.git/index.lock)이나 디스크를 확인해요" >> "$LOG_FILE"
  printf 'git add\tgit add\t커밋 실패: .git/index.lock 또는 디스크 확인\n' >> "$CNH_FAIL_FILE"
  DATA_OK=0
fi

# 새 자료가 없어도 지난 회차에 못 올린 커밋이 있으면 올려요
if [ "$(git rev-list --count origin/main..HEAD 2>/dev/null || echo 1)" -eq 0 ]; then
  echo "  ℹ️  올릴 데이터 없음 — push 건너뜀" >> "$LOG_FILE"
else
  # push 실패 시 최대 3회 재시도 (네트워크 일시 장애 대비)
  PUSH_OK=0
  for i in 1 2 3; do
    if git push origin HEAD:main >> "$LOG_FILE" 2>&1; then
      PUSH_OK=1
      break
    fi
    echo "  ⚠️  push 실패 (${i}/3회) — 10초 후 재시도..." >> "$LOG_FILE"
    sleep 10
  done
  if [ "$PUSH_OK" -eq 0 ] && push_data_on_top "$COMMIT_MSG" $COLLECTED >> "$LOG_FILE" 2>&1; then
    PUSH_OK=1
    echo "  ℹ️  원격에 다른 커밋(승인 전 코드 등)이 있어 자료만 그 위에 얹어 올렸어요" >> "$LOG_FILE"
  fi

  if [ "$PUSH_OK" -eq 0 ]; then
    echo "  ❌ push 3회 연속 실패 — 다음 크롤링 시 재시도됩니다." >> "$LOG_FILE"
    printf 'git push\tgit push\t3회 연속 실패\n' >> "$CNH_FAIL_FILE"
    DATA_OK=0
  else
    echo "  ✅ GitHub push 성공 → Vercel 자동 배포" >> "$LOG_FILE"
  fi
fi

FREE_MB="$(df -Pm "$SCRIPT_DIR" | awk 'NR==2{print $4}')"
[ "${FREE_MB:-9999}" -lt 500 ] && printf '디스크\t디스크\t여유 공간 %sMB\n' "$FREE_MB" >> "$CNH_FAIL_FILE"
# 카카오 토큰 갱신(crontab, 월요일 05:10)이 실패해 있으면 다시 해 보고, 그래도 안 되면 알려요
if [ -f .kakao_refresh_failed ] && ! "$SCRIPT_DIR/venv/bin/python3" kakao_notifier.py --refresh >> "$LOG_FILE" 2>&1; then
  printf '카카오 토큰\t카카오 토큰\t갱신 실패: 카카오에 다시 로그인해야 할 수 있어요\n' >> "$CNH_FAIL_FILE"
fi

# 실패·복구 알림: 수집원별로 세고, 접속 장애는 오래 이어질 때만 카카오톡으로 알려요. 판정 규칙은 fail_alert.py
FAIL_STATE_FILE="$SCRIPT_DIR/.cron_fail_state"
ALERT="$("$SCRIPT_DIR/venv/bin/python3" fail_alert.py check "$FAIL_STATE_FILE" "$CNH_FAIL_FILE" 2>> "$LOG_FILE")" || DATA_OK=0
if [ -n "$ALERT" ]; then
  if "$SCRIPT_DIR/venv/bin/python3" kakao_notifier.py --message "$ALERT" >> "$LOG_FILE" 2>&1; then
    "$SCRIPT_DIR/venv/bin/python3" fail_alert.py sent "$FAIL_STATE_FILE"  # 발송 성공 시에만 기록 → 실패하면 다음 회차에 재시도
  else
    DATA_OK=0  # 카카오가 안 되면 아래 생존 신호로라도 알려요 (healthchecks 메일)
  fi
fi

# 생존 신호: 핑이 끊기거나(jcloud 정지) /fail(이번 회차 데이터가 사이트에 못 올라감, 실패 알림을 못 보냄)이면 healthchecks.io 가 메일로 알려요
# 수집기 일부 실패는 카카오 알림 몫이라 여기선 성공으로 둬요 (같은 일로 알림이 두 번 오지 않게)
HC_PING_URL="$(grep -m1 '^HC_PING_URL=' "$SCRIPT_DIR/.env" 2>/dev/null | cut -d= -f2- | sed 's/[[:space:]]#.*//' | tr -d "\"' \r")"
if [ -n "$HC_PING_URL" ]; then
  [ "$DATA_OK" -eq 1 ] || HC_PING_URL="${HC_PING_URL%/}/fail"
  curl -fsS -m 10 --retry 3 "$HC_PING_URL" > /dev/null 2>&1 || echo "  ⚠️  생존 신호 전송 실패" >> "$LOG_FILE"
fi

echo "=================================================================" >> "$LOG_FILE"
echo "[$(date '+%Y-%m-%d %H:%M:%S %Z')] ✅ 전체 파이프라인 완료!" >> "$LOG_FILE"
echo "=================================================================" >> "$LOG_FILE"
