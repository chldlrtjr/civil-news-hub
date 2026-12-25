#!/bin/bash
# 매일 08:40 KST(crontab): 아침 요약을 Codex로 만들어 data/digest.json 으로 push 해요.
# 09:00 trigger_digest.sh 가 Actions를 깨우면 Actions는 이 파일로 카드를 만들어 텔레그램 발송만 해요.
# Codex 는 daily_digest.py 안에서 도구(셸·웹검색 등)를 모두 끈 채 빈 임시 폴더에서 돌아요.
cd "$(dirname "${BASH_SOURCE[0]}")" || exit 1
source server/deploy_guard.sh  # push_data_on_top
LOG="$PWD/cron_scrape.log"
echo "[$(date '+%F %T')] 아침 요약 만들기 (Codex)" >> "$LOG"
venv/bin/python3 daily_digest.py --build >> "$LOG" 2>&1 || { echo "  아침 요약 만들기 실패" >> "$LOG"; exit 1; }
git add data/digest.json
git diff --cached --quiet && exit 0
MSG="chore: [로컬 자동 수집] $(date '+%F') 아침 요약"
git commit -q -m "$MSG" >> "$LOG" 2>&1
for i in 1 2 3; do
  git push -q origin HEAD:main >> "$LOG" 2>&1 && exit 0
  # 원격이 그사이 바뀌었으면(승인 전 코드, 비상 수집) 그 커밋은 받지 않고 요약 파일만 그 위에 얹어 올려요
  push_data_on_top "$MSG" data/digest.json >> "$LOG" 2>&1 && exit 0
  sleep 10
done
echo "  아침 요약 push 실패" >> "$LOG"
exit 1
