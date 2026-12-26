#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
Civil News Hub - 콘테스트코리아 공모전 수집기 (contestkorea_contest_scraper.py)
위비티에 잘 안 올라오는 공공기관 아이디어·AI·해커톤 공모전을 채우려고 붙임 (2026-12).
- '아이디어·건축·창업', '학문·과학·IT' 분야 목록에서 접수중·마감임박만 쓴다 (목록은 등록순이라 마감된 것도 섞여 있음)
- 토목은 wevity.is_civil, 컴퓨터공학은 it_contest_scraper.is_it, 건축은 wevity.is_architecture, 아이디어·AI는 wevity.is_idea 필터를 그대로 쓴다
- 목록의 접수 기간은 'MM.DD~MM.DD'(연도 없음)라 오늘 기준으로 연도를 정하고, 옆의 D-day 와 하루 넘게 어긋나면 버린다
- robots.txt: User-agent: * / Allow: / (2026-12-10 확인). 매시간 분야마다 목록 몇 쪽만, 요청 사이 쉼
"""

import re
import time
from datetime import date, datetime, timedelta, timezone

import safe_http

KST = timezone(timedelta(hours=9))
HOST = "www.contestkorea.com"
LIST_URL = "https://www.contestkorea.com/sub/list.php?int_gbn=1&Txt_bcode={code}&page={page}"
VIEW_URL = "https://www.contestkorea.com/sub/view.php?int_gbn=1&Txt_bcode={code}&str_no={sn}"
HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; civil-news-hub/1.0)"}
# (분야 코드, 분야 이름, 최대 쪽수) — 한 쪽에 약 25건, 등록순이라 열린 공모전이 앞쪽 몇 쪽에 모임
CATEGORIES = [("031410001", "아이디어·건축·창업", 8), ("030310001", "학문·과학·IT", 8)]
OPEN_STATES = ("접수중", "마감임박")


class ContestKoreaFetchError(Exception):
    """목록을 읽지 못했거나 페이지 구조가 바뀜 → 호출한 쪽이 이전 회차 항목을 이어 씀"""


def _text(s):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", s or "")).replace("&amp;", "&").strip()


def resolve_period(period: str, today: date):
    """'11.27~12.11' → (시작일, 마감일). 연도가 없어서 마감일이 오늘보다 60일 넘게 지난 날이면 다음 해로 본다"""
    m = re.fullmatch(r"(\d{1,2})\.(\d{1,2})\s*~\s*(\d{1,2})\.(\d{1,2})", period.strip())
    if not m:
        return None
    sm, sd, em, ed = map(int, m.groups())
    try:
        end = date(today.year, em, ed)
        if end < today - timedelta(days=60):
            end = date(today.year + 1, em, ed)
        start = date(end.year if (sm, sd) <= (em, ed) else end.year - 1, sm, sd)
    except ValueError:
        return None
    return start, end


def parse_list_page(html: str, code: str, today: date):
    """목록 HTML → (열린 공모전 목록, 읽은 줄 수). 목록 자리가 없으면 None"""
    start_at = html.find('class="list_style_2"')
    if start_at < 0:
        return None
    rows = re.split(r'<div class="title">', html[start_at:])[1:]
    items, read = [], 0
    for row in rows:
        sn = re.search(r"str_no=(\d+)", row)
        title = re.search(r'<span class="txt">(.*?)</span>', row, re.S)
        organizer = re.search(r"<strong>주최</strong>\s*\.\s*(.*?)</li>", row, re.S)
        period = re.search(r"<em>접수</em>(.*?)</span>", row, re.S)
        state = re.search(r'<span class="condition"[^>]*>(.*?)</span>', row, re.S)
        dday = re.search(r'<span class="day"[^>]*>\s*D-(\d+|day)\s*</span>', row, re.I)
        resolved = resolve_period(_text(period.group(1)), today) if period else None
        if not (sn and title and resolved):
            continue
        read += 1
        start, end = resolved
        if _text(state.group(1) if state else "") not in OPEN_STATES or end < today:
            continue
        # 연도 추정이 맞는지 사이트의 D-day 로 확인 (어긋나면 틀린 마감일을 올리느니 버림)
        if dday and abs((end - today).days - (0 if dday.group(1).lower() == "day" else int(dday.group(1)))) > 1:
            continue
        sn = sn.group(1)
        items.append({
            "id": f"contestkorea-{sn}",
            "source_name": "콘테스트코리아",
            "title": _text(title.group(1)),
            "organizer": _text(organizer.group(1)) if organizer else "",
            "category": "일반",
            "badge_color": "blue",
            "prize": "",
            "target": "",
            "status": "접수중",
            "status_color": "emerald",
            "start_date": start.isoformat(),
            "period": f"{start.strftime('%Y.%m.%d')} ~ {end.strftime('%m.%d')} 마감",
            "deadline_date": end.isoformat(),
            "deadline_time": "23:59",
            "fields": [],
            "description": f"{_text(organizer.group(1))} 주최" if organizer else "",
            "link": VIEW_URL.format(code=code, sn=sn),
            "image": "",
            "is_active": True,
        })
    if rows and not read:
        raise ContestKoreaFetchError(f"{code} 목록 줄은 있는데 접수 기간을 하나도 못 읽음 — 페이지 구조 변경 의심")
    return items, read


# 같은 실행 안에서 토목용·IT용 수집이 같은 목록을 두 번 받지 않게
_pages = {}


def _get(code, page):
    url = LIST_URL.format(code=code, page=page)
    if url not in _pages:
        try:
            r = safe_http.fetch(url, headers=HEADERS, hosts={HOST})
        except OSError:  # socket.gaierror(safe_http 의 사전 주소 확인)와 requests.ConnectionError 둘 다
            # jcloud DNS 가 가끔 한 번씩 빈 응답을 줌 (2026-12-10 06:00 'No address associated with hostname') → 한 번만 다시
            time.sleep(3)
            r = safe_http.fetch(url, headers=HEADERS, hosts={HOST})
        if r.status_code != 200:
            raise ContestKoreaFetchError(f"{url} 응답 {r.status_code}")
        r.encoding = "utf-8"
        _pages[url] = r.text
        time.sleep(0.5)
    return _pages[url]


def fetch_contestkorea(keep, label: str, source: str) -> list:
    """분야별 목록에서 keep(contest)을 통과한 열린 공모전. 한 쪽이라도 실패하면 ContestKoreaFetchError (일부만 저장하지 않게)"""
    today = datetime.now(KST).date()
    results, seen = [], set()
    for code, cat_label, max_pages in CATEGORIES:
        empty_streak = opened = 0
        for page in range(1, max_pages + 1):
            try:
                html = _get(code, page)
            except (ContestKoreaFetchError, safe_http.BlockedError) as e:
                raise ContestKoreaFetchError(str(e)) from e
            except Exception as e:  # 네트워크 오류
                raise ContestKoreaFetchError(f"{cat_label} p{page}: {e}") from e
            parsed = parse_list_page(html, code, today)
            if parsed is None:
                _pages.pop(LIST_URL.format(code=code, page=page), None)
                raise ContestKoreaFetchError(f"{cat_label} p{page}: 목록 자리(list_style_2)를 못 찾음 — 페이지 구조 변경 의심")
            items, read = parsed
            if not read:
                break  # 마지막 쪽 다음
            # shortcut: 열린 공모전이 없는 쪽이 두 번 이어지면 그만 읽음, 오래 열린 공모전이 더 뒤에 있으면 놓칠 수 있음
            empty_streak = 0 if items else empty_streak + 1
            opened += len(items)
            for c in items:
                if c["id"] in seen or not keep(c):
                    continue
                seen.add(c["id"])
                c["source"] = source
                results.append(c)
            if empty_streak >= 2:
                break
        if not opened:  # 분야 전체에 접수 중인 것이 하나도 없는 날은 없어요
            raise ContestKoreaFetchError(f"{cat_label}: 접수 중인 줄을 하나도 못 읽음 — 상태 글자·페이지 구조 변경 의심")
    print(f"🎯 [콘테스트코리아] {label} 접수중 공모전 {len(results)}건")
    return results


def fetch_civil_contests() -> list:
    import wevity_contest_scraper
    return fetch_contestkorea(wevity_contest_scraper.is_civil, "토목", "contestkorea")


def fetch_it_contests() -> list:
    import it_contest_scraper
    items = fetch_contestkorea(it_contest_scraper.is_it, "컴퓨터공학", "contestkorea_it")
    for c in items:
        c["track"] = "it"
    return items


def fetch_architecture_contests() -> list:
    import wevity_contest_scraper
    items = fetch_contestkorea(wevity_contest_scraper.is_architecture, "건축", "contestkorea_arch")
    for c in items:
        c["track"] = "arch"
    return items


def fetch_idea_contests() -> list:
    import wevity_contest_scraper
    items = fetch_contestkorea(wevity_contest_scraper.is_idea, "아이디어·AI", "contestkorea_idea")
    for c in items:
        c["track"] = "idea"
    return items


if __name__ == "__main__":
    for c in fetch_civil_contests() + fetch_it_contests():
        print(f" - {c['source']} {c['deadline_date']} | {c['title']} | {c['organizer']}")
