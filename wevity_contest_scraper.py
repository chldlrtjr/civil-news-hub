#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
Civil News Hub - 위비티(wevity.com) 토목 분야 공모전 수집기 (wevity_contest_scraper.py)
- 위비티 '건축/건설/인테리어', '과학/공학', '기획/아이디어' 분야의 접수중 목록에서 토목 관련 공모전만 수집한다.
  (도로·철도 같은 토목 키워드에 더해 모듈러·콘테크·건설안전·플랜트 등 토목 취업에 도움되는 건설기술 분야 포함, 순수 건축·공간 디자인은 제외)
- 마감일은 위비티 목록에 표시된 D-day(위비티가 공고 원문 기준으로 계산한 값)로부터 날짜를 환산한다.
- 상세 페이지(접수기간·응모대상·상금·홈페이지·본문)는 하루 한 번만 읽어 data/wevity_detail_cache.json에 저장하고,
  목록 D-day로 계산한 마감일과 상세 접수기간을 교차 검증한다 (다르면 상세 우선, 로그에 남김).
"""

import json
import os
import re
from datetime import date, datetime, timezone, timedelta
import requests
from bs4 import BeautifulSoup

from jbnu_contest_scraper import find_result_info

BASE_URL = "https://www.wevity.com/"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36"
}
KST = timezone(timedelta(hours=9))

# (cidx, 분야명, 최대 페이지) — 분야 전체 목록에서 접수중·마감임박만 쓴다 (열린 공모전이 앞쪽에 모임).
# mode=ing(접수중만) 목록은 마감 7일 이내 '마감임박'을 빼서 쓰지 않음. 접수예정의 D-day는 접수 시작일 기준이라 마감일로 쓸 수 없음
# 어느 분야든 is_civil()을 통과한 토목 관련 공모전만 남긴다
CATEGORIES = [
    (24, "건축/건설/인테리어", 3),
    (22, "과학/공학", 3),
    (1, "기획/아이디어", 10),
]

# 제목에 하나라도 있으면 토목 관련으로 본다 ('도시공사'의 '시공'은 제외)
CIVIL_KEYWORDS = re.compile(
    r"토목|건설|(?<!도)시공|인프라|도로|교량|터널|철도|지하철|항만|수자원|하천|댐|상하수도|상수도|하수도|"
    r"지반|측량|교통|방재|재난|경관|BIM|스마트\s*(?:시티|도시)|도시\s*(?:계획|재생|설계)|국토|"
    r"토지주택|주택도시|농어촌공사|K-?water|WATER\s*KOREA|"
    # 토목 취업에 도움되는 건설기술·건설안전·플랜트·공간정보 분야
    r"모듈러|탈현장|OSC|콘테크|스마트\s*건설|디지털\s*트윈|시설물|구조물|내진|플랜트|"
    r"공간정보|GIS|추락|붕괴|중대재해|도시\s*개발|정비사업",
    re.I,
)
# 주최기관은 기관명 일부만 겹쳐도 걸리므로(부산항만공사의 창업 공모전 등) 토목 기관 목록과 맞을 때만 인정
CIVIL_ORGANIZERS = re.compile(
    r"한국도로공사|국토안전관리원|국가철도공단|한국철도|코레일|수자원공사|K-?water|토지주택공사|\bLH\b|"
    r"국토교통부|국토연구원|건설기술연구원|철도기술연구원|대한토목학회|농어촌공사|건설기술인협회|대한건설협회|"
    r"국토정보공사|\bLX\b|건설산업연구원|건설공제조합|상하수도협회|"
    r"삼성물산|DL이앤씨|포스코이앤씨|SK에코플랜트|HDC현대산업개발",
    re.I,
)
# 키워드가 걸려도 토목과 거리가 먼 공모전 (실내건축, 순수 건축·공간 디자인, 관광 콘텐츠 등)
NON_CIVIL_KEYWORDS = re.compile(
    r"인테리어|실내|관광|여행|스토리텔링|한옥|공간\s*디자인|건축\s*디자인|디자인\s*(?:상|어워드|award)",
    re.I,
)


def is_civil(contest: dict) -> bool:
    title = contest.get("title", "")
    matched = CIVIL_KEYWORDS.search(title) or CIVIL_ORGANIZERS.search(contest.get("organizer", ""))
    return bool(matched) and not NON_CIVIL_KEYWORDS.search(title)


# 분야와 상관없이 아이디어·창업·이름 짓기·AI 제작 공모전 (AI로 제출물을 만들기 좋은 것). 토목·컴공과 겹치면 contest_scraper 가 그쪽 분류로 합친다
IDEA_CATEGORIES = [
    (1, "기획/아이디어", 10),
    (2, "광고/마케팅", 3),
    (19, "디자인/캐릭터/웹툰", 3),
    (20, "웹/모바일/IT", 3),
    (21, "게임/소프트웨어", 3),
    (22, "과학/공학", 3),
    (24, "건축/건설/인테리어", 3),
    (25, "네이밍/슬로건", 3),
    (88, "취업/창업", 3),
]
IDEA_KEYWORDS = re.compile(
    r"아이디어|제안|정책\s*공모|기획(?!단)|창업|네이밍|이름|명칭|문구|슬로건|표어|"
    r"(?<![A-Za-z])AI(?![A-Za-z])|인공지능|생성형",
    re.I,
)
# 같은 분야에 섞여 올라오는 멘토·봉사·교육 모집을 빼려고 공모전이라는 말이 제목에 있어야 인정
CONTEST_WORDS = re.compile(r"공모|경진|경연|대회|콘테스트|챌린지|해커톤|아이디어톤|어워[드즈]|contest|challenge|award", re.I)
# 영상을 내는 공모전은 뺀다 (2026-12-19 사용자 결정). 위비티 영상 분야(cidx 10)도 그래서 읽지 않는다
NON_IDEA_KEYWORDS = re.compile(
    r"서포터즈|기자단|사진|논문|학술|수기|교정\s*서비스|이라면\?|"
    r"영상|숏\s*폼|숏\s*드라마|필름|영화\s*공모|UCC|video|film|CM송|홍보\s*콘텐츠",
    re.I,
)


def is_idea(contest: dict) -> bool:
    title = contest.get("title", "")
    return bool(IDEA_KEYWORDS.search(title) and CONTEST_WORDS.search(title)) and not NON_IDEA_KEYWORDS.search(title)


# 건축 탭 (2026-12-26 사용자 요청). 토목 필터에도 걸리는 것은 contest_scraper 가 토목으로 둔다. 제목만 봄 (주최가 건축학부인 부동산 행사가 있어서)
ARCH_KEYWORDS = re.compile(r"건축|한옥(?!\s*마을)|인테리어|공간\s*디자인")
ARCH_CONTEST = re.compile(r"건축\S*(?:대전|상)(?![가-힣])")  # '건축대전', '건축문화대상'은 공모전이라는 말이 제목에 없어요
NON_ARCH_KEYWORDS = re.compile(r"영상|숏\s*폼|UCC|사진|서포터즈|기자단|수기|관광|여행|스토리텔링", re.I)


def is_architecture(contest: dict) -> bool:
    title = contest.get("title", "")
    return bool(ARCH_KEYWORDS.search(title) and (CONTEST_WORDS.search(title) or ARCH_CONTEST.search(title))) and not NON_ARCH_KEYWORDS.search(title)


KNOWN_STATES = ("접수중", "마감임박", "접수예정", "마감")


class WevityFetchError(Exception):
    """위비티 목록을 하나도 읽지 못했을 때 (네트워크 오류 또는 페이지 구조 변경)"""


def parse_dday(text: str):
    """'D-12' → 12, 'D-day'/'D-0'/'오늘마감' → 0, 그 외 None"""
    m = re.search(r"D\s*-\s*(\d+)", text, re.I)
    if m:
        return int(m.group(1))
    if re.search(r"D\s*-\s*day|오늘", text, re.I):
        return 0
    return None


def parse_list_page(html: str, today: datetime, cidx: int) -> list:
    """목록 HTML → 공모전 dict 목록. 목록 영역(ul.list)이 없거나 읽을 수 있는 줄이 하나도 없으면 구조 변경으로 보고 None 반환"""
    soup = BeautifulSoup(html, "html.parser")
    ul = soup.select_one("ul.list")
    if ul is None:
        return None

    items, read = [], 0
    for li in ul.find_all("li", recursive=False):
        if "top" in (li.get("class") or []):
            continue  # 표 머리글
        a = li.select_one("div.tit > a")
        if not a:
            continue
        m = re.search(r"ix=(\d+)", a.get("href", ""))
        if not m:
            continue
        ix = m.group(1)

        # 제목 뒤에 붙는 '신규'·'SPECIAL' 뱃지(span) 제외
        title = " ".join(t.strip() for t in a.find_all(string=True, recursive=False) if t.strip())
        organizer = li.select_one("div.organ")
        organizer = organizer.get_text(strip=True) if organizer else ""
        day_div = li.select_one("div.day")
        day_text = day_div.get_text(" ", strip=True) if day_div else ""
        status_span = day_div.select_one("span.dday") if day_div else None
        status_text = status_span.get_text(strip=True) if status_span else ""
        sub = li.select_one("div.sub-tit")
        fields = []
        if sub:
            fields = [f.strip() for f in sub.get_text(strip=True).replace("분야 :", "").split(",") if f.strip()]

        read += bool(title and status_text in KNOWN_STATES)
        if status_text not in ("접수중", "마감임박"):
            continue
        days = parse_dday(day_text)
        if days is None or not title:
            continue

        # 위비티 D-day 는 남은 시간을 올림해서 셈: 마감 12-14 인 공고가 12-10 아침에 'D-5' (상세 페이지 9건 모두 하루 차이, 2026-12-10)
        deadline = (today + timedelta(days=max(days - 1, 0))).date()
        items.append({
            "id": f"wevity-{ix}",
            "source": "wevity",
            "source_name": "위비티",
            "title": title,
            "organizer": organizer,
            "category": "일반",
            "badge_color": "blue",
            "prize": "",
            "target": "",
            "status": "접수중",
            "status_color": "emerald",
            "period": f"~ {deadline.strftime('%Y.%m.%d')} 마감",
            "deadline_date": deadline.strftime("%Y-%m-%d"),
            "deadline_time": "23:59",
            "fields": fields,
            "description": f"{organizer} 주최 · 분야: {', '.join(fields)}" if fields else f"{organizer} 주최",
            "link": f"{BASE_URL}?c=find&s=1&gub=1&cidx={cidx}&gbn=view&ix={ix}",
            "image": "",
            "is_active": True,
        })
    return items if read else None


DETAIL_CACHE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "wevity_detail_cache.json")
MAX_DETAIL_FETCH = 15  # 한 회차에 새로 여는 상세 페이지 수 (나머지는 다음 정시 수집에)


# 대학생이 낼 수 있는가: 응모대상 칸이 '기타'뿐이면 본문의 자격 문장까지 봐요 ('재학 중인 학·석·박사'처럼 칸에는 안 적힌 것이 있어서)
OPEN_TARGET = re.compile(r"대학|일반|제한\s*없음|누구나|국민")
OPEN_BODY = re.compile(r"대학\(?원?\)?생|재학생|휴학생|학\s*[·,]\s*석|일반인|전\s*국민|대한민국\s*국민|이수한\s*누구나")
_WHO = r"(?:공모|응모|응시|참가|참여|지원|모집)\s*(?:자격|대상)"
ELIGIBILITY = re.compile(_WHO + r"\s*[:：]\s*([^\n■□◆●○]{4,60})")
# 자격 문장 안에서 학생도 된다는 말. '서울대학교 학생'은 그 학교만이라 낱말 첫머리의 '대학'만 봐요
OPEN_WHO = re.compile(r"대학\(?원?\)?생|재\(?휴?\)?학|휴학|학부|일반인|국민|시민|누구나|제한\s*없|(?<![가-힣])대학")
CLOSED_GROUP = re.compile(r"(?:선생님|교사|교원|초등학생|중학생|고등학생|청소년|임직원|공무원|소상공인|농업인)\s*누구나")
# 다른 전공만 되는 것도 뺌 (2026-12-26 사용자: 토목공학과라 건축 관련 학과만 되는 공모전은 낼 수 없음). 응모대상 칸은 '대학생'이고 본문에만 적혀 있어요
# shortcut: 자격 문장 밖에 적힌 전공 제한은 못 봐요 (건축 공모전 34건 중 1건), 더 나오면 본문 전체에서 찾기
MAJOR_ONLY = re.compile(r"(?:관련|유관)\s*(?:학과|학부|전공|분야|대학)|전공\s*(?:자|생|학생)|학과\s*(?:학생|재학|재적)")
ANY_MAJOR = re.compile(r"전공[^.,/]{0,15}(?:무관|불문|제한이?\s*없)|비전공|(?<!아닌 )일반인|시민|토목|건설|이공")
# 팀에 전공자가 한 명 있거나 대표면 되는 것은 남기고 조건을 보여 줘요 ("전공자 1인 이상 포함" | "최소 1인은 건축 관련 전공자", "대표는 건축 전공자")
NEED_ONE = re.compile(r"(?:\S+\s*)?(?:관련\s*)?(?:전공자?|학과)\s*\d\s*[인명][^-/)*.,]{0,4}(?:이상|포함|필수)[^-/)*.,]{0,8}"
                      r"|(?:최소\s*\d\s*[인명]|대표)[은는이]?\s[^-/)*.,]{0,12}(?:전공자|학과)")
TARGET_RULE = 3  # 위의 자격 규칙을 바꾸면 올려요: 오늘 읽어 둔 상세도 새 규칙으로 다시 읽게
_CLOCK = r"(?:(오전|오후|낮|밤)\s*)?(\d{1,2})\s*(?::\s*(\d{2})(?::\s*\d{2})?|시(?:\s*(\d{1,2})\s*분)?)"


def read_target(cell: str, text: str) -> tuple:
    """(참가 대상 글, 토목공학과 대학생이 낼 수 있는가). 칸이 비었거나 '기타'뿐이면 본문의 자격 문장으로 정하고, 그것도 없으면 모르는 것이라 빼지 않아요(빈 글 → 화면은 '원문에서 확인')"""
    flat = re.sub(r"\s+", " ", text)
    asks = " ".join(re.findall(_WHO + r"([^■□◆●○]{0,160})", flat))
    one = NEED_ONE.search(asks)
    if MAJOR_ONLY.search(asks) and not one and not ANY_MAJOR.search(asks):
        return asks.strip()[:60], False
    if OPEN_TARGET.search(cell):
        return f"{cell} ({one.group().strip()})" if one else cell, True
    written, only_etc = ELIGIBILITY.search(text), not cell.replace("기타", "").strip(" ,")
    shown = written.group(1).strip() if written else "" if only_etc else cell
    if OPEN_BODY.search(flat):
        return shown, True
    who = re.search(_WHO + r"([^■□◆●○]{0,80})", flat)
    if only_etc and (not who or OPEN_WHO.search(CLOSED_GROUP.sub(" ", who.group(1)))):
        return shown, True
    return cell, False


def _hour(half: str, hour: int):
    """적힌 시각 → 0~24시. 오전인지 오후인지 모르면('6시까지') None"""
    if (half == "오후" and hour < 12) or (half == "낮" and hour < 6) or (half == "밤" and 6 <= hour <= 12):
        return hour + 12
    if half == "밤" or (not half and 1 <= hour <= 8):
        return None
    return 0 if half == "오전" and hour == 12 else hour


def find_deadline_time(text: str, end_date: str) -> str:
    """본문에서 접수 마감 날짜 바로 뒤에 적힌 시각 → 'HH:MM'. 없거나, 값이 여럿이거나, 0시(그날의 시작인지 끝인지 모름)면 ''"""
    try:
        _, month, day = (int(x) for x in end_date.split("-"))
    except ValueError:
        return ""
    when = rf"0?{month}\s*(?:월|[./-])\s*0?{day}\s*(?:일|\.)?\s*(?:\([^)]{{1,4}}\))?"
    found = set()
    for m in re.finditer(rf"(?<!\d){when}\s*(?:당일\s*)?,?\s*{_CLOCK}\s*(까지|마감|에\s*마감|이전|전까지|[)\]\n]|$)", text):
        line = text[:m.start()].rsplit("\n", 1)[-1]
        # 같은 날의 발표·설명회 시각은 마감이 아님. '까지'가 없으면 앞에 기간(~)이나 접수·마감 같은 말이 있어야 함
        if re.search(r"발표|설명회|본선|예선|시상|행사|심사", line[-20:]) or (
                not m.group(5).strip(")] \n") and not re.search(r"~|접수|신청|마감|기한|제출|응모|모집", line)):
            continue
        hour = _hour(m.group(1), int(m.group(2)))
        if hour is not None and hour <= 24:
            found.add("23:59" if hour == 24 else f"{hour:02d}:{int(m.group(3) or m.group(4) or 0):02d}")
    return found.pop() if len(found) == 1 and "00:00" not in found else ""


def parse_detail(html: str, today: date):
    """상세 HTML → {start_date, end_date, deadline_time, target, students, prize_total, prize_first, homepage, result_date}. 정보 영역이 없으면 None"""
    soup = BeautifulSoup(html, "html.parser")
    ul = soup.select_one("ul.cd-info-list")
    if ul is None:
        return None
    info = {}
    for li in ul.find_all("li", recursive=False):
        tit = li.select_one("span.tit")
        if not tit:
            continue
        key = tit.get_text(strip=True)
        tit.extract()
        dday = li.select_one(".cil-dday")
        if dday:
            dday.extract()
        a = li.find("a")
        info[key] = a.get("href", "") if key == "홈페이지" and a else li.get_text(" ", strip=True)
    m = re.search(r"(\d{4}-\d{2}-\d{2})\s*~\s*(\d{4}-\d{2}-\d{2})", info.get("접수기간", ""))
    body = soup.select_one("#viewContents")
    text = body.get_text("\n", strip=True) if body else ""
    result_date, result_label = find_result_info(text, today) if body else ("", "")
    target, students = read_target(info.get("응모대상", ""), text)
    return {
        "start_date": m.group(1) if m else "",
        "end_date": m.group(2) if m else "",
        "deadline_time": find_deadline_time(text, m.group(2)) if m else "",
        "target": target,
        "students": students,
        "prize_total": info.get("총 상금", ""),
        "prize_first": info.get("1등 상금", ""),
        "homepage": info.get("홈페이지", "") if info.get("홈페이지", "").startswith("http") else "",
        "result_date": result_date,
        "result_label": result_label,
    }


def apply_detail(item: dict, detail: dict) -> str:
    """상세 정보를 카드에 반영. 목록 D-day 마감일과 상세 접수 마감일이 다르면 상세를 쓰고 그 내용을 돌려준다 (같으면 '')"""
    note = ""
    end = detail.get("end_date")
    if end and end != item.get("deadline_date"):
        note = f"위비티 교차 검증: {item.get('title')} 목록 마감 {item.get('deadline_date')} ≠ 상세 {end} → 상세 사용"
        item["deadline_date"] = end
    if end:
        item["deadline_source"] = "wevity_detail"
    if detail.get("deadline_time"):
        item["deadline_time"] = detail["deadline_time"]
    if detail.get("students") is False:
        item["students"] = False  # contest_scraper 가 목록에서 뺌
    start = detail.get("start_date", "")
    item["start_date"] = start
    if start and item.get("deadline_date"):
        end_text = item["deadline_date"][5:].replace("-", ".")
        item["period"] = f"{start.replace('-', '.')} ~ {end_text} " + (f"({detail['deadline_time']} 마감)" if detail.get("deadline_time") else "마감")
    for key in ("target", "prize_total", "prize_first", "homepage", "result_date", "result_label"):
        if detail.get(key):
            item[key] = detail[key]
    return note


def load_detail_cache() -> dict:
    try:
        with open(DETAIL_CACHE, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def save_detail_cache(cache: dict) -> None:
    tmp = DETAIL_CACHE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(cache, f, ensure_ascii=False, indent=1)
    os.replace(tmp, DETAIL_CACHE)


def _get_html(url: str) -> str:
    r = requests.get(url, headers=HEADERS, timeout=10)
    r.raise_for_status()
    r.encoding = "utf-8"
    return r.text


def enrich_with_details(items: list, cache: dict, today: date, get_html=_get_html, max_fetch: int = MAX_DETAIL_FETCH) -> list:
    """오늘 읽은 상세는 캐시를 쓰고, 아니면(예전 자격 규칙으로 읽은 것도) 새로 연다(한 회차 max_fetch건까지). 반환: 교차 검증 불일치 메시지 목록"""
    notes, fetched = [], 0
    for c in items:
        hit = cache.get(c["id"])
        if not (hit and hit.get("fetched") == today.isoformat() and hit.get("rule") == TARGET_RULE):
            if fetched >= max_fetch:
                if not hit:
                    continue
            else:
                fetched += 1
                try:
                    detail = parse_detail(get_html(c["link"]), today)
                except Exception as e:
                    print(f"  ⚠️ [Wevity] 상세 읽기 실패 {c['id']}: {e}")
                    detail = None
                if detail:
                    hit = cache[c["id"]] = {"fetched": today.isoformat(), "rule": TARGET_RULE, "detail": detail}
        if hit:
            note = apply_detail(c, hit["detail"])
            if note:
                notes.append(note)
    return notes


# 같은 실행 안에서 토목용·IT용 수집이 같은 분야 목록(과학/공학·기획/아이디어, 최대 13쪽)을 두 번 받지 않게 (성공한 쪽만)
_list_pages = {}


def fetch_wevity(categories, keep, label: str, source: str = "wevity") -> list:
    """위비티 접수중 공모전 중 keep(contest)을 통과한 것만 수집. 모든 요청이 실패하면 WevityFetchError"""
    print("\n" + "-" * 60)
    print(f"🌐 [Wevity] 위비티 {label} 분야 접수중 공모전 수집 시작")
    print("-" * 60)

    today = datetime.now(KST)
    results = []
    seen = set()
    ok_pages = 0
    errors = []

    for cidx, cat_label, max_pages in categories:
        seen_in_category = set()
        kept_count = 0
        for page in range(1, max_pages + 1):
            url = f"{BASE_URL}?c=find&s=1&gub=1&cidx={cidx}&gp={page}"
            html = _list_pages.get(url)
            if html is None:
                try:
                    r = requests.get(url, headers=HEADERS, timeout=10)
                    r.raise_for_status()
                    r.encoding = "utf-8"
                except Exception as e:
                    errors.append(f"{cat_label} p{page}: {e}")
                    break
                html = r.text
            items = parse_list_page(html, today, cidx)
            if items is None:
                errors.append(f"{cat_label} p{page}: 목록 영역(ul.list)을 찾지 못함 — 페이지 구조 변경 의심")
                break
            _list_pages[url] = html  # 목록 모양이 맞는 쪽만 (점검 페이지를 IT 수집까지 재사용하지 않게)
            ok_pages += 1
            new = [c for c in items if c["id"] not in seen_in_category]
            if not new:
                break  # 열린 공모전이 없는 쪽(뒤쪽은 마감된 것뿐)이거나 같은 목록이 반복됨
            for c in new:
                seen_in_category.add(c["id"])
                if c["id"] in seen or not keep(c):
                    continue
                seen.add(c["id"])
                c["source"] = source
                results.append(c)
                kept_count += 1
        print(f"  • {cat_label}: {label} 관련 {kept_count}건 (전체 {len(seen_in_category)}건 중)")

    for e in errors:
        print(f"  ⚠️ [Wevity] {e}")
    # 한 분야·한 쪽만 실패해도 실패로: 일부만 저장하면 그 공모전들이 한 시간 동안 사라졌다 돌아와요 (호출한 쪽이 이전 회차 위비티 항목을 씀)
    if ok_pages == 0 or errors:
        raise WevityFetchError("; ".join(errors) or "목록 페이지를 하나도 읽지 못함")

    cache = load_detail_cache()
    for note in enrich_with_details(results, cache, today.date()):
        print(f"  ⚠️ {note}")
    try:
        save_detail_cache(cache)
    except OSError as e:
        print(f"  ⚠️ [Wevity] 상세 캐시 저장 실패: {e}")
    print(f"🎯 [Wevity] {label} 접수중 공모전 총 {len(results)}건 수집 (상세 확인 {sum(1 for c in results if c.get('deadline_source') == 'wevity_detail')}건)")
    return results


def fetch_wevity_contests() -> list:
    """위비티 접수중 공모전 중 토목 관련만 수집"""
    return fetch_wevity(CATEGORIES, is_civil, "토목")


def fetch_architecture_contests() -> list:
    """위비티 접수중 공모전 중 건축만 수집 (아이디어·AI 가 읽는 것과 같은 목록이라 요청이 늘지 않음)"""
    items = fetch_wevity(IDEA_CATEGORIES, is_architecture, "건축", source="wevity_arch")
    for c in items:
        c["track"] = "arch"
    return items


def fetch_idea_contests() -> list:
    """위비티 접수중 공모전 중 아이디어·AI 제작 공모전만 수집"""
    items = fetch_wevity(IDEA_CATEGORIES, is_idea, "아이디어·AI", source="wevity_idea")
    for c in items:
        c["track"] = "idea"
    return items


if __name__ == "__main__":
    for c in fetch_wevity_contests():
        print(f" - {c['deadline_date']} | {c['title']} | {c['organizer']} | {c['link']}")
