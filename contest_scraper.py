#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
Civil News Hub - 토목 공모전 수집 파이프라인 (contest_scraper.py)
출처:
- manual : contest_notice_parser.MANUAL_CONTESTS (사람이 공식 공고를 보고 기재)
- wevity : wevity_contest_scraper (위비티 건축/건설 분야 접수중 목록)
- campus : jbnu_contest_scraper (전북대 교내·학생공지)
- devevent / wevity_it : it_contest_scraper (컴퓨터공학 공모전·해커톤, track="it"으로 따로 표시)
- contestkorea / contestkorea_it : contestkorea_contest_scraper (콘테스트코리아 아이디어·과학IT 분야, 같은 토목·IT 필터)
- wevity_arch / contestkorea_arch : 위 두 사이트의 건축 공모전 (track="arch")
- wevity_idea / contestkorea_idea : 위 두 사이트에서 분야와 상관없이 아이디어·AI 제작 공모전 (track="idea")
규칙 준수 (GEMINI.md):
1. contest_validator로 마감/과거/블랙리스트 항목 차단, 저장 직전 전수 재검증
2. 접수 마감된 공모전은 목록에서 즉시 제외 (Rule 1-⑤)
3. 카테고리 자동 감지 및 전체 건수 합산 일치 보장 (Rule 1-⑥)
4. 수집원 하나가 실패하면 그 수집원의 이전 데이터를 유지하고 exit 1 → cron 실패 알림
"""

import os
import re
import sys
import json
import urllib.parse
import urllib.request
from datetime import datetime, timezone, timedelta
from bs4 import BeautifulSoup
import contest_notice_parser
import contest_validator
import contestkorea_contest_scraper
import fail_alert
import it_contest_scraper
import jbnu_contest_scraper
import wevity_contest_scraper

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, "data")
CONTESTS_JSON_PATH = os.path.join(DATA_DIR, "contests.json")
KST = timezone(timedelta(hours=9))

# 카테고리 기본 정의 (토목, 건축, 전북대, 컴퓨터공학, 아이디어·AI 5분류 원칙)
CONTEST_CATEGORIES = [
    "ALL",
    "토목",
    "건축",
    "전북대",
    "컴퓨터공학",
    "아이디어·AI"
]

# (수집원 키, 이름, 수집 함수) — 앞에 있을수록 같은 공모전이 중복될 때 우선
SOURCES = [
    ("manual", "수동 등록", contest_notice_parser.get_manual_contests),
    ("campus", "전북대 공지", lambda: jbnu_contest_scraper.fetch_jbnu_contest_notices(
        previous=[c for c in load_previous_contests() if source_of(c) == "campus"])),
    ("wevity", "위비티", wevity_contest_scraper.fetch_wevity_contests),
    ("devevent", "데브이벤트", it_contest_scraper.fetch_devevent_contests),
    ("wevity_it", "위비티 IT", it_contest_scraper.fetch_wevity_it_contests),
    ("contestkorea", "콘테스트코리아", contestkorea_contest_scraper.fetch_civil_contests),
    ("contestkorea_it", "콘테스트코리아 IT", contestkorea_contest_scraper.fetch_it_contests),
    ("wevity_arch", "위비티 건축", wevity_contest_scraper.fetch_architecture_contests),
    ("contestkorea_arch", "콘테스트코리아 건축", contestkorea_contest_scraper.fetch_architecture_contests),
    ("wevity_idea", "위비티 아이디어", wevity_contest_scraper.fetch_idea_contests),
    ("contestkorea_idea", "콘테스트코리아 아이디어", contestkorea_contest_scraper.fetch_idea_contests),
]


def calculate_contest_dday(deadline_date_str: str, deadline_time_str: str = "18:00") -> dict:
    """
    공모전 마감 일시 기반 D-Day 및 마감 여부 판정
    - 마감 여부는 시·분 단위, D-n은 달력 날짜 차이 (내일 마감이면 시각과 무관하게 D-1)
    - 날짜를 해석할 수 없으면 마감으로 취급해 노출하지 않음
    """
    if not deadline_date_str or "상시" in str(deadline_date_str):
        return {"text": "상시접수", "days": 9999, "is_urgent": False, "is_closed": False}

    try:
        now_kst = datetime.now(KST)
        d_parts = [int(p) for p in deadline_date_str.strip().split("-")]
        t_parts = [int(p) for p in (deadline_time_str or "18:00").strip().split(":")]
        deadline_dt = datetime(d_parts[0], d_parts[1], d_parts[2], t_parts[0], t_parts[1], 0, tzinfo=KST)
    except Exception as e:
        print(f"⚠️ [D-Day] 마감일 해석 실패 ({deadline_date_str} {deadline_time_str}): {e}")
        return {"text": "접수마감", "days": -1, "is_urgent": False, "is_closed": True}

    if deadline_dt < now_kst:
        return {"text": "접수마감", "days": -1, "is_urgent": False, "is_closed": True}

    diff_days = (deadline_dt.date() - now_kst.date()).days
    if diff_days == 0:
        return {"text": "오늘마감", "days": 0, "is_urgent": True, "is_closed": False}
    return {"text": f"D-{diff_days}", "days": diff_days, "is_urgent": diff_days <= 3, "is_closed": False}


def extract_external_contest_image(link: str) -> str:
    """
    외부 공모전 공식 웹사이트의 og:image 태그 추출
    """
    if not link or link == "#":
        return ""
    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}
    try:
        req = urllib.request.Request(link, headers=headers)
        with urllib.request.urlopen(req, timeout=5) as resp:
            html = resp.read().decode("utf-8", errors="ignore")
            soup = BeautifulSoup(html, "html.parser")
            og = soup.find("meta", property="og:image") or soup.find("meta", attrs={"name": "og:image"})
            if og and og.get("content"):
                c = og["content"].strip()
                if c.startswith("http"):
                    return c
                elif c.startswith("/"):
                    parsed = urllib.parse.urlparse(link)
                    return f"{parsed.scheme}://{parsed.netloc}{c}"
    except Exception as e:
        print(f"⚠️ [External Contest Image] {link} 이미지 추출 실패: {e}")
    return ""


def normalize_title(title: str) -> str:
    """중복 판정용 제목 정규화: 괄호류·기호·공백 제거, 소문자"""
    return re.sub(r"[^0-9a-z가-힣]", "", str(title).lower())


def source_of(contest: dict) -> str:
    """이전 contests.json 항목의 수집원 키 (source 필드가 없던 예전 수동 항목은 manual)"""
    src = contest.get("source")
    return src if src in [key for key, _, _ in SOURCES] else "manual"


def is_duplicate_title(ntitle: str, seen_titles: set) -> bool:
    """정규화 제목이 같거나, 충분히 긴 제목이 다른 제목을 통째로 포함하면 같은 공모전으로 본다
    (예: '…앱 개발 공모전'과 '…앱 개발 공모전 (Code your App …)')"""
    if ntitle in seen_titles:
        return True
    return any(min(len(ntitle), len(t)) >= 12 and (ntitle in t or t in ntitle) for t in seen_titles)


FILL_FIELDS = ("start_date", "target", "prize", "prize_total", "prize_first", "homepage", "result_date", "result_label", "image")


def _groups(c: dict) -> list:
    """제목에 적힌 부문·대상 낱말 ('고등부'와 '대학부'는 다른 공모전)"""
    return sorted(re.findall(r"초등|중등|고등|대학|일반|청소년", str(c.get("title", ""))))


def is_same_contest(a: dict, b: dict) -> bool:
    """다른 사이트에 실렸고, 마감일이 같고, 제목이 괄호 속 말과 '학년도'만 다르면 같은 공모전 ('… 공모전 (한전KPS)' = '한전KPS … 공모전').
    비슷한 정도로 합치면 '전북대학교/충북대학교 창업 경진대회', '고등부/대학부'가 하나로 합쳐져 한쪽이 사라져요"""
    site = source_of(a).split("_")[0]
    if site == source_of(b).split("_")[0] and site != "campus":  # 교내 게시판만 같은 공지를 문구를 바꿔 다시 올려요
        return False
    if not a.get("deadline_date") or a["deadline_date"] != b.get("deadline_date"):
        return False
    numbers = [sorted(re.findall(r"\d+", str(c.get("title", "")))) for c in (a, b)]
    x, y = (normalize_title(re.sub(r"\([^)]*\)|학년도", "", str(c.get("title", "")))) for c in (a, b))
    return _groups(a) == _groups(b) and numbers[0] == numbers[1] and len(x) >= 8 and is_duplicate_title(x, {y})


def _words_and_numbers(title: str) -> tuple:
    """숫자 자리만 다른 제목 비교용 ('… 공모전 2026-2027' = '2026-2027 … 공모전', '제1회'와 '제2회'는 다름)"""
    return re.sub(r"\d", "", normalize_title(title)), sorted(re.findall(r"\d+", str(title)))


def _find_same(c: dict, kept: list):
    """id가 같거나 제목이 같은(포함 관계·괄호 속 말만 다른 것 포함) 이미 받은 공모전"""
    nt = normalize_title(c.get("title", ""))
    for k in kept:
        t = normalize_title(k.get("title", ""))
        if (c.get("id") and c.get("id") == k.get("id")) or (nt and (nt == t or _words_and_numbers(c["title"]) == _words_and_numbers(k.get("title", "")))):
            return k
        if (c.get("students") is False) != (k.get("students") is False) and _groups(c) != _groups(k):
            continue  # 학생이 못 내는 '… 고등부' 때문에 전체 공모전이 빠지지 않게
        if (nt and is_duplicate_title(nt, {t})) or is_same_contest(c, k):
            return k
    return None


def period_text(start: str, end: str, time: str = "") -> str:
    """'2026.12.09 ~ 01.08 (18:00 마감)'. 시각을 모르거나 그날 끝(23:59)이면 '마감'만"""
    return f"{start.replace('-', '.')} ~ {end[5:].replace('-', '.')} " + (f"({time} 마감)" if time and time != "23:59" else "마감")


def merge_duplicates(collected: list) -> tuple:
    """
    같은 공모전이 여러 출처에 있으면 하나로 합치며 교차 검증한다.
    - 마감일이 다르면 사람이 등록한 쪽, 그다음 위비티 상세 페이지로 확인한 쪽을 쓰고 불일치를 기록
    - 한쪽에만 있는 정보(시작일·대상·상금 등)는 채워 넣음
    반환: (합친 목록, 불일치 메시지 목록)
    """
    kept, notes = [], []
    for c in collected:
        same = _find_same(c, kept)
        if same is None:
            kept.append(c)
            continue
        if c.get("deadline_date") and c.get("deadline_date") != same.get("deadline_date"):
            trusted = c if c.get("deadline_source") == "wevity_detail" and same.get("deadline_source") != "wevity_detail" and same.get("source") != "manual" else same
            other = same if trusted is c else c
            notes.append(f"교차 검증: {same.get('title')} 마감일 {other.get('source')} {other.get('deadline_date')} ≠ "
                         f"{trusted.get('source')} {trusted.get('deadline_date')} → {trusted.get('source')} 사용")
            if trusted is c:
                for key in ("deadline_date", "deadline_time", "deadline_source"):
                    if c.get(key):
                        same[key] = c[key]
        elif same.get("source") != "manual" and same.get("deadline_time") == "23:59" and c.get("deadline_time") not in (None, "", "00:00"):
            same["deadline_time"] = c["deadline_time"]  # 날짜는 같고 한쪽만 마감 시각을 앎 (00:00 은 모른다는 뜻)
        for key in FILL_FIELDS:
            if not same.get(key) and c.get(key):
                same[key] = c[key]
        if c.get("students") is False and same.get("source") not in ("manual", "campus"):
            same["students"] = False  # 사람이 등록했거나 학교가 학생에게 알린 것은 그대로
        if same.get("start_date") and same.get("deadline_date") and same.get("source") != "manual":
            same["period"] = period_text(same["start_date"], same["deadline_date"], same.get("deadline_time", ""))
    return kept, notes


def load_previous_contests() -> list:
    try:
        with open(CONTESTS_JSON_PATH, "r", encoding="utf-8") as f:
            return json.load(f).get("contests", [])
    except Exception:
        return []


def collect_raw_contests() -> tuple:
    """
    수집원별로 공모전을 모은다. 수집원이 실패하면(접수 중인 것이 3건 넘던 곳이 갑자기 0건인 것도) 이전 데이터에서 그 수집원 항목을 이어 쓴다.
    반환: (raw_contests, failed_source_names)
    """
    previous = None
    raw = []
    failed = []
    for key, name, fetch in SOURCES:
        try:
            items = fetch()
            if not items and key != "manual":
                previous = load_previous_contests() if previous is None else previous
                today = datetime.now(KST).strftime("%Y-%m-%d")
                before = sum(source_of(c) == key and (c.get("deadline_date") or "") >= today for c in previous)
                if before >= 3:
                    raise RuntimeError(f"접수 중이던 {before}건이 갑자기 0건 — 사이트 구조 변경 의심")
        except Exception as e:
            print(f"❌ [{name}] 수집 실패: {e} → 이전 데이터 유지")
            failed.append(name)
            fail_alert.report(name, e)
            if previous is None:
                previous = load_previous_contests()
            items = [dict(c) for c in previous if source_of(c) == key]
        for c in items:
            c.setdefault("source", key)
        raw.extend(items)
    return raw, failed


def scrape_civil_contests():
    """
    토목 공모전 수집 및 정제 파이프라인
    - 수동 등록 + 전북대 공지 + 위비티 수집 → 중복 제거
    - contest_validator 무결성 검증으로 마감/과거/블랙리스트 항목 차단
    - 전체 건수 및 카테고리별 건수 동기화
    반환: (contests_data, failed_source_names)
    """
    print("\n" + "="*70)
    print("🚀 [Civil News Hub] 토목 공모전 수집 파이프라인 가동 (contest_scraper.py)")
    print("="*70)

    # 1. 수집 + 중복 제거 (id 또는 정규화 제목이 같으면 먼저 들어온 수집원 우선)
    collected, failed_sources = collect_raw_contests()
    raw_contests, cross_notes = merge_duplicates(collected)
    for note in cross_notes:
        print(f"⚠️ [{note}]")

    # 2. 유효 공모전 검증 (Rule 1-①, 1-⑤, 1-⑦: 무결성 검증 게이트)
    active_contests = []
    for c in raw_contests:
        # [카테고리 5분류 정규화: 토목 / 건축 / 전북대 / 컴퓨터공학 / 아이디어·AI]
        link = str(c.get("link", ""))
        source = str(c.get("source", ""))
        organizer = str(c.get("organizer", ""))
        title = str(c.get("title", ""))
        description = str(c.get("description", ""))
        track = str(c.get("track", ""))
        combined = f"{title} {organizer} {description}".lower()

        is_civil_domain = any(k in combined for k in [
            "도로", "철도", "토목", "도시계획", "수자원", "하천", "인프라",
            "교량", "터널", "지반", "건설", "스마트시티", "스마트도시",
            "국토", "한국도로공사", "국가철도공단", "k-water", "수자원공사",
            "성남시 창의도시계획", "물빛정원"
        ])

        # 토목·컴공 공모전은 앞 수집원이 이미 가져가서, 여기 남은 arch·idea 는 설명에 '건설' 같은 분야명이 있어도 토목으로 보내지 않는다
        if track == "arch":
            c["category"] = "건축"
            c["badge_color"] = "slate"
        elif track == "idea":
            c["category"] = "아이디어·AI"
            c["badge_color"] = "amber"
        elif (track == "it" or source in ("devevent", "wevity_it", "contestkorea_it")) and not is_civil_domain:
            c["category"] = "컴퓨터공학"
            c["track"] = "it"
            c["badge_color"] = "blue"
        elif is_civil_domain or source in ("manual", "wevity", "contestkorea"):
            c["category"] = "토목"
            c["track"] = "civil"
            c["badge_color"] = "emerald"
        else:
            c["category"] = "전북대"
            c["track"] = "campus"
            c["badge_color"] = "teal"

        if c.pop("students", True) is False:
            print(f"⛔ [대상 아님] {c.get('title')} -> 대학생이 낼 수 없음 (응모대상: {c.get('target')})")
            continue

        is_valid, reason = contest_validator.validate_contest(c)
        if not is_valid:
            print(f"⛔ [검증 엔진 차단] {c.get('title')} -> {reason}")
            continue

        dday_info = calculate_contest_dday(c.get("deadline_date", ""), c.get("deadline_time", "18:00"))
        if dday_info["is_closed"]:
            print(f"❌ [마감 내림] {c['title']} ({c.get('period', '')}) -> 접수 마감되어 목록 제외")
            continue

        c["dday_info"] = dday_info
        if c.get("status") != "접수예정" and c.get("status") != "상시접수":
            c["status"] = "접수중"
            c["status_color"] = "emerald"

        # [공모전 포스터/대표 이미지] 공식 홈페이지의 og:image만 사용
        # (위비티·전북대는 og:image가 사이트 공통 로고라 쓰지 않음, 전북대는 수집기가 포스터를 직접 추출)
        if not c.get("image"):
            c["image"] = extract_external_contest_image(c.get("link", "")) if c.get("source") == "manual" else ""

        active_contests.append(c)

    # [방어막] 수집 목록 일괄 무결성 재검증
    verified_contests, rejected = contest_validator.filter_and_validate_contests(active_contests)
    if rejected:
        print(f"⚠️ [비상 경보] 필터링 후 잔류한 부적격 공모전 {len(rejected)}건 발견:")
        for rej in rejected:
            print(f"   - {rej['contest'].get('title')}: {rej['reason']}")
        active_contests = verified_contests

    # 3. 카테고리 동적 감지 및 검증 (Rule 1-⑥)
    categories = list(CONTEST_CATEGORIES)
    for c in active_contests:
        cat = c.get("category", "일반")
        if cat and cat not in categories:
            categories.append(cat)

    # 4. 정렬 (마감 임박순 -> 상시접수/접수예정 순)
    def sort_key(item):
        d = item.get("dday_info", {}).get("days", 999)
        if item.get("status") == "상시접수":
            return 9999
        if item.get("status") == "접수예정":
            return 5000 + d
        return d

    active_contests.sort(key=sort_key)

    # 5. 카테고리별 건수 일치 교차 검증
    print("\n📊 [카테고리별 유효 공모전 건수 현황]:")
    cat_sum = 0
    for cat in categories:
        if cat == "ALL":
            continue
        cnt = len([c for c in active_contests if c.get("category") == cat])
        print(f"  • {cat}: {cnt}건")
        cat_sum += cnt

    print(f"  -------------------------------------")
    print(f"  총 건수 [ALL]: {len(active_contests)}건 | 개별 카테고리 합계: {cat_sum}건")
    if len(active_contests) == cat_sum:
        print("  ✅ 전체 건수와 개별 카테고리 탭 건수 합산이 일치합니다 (Rule 1-⑥)")
    else:
        print(f"  ⚠️ [불일치 감지] 전체({len(active_contests)}) != 합계({cat_sum})")

    # 6. JSON 파일 저장
    now_kst = datetime.now(KST)
    contests_data = {
        "last_updated": now_kst.strftime("%Y-%m-%d %H:%M:%S"),
        "last_updated_display": now_kst.strftime("%m월 %d일 %H:%M"),
        "total_count": len(active_contests),
        "featured_count": len(active_contests),
        "categories": categories,
        "contests": active_contests
    }

    os.makedirs(DATA_DIR, exist_ok=True)
    temp_path = CONTESTS_JSON_PATH + ".tmp"
    with open(temp_path, "w", encoding="utf-8") as f:
        json.dump(contests_data, f, ensure_ascii=False, indent=2)
    os.replace(temp_path, CONTESTS_JSON_PATH)

    print(f"\n✅ 검증 완료된 총 {len(active_contests)}건의 공모전 저장 완료! ({CONTESTS_JSON_PATH})")
    if failed_sources:
        print(f"⚠️ 수집 실패 수집원: {', '.join(failed_sources)} (해당 수집원은 이전 데이터로 유지됨)")
    return contests_data, failed_sources


if __name__ == "__main__":
    _, failed = scrape_civil_contests()
    # 실패한 수집원이 있으면 exit 1 → cron_scrape.sh가 카카오톡 실패 알림 발송
    sys.exit(1 if failed else 0)
