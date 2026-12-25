#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
Civil News Hub - 전북대학교 공지사항 공모전 수집기 (jbnu_contest_scraper.py)
출처:
- 전북대 교내공지: https://www.jbnu.ac.kr/web/news/notice/sub01.do (menu=2377)
- 전북대 학생공지: https://www.jbnu.ac.kr/web/news/notice/sub02.do (menu=2378)
동작:
1. 두 게시판을 '공모전/경진대회/공모'로 검색해 후보 글을 찾는다.
2. VERIFIED_JBNU_FACTS(사람이 공고를 보고 상금·대상까지 기재한 항목)에 있는 글은 그 데이터를 쓴다.
3. 등록되지 않은 새 글은 공지 제목·본문에 적힌 마감일을 추출해 기본 카드로 만든다.
4. 본문에 마감일이 없고 포스터만 있는 글은 contest_poster_reader로 포스터를 읽어,
   근거 문장 검증을 통과한 마감일이 있을 때만 카드로 만든다. 그래도 없으면 노출하지 않고 로그로 남긴다.
5. 머리말만 다른 재공지(같은 공모전)는 최신 글 하나만 남긴다.
"""

import calendar
import json
import os
import re
import urllib.request
import urllib.parse
from datetime import datetime, timezone, timedelta, date
from bs4 import BeautifulSoup
import contest_poster_reader
import safe_http
import contest_validator

KST = timezone(timedelta(hours=9))

# 배제 키워드 목록 (설명회, 취소, 단순 동아리 모집 등)
EXCLUDE_KEYWORDS = [
    "설명회", "취소", "신입기수", "동아리", "선발", "단기근무", "합격", "결과발표",
    "마약", "도민체육대회", "아동권리영화제", "참관", "공동연구", "연구사업"
]
# 게시판 검색은 본문까지 봐서 장학금·졸업 공지도 걸려요 → 제목에 공모전다운 말이 있는 글만 후보로
CONTEST_TITLE_RE = re.compile(r"공모|경진|대회|챌린지|해커톤|데이터톤|메이커톤|프롬프톤|아이디어|콘테스트|어워드|hackathon|challenge|contest", re.I)

# 전북대 공모전 검증 팩트 데이터베이스 (Verified Fact Knowledge Base)
VERIFIED_JBNU_FACTS = {
    # 2026-12-25 포스터를 보고 등록: 게시판 2쪽으로 밀려 검색에 안 잡히는 글
    "220380": {
        "id": "campus-220380",
        "source": "campus",
        "source_name": "교내공지",
        "title": "2026학년도 J-ABLE 활용 학습 수기 공모전",
        "organizer": "교육혁신본부 교육혁신부",
        "category": "전북대",
        "badge_color": "teal",
        "prize": "총 상금 280만원 (최우수상 30만원 등 20명)",
        "target": "",
        "status": "접수중",
        "status_color": "emerald",
        "period": "2026.11.27 ~ 12.31 (23:59 마감)",
        "deadline_date": "2026-12-31",
        "deadline_time": "23:59",
        "result_date": "2027-01-15",
        "description": "J-ABLE 프로그램에 참여한 계기와 과정, AI 맞춤형 보완 학습을 활용한 방법, 참여 전후의 변화를 수기로 써서 LMS 레포트로 제출",
        "link": "https://www.jbnu.ac.kr/web/Board/220380/detailView.do",
        "is_active": True
    },
    # 2026-12-25 포스터와 주최 측 누리집(dbifc.co.kr '신청 및 출품 기간 2026.12.1 ~ 2027.2.28')을 보고 등록: 포스터에 접수라는 말이 없어 자동으로 못 읽는 글
    "220621": {
        "id": "campus-220621",
        "source": "campus",
        "source_name": "교내공지",
        "title": "제17회 DB보험금융공모전(IFC)",
        "organizer": "DB김준기문화재단",
        "category": "전북대",
        "badge_color": "teal",
        "prize": "",
        "target": "국내 또는 외국 대학 학부생, 석사 또는 석박통합 4학기(2026 가을학기 기준)",
        "status": "접수중",
        "status_color": "emerald",
        "period": "2026.12.01 ~ 02.28 (23:59 마감)",
        "deadline_date": "2027-02-28",
        "deadline_time": "23:59",
        "description": "보험·증권·경제 분야 공모전. 수상 특전은 월스트리트 금융사 본사와 학술세미나(ASSA) 탐방, 장려상 이상 입상하면 DB손해보험·DB증권 입사 지원 때 우대",
        "link": "https://www.jbnu.ac.kr/web/Board/220621/detailView.do",
        "is_active": True
    },
    "217679": {
        "id": "campus-217679",
        "source": "campus",
        "source_name": "교무처 공지",
        "title": "2026 JBNU 학생설계전공 공모전",
        "organizer": "전북대 교무처 교무과",
        "category": "전북대",
        "badge_color": "teal",
        "prize": "총 상금 520만원 · 총장상",
        "prize_details": [
            {"rank": "최우수상", "award": "전북대학교 총장상", "prize": "1팀 (상금 70만원)"},
            {"rank": "우수상", "award": "전북대학교 총장상", "prize": "2팀 (각 50만원)"},
            {"rank": "장려상", "award": "교무처장상", "prize": "5팀 (각 30만원)"},
            {"rank": "입선", "award": "교무처장상", "prize": "10팀 (각 20만원)"}
        ],
        "benefits": [
            "수상 학생설계전공 실제 전북대학교 정규 융합 교육과정 개설 추진",
            "전북대학교 총장 명의 공식 상장 수여 및 포상금 지급",
            "자기설계전공 신청 시 우선 심의 승인 혜택"
        ],
        "target": "전북대 학부 재학생 (2학년 이상)",
        "target_details": "전북대학교 학부 2~4학년 재학생 (휴학생 제외 / 개인 또는 최대 3인 이내 팀)",
        "status": "접수중",
        "status_color": "emerald",
        "period": "2026.08.31 ~ 11.06 (18:00 마감)",
        "deadline_date": "2026-11-06",
        "deadline_time": "18:00",
        "fields": ["융합전공 설계", "자기설계전공", "AI·인프라 융복합", "진로 맞춤형 커리큘럼"],
        "submission_info": "학생설계전공 교육과정 신청서, 교과목 이수계획서 및 전공 설계 설명서 (온라인 오아시스 접수)",
        "evaluation_steps": ["1차 서류 적격성 심사", "2차 학생설계전공심의위원회 본선 심사", "최종 결과 발표 및 시상식"],
        "contact": "전북대학교 교무처 교무과 (063-270-2092)",
        "description": "학생 스스로 2개 이상의 학과(부) 전공을 융합하여 새로운 맞춤형 교육과정을 직접 설계하는 전북대학교 자기설계전공 공모전",
        "link": "https://www.jbnu.ac.kr/web/Board/217679/detailView.do",
        "is_active": True
    },
    "218130": {
        "id": "campus-218130",
        "source": "campus",
        "source_name": "취업진로지원과 공지",
        "title": "2026학년도 2학기 전공·진로 로드맵 공모전",
        "organizer": "전북대 취업진로지원과",
        "category": "전북대",
        "badge_color": "teal",
        "prize": "총 상금 230만원 (최우수상 30만원 등 15명)",
        "prize_details": [
            {"rank": "최우수상", "award": "취업진로지원과장 표창", "prize": "1명 (상금 30만원)"},
            {"rank": "우수상", "award": "취업진로지원과장 표창", "prize": "2명 (각 25만원)"},
            {"rank": "장려상", "award": "취업진로지원과장 표창", "prize": "3명 (각 20만원)"},
            {"rank": "입선", "award": "취업진로지원과장 표창", "prize": "9명 (각 10만원)"}
        ],
        "benefits": [
            "우수작 전북대학교 취업진로지원과 공식 홈페이지 우수사례 게시 및 공유",
            "취업진로 전문가 1:1 맞춤형 진로 컨설팅 피드백 제공",
            "진로 포트폴리오 구축 및 큰사람포인트 연계 혜택"
        ],
        "target": "전북대 신입생 (모집단위 계열별 입학생)",
        "target_details": "2026학년도 모집단위 계열별 입학 재학생 중 전공·진로 심화 탐색을 희망하는 학생 (휴학생 제외)",
        "status": "접수중",
        "status_color": "emerald",
        "period": "2026.09.28 ~ 10.16 (18:00 마감)",
        "deadline_date": "2026-10-16",
        "deadline_time": "18:00",
        "fields": ["자기주도 진로설계", "전공탐색 로드맵", "역량개발 계획", "포트폴리오"],
        "submission_info": "공모전 신청서 및 전공·진로 로드맵 설계서 (PPT/PDF 10~15페이지 내외, 온라인 취업지원과 홈페이지 접수)",
        "evaluation_steps": ["1차 서류심사 (응모자 전원)", "2차 발표심사 (상위 15명)", "최종 시상식"],
        "contact": "전북대학교 취업진로지원과 (063-270-4831)",
        "description": "신입생의 체계적인 전공 탐색과 대학생활 목표 설정을 돕는 자기주도형 전공·진로 로드맵 설계 공모전",
        "link": "https://www.jbnu.ac.kr/web/Board/218130/detailView.do",
        "is_active": True
    },
    "217895": {
        "id": "campus-217895",
        "source": "campus",
        "source_name": "창업교육센터 공지",
        "title": "2026년 청년 벤처클럽 아이디어 경진대회",
        "organizer": "전북대 창업교육센터",
        "category": "전북대",
        "badge_color": "teal",
        "prize": "창업교육센터장상 & 창업동아리 연계 지원",
        "prize_details": [
            {"rank": "우수 아이디어", "award": "창업교육센터장상", "prize": "상장 및 시상"},
            {"rank": "후속 연계", "award": "창업 패키지", "prize": "2027년 예비 창업동아리 우선 선발 및 시제품 제작 지원"}
        ],
        "benefits": [
            "지역문제 해결형 후속 경진대회 본선 진출 기회 제공",
            "창업 전문가 온라인 사전 교육 및 1:1 멘토링 지원",
            "2027년 예비 창업동아리 연계 지원 및 창업 마일리지 부여"
        ],
        "target": "전북대 재학생 (1~5인 팀)",
        "target_details": "전북대학교 교내 재학생 (개인 또는 1~5인 팀)",
        "status": "접수중",
        "status_color": "emerald",
        "period": "2026.09.23 ~ 10.09 (18:00 마감)",
        "deadline_date": "2026-10-09",
        "deadline_time": "18:00",
        "fields": ["지역사회 문제해결", "잠재자원 발굴", "혁신 비즈니스 모델", "로컬 서비스 아이디어"],
        "submission_info": "참가신청서 및 아이디어 제안서 (이메일 koyoho774@naver.com 접수)",
        "evaluation_steps": ["서류 접수", "온라인 사전 교육", "경진대회 발표 평가", "최종 시상"],
        "contact": "전북대학교 산학협력단 창업교육센터 (063-270-4530)",
        "description": "전북 지역의 당면 과제와 잠재 자원을 발굴하여 창의적인 제품 및 서비스로 발전시키는 청년 창업 아이디어 경진대회",
        "link": "https://www.jbnu.ac.kr/web/Board/217895/detailView.do",
        "is_active": True
    },
    "217301": {
        "id": "campus-217301",
        "source": "campus",
        "source_name": "교육혁신본부 공지",
        "title": "2026학년도 AI 활용 나만의 학습법 공모전",
        "organizer": "전북대 교육혁신본부",
        "category": "전북대",
        "badge_color": "teal",
        "prize": "총 상금 270만원 · 교육혁신본부장상",
        "prize_details": [
            {"rank": "대상", "award": "교육혁신본부장상", "prize": "1팀 (상금 50만원)"},
            {"rank": "최우수상", "award": "교육혁신본부장상", "prize": "2팀 (각 35만원)"},
            {"rank": "우수상", "award": "교육혁신본부장상", "prize": "3팀 (각 25만원)"},
            {"rank": "장려상", "award": "교육혁신본부장상", "prize": "5팀 (각 15만원)"}
        ],
        "benefits": [
            "전북대학교 교육혁신본부장 명의 공식 상장 수여",
            "입상자 결과물 전북대 공식 유튜브 및 학습법 포털 우수사례 공유",
            "큰사람포인트 부여 및 교내 발표회 초청"
        ],
        "target": "전북대 재학생",
        "target_details": "전북대학교 학부 재학생 (휴학생 제외 / 개인 또는 최대 3인 팀)",
        "status": "접수중",
        "status_color": "emerald",
        "period": "2026.09.09 ~ 10.11 (23:59 마감)",
        "deadline_date": "2026-10-11",
        "deadline_time": "23:59",
        "fields": ["생성형 AI 학습법", "ChatGPT·Claude 활용", "전공 학습 노하우", "AI 포트폴리오"],
        "submission_info": "참가신청서 및 AI 활용 학습 결과물/요약서 (온라인 교육혁신본부 접수)",
        "evaluation_steps": ["1차 서류 심사", "입상자 선정 공지", "입상자 발표회 및 시상식"],
        "contact": "전북대학교 교육혁신본부 교육혁신부 (063-270-4275)",
        "description": "ChatGPT, Claude, NotebookLM 등 생성형 AI를 활용하여 교과 전공 및 자격증을 학습한 창의적인 노하우와 성과를 공유하는 공모전",
        "link": "https://www.jbnu.ac.kr/web/Board/217301/detailView.do",
        "is_active": True
    },
    "217447": {
        "id": "campus-217447",
        "source": "campus",
        "source_name": "학생지원과 공지",
        "title": "제2회 성남시 창의도시계획 공모전 ('성남 물빛정원' 글로벌 랜드마크 개발)",
        "organizer": "성남시 공공개발정책과",
        "category": "전북대",
        "badge_color": "teal",
        "prize": "총 상금 400만원 · 성남시장상 (대상 200만원)",
        "prize_details": [
            {"rank": "대상", "award": "성남시장상", "prize": "1점 (상금 200만원)"},
            {"rank": "우수상", "award": "성남시장상", "prize": "1점 (상금 100만원)"},
            {"rank": "장려상", "award": "성남시장상", "prize": "2점 (각 50만원)"}
        ],
        "benefits": [
            "성남시장 공식 표창 수여",
            "수상작 성남 물빛정원 글로벌 랜드마크 조성 마스터플랜 수립 시 적극 반영",
            "성남시 공식 도시계획 포럼 초청 발표 기회"
        ],
        "target": "전국 대학생 및 대학원생 (4인 이내 팀)",
        "target_details": "전국 대학생 및 대학원생 (개인 또는 최대 4인 이내 팀 / 팀당 1건 출품)",
        "status": "접수예정",
        "status_color": "blue",
        "period": "2026.11.02 ~ 11.06 (18:00 마감)",
        "deadline_date": "2026-11-06",
        "deadline_time": "18:00",
        "fields": ["성남 물빛정원 랜드마크", "수변공간 도시계획", "스마트 워터프론트", "보행친화 인프라"],
        "submission_info": "참가신청서, 작품설명서, 도시계획 패널 (이메일 lgowe@korea.kr 또는 방문 접수)",
        "evaluation_steps": ["서류 및 작품 접수", "도시계획 전문가 심사", "최종 당선작 발표 및 시상식"],
        "contact": "성남시 공공개발정책과 전략개발팀 (031-729-4494)",
        "description": "성남시 물빛정원을 글로벌 수변 랜드마크로 조성하기 위한 참신한 도시계획 및 공간 인프라 아이디어 전국 대학(원)생 공모전",
        "link": "https://www.jbnu.ac.kr/web/Board/217447/detailView.do",
        "is_active": True
    },
    "217863": {
        "id": "campus-217863",
        "source": "campus",
        "source_name": "학생지원과 공지",
        "title": "2026 제주국제건축문화제 건축문화대상 건축사진 공모전",
        "organizer": "제주특별자치도",
        "category": "전북대",
        "badge_color": "teal",
        "prize": "제주특별자치도지사 표창 및 부상",
        "prize_details": [
            {"rank": "대상/본상", "award": "제주특별자치도지사 표창", "prize": "상장 및 부상"},
            {"rank": "특선(대학생)", "award": "제주특별자치도지사 표창", "prize": "2점 (상장 및 부상)"}
        ],
        "benefits": [
            "2026 제주국제건축문화제 개막식(제주문예회관) 공식 시상",
            "제주문예회관 제1전시실 수상작 전국 특별 전시 개최",
            "공식 작품 도록 제작 및 전국 건축도서관 배포"
        ],
        "target": "전국 대학생 및 휴학생",
        "target_details": "전국 대학생 및 휴학생 (중·고등학생 부문과 분리 평가)",
        "status": "접수중",
        "status_color": "emerald",
        "period": "2026.09.23 ~ 10.12 (15:00 마감)",
        "deadline_date": "2026-10-12",
        "deadline_time": "15:00",
        "fields": ["제주 전통 및 현대 건축", "도시 공간 조형미", "친환경 건축 인프라", "드론·건축사진"],
        "submission_info": "출품작 사진 파일 (디지털 사진 JPG 원본) 및 참가신청서 (이메일 2026iiaf@gmail.com 접수)",
        "evaluation_steps": ["작품 접수", "도내외 건축·사진 전문가 심사", "수상작 발표", "작품 전시 및 개막식 시상"],
        "contact": "제주국제건축문화제 운영사무국 (064-752-1220)",
        "description": "제주도의 수려한 자연과 어우러진 건축물 및 도시 인프라 공간의 가치를 조명하는 전국 대학생 건축사진 공모전",
        "link": "https://www.jbnu.ac.kr/web/Board/217863/detailView.do",
        "is_active": True
    },
    "217690": {
        "id": "campus-217690",
        "source": "campus",
        "source_name": "교내공지",
        "title": "2026년 데이터안심구역 활용 공동경진대회",
        "organizer": "전북특별자치도 · 국민연금공단",
        "category": "전북대",
        "badge_color": "teal",
        "prize": "총 20점 시상 및 국민연금공단 채용 우대",
        "prize_details": [
            {"rank": "대상", "award": "과학기술정보통신부 장관상", "prize": "상장 및 상금"},
            {"rank": "최우수상", "award": "전북특별자치도지사상", "prize": "상장 및 상금"},
            {"rank": "우수상", "award": "국민연금공단 이사장상", "prize": "상장 및 상금"}
        ],
        "benefits": [
            "국민연금공단 및 주관 공공기관 신규 채용 시 서류전형 가점 우대",
            "데이터안심구역 금융·연금 미개방 데이터 분석 분석환경 무상 지원",
            "우수 분석 알고리즘 모델 사업화 IR 연계 멘토링"
        ],
        "target": "데이터 활용에 관심 있는 국민 누구나",
        "target_details": "데이터 분석 및 활용에 관심 있는 대한민국 국민 누구나 (개인 또는 팀)",
        "status": "접수중",
        "status_color": "emerald",
        "period": "2026.09.01 ~ 10.22 (18:00 마감)",
        "deadline_date": "2026-10-22",
        "deadline_time": "18:00",
        "fields": ["국민연금 빅데이터 분석", "데이터안심구역 AI 모델", "공공 인프라 데이터 혁신", "금융·복지 정책 제안"],
        "submission_info": "경진대회 참가신청서 및 분석 제안서 (온라인 전용 접수)",
        "evaluation_steps": ["1차 서류 심사", "2차 데이터안심구역 본선 분석", "최종 피칭 및 시상식"],
        "contact": "데이터안심구역 경진대회 운영사무국 (전북창조경제혁신센터)",
        "description": "전북 금융혁신 빅데이터 및 미개방 공공데이터를 활용하여 사회문제 해결 알고리즘과 비즈니스 모델을 발굴하는 전국 경진대회",
        "link": "https://www.jbnu.ac.kr/web/Board/217690/detailView.do",
        "is_active": True
    },
    "217263": {
        "id": "campus-217263",
        "source": "campus",
        "source_name": "총무과 공지",
        "title": "2026 제2회 화성시 공공디자인 공모전 (공사장 가설울타리 디자인)",
        "organizer": "화성시 공공디자인과",
        "category": "전북대",
        "badge_color": "teal",
        "prize": "총 상금 1,600만원 · 화성시장상 (대상 500만원)",
        "prize_details": [
            {"rank": "일반부 최우수상", "award": "화성시장상", "prize": "1점 (상금 500만원)"},
            {"rank": "일반부 우수상", "award": "화성시장상", "prize": "2점 (각 200만원)"},
            {"rank": "일반부 장려상", "award": "화성시장상", "prize": "3점 (각 100만원)"},
            {"rank": "일반부 입선", "award": "화성시장상", "prize": "5점 (각 50만원)"}
        ],
        "benefits": [
            "화성시 관내 대규모 인프라 및 건축 건설현장 가설울타리 표준 디자인 실제 시공 적용",
            "화성시장 공식 훈격 표창 수여",
            "시청 로비 및 공식 웹사이트 수상작 전시"
        ],
        "target": "만 18세 이상 누구나",
        "target_details": "공공디자인에 관심 있는 만 18세 이상 누구나 (개인 또는 3인 이내 팀 / 1인(팀)당 2작품 이내)",
        "status": "접수중",
        "status_color": "emerald",
        "period": "2026.09.14 ~ 10.16 (23:59 마감)",
        "deadline_date": "2026-10-16",
        "deadline_time": "23:59",
        "fields": ["공사장 가설울타리 그래픽", "도시 안전 공공디자인", "친환경 인프라 시각 디자인", "스마트 도시미관"],
        "submission_info": "출품신청서, 작품설명서, 디자인 패널 A1 규격 파일 (이메일 접수)",
        "evaluation_steps": ["작품 접수", "공공디자인 진흥위원회 심사", "당선작 발표 및 시상식"],
        "contact": "화성시 공공디자인과 공공디자인팀 (031-5189-6316)",
        "description": "건설 공사장의 삭막한 가설울타리를 도시의 품격과 안전을 높이는 예술 공간으로 탈바꿈시키는 대국민 공공디자인 공모전",
        "link": "https://www.jbnu.ac.kr/web/Board/217263/detailView.do",
        "is_active": True
    },
    "217692": {
        "id": "campus-217692",
        "source": "campus",
        "source_name": "교내공지",
        "title": "AI 활용 부정행위 예방을 위한 대국민 콘텐츠 공모전",
        "organizer": "한국산업인력공단",
        "category": "전북대",
        "badge_color": "teal",
        "prize": "총 상금 650만원 · 한국산업인력공단 이사장상",
        "prize_details": [
            {"rank": "대상", "award": "한국산업인력공단 이사장상", "prize": "1점 (상금 200만원)"},
            {"rank": "최우수상", "award": "한국산업인력공단 이사장상", "prize": "2점 (각 100만원)"},
            {"rank": "우수상", "award": "한국산업인력공단 이사장상", "prize": "3점 (각 50만원)"},
            {"rank": "장려상", "award": "한국산업인력공단 이사장상", "prize": "5점 (각 20만원)"}
        ],
        "benefits": [
            "한국산업인력공단 이사장 공식 표창 수여",
            "수상작 국가자격시험 현장 및 공식 SNS 대국민 부정행위 예방 캠페인 콘텐츠 송출"
        ],
        "target": "대한민국 국민 누구나",
        "target_details": "대한민국 국민 누구나 참여 가능 (개인 또는 팀 / 숏폼 영상, 웹툰, 포스터 부문)",
        "status": "접수중",
        "status_color": "emerald",
        "period": "2026.09.16 ~ 10.15 (18:00 마감)",
        "deadline_date": "2026-10-15",
        "deadline_time": "18:00",
        "fields": ["AI 부정행위 예방", "자격시험 공정 문화", "숏폼 영상", "웹툰·포스터"],
        "submission_info": "공모전 참가신청서 및 공모작품 파일 (이메일 dahye9110@hrdkorea.or.kr 제출)",
        "evaluation_steps": ["1차 서류 적격성 심사", "2차 전문가 심사", "대국민 온라인 투표", "최종 시상"],
        "contact": "한국산업인력공단 능력평가기획부 (052-714-8664)",
        "description": "생성형 AI 등 디지털 기술 확산에 따른 국가기술자격시험 부정행위를 예방하고 공정한 시험 문화를 조성하기 위한 대국민 콘텐츠 공모전",
        "link": "https://www.jbnu.ac.kr/web/Board/217692/detailView.do",
        "is_active": True
    }
}

def clean_text(text: str) -> str:
    if not text:
        return ""
    text = re.sub(r'<[^>]+>', '', text)
    text = re.sub(r'\s+', ' ', text)
    return text.strip()


def is_contest_title(title: str) -> bool:
    """공모전다운 말이 있고 배제 키워드(설명회, 취소, 동아리 등)가 없는 제목"""
    return bool(CONTEST_TITLE_RE.search(title)) and not any(ex in title for ex in EXCLUDE_KEYWORDS)


class JbnuFetchError(Exception):
    """전북대 게시판 검색 요청이 전부 실패했을 때"""


def scrape_jbnu_board(base_url: str, menu_id: int, keywords: list, max_pages: int = 1) -> tuple:
    """
    전북대 공지사항 게시판(교내공지 or 학생공지) 실시간 크롤링
    반환: ([{'pst_id', 'title', 'date', 'writer', 'menu'}], 성공한 요청 수)
    """
    discovered = []
    seen_ids = set()
    ok_requests = 0

    for kw in keywords:
        for page in range(1, max_pages + 1):
            params = urllib.parse.urlencode({
                "pageIndex": page,
                "menu": menu_id,
                "searchKeyword": kw,
                "searchCondition": "all"
            })
            url = f"{base_url}?{params}"
            req = urllib.request.Request(url, headers={
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36"
            })
            try:
                with urllib.request.urlopen(req, timeout=8) as resp:
                    html = resp.read().decode("utf-8", errors="ignore")
            except Exception as e:
                print(f"⚠️ [JBNU Scraper] {base_url} (menu={menu_id}, kw='{kw}') 페이지 {page} 오류: {e}")
                continue

            soup = BeautifulSoup(html, "html.parser")
            # 검색 결과가 없어도 게시판 표는 있어요(고정 공지 행). 표가 없으면 점검·구조 변경 → 성공으로 안 셈
            if not soup.select_one("table tbody"):
                print(f"⚠️ [JBNU Scraper] {base_url} (menu={menu_id}, kw='{kw}') 페이지 {page}: 게시판 표 없음")
                continue
            rows = soup.select("table tbody tr")
            if not any(tr.select_one("td.td-title a.title") for tr in rows):
                print(f"⚠️ [JBNU Scraper] {base_url} (menu={menu_id}, kw='{kw}') 페이지 {page}: 제목 줄 없음")
                continue
            ok_requests += 1
            for tr in rows:
                title_a = tr.select_one("td.td-title a.title")
                if not title_a:
                    continue

                title_text = clean_text(title_a.get_text())
                onclick = title_a.get("onclick", "")
                m = re.search(r'pf_DetailMove\([\'"]?(\d+)[\'"]?\)', onclick)
                if not m:
                    continue
                pst_id = m.group(1)
                if pst_id in seen_ids:
                    continue
                seen_ids.add(pst_id)

                if not is_contest_title(title_text):
                    continue

                # 날짜 및 작성자
                etc_li = tr.select("ul.etc-list li")
                date_str = clean_text(etc_li[0].get_text()) if len(etc_li) > 0 else ""
                writer_p = tr.select_one("p.brd-writer")
                writer_str = clean_text(writer_p.get_text()) if writer_p else "전북대학교"

                discovered.append({
                    "pst_id": pst_id,
                    "title": title_text,
                    "date": date_str,
                    "writer": writer_str,
                    "menu": menu_id
                })

    return discovered, ok_requests


# 공지 상세는 하루 한 번만 받아요 (매시간 같은 글을 다시 받지 않게). 받기가 실패하면 예전에 받은 본문을 써서
# 그 공모전이 한 시간 동안 목록에서 사라지지 않게 해요. 30일 넘게 안 쓴 글은 지워요
DETAIL_CACHE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "jbnu_detail_cache.json")
DETAIL_CACHE_DAYS = 30
_detail_cache = None


def _load_detail_cache() -> dict:
    global _detail_cache
    if _detail_cache is None:
        try:
            with open(DETAIL_CACHE, encoding="utf-8") as f:
                _detail_cache = json.load(f)
        except Exception:
            _detail_cache = {}
    return _detail_cache


def save_detail_cache() -> None:
    if _detail_cache is None:
        return
    cutoff = (datetime.now(KST).date() - timedelta(days=DETAIL_CACHE_DAYS)).isoformat()
    keep = {k: v for k, v in _detail_cache.items() if v.get("fetched", "") >= cutoff}
    tmp = DETAIL_CACHE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(keep, f, ensure_ascii=False, indent=1)
    os.replace(tmp, DETAIL_CACHE)


def _read_post_detail(pst_id: str) -> tuple:
    """
    전북대 공지 상세 페이지에서 (본문 텍스트, 포스터 이미지 URL) 추출. 요청 실패는 예외로 올려요
    포스터 규칙: visibility:hidden 팝업 배너 제외, 본문 칸 안의 첫 번째 /common/file.do 이미지.
    본문 칸에 없으면 style에 max-width:100%가 포함된 첫 번째 이미지
    """
    url = f"https://www.jbnu.ac.kr/web/Board/{pst_id}/detailView.do"
    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}
    body_text, poster = "", ""
    r = safe_http.fetch(url, headers=headers, timeout=8, deadline=30, hosts=safe_http.JBNU_HOSTS)
    r.raise_for_status()
    html = r.content.decode("utf-8", errors="ignore")
    soup = BeautifulSoup(html, "html.parser")

    content = soup.select_one(".com-post-content-01")
    if content:
        body_text = re.sub(r"\s+", " ", content.get_text(" ")).strip()

    inside = content.find_all("img") if content else []
    for img in inside + soup.find_all("img"):
        src = img.get("src", "")
        style = img.get("style", "")
        if "/common/file.do" in src:
            if "visibility: hidden" in style:
                continue
            if any(img is x for x in inside) or "max-width:100%" in style or "max-width: 100%" in style:
                cand = urllib.parse.urljoin(url, src)
                # 공지 본문에 다른 사이트·file:// 주소가 들어 있으면 포스터로 쓰지 않음 (사이트 노출·판독 요청 방지)
                if safe_http.allowed(cand, safe_http.JBNU_HOSTS):
                    poster = cand
                    break
    return body_text, poster


def fetch_jbnu_post_detail(pst_id: str, read=_read_post_detail) -> tuple:
    """(본문 텍스트, 포스터 URL). 오늘 받은 글은 캐시, 받기가 실패하면 예전 캐시, 그것도 없으면 빈 값"""
    cache = _load_detail_cache()
    today = datetime.now(KST).date().isoformat()
    hit = cache.get(pst_id)
    if hit and hit.get("fetched") == today:
        return hit["body"], hit["poster"]
    try:
        body_text, poster = read(pst_id)
    except Exception as e:
        print(f"⚠️ [JBNU Detail] {pst_id} 상세 페이지 조회 실패{' — 이전에 받은 본문 사용' if hit else ''}: {e}")
        return (hit["body"], hit["poster"]) if hit else ("", "")
    if not (body_text or poster):
        # 200 으로 온 점검 페이지 등: 저장하지 않고(다음 회차에 다시) 예전 본문이 있으면 그걸 써요
        print(f"⚠️ [JBNU Detail] {pst_id} 상세 본문이 비어 있음{' — 이전에 받은 본문 사용' if hit else ''}")
        return (hit["body"], hit["poster"]) if hit else ("", "")
    cache[pst_id] = {"fetched": today, "body": body_text, "poster": poster}
    return body_text, poster


def extract_jbnu_poster_image(pst_id: str) -> str:
    return fetch_jbnu_post_detail(pst_id)[1]


def poster_bytes(pst_id: str, url: str) -> int:
    """포스터 파일 크기. 휴대폰 화면이 1MB 넘는 그림은 누를 때만 받게 카드에 적어요. 글마다 하루 한 번만 묻고, 모르면 0(다음 회차에 다시)"""
    hit = _load_detail_cache().get(pst_id, {})
    if not hit.get("poster_bytes"):
        try:
            hit["poster_bytes"] = safe_http.size(
                url, headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}, timeout=8, hosts=safe_http.JBNU_HOSTS)
        except Exception as e:
            print(f"⚠️ [JBNU Poster] {pst_id} 포스터 크기 확인 실패: {e}")
    return hit.get("poster_bytes", 0)


# 날짜 표기: '2026년 11월 4일', '2026. 11. 4.', '2026-11-04', '11월 4일', '11/4', '11.4.' (+ 선택적 요일 괄호)
_FULL_DATE = re.compile(r"(20\d{2})\s*[년.\-/]\s*(\d{1,2})\s*[월.\-/]\s*(\d{1,2})(?!\d)\s*일?\.?")
_SHORT_DATE = re.compile(r"(?<![\d.])(\d{1,2})\s*(?:월\s*(\d{1,2})\s*일|[./]\s*(\d{1,2})(?!\d))\.?")
_TIME = re.compile(r"^\s*(?:\(\s*[월화수목금토일]\s*\))?\s*(?:[월화수목금토일]요일)?\s*(?:(\d{1,2}):(\d{2})|(오전|오후)?\s*(\d{1,2})\s*시)")
# 마감일이 놓이는 문맥: '…까지' 바로 앞, 또는 '마감/기한/OO기간/( 기간 )' 바로 뒤
_UNTIL = re.compile(r"까지")
_DEADLINE_KW = re.compile(r"마감|기한|(?:접수|신청|공모|모집|응모|제출)\s*기간|[(\[]\s*기간\s*[)\]]")
_TILDE = re.compile(r"[~∼〜]")


def _find_dates(segment: str, posted: date) -> list:
    """segment 안의 [(날짜, 날짜 끝 위치)] (등장 순). 연도가 없으면 게시일 기준으로 보정"""
    found = []
    taken = []
    for m in _FULL_DATE.finditer(segment):
        try:
            found.append((m.start(), date(int(m.group(1)), int(m.group(2)), int(m.group(3))), m.end()))
            taken.append((m.start(), m.end()))
        except ValueError:
            pass
    for m in _SHORT_DATE.finditer(segment):
        if any(a <= m.start() < b for a, b in taken):
            continue
        month = int(m.group(1))
        day = int(m.group(2) or m.group(3))
        try:
            d = date(posted.year, month, day)
            if d < posted - timedelta(days=30):
                d = date(posted.year + 1, month, day)
        except ValueError:
            continue
        found.append((m.start(), d, m.end()))
    found.sort(key=lambda x: x[0])
    return [(d, end) for _, d, end in found]


_RESULT_KEY = re.compile(r"(결과|수상자?|수상작|당선자?|당선작|합격자?|입상자?|최종|선정)\s*(발표|공고|안내|통보|공지)")


# 발표 문구 뒤를 읽다가 구분 기호나 다른 일정 단어가 나오면 멈춤 ('결과 발표: 개별 통보 ○ 시상식 12. 20.'의 시상식 날짜 방지)
_RESULT_STOP = re.compile(r"[○●■□◆◇※▶\n/]|마감|시상|접수|제출|활동|교육|행사")


# '11월 말' '12월 중순' '1월 초'처럼 날짜 없이 시기만 적힌 경우 (앞에 연도 '2026.'·''26.'이 붙기도 함)
_FUZZY_MONTH = re.compile(r"(?:(20\d{2})\s*[년.]\s*|'\d{2}\s*[.]\s*)?(\d{1,2})\s*월\s*(초순|초|중순|중|하순|말|경)")
_FUZZY_DAY = {"초": 10, "초순": 10, "중": 20, "중순": 20}  # 말·하순·경은 그 달 말일


def _fuzzy_month(segment: str, posted: date):
    """segment 첫 '12월 중' → (대략 날짜, '12월 중') 또는 None. 연도가 없으면 게시일 기준으로 보정"""
    m = _FUZZY_MONTH.search(segment)
    if not m:
        return None
    month, word = int(m.group(2)), m.group(3)
    if not 1 <= month <= 12:
        return None
    year = int(m.group(1)) if m.group(1) else posted.year
    if not m.group(1) and date(year, month, 28) < posted - timedelta(days=30):
        year += 1
    day = _FUZZY_DAY.get(word) or calendar.monthrange(year, month)[1]
    return date(year, month, day), f"{month}월 {word}"


def find_result_info(text: str, posted: date) -> tuple:
    """결과 발표 시기 → ('YYYY-MM-DD', 표시 글자). 정확한 날짜면 글자는 '', '12월 중'처럼 시기만 있으면 대략 날짜 + '12월 중'.
    발표 문구 뒤(구분 기호 전, 최대 40자)를 읽고, 여러 개면 가장 늦은 것. 없으면 ('', '')"""
    found = []
    for m in _RESULT_KEY.finditer(text or ""):
        window = text[m.end():m.end() + 40]
        if window.startswith("회"):  # '입상자 발표회'는 결과가 아니라 행사
            continue
        window = window.lstrip(" \t\n:：.-")  # 포스터는 '결과 발표\n2027. 1. 15.'처럼 다음 줄에 날짜
        window = re.sub(r"^(?:[/·]|및)\s*시상식?\s*[:：]?\s*", "", window).lstrip(" \t\n:：.-")  # '결과 발표 / 시상 : 11월 말'
        stop = _RESULT_STOP.search(window)
        seg = window[:stop.start()] if stop else window
        exact = _find_dates(seg, posted)[:1]
        if exact:
            found.append((exact[0][0], ""))
            continue
        fuzzy = _fuzzy_month(seg, posted)
        if fuzzy:
            found.append(fuzzy)
    if not found:
        return "", ""
    d, label = max(found, key=lambda x: x[0])
    return d.isoformat(), label


def find_result_date(text: str, posted: date) -> str:
    """find_result_info의 날짜만 (시기만 적힌 경우는 대략 날짜)"""
    return find_result_info(text, posted)[0]


def _time_after(segment: str, pos: int):
    """날짜 바로 뒤의 '18:00' / '오후 6시' → 'HH:MM'"""
    m = _TIME.match(segment[pos:pos + 25])
    if not m:
        return None
    if m.group(1):
        hour, minute = int(m.group(1)), int(m.group(2))
    else:
        hour, minute = int(m.group(4)), 0
        if m.group(3) == "오후" and hour < 12:
            hour += 12
    return f"{hour:02d}:{minute:02d}" if hour <= 23 and minute <= 59 else None


def extract_deadline(text: str, posted: date, title: str = ""):
    """
    공지 제목·본문에서 접수 마감일시 추출 → (date, 'HH:MM') 또는 None
    - '…까지' 바로 앞(40자 이내)의 마지막 날짜
    - '마감/기한/OO기간' 바로 뒤(70자 이내): '~'가 있으면 그 뒤 첫 날짜, 없으면 첫 날짜
    - 제목의 '(~10.29.)' 표기 (본문의 '~'는 행사 일정일 수 있어 제목에서만 인정)
    - 후보가 여러 개면 가장 늦은 날짜 (1차·최종 마감이 같이 적힌 경우 최종 기준)
    - 게시일 이전이거나 게시일로부터 180일 넘게 떨어진 날짜는 오인식으로 보고 버림
    - 시각이 없으면 23:59
    """
    candidates = []
    for m in _TILDE.finditer(title):
        seg = title[m.end():m.end() + 20]
        dates = _find_dates(seg, posted) if re.match(r"\s*\d", seg) else []
        if dates:
            d, end = dates[0]
            candidates.append((d, _time_after(seg, end)))
    text = f"{title} {text}"
    for m in _UNTIL.finditer(text):
        seg = text[max(0, m.start() - 40):m.start()]
        dates = _find_dates(seg, posted)
        if dates:
            d, end = dates[-1]
            candidates.append((d, _time_after(seg, end)))
    for m in _DEADLINE_KW.finditer(text):
        seg = text[m.end():m.end() + 70]
        tilde = re.search(r"[~∼〜]", seg)
        if tilde:
            seg = seg[tilde.end():]
        dates = _find_dates(seg, posted)
        if dates:
            d, end = dates[0]
            candidates.append((d, _time_after(seg, end)))

    candidates = [(d, t) for d, t in candidates if posted <= d <= posted + timedelta(days=180)]
    if not candidates:
        return None
    best = max(d for d, _ in candidates)
    times = [t for d, t in candidates if d == best and t]
    return best, (times[0] if times else "23:59")


def posted_date(item: dict) -> date:
    try:
        return datetime.strptime(item["date"], "%Y-%m-%d").date()
    except ValueError:
        return datetime.now(KST).date()


def build_basic_contest(item: dict, body_text: str, poster: str):
    """팩트 DB에 없는 새 공지 → 마감일이 명시된 경우에만 기본 카드 dict, 아니면 None"""
    found = extract_deadline(body_text, posted_date(item), title=item["title"])
    if not found:
        return None
    return make_card(item, body_text, poster, *found)


def build_poster_contest(item: dict, poster: str, info: dict) -> dict:
    """포스터 판독 결과(contest_poster_reader.verify 통과분) → 기본 카드 + 상금·참가대상"""
    transcript = re.sub(r"\s+", " ", info["transcript"]).strip()
    card = make_card(item, transcript, poster, info["deadline"], info["deadline_time"])
    card["prize"] = info["prize"]
    card["target"] = info["target"]
    card["deadline_source"] = "poster"
    return card


def repost_key(title: str) -> str:
    """'(전주시도시재생센터) …' / '(전주시도시재생지원센터) …'처럼 머리말만 다른 재공지를 같은 글로 묶는 키"""
    t = re.sub(r"^\s*(?:[(\[][^)\]]*[)\]]\s*)+", "", title)
    t = re.sub(r"\(?(?:재공고|기간\s*연장|마감\s*연장)\)?|재(?=안내)", "", t)
    return re.sub(r"[^0-9a-z가-힣]", "", t.lower())


def make_card(item: dict, body_text: str, poster: str, deadline: date, deadline_time: str) -> dict:
    posted = posted_date(item)
    # 제목 앞 '[부서명]' 표기는 주관 부서로 사용
    m = re.match(r"^\s*\[([^\]]+)\]", item["title"])
    organizer = m.group(1) if m and m.group(1) != "공모전" else (item.get("writer") or "전북대학교")
    desc = body_text[:200] + ("…" if len(body_text) > 200 else "")
    result_date, result_label = find_result_info(body_text, posted)  # 포스터 경로는 판독문이 body_text로 들어옴
    if result_date <= deadline.isoformat():
        result_date, result_label = "", ""  # 마감 전 날짜는 발표일일 수 없음

    return {
        "id": f"campus-{item['pst_id']}",
        "source": "campus",
        "source_name": "교내공지" if item.get("menu") == 2377 else "학생공지",
        "title": item["title"],
        "organizer": organizer,
        "category": "전북대",
        "badge_color": "teal",
        "prize": "",
        "target": "",
        "status": "접수중",
        "status_color": "emerald",
        "period": f"{posted.strftime('%Y.%m.%d')} ~ {deadline.strftime('%m.%d')} ({deadline_time} 마감)",
        "deadline_date": deadline.strftime("%Y-%m-%d"),
        "deadline_time": deadline_time,
        "result_date": result_date,
        "result_label": result_label,
        "description": desc or item["title"],
        "link": f"https://www.jbnu.ac.kr/web/Board/{item['pst_id']}/detailView.do",
        "image": poster,
        "is_active": True
    }


def fetch_jbnu_contest_notices(max_pages: int = 1, previous: list = ()) -> list:
    """
    교내공지(sub01.do) 및 학생공지(sub02.do)에서 접수중 공모전을 수집하고 검증하여 반환
    previous: 지난 회차의 전북대 항목. 새 글에 밀려 첫 쪽에서 사라진 것을 마감 때까지 이어 실어요
    게시판 요청이 전부 실패하면 JbnuFetchError
    """
    print("\n" + "-"*60)
    print("🎓 [JBNU Contest] 전북대학교 교내공지 & 학생공지 공모전 수집 시작")
    print("-"*60)

    boards = [
        ("교내공지", "https://www.jbnu.ac.kr/web/news/notice/sub01.do", 2377),
        ("학생공지", "https://www.jbnu.ac.kr/web/news/notice/sub02.do", 2378)
    ]
    keywords = ["공모전", "경진대회", "공모"]

    all_discovered = []
    total_ok = 0
    for label, base_url, menu_id in boards:
        items, ok = scrape_jbnu_board(base_url, menu_id, keywords, max_pages=max_pages)
        total_ok += ok
        print(f"  • {label} (menu={menu_id}) 탐색: {len(items)}건의 공모전 후보 감지")
        all_discovered.extend(items)
    if total_ok == 0:
        raise JbnuFetchError("전북대 공지 게시판 검색 요청이 모두 실패했습니다")
    if not all_discovered:
        raise JbnuFetchError("공모전으로 검색했는데 공모전 제목이 하나도 없습니다 — 글자 깨짐·구조 변경 의심")

    valid_contests = []
    processed_ids = set()
    no_deadline = []
    seen_reposts = set()
    poster_cache = contest_poster_reader.load_cache()
    api_key = contest_poster_reader.load_api_key()
    poster_quota_hit = False

    # 최신 글부터 처리해야 재공지 중 최신 글이 남는다
    all_discovered.sort(key=lambda it: int(it["pst_id"]) if it["pst_id"].isdigit() else 0, reverse=True)
    for item in all_discovered:
        pst_id = item["pst_id"]
        if pst_id in processed_ids:
            continue
        processed_ids.add(pst_id)
        rkey = repost_key(item["title"])
        if rkey in seen_reposts and pst_id not in VERIFIED_JBNU_FACTS:
            print(f"  ♻️ [재공지 중복 제외] [{pst_id}] {item['title']}")
            continue
        seen_reposts.add(rkey)

        # 1. 팩트 DB에 있는 글: 사람이 기재한 상세 데이터 사용
        if pst_id in VERIFIED_JBNU_FACTS:
            contest_data = dict(VERIFIED_JBNU_FACTS[pst_id])
            is_valid, reason = contest_validator.validate_contest(contest_data)
            if is_valid:
                contest_data["image"] = extract_jbnu_poster_image(pst_id)
                print(f"  ✅ [팩트 DB] {contest_data['title']} (마감: {contest_data['deadline_date']})")
                valid_contests.append(contest_data)
            else:
                print(f"  ⛔ [검증 엔진 제외] {contest_data['title']} -> {reason}")
            continue

        # 2. 새 글: 본문·제목에서 마감일을 찾을 수 있을 때만 기본 카드로 노출
        body_text, poster = fetch_jbnu_post_detail(pst_id)
        contest_data = build_basic_contest(item, body_text, poster)

        # 3. 본문에 마감일이 없으면 포스터를 읽어 검증된 마감일이 있을 때만 카드로
        if contest_data is None and poster and api_key and not poster_quota_hit:
            try:
                info = contest_poster_reader.read_poster(
                    pst_id, poster, posted_date(item), _find_dates, poster_cache, api_key)
                if info:
                    contest_data = build_poster_contest(item, poster, info)
            except contest_poster_reader.PosterQuotaError:
                poster_quota_hit = True
                print("  ⚠️ [포스터 판독] Gemini 무료 한도 초과 — 남은 포스터는 다음 회차에 다시 시도")
            except Exception as e:
                print(f"  ⚠️ [포스터 판독] {pst_id} 실패 (다음 회차 재시도): {e}")

        if contest_data is None:
            no_deadline.append(item)
            continue
        is_valid, reason = contest_validator.validate_contest(contest_data)
        if is_valid:
            via = " · 포스터 판독" if contest_data.get("deadline_source") == "poster" else ""
            print(f"  🆕 [자동 수집{via}] {contest_data['title']} (마감: {contest_data['deadline_date']} {contest_data['deadline_time']})")
            valid_contests.append(contest_data)
        else:
            print(f"  ⛔ [검증 엔진 제외] {contest_data['title']} -> {reason}")

    # 3. 팩트 DB 항목 중 이번 검색 결과(1페이지)에 안 잡힌 유효 항목 병합
    for pst_id, fact in VERIFIED_JBNU_FACTS.items():
        if pst_id not in processed_ids:
            is_valid, reason = contest_validator.validate_contest(fact)
            if is_valid:
                c_data = dict(fact)
                c_data["image"] = extract_jbnu_poster_image(pst_id)
                valid_contests.append(c_data)
                processed_ids.add(pst_id)

    # 4. 지난 회차에 있던 것 가운데 이번에 글 자체가 안 보인 것: 마감 전이고 재공지도 없으면 이어 실어요
    for c in previous:
        if c.get("id", "").replace("campus-", "") in processed_ids or repost_key(c.get("title", "")) in seen_reposts:
            continue
        if is_contest_title(c.get("title", "")) and contest_validator.validate_contest(c)[0]:
            print(f"  📌 [이어 싣기] {c['title']} (마감: {c['deadline_date']})")
            valid_contests.append(c)

    for c in valid_contests:
        if c.get("image"):
            c["image_bytes"] = poster_bytes(c["id"].replace("campus-", ""), c["image"])

    try:
        contest_poster_reader.save_cache(poster_cache)
    except OSError as e:
        print(f"  ⚠️ [포스터 판독] 캐시 저장 실패: {e}")
    try:
        save_detail_cache()
    except OSError as e:
        print(f"  ⚠️ [JBNU Detail] 상세 캐시 저장 실패: {e}")

    if no_deadline:
        print(f"  ℹ️ 마감일이 글·포스터에 명시되지 않아 제외한 후보 {len(no_deadline)}건 (필요하면 VERIFIED_JBNU_FACTS에 수동 등록):")
        for item in no_deadline:
            print(f"     - [{item['pst_id']}] {item['date']} {item['title']}")

    print(f"🎯 [JBNU Contest] 최종 전북대학교 접수중 공모전: 총 {len(valid_contests)}건")
    print("-"*60 + "\n")
    return valid_contests

if __name__ == "__main__":
    contests = fetch_jbnu_contest_notices()
    print(f"\n총 {len(contests)}건 검증 완료:")
    for c in contests:
        print(f" - [{c['category']}] {c['title']} | {c['period']} | {c['link']}")
