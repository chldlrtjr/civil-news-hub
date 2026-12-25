#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
Civil News Hub - 수동 등록 공모전 목록 (contest_notice_parser.py)
- 공모전 모음 사이트(wevity_contest_scraper)로 잡히지 않는 토목 분야 공모전을 사람이 공식 공고를 보고 직접 기재한다.
- 이 파일의 내용은 자동으로 갱신되지 않는다. 새 공모전 추가·수정 시 공식 공고문과 대조해 직접 고칠 것.
- 마감이 지난 항목은 contest_validator가 자동으로 걸러내므로 지우지 않아도 노출되지 않는다.
"""

from datetime import timedelta

import contest_validator

MANUAL_CONTESTS = [
    # 한국도로공사 제15회 도로경관디자인대전
    {
        "source": "manual",
        "source_name": "공식 홈페이지",
        "id": "fc-ex-design26",
        "title": "제15회 도로경관디자인 대전",
        "organizer": "한국도로공사 (후원 국토교통부)",
        "category": "일반",
        "badge_color": "blue",
        "prize": "총 상금 2,240만원 · 국토교통부 장관상 (대상 500만원)",
        "prize_details": [
            {
                "rank": "대상",
                "award": "국토교통부 장관상",
                "prize": "1점 (500만원)"
            },
            {
                "rank": "최우수상",
                "award": "한국도로공사 사장상",
                "prize": "2점 (각 200만원)"
            },
            {
                "rank": "우수상",
                "award": "한국도로공사 사장상",
                "prize": "4점 (각 100만원)"
            },
            {
                "rank": "장려상",
                "award": "한국도로공사 사장상",
                "prize": "6점 (각 50만원)"
            },
            {
                "rank": "입선",
                "award": "한국도로공사 사장상",
                "prize": "10점 (각 20만원)"
            }
        ],
        "benefits": [
            "수상작 실제 고속도로 설계 및 현장 시공 적극 반영",
            "국토교통부 장관상 및 한국도로공사 사장상 공식 표창",
            "수상작 공식 작품 도록 발간 및 온·오프라인 전국 전시회 개최"
        ],
        "target": "대한민국 국민 누구나 (대학생, 일반 / 2인 이하 팀)",
        "target_details": "대한민국 국민 누구나 지원 가능 (대학생 부문, 일반 부문 분리 평가 / 개인 또는 최대 2인 이내 팀)",
        "status": "접수중",
        "status_color": "emerald",
        "period": "2026.08.24 ~ 10.29 (18:00 마감)",
        "deadline_date": "2026-10-29",
        "deadline_time": "18:00",
        "fields": [
            "지하고속도로 입출구부 경관",
            "휴게시설 보행안전 디자인",
            "스마트 생태통로",
            "고속도로 교량 및 방음시설"
        ],
        "submission_info": "참가신청서, 작품설명서(A4 3매 이내 PDF), 작품패널(A2 규격 JPG, 300dpi 해상도, 30MB 이내)",
        "evaluation_steps": [
            "1차 서류 및 패널 예선심사 (24팀 선발)",
            "2차 전문가 본선 발표심사",
            "대국민 온라인 국민참여 투표",
            "최종 시상식"
        ],
        "contact": "도로경관디자인 대전 공모전 운영사무국 (02-6953-1310 / ex@contestweb.net)",
        "description": "휴게소 보행안전, 지하고속도로 입출구부, 생태통로 등 인프라 시설물의 심미성과 안전성을 높이는 대국민 디자인 공모전",
        "link": "https://www.ex-contest.co.kr/design26",
        "is_active": True
    },
    # 환경부 · 한국수자원공사 2026 대한민국 물산업 혁신 창업대전
    {
        "source": "manual",
        "source_name": "공식 홈페이지",
        "id": "fc-water-startup2026",
        "title": "2026 대한민국 물산업 혁신 창업대전",
        "organizer": "환경부 · 한국수자원공사 (K-water)",
        "category": "일반",
        "badge_color": "blue",
        "prize": "기후에너지환경부 장관상 · 총 상금 2,000만원",
        "prize_details": [
            {
                "rank": "대상",
                "award": "기후에너지환경부 장관상",
                "prize": "1팀 (상금 1,000만원)"
            },
            {
                "rank": "최우수상",
                "award": "한국수자원공사 사장상",
                "prize": "2팀 (각 300만원)"
            },
            {
                "rank": "우수상",
                "award": "한국수자원공사 사장상",
                "prize": "4팀 (각 100만원)"
            }
        ],
        "benefits": [
            "K-water 물산업 혁신창업 랩(대전 본원/판교) 무상 입주 공간 지원",
            "한국수자원공사 댐·정수장·하천 실물 인프라 현장 테스트베드(PoC) 무상 제공",
            "중기부 TIPS(팁스) 추천 연계 및 벤처캐피탈(VC) 실질 투자유치 IR 매칭",
            "해외 글로벌 물 포럼(IWA, ACE 등) K-water 공동관 전시 참가 전액 지원"
        ],
        "target": "대학생, 일반인(아이디어부문) / 초기 스타트업(사업화부문)",
        "target_details": "[아이디어 부문] 물산업에 관심 있는 대학(원)생 및 예비창업자 / [사업화 부문] 창업 7년 이내 스타트업 및 중소기업",
        "status": "접수중",
        "status_color": "emerald",
        "period": "2026.08.25 ~ 09.23 (18:00 마감)",
        "deadline_date": "2026-09-23",
        "deadline_time": "18:00",
        "fields": [
            "기후위기 대응 스마트 물관리 (AI·IoT)",
            "탄소중립 수자원 인프라 및 수상태양광",
            "하천 유역 수해 예방 및 지능형 댐",
            "스마트 관망 및 AI 누수 감지"
        ],
        "submission_info": "참가신청서, 사업/아이디어 제안서(양식 HWP/PDF 10매 이내), 비즈니스 모델 요약 PPT",
        "evaluation_steps": [
            "1차 서면평가 (아이디어 20팀, 사업화 20팀)",
            "2차 발표평가 (18팀 선발)",
            "전문가 멘토링 & 부트캠프",
            "최종 파이널 데모데이 및 시상식"
        ],
        "contact": "대한민국 물산업 창업대전 운영사무국 (042-629-2512, 2513 / startupwater@kwater.or.kr)",
        "description": "기후위기 대응 스마트 물관리, 탄소중립 및 물-에너지 융합 인프라를 선도할 유망 스타트업과 혁신 아이디어 발굴 공모전",
        "link": "https://www.kwater.or.kr/wis/wq/index.do?w2xPath=/wis/ui/index.xml&&ntfDivCd=PBLANC&&targetMenuId=WISWS02120701&&tabId=203030&&pbanno=WS260098",
        "is_active": True
    },
    # SK에코플랜트 2026 콘테크 미트업 데이 공모전
    {
        "source": "manual",
        "source_name": "공식 홈페이지",
        "id": "fc-sk-contech2026",
        "title": "SK에코플랜트 2026 콘테크 미트업 데이 공모전",
        "organizer": "SK에코플랜트 · 연구개발특구진흥재단",
        "category": "일반",
        "badge_color": "blue",
        "prize": "공동 R&D 자금 지원 및 사업화·투자유치 협력 기회 (총 1억원 규모)",
        "prize_details": [
            {
                "rank": "선정 기업",
                "award": "SK에코플랜트 파트너십",
                "prize": "기술개발(R&D) 및 실증 PoC 자금 차등 지원 (팀당 최대 3,000만원)"
            },
            {
                "rank": "투자 유치",
                "award": "SK 증권 및 벤처펀드",
                "prize": "우수 혁신 기술 보유 기업 지분 투자 심사 연계"
            }
        ],
        "benefits": [
            "SK에코플랜트 실제 국내외 건설·인프라 현장 테스트베드(PoC) 무상 적용",
            "공동 특허 출원 및 사업화 우선 협상권 보장",
            "연구개발특구진흥재단 공공 R&D 정부지원사업 과제 매칭 지원"
        ],
        "target": "스마트 건설 스타트업 및 중소·중견기업",
        "target_details": "스마트건설, 탄소중립, 친환경 인프라 분야 혁신 기술을 보유한 스타트업, 중소기업 및 예비창업팀",
        "status": "접수중",
        "status_color": "emerald",
        "period": "2026.09.07 ~ 09.30 (23:59 마감)",
        "deadline_date": "2026-09-30",
        "deadline_time": "23:59",
        "fields": [
            "AI 데이터센터 설계 및 인프라 시공",
            "OSC (탈현장 모듈러 시공 공법)",
            "시공 자동화 로봇 및 원격 무인화",
            "폐기물 업사이클링 친환경 인프라"
        ],
        "submission_info": "참가신청서 및 회사/기술소개서(자유양식 PDF 20장 이내 IR Pitch Deck)",
        "evaluation_steps": [
            "서류심사 (기술 적격성 평가)",
            "1:1 실무 밋업 심사",
            "최종 피칭 및 PoC 협약 체결"
        ],
        "contact": "SK에코플랜트 이노베이션팀 (contech@sk.com)",
        "description": "AI 데이터센터, OSC(탈현장 시공), 시공 자동화 로봇, 안전 및 친환경 인프라 혁신 솔루션을 발굴하는 오픈 이노베이션 공모전",
        "link": "https://innobranch.com/front/challenge/detail/1451",
        "is_active": True
    },
    # 국토교통부 · 고용노동부 · 안전보건공단 2026 건설 추락사고 예방 콘텐츠 공모전
    {
        "source": "manual",
        "source_name": "공식 홈페이지",
        "id": "fc-safe-fall2026",
        "title": "2026 건설 추락사고 예방 콘텐츠 공모전",
        "organizer": "국토교통부 · 고용노동부 · 한국산업안전보건공단",
        "category": "일반",
        "badge_color": "blue",
        "prize": "총 상금 3,200만원 · 대상 4점(각 500만원) 장관상",
        "prize_details": [
            {
                "rank": "대상",
                "award": "국토교통부 장관상 및 고용노동부 장관상",
                "prize": "부문별 4점 (각 500만원)"
            },
            {
                "rank": "최우수상",
                "award": "한국산업안전보건공단 이사장상",
                "prize": "부문별 4점 (각 200만원)"
            },
            {
                "rank": "우수상",
                "award": "건설 관련 유관기관장상",
                "prize": "부문별 4점 (각 100만원)"
            }
        ],
        "benefits": [
            "수상작은 전국 국토교통부 인허가 대형 건설현장 표준 안전교육 교재로 채택",
            "국토교통부 건설안전신기술 지정 신청 시 기술성 평가 우대 가점",
            "안전보건공단 공식 유튜브 및 전국 건설현장 전광판 송출 캠페인 진행"
        ],
        "target": "전 국민 누구나 (학생, 건설현장 근로자, 일반)",
        "target_details": "대한민국 국민 누구나 (학생, 건설현장 기술자 및 근로자, 안전관리자, 일반 시민 / 개인 또는 팀)",
        "status": "접수예정",
        "status_color": "blue",
        "period": "2026.09.14 ~ 10.13 (18:00 마감)",
        "deadline_date": "2026-10-13",
        "deadline_time": "18:00",
        "fields": [
            "스마트 추락방지 에어백/센서 시스템",
            "가설구조물(비계, 동바리) 안전공법",
            "현장 근로자 체감형 숏폼 영상",
            "외국인 근로자 소통형 안전 카드뉴스"
        ],
        "submission_info": "[아이디어] 제안서 A4 5매 이내 / [영상] 60초 이내 MP4(FHD, 세로형 권장) / [카드뉴스] 10장 이내 이미지 파일",
        "evaluation_steps": [
            "1차 적격성 서류검토",
            "2차 전문가 본선심사",
            "대국민 표절검증 및 온라인 투표",
            "최종 시상식"
        ],
        "contact": "건설 추락사고 예방 공모전 운영사무국 (02-334-9044 / safe@contestweb.net)",
        "description": "건설현장 추락재해 예방을 위한 숏폼 영상, 정책제안 및 스마트 안전 신기술·현장개선 우수사례 대국민 공모전",
        "link": "https://safecontest.kr/summary",
        "is_active": True
    },
    # 전국 장애-비장애 대학(원)생 창업경진대회: 위비티는 사업계획서 제출일(1.10)을 마감으로 적지만 참가 신청은 1.8 18:00 에 끝나요
    # 2026-12-25 공식 신청 포털의 '사전 모집 및 선발 일정'을 보고 등록. id 는 위비티와 같게 둬서 이미 저장한 책갈피가 이어져요
    {
        "source": "manual",
        "source_name": "공식 신청 포털",
        "id": "wevity-112862",
        "title": "제6회 전국 장애-비장애 대학(원)생 창업경진대회",
        "organizer": "청년장애인 창업공유대학(12개 국립대학)",
        "category": "아이디어·AI",
        "track": "idea",
        "badge_color": "amber",
        "prize": "",
        "target": "대학생, 대학원생",
        "status": "접수중",
        "status_color": "emerald",
        "start_date": "2026-12-09",
        "period": "2026.12.09 ~ 01.08 (18:00 마감)",
        "deadline_date": "2027-01-08",
        "deadline_time": "18:00",
        "fields": ["취업/창업"],
        "description": "장애·비장애 대학(원)생 5명이 한 팀으로 3박 4일 합숙(2027.2.1~2.4)하며 창업 아이템을 만드는 대회. 팀마다 장애학생이 1명 이상 있어야 해요. "
                       "팀이 없어도 1월 8일 18시까지 개별 신청할 수 있고, 사업계획서는 1월 10일 24시까지 내요",
        "link": "https://inclusive-startup.ai.studio",
        "is_active": True
    },
    # 국가철도공단 철도 유휴부지 활용사업 민간제안 공모
    # 2026-12-25 내림: 응모 대상이 지방자치단체·민간 개발 제안자(기업)라 학생이 낼 수 없어요
    {
        "source": "manual",
        "source_name": "공식 홈페이지",
        "id": "fc-rail-idle2026",
        "title": "국가철도공단 철도 유휴부지 활용사업 공모",
        "organizer": "국가철도공단",
        "category": "일반",
        "badge_color": "blue",
        "prize": "최장 20년간 국유재산 부지 무상/저리 사용 및 독점 개발권",
        "prize_details": [
            {
                "rank": "선정 제안자",
                "award": "국가철도공단 협약 체결",
                "prize": "최장 20년간 국유철도 유휴부지 장기 개발·운영권 허가"
            },
            {
                "rank": "우수 사업",
                "award": "행정 인허가 인큐베이팅",
                "prize": "철도공단-지자체-민간 3자 협약 및 인허가 원스톱 행정 지원"
            }
        ],
        "benefits": [
            "최장 20년간 안정적인 국유재산 장기 사용권 보장",
            "철도공단 공식 개발 파트너십 구축 및 민관 거버넌스 지원"
        ],
        "target": "지방자치단체 및 민간 개발 제안자",
        "target_details": "지방자치단체, 민간 디벨로퍼, 토목 엔지니어링 및 도시설계 전문기업 컨소시엄",
        "status": "상시접수",
        "status_color": "purple",
        "period": "2026.01.27 ~ 12.31 (상시접수)",
        "deadline_date": "2026-12-31",
        "deadline_time": "18:00",
        "fields": [
            "철도 폐선부지 및 폐터널 재생 인프라 개발",
            "고가철도 교량 하부 주민친화 복합공간",
            "환승 복합역사 입체개발",
            "스마트 친환경 물류 인프라"
        ],
        "submission_info": "민간제안서, 토목/배치 기본구상도면, 재원조달계획서 및 사업타당성 분석 보고서",
        "evaluation_steps": [
            "제안서 수시 접수",
            "철도공단 유휴부지 실무평가",
            "철도유휴부지 활용심의위원회 최종 의결",
            "사업 협약 체결"
        ],
        "contact": "국가철도공단 자산운영처 유휴부지개발부 (042-607-4235)",
        "description": "철도 폐선부지, 복합역사 하부공간 및 선로 유휴부지를 활용한 주민친화 공간 조성 및 스마트 인프라 개발 제안 공모",
        "link": "https://www.kr.or.kr/boardCnts/view.do?boardID=52&boardSeq=1122113",
        "is_active": False
    }
]


def get_manual_contests() -> list:
    """
    수동 등록 공모전 중 검증(마감·블랙리스트 등)을 통과한 항목.
    마감된 지 30일 안 된 것도 함께 넘겨요: 다른 수집원이 같은 공모전을 더 늦은 날짜(작품 제출일 등)로 되살리지 못하게
    합칠 때 이쪽으로 흡수되고, 그 뒤 contest_scraper 의 검증에서 마감으로 빠져요
    """
    today = contest_validator.get_current_kst().date()
    recent = (today - timedelta(days=30)).isoformat()
    results = []
    for c in MANUAL_CONTESTS:
        is_valid, reason = contest_validator.validate_contest(c)
        if is_valid or (c.get("is_active", True) and recent <= c["deadline_date"] <= today.isoformat()):
            results.append(dict(c))
        if not is_valid:
            print(f"  ⛔ [수동 등록 제외] {c['title']} -> {reason}")
    print(f"📝 [수동 등록 공모전] {len(results)}/{len(MANUAL_CONTESTS)}건 유효")
    return results


if __name__ == "__main__":
    for c in get_manual_contests():
        print(f" - {c['title']} | {c['period']} | {c['link']}")
