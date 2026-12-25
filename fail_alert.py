"""자동 수집 실패 알림 판정 (cron_scrape.sh 가 회차마다 한 번 불러요).

수집원(위비티, 고용24 …)마다 따로 세요. 같은 파일에서 도는 다른 사이트가 번갈아 실패해도 연속으로 치지 않아요.
- 접속 장애(시간 초과·DNS·5xx): 우리가 고칠 게 없고 대개 저절로 풀려서 TRANSIENT_RUNS 회 연속일 때 알려요
- 그 밖(페이지 구조 변경·키 오류·스크립트 오류·git push): HARD_RUNS 회 연속이면 알려요
- 알린 실패가 풀리면 복구를 한 번 알려요. 알리지 않은 실패는 복구도 조용해요

수집기는 실패할 때 report() 를 불러요. CNH_FAIL_FILE 이 없으면(직접 실행·Actions) 아무 일도 안 해요.
실패 기록 한 줄: 단계(파일 이름) <탭> 수집원 <탭> 오류. 단계와 수집원이 같으면 단계 전체가 죽은 거예요.

사용: python fail_alert.py check STATE 실패기록파일  → 보낼 메시지 출력(없으면 빈 출력)
      python fail_alert.py sent STATE               → 발송 성공 기록 (실패하면 다음 회차에 다시 보내요)
"""
import json
import os
import re
import sys

HARD_RUNS = 2
TRANSIENT_RUNS = 6  # 매시 수집이라 약 6시간
REPEAT_RUNS = {"git push": 24, "git add": 24}  # 사이트 전체가 멈추는 실패는 알린 뒤에도 하루마다 다시 알려요

TRANSIENT = re.compile(
    r"timed? ?out|시간 한도|NameResolution|No address associated|Name or service not known|name resolution"
    r"|ConnectionError|NewConnectionError|Connection (?:aborted|reset|refused)|RemoteDisconnected|unreachable"
    r"|(?:HTTP Error|응답) (?:5\d\d|429)\b|\b5\d\d Server Error"
    r"|요청이 모두 실패|접속하지 못했", re.I)
HARD = re.compile(r"구조 변경|형식 변경")


def is_transient(error):
    """오류가 섞여 있으면(일부 시간 초과 + 일부 구조 변경) 고칠 게 있는 쪽으로 봐요"""
    return bool(TRANSIENT.search(error)) and not HARD.search(error)


def report(name, error):
    path = os.environ.get("CNH_FAIL_FILE")
    if not path:
        return
    step = os.path.basename(sys.argv[0])
    text = " ".join(str(error).split())[:500]
    try:
        with open(path, "a", encoding="utf-8") as f:
            f.write(f"{step}\t{name}\t{text}\n")
    except OSError as e:  # 알림 기록 때문에 수집이 멈추면 안 돼요
        print(f"⚠️ 실패 기록을 남기지 못했어요: {e}")


def _load(path):
    try:
        with open(path, encoding="utf-8") as f:
            state = json.load(f)
        # alerted: {수집원: 마지막으로 알렸을 때의 연속 실패 수} (예전 파일에는 단계 이름이 적혀 있어요)
        return {"fails": dict(state["fails"]),
                "alerted": {n: c if isinstance(c, int) else 0 for n, c in state["alerted"].items()}}
    except (OSError, ValueError, KeyError, TypeError):  # 없음·예전 두 줄 형식
        return {"fails": {}, "alerted": {}}


def _save(path, state):
    temp = path + ".tmp"
    with open(temp, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False)
    os.replace(temp, path)


def read_records(path):
    """→ {수집원: (단계, 오류)}"""
    records = {}
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            parts = line.rstrip("\n").split("\t", 2)
            if len(parts) == 3:
                records[parts[1]] = (parts[0], parts[2])
    return records


def check(path, records):
    """이번 회차 실패를 반영하고 보낼 메시지를 돌려줘요(없으면 빈 문자열)"""
    state = _load(path)
    old, alerted = state["fails"], state["alerted"]
    dead_steps = {step for name, (step, _e) in records.items() if step == name}

    # 단계 전체가 죽으면 그 안의 수집원은 됐는지 알 수 없어서 지난 상태 그대로 둬요
    fails = {n: f for n, f in old.items() if n not in records and f["step"] in dead_steps}
    for name, (step, error) in records.items():
        prev = old.get(name, {"count": 0, "hard": 0})
        fails[name] = {"step": step, "count": prev["count"] + 1,
                       "hard": 0 if is_transient(error) else prev["hard"] + 1, "error": error}

    new = [n for n in records if (n not in alerted or fails[n]["count"] - alerted[n] >= REPEAT_RUNS.get(n, 10**9))
           and (fails[n]["hard"] >= HARD_RUNS or fails[n]["count"] >= TRANSIENT_RUNS)]
    recovered = [n for n in alerted if n not in fails]
    pending = {n: s for n, s in alerted.items() if n not in recovered}
    pending.update({n: fails[n]["count"] for n in new})
    _save(path, {"fails": fails, "alerted": alerted, "pending": pending})

    parts = []
    if new:
        lines = []
        for n in new:
            f = fails[n]
            kind = "확인 필요" if f["hard"] >= HARD_RUNS else "접속 장애"
            lines.append(f"- {n}: {kind}, {f['count']}회 연속\n  {f['error'][:80]}")
        parts.append("⚠️ [Civil News Hub] 자동 수집 실패\n" + "\n".join(lines))
    if recovered:
        parts.append("✅ [Civil News Hub] 자동 수집 복구: " + ", ".join(recovered))
    return "\n\n".join(parts)


def mark_sent(path):
    with open(path, encoding="utf-8") as f:
        state = json.load(f)
    state["alerted"] = state.pop("pending", state["alerted"])
    _save(path, state)


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if sys.argv[1] == "check":
        print(check(sys.argv[2], read_records(sys.argv[3])))
    elif sys.argv[1] == "sent":
        mark_sent(sys.argv[2])
    else:
        sys.exit(f"unknown command: {sys.argv[1]}")
