import os
import sys
import unittest
from datetime import datetime, timedelta, timezone
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import scraper  # noqa: E402

KST = timezone(timedelta(hours=9))
CAT = scraper.CATEGORIES[1]


def rfc822(dt):
    return dt.strftime("%a, %d %b %Y %H:%M:%S +0900")


class ProcessCandidateTest(unittest.TestCase):
    def process(self, title, pub_date, link="https://example.com/a/1", seen=None, desc=""):
        return scraper.process_candidate_article(
            title, link, pub_date, desc, "테스트일보", CAT, KST, set() if seen is None else seen)

    def test_id_is_stable_across_processes(self):
        # 내장 hash()와 달리 링크가 같으면 언제 실행해도 같은 ID
        now = rfc822(datetime.now(KST))
        a = self.process("국도 77호선 교량 착공", now)
        b = self.process("국도 77호선 교량 착공", now)
        self.assertEqual(a["id"], b["id"])
        self.assertEqual(a["id"], "f1d001462aa0")  # sha1("https://example.com/a/1")[:12]
        self.assertNotIn("views", a)

    def test_unknown_or_old_date_is_dropped(self):
        self.assertIsNone(self.process("국도 77호선 교량 착공", ""))
        old = rfc822(datetime.now(KST) - timedelta(days=scraper.MAX_ARTICLE_AGE_DAYS + 1))
        self.assertIsNone(self.process("국도 77호선 교량 착공", old))

    def test_dedup_uses_whole_title(self):
        seen = set()
        now = rfc822(datetime.now(KST))
        # 앞 20글자가 같아도 다른 기사면 둘 다 수집
        self.assertIsNotNone(self.process("국토교통부 2026년 도로 정비 기본계획 발표 수도권", now, "https://e.com/1", seen))
        self.assertIsNotNone(self.process("국토교통부 2026년 도로 정비 기본계획 발표 영남권", now, "https://e.com/2", seen))
        self.assertIsNone(self.process("국토교통부 2026년 도로 정비 기본계획 발표 영남권", now, "https://e.com/3", seen))

    def test_excludes_corporate_donation_news(self):
        now = rfc822(datetime.now(KST))
        self.assertIsNone(self.process("한국도로공사 충북본부, 청주 취약계층에 온누리상품권 300만원 기탁", now))


    def test_letters_inside_an_address_do_not_exclude(self):
        # 구글 RSS 설명에 든 기사 주소의 암호 같은 글자에 vnd·gpu 가 우연히 들어 있어 토목 기사가 매일 몇 건씩 빠졌어요
        now = rfc822(datetime.now(KST))
        title = "1조 2천억원 '오산~용인 고속도로' 건설 사업 본격 추진"
        desc = f'<a href="https://news.google.com/rss/articles/CBMiVnDaGpUx1" target="_blank">{title}</a>&nbsp;<font color="#6f6f6f">기호일보</font>'
        self.assertIsNotNone(self.process(title, now, desc=desc))
        for noise in ("24조 VND 규모의 고속도로 건설", "GPU 데이터 처리 도로 공사", "순환도로 개통 예정 - Vietnam.vn"):
            self.assertIsNone(self.process(noise, now), noise)

    def test_exclude_word_inside_another_word_does_not_exclude(self):
        now = rfc822(datetime.now(KST))
        for title in ("한국도로공사, 경부고속도로 휴게소 5곳에 충전소 운영", "건설 노동정책 토론회…철도 현장 안전", "도시위원회, 도로 정비안 심의",
                      "하천 정비 조성금 확대", "토목공사 기성금 제때 지급", "국토부, 도로 안전 검증시스템 도입", "국토부 발주가 늘어난 도로 공사", "전주가 도로 공사 1위",
                      # 2026-10~12월에 실제로 빠졌던 말: 수주가·영주가·청주가·토지주가, 이름에 '성금'이 든 기자
                      "내년 철도 건설수주가 4.1% 늘어", "영주가 새 철도 100년 연다", "청주가 바뀐다…광역철도 착공", "토지주가 진입로 막아 도로 공사 중단", "노후 교량 철거 [신문/강성금 기자]",
                      "토목 수주가뭄에 중견사 비상", "하이퍼튜브 실증시설 새만금에 착공", "정부고시 민자사업으로 고속도로 추진", "동부고가도로 철거 공사 착수",
                      "열차자동정지장치 도입…철도 안전", "하도급 대금 내부고발…지하철 공사 현장", "안동정수장 상수도 공사 준공"):
            self.assertIsNotNone(self.process(title, now), title)
        for title in ("[부고] 도로공사 홍길동 본부장 부친상", "토목 업계 동정", "지하철 시위로 출근길 도로 혼잡", "철도 관련주 주가 급등", "도로공사, 이웃돕기 성금 전달", "증시 흔든 철도 파업",
                      "건설주 주가 하락에 도로 공사 차질", "철도 관련주가 23일 강세", "뉴욕증시 급등에 철도주 강세", "국내증시 흔든 철도 파업"):
            self.assertIsNone(self.process(title, now), title)

    def test_volleyball_is_dropped_but_construction_scores_are_not(self):
        now = rfc822(datetime.now(KST))
        for title in ("한국도로공사, GS칼텍스전 6연패 끊고 3-0 승리…승점 4 차 1위", "'모마 26점' 도로공사, 3-0 완파…V리그 선두 질주", "[사진]도로공사 박정아, '블로킹 벽 넘긴다'",
                      "[사진] 활짝 웃는 김세빈과 한국도로공사 선수들", "여자배구 도로공사 10승 고지 선착", "정용 도로공사, 첫 선발 경기서 11득점 맹활약",
                      "'선장 잃은' 도로공사, 대행 체제로 시즌 출발…유망주가 성장하지 못해"):
            self.assertIsNone(self.process(title, now), title)
        for title in ("정용 동구의원 \"도로공사 관리·감독 부실\" 지적", "도로공사, 고속도로 3-1 공구 착공", "도로공사 지배구조 개편…사장 교체", "도로공사-GS칼텍스 수소충전소 협약",
                      "도로공사, 통행료 소송 3-1 승소", "도로공사 휴게소에 정관장 매장 들어선다", "도로공사 노사 임금협상 타결…선수들도 환영"):
            self.assertIsNotNone(self.process(title, now), title)


class CleanHtmlTest(unittest.TestCase):
    def test_every_entity_is_turned_into_its_letter(self):
        self.assertEqual(scraper.clean_html("<b>&lsquo;도로&rsquo;</b>&nbsp;&middot; 철도&hellip; &quot;A&amp;B&quot; &#39;x&#39;"), "‘도로’ · 철도… \"A&B\" 'x'")


class PublisherResolveTest(unittest.TestCase):
    def test_clean_site_name(self):
        self.assertEqual(scraper.clean_site_name("울산매일 - 울산최초, 최고의 조간신문"), "울산매일")
        self.assertEqual(scraper.clean_site_name("컨슈머타임스(Consumertimes)"), "컨슈머타임스")
        self.assertEqual(scraper.clean_site_name("국제신문"), "국제신문")
        self.assertEqual(scraper.clean_site_name("시사코리아뉴스 [시사 K뉴스]"), "시사코리아뉴스")

    def site_name(self, pages, url="https://e.kr/news/1"):
        def fetch(u, **kw):
            if u not in pages:
                raise scraper.safe_http.BlockedError(u)
            return mock.Mock(status_code=200, encoding="utf-8", text=pages[u])
        with mock.patch.object(scraper.safe_http, "fetch", side_effect=fetch):
            return scraper.fetch_site_name(url)

    def test_site_name_falls_back_to_front_page(self):
        og, title = '<meta property="og:site_name" content="{}">'.format, "<title>{}</title>".format
        self.assertEqual(self.site_name({"https://e.kr/news/1": og("경북일보"), "https://e.kr/": og("다른 이름")}), "경북일보")
        self.assertEqual(self.site_name({"https://e.kr/news/1": title("도로 준공"), "https://e.kr/": og("부산MBC")}), "부산MBC")  # 기사 제목은 이름이 아니에요
        self.assertEqual(self.site_name({"https://e.kr/": title("더벨 - 국내 최고 자본시장 미디어")}), "더벨")
        self.assertEqual(self.site_name({"https://e.kr/": og("ktv.go.kr") + title("KTV 국민방송")}), "KTV 국민방송")
        self.assertEqual(self.site_name({"https://e.kr/": og("(주) 서울경제티브이") + title("서울경제TV")}), "서울경제TV")
        self.assertEqual(self.site_name({"https://e.kr/": title("JTV")}), "JTV")
        for not_a_name in ("index html", "Just a moment...", "냉난방공조 신재생 녹색건축 전문저널'칸'", ""):
            self.assertEqual(self.site_name({"https://e.kr/": title(not_a_name)}), "", not_a_name)

    def test_google_source_that_is_an_address_becomes_a_name(self):
        g = "https://news.google.com/rss/articles/"
        arts = [{"link": g + "1", "publisher": "https://www.newscenterkorea.com/"}, {"link": g + "2", "publisher": "www.gukjenews.com"},
                {"link": g + "3", "publisher": "https://www.bplusnews.com/"}, {"link": g + "4", "publisher": "SBS Biz"}, {"link": g + "5", "publisher": "Laodong.vn"},
                {"link": g + "6", "publisher": "news.sbs.co.kr"}]
        names = {"https://www.newscenterkorea.com/": "뉴스센터", "https://www.gukjenews.com/": "국제뉴스", "https://news.sbs.co.kr/": "SBS 뉴스", "https://www.bplusnews.com/": ""}
        with mock.patch.object(scraper, "fetch_site_name", side_effect=lambda u: names[u]):
            scraper.resolve_unknown_publishers(arts)
        self.assertEqual([a["publisher"] for a in arts], ["뉴스센터", "국제뉴스", "bplusnews.com", "SBS Biz", "Laodong.vn", "SBS 뉴스"])

    def test_resolves_once_per_domain_and_falls_back_to_domain(self):
        arts = [
            {"link": "https://www.ulsanpress.net/news/1", "publisher": "네이버뉴스"},
            {"link": "https://www.ulsanpress.net/news/2", "publisher": "네이버뉴스"},
            {"link": "https://jtv.co.kr/news/article.php?id=1", "publisher": "네이버뉴스"},
            {"link": "https://news.google.com/rss/articles/x", "publisher": "언론사"},
            {"link": "https://www.yna.co.kr/1", "publisher": "연합뉴스"},
        ]
        names = {"https://www.ulsanpress.net/news/1": "울산신문", "https://jtv.co.kr/news/article.php?id=1": ""}
        with mock.patch.object(scraper, "fetch_site_name", side_effect=lambda u: names[u]) as fetch:
            scraper.resolve_unknown_publishers(arts)
        self.assertEqual(fetch.call_count, 2)
        self.assertEqual([a["publisher"] for a in arts], ["울산신문", "울산신문", "jtv.co.kr", "언론사", "연합뉴스"])


class DropNewsImagesTest(unittest.TestCase):
    def test_images_are_blanked_for_lead_and_related_articles(self):
        arts = [{"title": "a", "image": "https://cdn.e.com/1.jpg",
                 "related_articles": [{"title": "b", "image": "https://cdn.e.com/2.jpg"}]},
                {"title": "c", "image": "https://cdn.e.com/3.jpg"}]
        scraper.drop_news_images(arts)
        self.assertEqual([a["image"] for a in arts], ["", ""])
        self.assertEqual(arts[0]["related_articles"][0]["image"], "")

    def test_photo_extraction_is_skipped_while_images_are_off(self):
        self.assertFalse(scraper.NEWS_IMAGES)
        arts = [{"id": "1", "title": "교량 공사 착공", "snippet": "", "link": "https://e.com/1", "publisher": "언론사",
                 "iso_date": "2026-11-24T10:00:00+09:00"}]
        with mock.patch.object(scraper, "extract_images_for_article_list") as ext:
            scraper.cluster_related_articles(arts)
        ext.assert_not_called()


class ClusterTest(unittest.TestCase):
    @staticmethod
    def art(title, snippet="", iso="2026-10-28T10:00:00+09:00"):
        return {"id": title[:8], "title": title, "snippet": snippet, "link": "https://e.com/" + title[:4],
                "publisher": "언론사", "iso_date": iso, "image": "x"}

    def cluster(self, arts):
        with mock.patch.object(scraper, "extract_images_for_article_list"):
            final, dup = scraper.cluster_related_articles(arts)
        return final

    def test_same_press_release_with_different_titles_is_grouped(self):
        # 실제 사례: 제목 공통 단어는 '지하안전평가' 하나뿐이지만 첫 문단이 같은 보도자료
        a = self.art("장종태의원, 지하안전평가 받고도 땅 꺼졌다.",
                     "장종태 더불어민주당 국회의원(대전 서구.갑) 굴착공사 현장 인근에서 발생한 싱크홀 56건 가운데 30건, "
                     "절반 이상이 이미 지하안전평가를 마친 현장에서 일어난 것으로 나타났다.")
        b = self.art("장종태 의원, 싱크홀 56건 가운데 30건 절반 이상 지하안전평가 완료",
                     "굴착공사 현장 인근에서 발생한 싱크홀 56건 가운데 30건 절반 이상이 이미 지하안전평가를 마친 "
                     "현장에서 일어난 것으로 나타났다. 더불어민주당 장종태(초선, 대전 서구갑) 의원이 22일")
        self.assertEqual(len(self.cluster([a, b])), 1)

    def test_blank_snippet_is_not_compared(self):
        self.assertEqual(len(self.cluster([self.art("교량 공사 착공"), self.art("터널 공사 준공")])), 2)

    def test_opinion_piece_is_never_grouped(self):
        column = self.art("[이용희 칼럼] 동천 생태하천 복원 전략은 자연기반해법으로")
        news = self.art("인천 굴포천, 666억원 투입해 생태하천 복원…부평구 장관 표창")
        self.assertEqual(len(self.cluster([column, news])), 2)

    def test_opinion_flag_survives_prefix_stripping(self):
        now = rfc822(datetime.now(KST))
        a = scraper.process_candidate_article("[사설] 싱크홀 대책 시급한 도로", "https://e.com/s", now, "", "신문", CAT, KST, set())
        self.assertTrue(a["is_opinion"])
        self.assertFalse(a["title"].startswith("[사설]"))


class GoogleEnrichTest(unittest.TestCase):
    FALLBACK = ""

    def test_missing_summary_stays_blank(self):
        # '○○ 분야 최신 인프라 동향 및 사업 세부 내용을 확인하세요' 를 지어 넣어서 화면과 아침 요약에 기사 내용처럼 나갔어요
        now = rfc822(datetime.now(KST))
        a = scraper.process_candidate_article("국도 77호선 교량 착공", "https://e.com/s", now, "국도 77호선 교량 착공", "신문", CAT, KST, set())
        self.assertEqual(a["snippet"], "")

    def test_blank_snippet_replaced_with_original_lede_and_image(self):
        arts = [{"title": "서해안철도 공동 대응", "link": "https://news.google.com/rss/articles/a", "snippet": self.FALLBACK, "image": ""},
                {"title": "네이버 기사", "link": "https://e.com/n", "snippet": "원래 요약", "image": ""}]
        meta = {"description": "[시사의창=송상교기자] 전북과 전남광주 서해안권 5개 시군이 철도교통 단절 해소와 지역 간 상생발전을 위해 하나로 뭉쳤다.",
                "image": "https://cdn.e.com/p.jpg"}
        with mock.patch.object(scraper, "fetch_article_meta", return_value=meta) as fetch:
            scraper.enrich_google_articles(arts)
        fetch.assert_called_once_with("https://news.google.com/rss/articles/a")  # 구글 기사만 조회
        self.assertTrue(arts[0]["snippet"].startswith("[시사의창"))
        self.assertEqual(arts[0]["image"], "https://cdn.e.com/p.jpg")
        self.assertEqual(arts[1]["snippet"], "원래 요약")

    def test_cached_lede_is_not_fetched_again_and_failures_retry(self):
        import tempfile
        meta = {"description": "전북과 전남광주 서해안권 5개 시군이 철도교통 단절 해소와 지역 간 상생발전을 위해 하나로 뭉쳤다.", "image": "", "published": ""}
        new = lambda: [{"title": "서해안철도 공동 대응", "link": "https://news.google.com/rss/articles/a", "snippet": self.FALLBACK, "image": ""},
                       {"title": "다른 기사", "link": "https://news.google.com/rss/articles/b", "snippet": self.FALLBACK, "image": ""}]
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "c.json")
            ok_a = lambda link: meta if link.endswith("/a") else {"description": "", "image": ""}  # b 는 실패
            with mock.patch.object(scraper, "fetch_article_meta", side_effect=ok_a) as fetch:
                scraper.enrich_google_articles(new(), cache_path=path)
            self.assertEqual(fetch.call_count, 2)
            arts = new()
            with mock.patch.object(scraper, "fetch_article_meta", return_value={"description": "", "image": ""}) as fetch:
                scraper.enrich_google_articles(arts, cache_path=path)
            fetch.assert_called_once_with("https://news.google.com/rss/articles/b")  # 실패했던 것만 다시
            self.assertTrue(arts[0]["snippet"].startswith("전북과"))

    def article(self, key, title="서해안철도 공동 대응"):
        return {"title": title, "link": f"https://news.google.com/rss/articles/{key}", "snippet": self.FALLBACK, "image": ""}

    def test_old_article_served_as_new_is_dropped(self):
        # 구글이 2009년·2019년 기사를 오늘 기사로 줬어요 (2026-12-25 실제). 원문에 적힌 날짜로 걸러요
        day = lambda n: (datetime.now(KST) - timedelta(days=n)).strftime("%Y-%m-%d")  # noqa: E731
        lede = "전북과 전남광주 서해안권 5개 시군이 철도교통 단절 해소와 지역 간 상생발전을 위해 하나로 뭉쳤다."
        dates = {"old": "2009-04-30", "recent": day(2), "unknown": "", "edge": day(scraper.MAX_ARTICLE_AGE_DAYS)}
        arts = [self.article(k) for k in dates]
        with mock.patch.object(scraper, "fetch_article_meta", side_effect=lambda link: {"description": lede, "image": "", "published": dates[link.rsplit("/", 1)[1]]}):
            scraper.enrich_google_articles(arts)
        self.assertEqual([a["link"].rsplit("/", 1)[1] for a in arts], ["recent", "unknown", "edge"])

    def test_volleyball_found_in_the_lede_is_dropped(self):
        arts = [self.article("a", "도로공사 신인은 긁지 않은 복권"), self.article("b")]
        lede = "여자 프로배구 한국도로공사가 올 시즌에도 새로운 기대주를 앞세워 선두를 지키고 있다. 김천 홈에서 열린 경기였다."
        with mock.patch.object(scraper, "fetch_article_meta", side_effect=lambda link: {"description": lede if link.endswith("/a") else "", "image": "", "published": ""}):
            scraper.enrich_google_articles(arts)
        self.assertEqual([a["title"] for a in arts], ["서해안철도 공동 대응"])

    def test_cache_without_published_date_is_refreshed_little_by_little(self):
        # 예전 캐시에는 게시일이 없어요: 한 번에 수백 건을 다시 받지 않게 나눠서, 그동안은 저장된 요약을 써요
        import json
        import tempfile
        lede = "전북과 전남광주 서해안권 5개 시군이 철도교통 단절 해소와 지역 간 상생발전을 위해 하나로 뭉쳤다."
        with tempfile.TemporaryDirectory() as d, mock.patch.object(scraper, "MAX_META_REFRESH", 2):
            path = os.path.join(d, "c.json")
            today = datetime.now(KST).date().isoformat()
            with open(path, "w", encoding="utf-8") as f:
                json.dump({self.article(i)["link"]: {"description": lede, "image": "", "fetched": today} for i in range(5)}, f)
            arts = [self.article(i) for i in range(5)]
            with mock.patch.object(scraper, "fetch_article_meta", return_value={"description": lede, "image": "", "published": today}) as fetch:
                scraper.enrich_google_articles(arts, cache_path=path)
                self.assertEqual(fetch.call_count, 2)
                scraper.enrich_google_articles([self.article(i) for i in range(5)], cache_path=path)
                self.assertEqual(fetch.call_count, 4)
        self.assertTrue(all(a["snippet"].startswith("전북과") for a in arts))

    def test_short_or_title_only_description_keeps_fallback(self):
        arts = [{"title": "서해안철도 공동 대응", "link": "https://news.google.com/rss/articles/a", "snippet": self.FALLBACK, "image": ""}]
        with mock.patch.object(scraper, "fetch_article_meta", return_value={"description": "서해안철도 공동 대응", "image": ""}):
            scraper.enrich_google_articles(arts)
        self.assertEqual(arts[0]["snippet"], self.FALLBACK)

    def test_byline_ignored_in_lede_comparison(self):
        a = scraper.lede_shingles("[시사의창=송상교기자] 전북과 전남광주 서해안권 5개 시군이 철도교통 단절 해소와 지역 간 상생발전을 위해 하나로 뭉쳤다.")
        b = scraper.lede_shingles("전북과 전남광주 서해안권 5개 시군이 철도교통 단절 해소와 지역 간 상생발전을 위해 하나로 뭉쳤다.")
        self.assertEqual(a, b)


class TrendingKeywordsTest(unittest.TestCase):
    def test_fallback_only_uses_keywords_present_in_articles(self):
        arts = [{"title": "GTX-C 노선 착공", "snippet": ""}, {"title": "고속도로 확장 개통", "snippet": ""}]
        kws = scraper.extract_trending_keywords(arts)
        self.assertNotIn("지천댐", kws)
        for kw in kws:
            self.assertTrue(any(kw.lower() in (a["title"] + a["snippet"]).lower() for a in arts), kw)

    def test_no_articles_no_keywords(self):
        self.assertEqual(scraper.extract_trending_keywords([]), [])


class NaverDirectDateTest(unittest.TestCase):
    HTML = """
    <div class="card"><a href="https://news.example.com/1"><span class="sds-headline1">교량 보수 공사 착공</span></a>
      <span class="sds-body1">본문</span>
      <span class="sds-profile-info-subtext">2026.10.20.</span></div>
    """

    def test_absolute_date_is_parsed_not_treated_as_now(self):
        resp = mock.Mock(status_code=200, text=self.HTML)
        now = datetime(2026, 10, 28, 21, 0, tzinfo=KST)
        with mock.patch.object(scraper.requests, "get", return_value=resp):
            items = scraper.scrape_naver_news_direct("교량", now_kst=now)
        self.assertEqual(len(items), 1)
        self.assertTrue(items[0]["pubDate"].startswith("Tue, 20 Oct 2026"))

    def test_spaces_around_highlighted_words_are_kept(self):
        # 네이버는 검색어를 <mark> 로 감싸요: 조각마다 공백을 지워서 '13.5㎞고속화도로추진'이 됐어요
        html = self.HTML.replace("교량 보수 공사 착공", "\n  마도~송산 13.5㎞ <mark>고속화도로</mark> 추진, <mark>고속도로</mark>의 변신<span>새 창 열림</span>").replace(
            "본문", "낡은 <mark>교량</mark> 보수")
        with mock.patch.object(scraper.requests, "get", return_value=mock.Mock(status_code=200, text=html)):
            [item] = scraper.scrape_naver_news_direct("고속도로", now_kst=datetime(2026, 10, 28, 21, 0, tzinfo=KST))
        self.assertEqual((item["title"], item["description"]), ("마도~송산 13.5㎞ 고속화도로 추진, 고속도로의 변신", "낡은 교량 보수"))

    def test_http_error_returns_none(self):
        with mock.patch.object(scraper.requests, "get", return_value=mock.Mock(status_code=503, text="")):
            self.assertIsNone(scraper.scrape_naver_news_direct("교량"))


class FailureHandlingTest(unittest.TestCase):
    def test_zero_articles_does_not_overwrite(self):
        with mock.patch.object(scraper, "fetch_rss_for_term", return_value=None), \
                mock.patch.object(scraper, "scrape_naver_news_direct", return_value=None), \
                mock.patch.dict(os.environ, {"NAVER_CLIENT_ID": "", "NAVER_CLIENT_SECRET": ""}), \
                mock.patch.object(scraper.os, "replace") as replace:
            with self.assertRaises(scraper.NewsFetchError):
                scraper.scrape_civil_news()
            replace.assert_not_called()

    def test_api_hub_request_stays_within_2027_limits(self):
        with mock.patch.object(scraper.urllib.request, "urlopen", side_effect=OSError) as urlopen:
            scraper.fetch_naver_news_for_term("교량", "id", "secret")
        url = urlopen.call_args[0][0].full_url
        self.assertIn("&display=20&sort=sim", url)

    def test_api_hub_failure_falls_back_to_direct_and_is_reported(self):
        now = rfc822(datetime.now(KST))
        direct = [{"title": "국도 77호선 교량 착공", "link": "https://e.com/n1", "originallink": "https://e.com/n1",
                   "publisher": "테스트일보", "pubDate": now, "description": ""}]
        with mock.patch.object(scraper, "fetch_rss_for_term", return_value=[]), \
                mock.patch.object(scraper, "fetch_naver_news_for_term", return_value=None), \
                mock.patch.object(scraper, "scrape_naver_news_direct", return_value=direct) as direct_mock, \
                mock.patch.object(scraper, "cluster_related_articles", side_effect=lambda a: ([dict(x, related_articles=[]) for x in a], 0)), \
                mock.patch.dict(os.environ, {"NAVER_CLIENT_ID": "id", "NAVER_CLIENT_SECRET": "secret"}), \
                mock.patch.object(scraper.os, "replace"), \
                mock.patch("builtins.open", mock.mock_open()):
            result = scraper.scrape_civil_news()
        self.assertTrue(direct_mock.called)
        self.assertEqual(result["total_count"], 1)
        self.assertEqual(result["failed_sources"], ["네이버 API HUB"])

    def test_non_google_link_works_without_decoder(self):
        html = '<meta property="og:image" content="https://cdn.example.com/photo/1.jpg">'
        with mock.patch.object(scraper, "googlenewsdecoder", None), mock.patch.object(scraper, "NEWS_IMAGES", True), \
                mock.patch.object(scraper.safe_http, "fetch", return_value=mock.Mock(status_code=200, text=html)):
            self.assertEqual(scraper.extract_news_og_image("https://news.example.com/1"), "https://cdn.example.com/photo/1.jpg")
            self.assertEqual(scraper.extract_news_og_image("https://news.google.com/rss/articles/abc"), "")

    def test_published_date_is_read_from_the_article(self):
        for value, want in (("2009-04-30T10:20:00+09:00", "2009-04-30"), ("2019.5.7 09:00", "2019-05-07"), ("20190507093000", "2019-05-07"), ("어제", "")):
            html = f'<meta property="article:published_time" content="{value}"><meta property="og:description" content="요약">'
            with mock.patch.object(scraper.safe_http, "fetch", return_value=mock.Mock(status_code=200, text=html)):
                self.assertEqual(scraper.fetch_article_meta("https://news.example.com/1")["published"], want, value)

    def test_no_photo_requests_while_images_are_off(self):
        html = '<meta property="og:image" content="http://cdn.example.com/photo/1_v150.jpg"><meta property="og:description" content="요약">'
        with mock.patch.object(scraper.safe_http, "fetch", return_value=mock.Mock(status_code=200, text=html)) as get:
            meta = scraper.fetch_article_meta("https://news.example.com/1")
        self.assertEqual((meta["image"], meta["description"]), ("", "요약"))
        self.assertEqual(get.call_count, 1)  # 기사 원문 한 번만 (사진 확인 요청 없음)


if __name__ == "__main__":
    unittest.main()
