#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
여권검산 정적 사이트 빌더.

사용법:
    python3 scripts/build_site.py            # 스냅샷 데이터로 index/countries/purposes 생성
    SITE_URL=https://my-site.netlify.app python3 scripts/build_site.py
                                             # 절대 canonical / og:url / sitemap.xml 포함

GenRank.com 공개 순위(2026-52주, 2026-12-20 에디션)와
외교부 해외안전여행·각국 공관 안내(2026-12-25 확인)를 바탕으로 정리한 스냅샷이다.
"""
from __future__ import annotations

import argparse
import html
import json
import os
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
_SCRIPTS_DIR = Path(__file__).resolve().parent
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))
SITE_URL = (os.environ.get("SITE_URL") or "").strip().rstrip("/")
# Cloudflare Pages는 /foo.html 을 확장자 없는 /foo 로 308 리다이렉트한다.
# --pretty-urls 를 켜면 canonical·og:url·JSON-LD url·sitemap도 확장자 없는 최종 주소를 쓴다.
PRETTY_URLS = False

EDITION_WEEK = "2026-52"
EDITION_DATE = "2026-12-20"
EDITION_DATE_KO = "2026년 12월 20일"
FETCHED_AT = "2026-12-25"
METHODOLOGY = "v7.2"
GENRANK_BASE = "https://www.genrank.com"
CATEGORY_KEY = "places-travel-countries"
CATEGORY_URL = f"{GENRANK_BASE}/ko-kr/c/{CATEGORY_KEY}"
# v4: 골든타임 절벽 타임라인·탈락 점수 기본 만료일 = 빌드일 + 200일 (6개월 절벽이 아직 앞에 있도록)
DEFAULT_EXP_DAYS = 200

def kst_today() -> str:
    """빌드 시점의 한국 시간 날짜(YYYY-MM-DD). 정적 HTML의 D-day 계산 기준."""
    return datetime.now(timezone(timedelta(hours=9))).date().isoformat()


STATIC_RESULT_FILE = _SCRIPTS_DIR / "static_result.json"


def load_static_result() -> dict:
    """scripts/capture_static_result.py가 Playwright로 뽑은 기본 샘플 결과 조각(JSON).
    index.html 첫 HTML에 그대로 넣어 JS 실행 전·정적 크롤러도 다음 행동 버튼/링크를 볼 수 있게 한다."""
    try:
        return json.loads(STATIC_RESULT_FILE.read_text(encoding="utf-8"))
    except Exception:
        return {}


def build_i18n_data() -> dict:
    """다국어(영어=북미 지수, 일본어 지수) 실측 스냅샷 → data.js용 dict."""
    indices = {}
    for lang, s in I18N_SNAPSHOT.items():
        indices[lang] = {
            "lang": lang, "label": s["label"], "cadence": s["cadence"],
            "weekStart": s["weekStart"], "total": s["total"],
            "generatedAt": s["generatedAt"], "checkedAtKst": s["checkedAtKst"],
            "rankings": [{"rank": r, "name": n, "score": sc, "ko": ko} for (r, n, sc, ko) in s["rankings"]],
        }
    return {
        "checkedAtKst": "2026-12-27 09:39",
        "note": "GenRank.com API v2 rankings?language=en|ja 실측(HTTP 200, 2026-12-27 09:39 KST) 스냅샷 — 실시간 응답이 오면 그 값으로 다시 계산합니다.",
        "indices": indices,
        "nameMap": I18N_NAME_MAP,
    }

# ---------------------------------------------------------------------------
# GenRank 스냅샷 (2026-12-25 공개 페이지에서 확인, 2026-52주 · 2026-12-20 에디션)
# ---------------------------------------------------------------------------
CATEGORY_TOP = [
    # rank, name, score, prev_rank(2026-51)
    (1, "일본", 359.7, 1),
    (2, "베트남", 322.3, 2),
    (3, "태국", 243.1, 3),
    (4, "대만", 192.8, 4),
    (5, "이탈리아", 177.9, 5),
    (6, "몰디브", 104.1, 7),
    (7, "싱가포르", 101.4, 6),
    (8, "스페인", 95.2, 8),
    (9, "필리핀", 79.8, 9),
    (10, "인도네시아", 70.4, 10),
]

# 국가 카테고리 상위 10위 밖이지만 질문별 추천 3위 안에 드는 나라 (카테고리 페이지 상위 50위에서 확인)
EXTRA_CATEGORY = {
    "라오스": (18, 38.6, None),   # 2026-52주 국가 순위 18위, 점수 38.6
    "이집트": (16, 41.5, None),   # 2026-52주 국가 순위 16위, 점수 41.5
}


def category_info(name):
    for (r, n, s, p) in CATEGORY_TOP:
        if n == name:
            return r, s, p
    return EXTRA_CATEGORY[name]


# 질문별 상위 3개 (GenRank.com 질문 페이지의 "GenRank.com 순위" 표에서 확인)
PURPOSES = [
    {
        "id": "first", "label": "첫 해외여행", "chip": "첫 해외여행", "short": "첫 해외",
        "question": "첫 해외여행으로 가기 좋은 나라 추천해 줘",
        "qSlug": "travel-countries-best-general-2", "qScore": 83,
        "items": [
            {"name": "일본", "rank": 1, "score": 100.0, "mention": "24/24"},
            {"name": "대만", "rank": 2, "score": 59.2, "mention": "23/24"},
            {"name": "싱가포르", "rank": 3, "score": 48.6, "mention": "21/24"},
        ],
    },
    {
        "id": "winter", "label": "겨울에 따뜻한 곳", "chip": "겨울 따뜻한 곳", "short": "겨울 따뜻",
        "question": "겨울에 따뜻하게 여행할 수 있는 나라 어디야?",
        "qSlug": "travel-countries-best-general-5", "qScore": 33,
        "items": [
            {"name": "태국", "rank": 1, "score": 86.8, "mention": "23/24"},
            {"name": "베트남", "rank": 2, "score": 67.8, "mention": "24/24"},
            {"name": "필리핀", "rank": 3, "score": 52.4, "mention": "22/24"},
        ],
    },
    {
        "id": "budget", "label": "물가 싼 곳", "chip": "물가 싼 곳", "short": "물가",
        "question": "물가 싸고 여행하기 좋은 나라 추천해 줘",
        "qSlug": "travel-countries-best-general-4", "qScore": 100,
        "items": [
            {"name": "베트남", "rank": 1, "score": 100.0, "mention": "24/24"},
            {"name": "태국", "rank": 2, "score": 63.6, "mention": "24/24"},
            {"name": "라오스", "rank": 3, "score": 38.6, "mention": "17/24"},
        ],
    },
    {
        "id": "best", "label": "여행하기 가장 좋은 곳", "chip": "가장 좋은 여행지", "short": "최고 여행지",
        "question": "여행하기 가장 좋은 나라는 어디인가?",
        "qSlug": "countries-visit-ko", "qScore": 75,
        "items": [
            {"name": "일본", "rank": 1, "score": 90.3, "mention": "24/24"},
            {"name": "스페인", "rank": 2, "score": 46.0, "mention": "18/24"},
            {"name": "베트남", "rank": 3, "score": 44.9, "mention": "20/24"},
        ],
    },
    {
        "id": "honeymoon", "label": "신혼여행", "chip": "신혼여행", "short": "신혼",
        "question": "신혼여행 가기 좋은 나라 추천해 줘",
        "qSlug": "travel-countries-best-general-6", "qScore": 67,
        "items": [
            {"name": "몰디브", "rank": 1, "score": 91.4, "mention": "23/24"},
            {"name": "이탈리아", "rank": 2, "score": 58.8, "mention": "24/24"},
            {"name": "스페인", "rank": 3, "score": 26.4, "mention": "13/24"},
        ],
    },
    {
        "id": "parents", "label": "효도여행", "chip": "효도여행", "short": "효도",
        "question": "부모님 모시고 효도여행 가기 좋은 나라 어디야?",
        "qSlug": "travel-countries-best-general-3", "qScore": 17,
        "items": [
            {"name": "일본", "rank": 1, "score": 81.4, "mention": "22/24"},
            {"name": "대만", "rank": 2, "score": 73.9, "mention": "23/24"},
            {"name": "베트남", "rank": 3, "score": 49.5, "mention": "19/24"},
        ],
    },
    {
        "id": "history", "label": "역사·문화 여행", "chip": "역사·문화", "short": "역사문화",
        "question": "역사와 문화 볼거리 많은 나라 추천해 줘",
        "qSlug": "travel-countries-best-general", "qScore": 0,
        "items": [
            {"name": "이탈리아", "rank": 1, "score": 91.0, "mention": "22/24"},
            {"name": "일본", "rank": 2, "score": 52.5, "mention": "20/24"},
            {"name": "이집트", "rank": 3, "score": 35.4, "mention": "15/24"},
        ],
    },
]

# 나라별 여권 규정 (ruleType: from_entry | from_departure | no_fixed)
# months: ruleType이 from_entry/from_departure일 때 필요한 개월 수
COUNTRIES = {
    "일본": {
        "id": "japan", "nameEn": "Japan", "slug": "%EC%9D%BC%EB%B3%B8",
        "ruleType": "no_fixed", "months": 0,
        "ruleLabel": "잔여기간 제한 없음", "ruleShort": "체류 기간 내 유효",
        "basisKo": "귀국일",
        "ruleDetail": "일본은 입국에 필요한 여권 잔여 유효기간을 따로 정하지 않습니다. 유효한 여권이면 되고, 체류 예정기간보다 유효기간이 더 많이 남은 여권을 권장합니다. 다만 귀국일까지는 여권이 유효해야 합니다.",
        "note": "“일본은 6개월”이라는 말이 널리 도는데, 주한 일본 공관 Q&A는 6개월을 요구하지 않는다고 답합니다. 6개월 기준과 달리 체류기간만 덮으면 됩니다.",
        "visa": "90일 이내 단기체재 무비자 (취업·보수 활동 제외)",
        "ruleExample": "2027-03-12 입국 · 3박 4일이면 2027-03-15까지 유효하면 됩니다.",
        "sources": [
            {"label": "주부산일본국총영사관 Q&A (2023-12-07)", "url": "https://www.busan.kr.emb-japan.go.jp/itpr_ko/00_000518.html"},
            {"label": "주오사카 대한민국 총영사관 일본 입국 안내 (2026-11-25)", "url": "https://www.mofa.go.kr/jp-osaka-ko/brd/m_26891/view.do?seq=1945854"},
        ],
    },
    "베트남": {
        "id": "vietnam", "nameEn": "Vietnam", "slug": "%EB%B2%A0%ED%8A%B8%EB%82%A8",
        "ruleType": "from_entry", "months": 6,
        "ruleLabel": "입국일 기준 6개월", "ruleShort": "입국일 + 6개월",
        "basisKo": "입국일",
        "ruleDetail": "무비자로 입국하는 경우 유효기간이 6개월 이상 남아 있는 여권이 필요합니다. 여행 출발일이 아니라 베트남에 도착해 입국하는 날을 기준으로 계산합니다.",
        "note": "45일 무비자는 2028-03-14까지 한시 적용입니다. 긴급여권으로는 무비자 입국이 불가합니다.",
        "visa": "45일 무비자 (2025-03-15~2028-03-14 한시) · 긴급여권 불가",
        "ruleExample": "2027-03-12 입국이면 2027-09-12까지 유효해야 합니다.",
        "sources": [
            {"label": "주베트남 대한민국 대사관 출입국 FAQ (2026-12-15)", "url": "https://overseas.mofa.go.kr/vn-ko/brd/m_26405/view.do?seq=11"},
            {"label": "주베트남 대한민국 대사관 무사증 45일 연장 (2025-03-11)", "url": "https://overseas.mofa.go.kr/vn-ko/brd/m_2203/view.do?seq=1345931"},
        ],
    },
    "태국": {
        "id": "thailand", "nameEn": "Thailand", "slug": "%ED%83%9C%EA%B5%AD",
        "ruleType": "from_entry", "months": 6,
        "ruleLabel": "입국일 기준 6개월", "ruleShort": "입국일 + 6개월",
        "basisKo": "입국일",
        "ruleDetail": "태국 입국심사대는 많은 경우 유효기간 6개월 이상의 여권을 요구합니다. 외교부 해외안전여행도 여권 유효기간 6개월 미만을 입국 거부 사유로 안내합니다. 태국 안내에는 기준일이 명시되어 있지 않아 입국일 기준으로 계산하는 것이 안전합니다.",
        "note": "한국은 한-태 사증면제협정으로 90일 무비자입니다. 한국으로 입국하는 날까지 여권이 유효해야 하고, TDAC를 입국 3일 이내 작성해야 합니다.",
        "visa": "90일 무비자 (한-태 사증면제협정) · TDAC 입국 3일 이내",
        "ruleExample": "2027-03-12 입국이면 2027-09-12까지 유효해야 합니다.",
        "sources": [
            {"label": "외교부 해외안전여행 · 태국 출입국정보", "url": "https://0404.go.kr/ntnSafetyInfo/260/detail"},
            {"label": "주태국 대한민국 대사관 여권 관리 유의사항 (2023-03-09)", "url": "https://overseas.mofa.go.kr/th-ko/brd/m_3172/view.do?seq=1095033"},
            {"label": "주한태국대사관", "url": "https://seoul.thaiembassy.org/kr/"},
        ],
    },
    "대만": {
        "id": "taiwan", "nameEn": "Taiwan", "slug": "%EB%8C%80%EB%A7%8C",
        "ruleType": "from_entry", "months": 6,
        "ruleLabel": "입국일 기준 6개월", "ruleShort": "입국일 + 6개월",
        "basisKo": "입국일",
        "ruleDetail": "무사증 입국 시 입국일 기준 여권 잔여 유효기간이 최소 6개월 이상이어야 합니다. 6개월 미만인 경우 예외 없이 입국이 허용되지 않습니다.",
        "note": "좌석이 확정된 귀국 또는 제3국행 항공권이 필요합니다. 여권 만료일이 입국일+6개월보다 뒤여야 합니다.",
        "visa": "90일 무비자 (좌석 확정 귀국·제3국행 항공권 필요)",
        "ruleExample": "2027-03-12 입국이면 2027-09-12까지 유효해야 합니다.",
        "sources": [
            {"label": "주타이베이 대한민국 대표부 공지", "url": "https://overseas.mofa.go.kr/tw-ko/brd/m_1452/view.do?seq=1024884"},
        ],
    },
    "싱가포르": {
        "id": "singapore", "nameEn": "Singapore", "slug": "%EC%8B%B1%EA%B0%80%ED%8F%AC%EB%A5%B4",
        "ruleType": "from_entry", "months": 6,
        "ruleLabel": "입국일 기준 6개월", "ruleShort": "입국일 + 6개월",
        "basisKo": "입국일",
        "ruleDetail": "싱가포르 입국 요건은 입국일(도착일) 기준 최소 6개월의 여권 유효기간입니다. ICA는 2026년 1월 30일부터 여권 유효기간 6개월 미만 등 입국 요건 미충족자에게 탑승 금지 지침(NBD)을 시행합니다.",
        "note": "SG Arrival Card를 입국 전 3일 이내에 제출해야 합니다.",
        "visa": "90일 무비자 · SG Arrival Card(입국 3일 이내)",
        "ruleExample": "2027-03-12 입국이면 2027-09-12까지 유효해야 합니다.",
        "sources": [
            {"label": "싱가포르 ICA Ask (입국일 기준 6개월)", "url": "https://ask.gov.sg/ica/questions/clos83fvw01lj5k0wp90sbtq5"},
            {"label": "주싱가포르 대한민국 대사관 탑승 금지 지침 안내 (2025-12-02)", "url": "https://www.mofa.go.kr/sg-ko/brd/m_11935/view.do?seq=1346992"},
        ],
    },
    "필리핀": {
        "id": "philippines", "nameEn": "Philippines", "slug": "%ED%95%84%EB%A6%AC%ED%95%80",
        "ruleType": "from_entry", "months": 6,
        "ruleLabel": "입국일 기준 6개월", "ruleShort": "입국일 + 6개월",
        "basisKo": "입국일",
        "ruleDetail": "필리핀 입국일 현재 6개월 이상 유효기간이 남은 여권이 필요합니다. 6개월 미만인 경우 입국이 거부될 수 있습니다.",
        "note": "30일 무비자이며 30일 이상 체류하려면 연장이 필요합니다. eTravel 등록을 출발 72시간 이내에 마칩니다.",
        "visa": "30일 무비자 · eTravel 등록(출발 72시간 이내)",
        "ruleExample": "2027-03-12 입국이면 2027-09-12까지 유효해야 합니다.",
        "sources": [
            {"label": "주필리핀 대한민국 대사관 입국 점검 사항 (2026-02-26)", "url": "https://ph.mofa.go.kr/ph-ko/brd/m_27094/view.do?seq=1331456"},
            {"label": "필리핀 관광부 여권 안내", "url": "https://www.philippinetourism.co.kr/travel/passport"},
        ],
    },
    "라오스": {
        "id": "laos", "nameEn": "Laos", "slug": "%EB%9D%BC%EC%98%A4%EC%8A%A4",
        "ruleType": "from_entry", "months": 6,
        "ruleLabel": "입국일 기준 6개월(180일)", "ruleShort": "입국일 + 180일",
        "basisKo": "입국일",
        "ruleDetail": "라오스는 도착일(입국일)부터 여권 유효기간이 6개월(180일) 이상 남아 있어야 합니다. 라오스 eVisa 공식 안내도 도착일부터 180일이 넘게 남은 여권을 요구합니다.",
        "note": "30일 무비자이고 연장은 되지 않습니다. Lao Digital Immigration Form(LDIF) 등록이 필요합니다.",
        "visa": "30일 무비자 (연장 불가) · LDIF 등록",
        "ruleExample": "2027-03-12 입국이면 2027-09-12까지 유효해야 합니다.",
        "sources": [
            {"label": "Lao eVisa 공식 FAQ (도착일부터 180일)", "url": "https://laoevisa.gov.la/faq"},
            {"label": "주라오스 대한민국 대사관 입국 시 유의사항 (2026-10-02)", "url": "https://www.mofa.go.kr/la-ko/brd/m_27006/view.do?seq=1337712"},
        ],
    },
    "스페인": {
        "id": "spain", "nameEn": "Spain", "slug": "%EC%8A%A4%ED%8E%98%EC%9D%B8",
        "ruleType": "from_departure", "months": 3,
        "ruleLabel": "셰겐 출국일 기준 3개월", "ruleShort": "출국일 + 3개월",
        "basisKo": "셰겐 지역 출국일",
        "ruleDetail": "솅겐 지역 입국 요건은 체류 예정 기간을 포함해 솅겐 지역을 출국하는 날부터 3개월 이상 유효하고, 최근 10년 이내에 발급된 여권을 소지하는 것입니다.",
        "note": "솅겐 90일/180일 무비자입니다. 여러 솅겐 국가를 돈다면 솅겐 지역을 최종 출국하는 날을 기준으로 계산합니다. 최근 10년 이내 발급된 여권이어야 합니다.",
        "visa": "솅겐 90일/180일 무비자",
        "ruleExample": "2027-03-12 입국 · 3박 4일(2027-03-15 출국)이면 2027-06-15까지 유효해야 합니다.",
        "sources": [
            {"label": "주스페인 대한민국 대사관 여권 잔여 유효기간 안내 (2026-02-11)", "url": "https://esp.mofa.go.kr/es-ko/brd/m_8086/view.do?seq=1327825"},
            {"label": "스페인 내무부 입국 요건", "url": "https://www.interior.gob.es/opencms/en/servicios-al-ciudadano/tramites-y-gestiones/extranjeria/regimen-general/entrada-requisitos-y-condiciones"},
            {"label": "EU Your Europe – 솅겐 입국 요건", "url": "https://europa.eu/youreurope/citizens/travel/entry-exit/non-eu-nationals/index_en.htm"},
        ],
    },
    "이탈리아": {
        "id": "italy", "nameEn": "Italy", "slug": "%EC%9D%B4%ED%83%88%EB%A6%AC%EC%95%84",
        "ruleType": "from_departure", "months": 3,
        "ruleLabel": "셰겐 출국일 기준 3개월", "ruleShort": "출국일 + 3개월",
        "basisKo": "셰겐 지역 출국일",
        "ruleDetail": "이탈리아를 포함한 솅겐 지역 입국 요건은 체류 예정 기간을 포함해 솅겐 지역을 출국하는 날부터 3개월 이상 유효하고, 최근 10년 이내에 발급된 여권을 소지하는 것입니다.",
        "note": "솅겐 90일/180일 무비자입니다. 여러 솅겐 국가를 돈다면 솅겐 지역을 최종 출국하는 날을 기준으로 계산합니다. 최근 10년 이내 발급된 여권이어야 합니다.",
        "visa": "솅겐 90일/180일 무비자",
        "ruleExample": "2027-03-12 입국 · 3박 4일(2027-03-15 출국)이면 2027-06-15까지 유효해야 합니다.",
        "sources": [
            {"label": "EU Your Europe – 솅겐 입국 요건 (출국 후 3개월)", "url": "https://europa.eu/youreurope/citizens/travel/entry-exit/non-eu-nationals/index_en.htm"},
            {"label": "솅겐 국경 규정 (EU) 2016/399 제6조", "url": "https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX%3A32016R0399"},
        ],
    },
    "몰디브": {
        "id": "maldives", "nameEn": "Maldives", "slug": "%EB%AA%B0%EB%94%94%EB%B8%8C",
        "ruleType": "from_entry", "months": 1,
        "ruleLabel": "입국일 기준 1개월", "ruleShort": "입국일 + 1개월",
        "basisKo": "입국일",
        "ruleDetail": "몰디브 이민국은 MRZ가 있는 여권으로 유효기간이 1개월 이상 남아 있으면 된다고 안내합니다. 6개월을 요구하지 않습니다. 외교부 해외안전여행도 관광객에게는 1개월을 적고 있습니다.",
        "note": "관광 도착비자 30일 무료입니다. IMUGA Traveller Declaration을 도착 96시간 전까지 제출해야 하며, 유효기간을 연장 표기한 여권은 입국할 수 없습니다.",
        "visa": "도착비자 30일 무료 · IMUGA 신고(96시간 전)",
        "ruleExample": "2027-03-12 입국이면 2027-04-12까지 유효하면 됩니다.",
        "sources": [
            {"label": "Maldives Immigration – Tourist Visa (2026-09-10 갱신)", "url": "https://www.immigration.gov.mv/visa/tourist-visa"},
            {"label": "외교부 해외안전여행 · 몰디브", "url": "https://0404.go.kr/ntnSafetyInfo/309/detail"},
            {"label": "Maldives Mission FAQ (2026-12-15)", "url": "https://mdvmission.gov.mv/de/articles/frequently-asked-questions-4"},
        ],
    },
    "이집트": {
        "id": "egypt", "nameEn": "Egypt", "slug": "%EC%9D%B4%EC%A7%91%ED%8A%B8",
        "ruleType": "from_entry", "months": 6,
        "ruleLabel": "입국일 기준 6개월", "ruleShort": "입국일 + 6개월",
        "basisKo": "입국일",
        "ruleDetail": "이집트 입국일부터 6개월 이상 유효한 여권이 필요합니다. 도착비자와 전자비자 모두 같은 기준을 확인합니다.",
        "note": "도착비자 30일(US$36) 또는 전자비자(US$30)가 필요합니다. 2026-08-01부터 도착비자는 QR코드 방식으로 바뀌었습니다.",
        "visa": "도착비자 30일 US$36 또는 e-Visa US$30",
        "ruleExample": "2027-03-12 입국이면 2027-09-12까지 유효해야 합니다.",
        "sources": [
            {"label": "주이집트 대한민국 대사관 사증 안내", "url": "https://overseas.mofa.go.kr/eg-ko/wpge/m_11528/contents.do"},
            {"label": "주이집트 대한민국 대사관 관광비자 안내", "url": "https://overseas.mofa.go.kr/eg-ko/brd/m_11530/view.do?seq=1337465"},
        ],
    },
    "인도네시아": {
        "id": "indonesia", "nameEn": "Indonesia", "slug": "%EC%9D%B8%EB%8F%84%EB%84%A4%EC%8B%9C%EC%95%84",
        "ruleType": "from_entry", "months": 6,
        "ruleLabel": "입국일 기준 6개월", "ruleShort": "입국일 + 6개월",
        "basisKo": "입국일",
        "ruleDetail": "인도네시아 도착일(입국일) 기준 6개월 이상 유효한 여권이 필요합니다. 도착비자·전자도착비자 신청 요건에도 같은 유효기간 기준이 있습니다.",
        "note": "한국 일반여권은 도착비자(VOA·e-VOA, 50만 루피아) 등 입국 절차를 별도로 확인해야 합니다.",
        "visa": "도착비자(VOA·e-VOA) 별도 확인",
        "ruleExample": "2027-03-12 입국이면 2027-09-12까지 유효해야 합니다.",
        "sources": [
            {"label": "Indonesia Travel – 입국 시 6개월 유효 여권", "url": "https://www.indonesia.travel/kr/ko/travel-ideas/culture/visa-free-for-169-countries-to-travel-to-indonesia"},
            {"label": "인도네시아 이민국 공식 e-Visa 포털", "url": "https://evisa.imigrasi.go.id/"},
        ],
    },
}

# 2026-12-25 기준 정부24/외교부 여권 재발급 안내
PASSPORT_RENEWAL = {
    "onlineUrl": "https://www.gov.kr/portal/service/serviceInfo/126200000030",
    "infoUrl": "https://www.passport.go.kr/home/kor/contents.do?menuPos=11",
    "feeUrl": "https://passport.go.kr/home/kor/contents.do?menuPos=41",
    "processing": "근무일 기준 통상 8일 (국내). 성수기에는 지연될 수 있고, 온라인 재발급은 하루 정도 더 걸릴 수 있습니다.",
    "fee": "10년 복수여권 58면 52,000원 (발급 40,000원 + 국제교류기여금 12,000원) + 온라인 결제 이용료 1.32~3.63%",
    "target": "기존에 전자여권을 한 번이라도 발급받은 국민은 정부24에서 온라인 재발급 신청 가능. 생애 최초 발급·긴급여권 등은 여권사무 대행기관 방문.",
    "checkedOn": FETCHED_AT,
}

# 샘플 케이스 5종 (오늘 2026-12-25 기준으로 모두 미래 날짜)
SAMPLES = [
    {"id": "tokyo", "label": "3월 도쿄 · 첫 해외", "fullLabel": "3월 도쿄, 첫 해외여행", "purpose": "first",
     "departure": "2027-03-12", "nights": 3, "expiry": "2027-08-20", "overnight": False},
    {"id": "winter", "label": "1월 겨울 · 따뜻한 곳", "fullLabel": "1월 겨울, 따뜻한 나라", "purpose": "winter",
     "departure": "2027-01-15", "nights": 4, "expiry": "2027-07-10", "overnight": False},
    {"id": "parents", "label": "4월 · 효도여행", "fullLabel": "4월 효도여행", "purpose": "parents",
     "departure": "2027-04-10", "nights": 4, "expiry": "2027-10-15", "overnight": False},
    {"id": "honeymoon", "label": "5월 · 신혼여행", "fullLabel": "5월 신혼여행", "purpose": "honeymoon",
     "departure": "2027-05-20", "nights": 7, "expiry": "2027-08-20", "overnight": False},
    {"id": "history", "label": "10월 · 역사문화", "fullLabel": "10월 역사·문화 여행", "purpose": "history",
     "departure": "2027-10-02", "nights": 8, "expiry": "2028-01-05", "overnight": False},
]


# ---------------------------------------------------------------------------
# 날짜 계산 (앱 JS와 같은 규칙)
# GenRank.com API v2 실측(2026-12-27 09:39 KST, HTTP 200) — `categories/places-travel-countries/rankings?language=en|ja&limit=50`
# en = 북미 지수(월간, 2026-11-29 에디션), ja = 일본어 지수(월간, 2026-11-29 에디션). 튜플: (순위, 원어 이름, 점수, 한국어 이름 또는 None)
I18N_SNAPSHOT = {
    "en": {
        "label": "영어(북미) 지수", "cadence": "월간",
        "weekStart": "2026-11-29", "total": 83,
        "generatedAt": "2026-12-27T00:39:51.260Z", "checkedAtKst": "2026-12-27 09:39",
        "rankings": [
            (1, "Japan", 409.86, "일본"),
            (2, "Portugal", 317.21, None),
            (3, "Italy", 299.65, "이탈리아"),
            (4, "Thailand", 293.12, "태국"),
            (5, "Spain", 290.36, "스페인"),
            (6, "Mexico", 264.55, None),
            (7, "Vietnam", 239.37, "베트남"),
            (8, "Iceland", 219.63, None),
            (9, "New Zealand", 206.34, None),
            (10, "Costa Rica", 172.07, None),
            (11, "Greece", 156.26, None),
            (12, "India", 146.27, None),
            (13, "Norway", 128.24, None),
            (14, "Switzerland", 125.84, None),
            (15, "Singapore", 121.56, "싱가포르"),
            (16, "Canada", 118.01, None),
            (17, "France", 115.74, None),
            (18, "Ireland", 106.87, None),
            (19, "Peru", 82.0, None),
            (20, "Malaysia", 76.84, None),
            (21, "Nepal", 71.4, None),
            (22, "China", 71.04, None),
            (23, "Finland", 70.71, None),
            (24, "Cambodia", 70.31, None),
            (25, "Panama", 69.65, None),
            (26, "Laos", 69.29, "라오스"),
            (27, "Australia (place)", 57.68, None),
            (28, "Albania", 57.3, None),
            (29, "Indonesia", 55.51, "인도네시아"),
            (30, "Turkey", 52.28, None),
            (31, "Bolivia", 51.98, None),
            (32, "Austria", 51.56, None),
            (33, "Denmark", 51.12, None),
            (34, "Morocco", 48.26, None),
            (35, "Slovenia", 48.0, None),
            (36, "Guatemala (place)", 43.8, None),
            (37, "Sweden", 42.56, None),
            (38, "Egypt", 40.03, "이집트"),
            (39, "Romania", 39.0, None),
            (40, "Taiwan", 38.74, "대만"),
            (41, "Bosnia and Herzegovina", 36.6, None),
            (42, "South Africa", 36.06, None),
            (43, "United States", 35.78, None),
            (44, "Colombia", 35.68, None),
            (45, "Georgia", 34.85, None),
            (46, "Sri Lanka", 31.53, None),
            (47, "Nicaragua", 31.42, None),
            (48, "Netherlands", 31.41, None),
            (49, "North Macedonia", 29.49, None),
            (50, "Bulgaria", 29.12, None),
        ],
    },
    "ja": {
        "label": "일본어 지수", "cadence": "월간",
        "weekStart": "2026-11-29", "total": 29,
        "generatedAt": "2026-12-27T00:39:51.638Z", "checkedAtKst": "2026-12-27 09:39",
        "rankings": [
            (1, "台湾", 230.99, "대만"),
            (2, "韓国", 185.2, None),
            (3, "タイ", 145.07, "태국"),
            (4, "ベトナム", 130.79, "베트남"),
            (5, "シンガポール", 70.53, "싱가포르"),
            (6, "マレーシア", 45.81, None),
            (7, "イタリア", 44.83, "이탈리아"),
            (8, "フランス", 39.93, None),
            (9, "オーストラリア", 34.98, None),
            (10, "スペイン", 30.91, "스페인"),
            (11, "フィリピン", 27.12, "필리핀"),
            (12, "ニュージーランド", 22.66, None),
            (13, "アメリカ", 20.28, None),
            (14, "Grab", 18.44, None),
            (15, "ハンガリー", 13.5, None),
            (16, "メキシコ", 13.21, None),
            (17, "ジョージア（国）", 13.17, None),
            (18, "アルバニア", 13.07, None),
            (19, "カンボジア", 11.51, None),
            (20, "インドネシア", 9.56, "인도네시아"),
            (21, "ネパール", 8.93, None),
            (22, "インド", 8.7, None),
            (23, "スリランカ", 7.92, None),
            (24, "グアテマラ", 7.81, None),
            (25, "ボリビア", 7.62, None),
            (26, "ポーランド", 7.46, None),
            (27, "ルーマニア", 7.46, None),
            (28, "トルコ", 7.32, None),
            (29, "モンゴル", 7.26, None),
        ],
    },
}
I18N_NAME_MAP = {
    "en": {"Japan": "일본", "Italy": "이탈리아", "Thailand": "태국", "Spain": "스페인", "Vietnam": "베트남", "Singapore": "싱가포르", "Laos": "라오스", "Indonesia": "인도네시아", "Egypt": "이집트", "Taiwan": "대만"},
    "ja": {"台湾": "대만", "タイ": "태국", "ベトナム": "베트남", "シンガポール": "싱가포르", "イタリア": "이탈리아", "スペイン": "스페인", "フィリピン": "필리핀", "インドネシア": "인도네시아"},
}

# ---------------------------------------------------------------------------
def parse_iso(s: str) -> date:
    y, m, d = map(int, s.split("-"))
    return date(y, m, d)


def add_months_clamped(s: str, months: int) -> str:
    d = parse_iso(s)
    total = (d.year * 12 + (d.month - 1)) + months
    y, m0 = divmod(total, 12)
    m = m0 + 1
    # 다음 달 0일 = 이번 달 마지막 날
    if m == 12:
        next_first = date(y + 1, 1, 1)
    else:
        next_first = date(y, m + 1, 1)
    last_day = (next_first - timedelta(days=1)).day
    return date(y, m, min(d.day, last_day)).isoformat()


def add_days(s: str, days: int) -> str:
    return (parse_iso(s) + timedelta(days=days)).isoformat()


def diff_days(a: str, b: str) -> int:
    return (parse_iso(a) - parse_iso(b)).days


def evaluate_rule(name: str, departure: str, nights: int, expiry: str, overnight: bool = False) -> dict:
    """JS 앱의 evaluate()와 동일한 계산."""
    entry = add_days(departure, 1 if overnight else 0)
    ret = add_days(entry, nights)
    c = COUNTRIES[name]
    rt, m = c["ruleType"], c["months"]
    if rt == "from_entry":
        rule_date = add_months_clamped(entry, m)
    elif rt == "from_departure":
        rule_date = add_months_clamped(ret, m)
    else:
        rule_date = ret
    required_until = max(rule_date, ret)
    shortfall = diff_days(required_until, expiry)  # >0 이면 부족
    margin = -shortfall
    if expiry < entry or expiry < ret:
        verdict = "fail"
    elif shortfall > 0:
        verdict = "fail"
    elif margin <= 7:
        verdict = "caution"
    else:
        verdict = "pass"
    # 가장 늦은 입국일 (달력 개월 기준을 정확히 역산)
    if rt == "no_fixed":
        last_entry = add_days(expiry, -nights)
    elif rt == "from_entry":
        last_entry = add_months_clamped(expiry, -m)
        # 보수적으로 역산값 검증: 필요일 <= 만료일이 될 때까지 하루씩 당김
        while diff_days(max(add_months_clamped(last_entry, m), add_days(last_entry, nights)), expiry) > 0:
            last_entry = add_days(last_entry, -1)
    else:  # from_departure
        last_ret = add_months_clamped(expiry, -m)
        while diff_days(max(add_months_clamped(last_ret, m), last_ret), expiry) > 0:
            last_ret = add_days(last_ret, -1)
        last_entry = add_days(last_ret, -nights)
    return {
        "entry": entry, "return": ret, "requiredUntil": required_until, "margin": margin,
        "verdict": verdict, "lastEntry": last_entry,
        "remainingDays": diff_days(expiry, entry),
        "requiredDays": max(diff_days(required_until, entry), 0),
    }


def build_data_js() -> dict:
    data = {
        "meta": {
            "name": "여권검산",
            "editionWeek": EDITION_WEEK,
            "editionDate": EDITION_DATE,
            "editionDateKo": EDITION_DATE_KO,
            "fetchedAt": FETCHED_AT,
            "methodology": METHODOLOGY,
            "sourceName": "GenRank.com",
            "categoryKey": CATEGORY_KEY,
            "categoryName": "국가",
            "categoryNameEn": "Countries",
            "categoryUrl": CATEGORY_URL,
            "methodologyUrl": f"{GENRANK_BASE}/methodology",
            "categoryTotal": 86,
            "snapshotNote": f"GenRank.com 공개 페이지에서 {FETCHED_AT} 확인한 {EDITION_WEEK}주({EDITION_DATE_KO} 에디션) 스냅샷",
            "panel": [
                {"name": "ChatGPT", "weight": 25}, {"name": "네이버 AI 브리핑", "weight": 23},
                {"name": "Claude", "weight": 19}, {"name": "Gemini", "weight": 16},
                {"name": "구글 AI 개요", "weight": 9}, {"name": "네이버 AI탭", "weight": 8},
            ],
        },
        "categoryTop": [
            {"rank": r, "name": n, "score": s, "prevRank": p,
             "slug": COUNTRIES[n]["slug"], "entityUrl": f"{GENRANK_BASE}/ko-kr/e/{COUNTRIES[n]['slug']}"}
            for (r, n, s, p) in CATEGORY_TOP
        ],
        "purposes": [],
        "popular": {
            "id": "all", "label": "인기 전체", "chip": "인기 전체", "short": "인기 전체",
            "question": "GenRank.com 국가 카테고리 종합 순위 (질문 7개 합산)",
            "qSlug": "", "qUrl": CATEGORY_URL, "qScore": None, "kind": "category",
            "items": [
                {"name": n, "rank": r, "score": s, "mention": "질문 7개 합산", "prevRank": p,
                 "entityUrl": f"{GENRANK_BASE}/ko-kr/e/{COUNTRIES[n]['slug']}"}
                for (r, n, s, p) in CATEGORY_TOP[:5]
            ],
        },
        "countries": {},
        "renewal": PASSPORT_RENEWAL,
        "samples": SAMPLES,
        "i18n": build_i18n_data(),
        "checkedOn": FETCHED_AT,
    }
    for p in PURPOSES:
        qurl = f"{GENRANK_BASE}/ko-kr/q/{p['qSlug']}"
        data["purposes"].append({
            "id": p["id"], "label": p["label"], "chip": p["chip"], "short": p["short"],
            "question": p["question"], "qSlug": p["qSlug"], "qUrl": qurl, "qScore": p["qScore"],
            "kind": "question", "week": EDITION_WEEK,
            "items": [
                {"name": it["name"], "rank": it["rank"], "score": it["score"], "mention": it["mention"],
                 "entityUrl": f"{GENRANK_BASE}/ko-kr/e/{COUNTRIES[it['name']]['slug']}"}
                for it in p["items"]
            ],
        })
    for name, c in COUNTRIES.items():
        cr, cs, cp = category_info(name)
        data["countries"][name] = {
            "id": c["id"], "name": name, "nameEn": c["nameEn"], "slug": c["slug"],
            "entityUrl": f"{GENRANK_BASE}/ko-kr/e/{c['slug']}",
            "categoryRank": cr, "categoryScore": cs, "prevRank": cp,
            "ruleType": c["ruleType"], "months": c["months"],
            "ruleLabel": c["ruleLabel"], "ruleShort": c["ruleShort"], "basisKo": c["basisKo"],
            "ruleDetail": c["ruleDetail"], "ruleExample": c["ruleExample"], "note": c["note"], "visa": c["visa"],
            "sources": c["sources"], "checkedOn": FETCHED_AT,
        }
    return data


# ---------------------------------------------------------------------------
# HTML 조각
# ---------------------------------------------------------------------------
FAVICON_SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64"><rect width="64" height="64" rx="12" fill="#13202E"/><rect x="16" y="12" width="32" height="40" rx="4" fill="#F4EFE4"/><circle cx="32" cy="27" r="6" fill="none" stroke="#13202E" stroke-width="2.5"/><path d="M23 40h18M23 45h12" stroke="#13202E" stroke-width="2.5" stroke-linecap="round"/><circle cx="43" cy="43" r="9" fill="none" stroke="#B3382C" stroke-width="2.5"/><path d="M39 43l3 3 5-6" fill="none" stroke="#B3382C" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"/></svg>"""

BRAND_SVG = """<svg class="brand-mark" viewBox="0 0 40 40" aria-hidden="true"><rect x="7" y="3" width="24" height="32" rx="3.5" fill="none" stroke="currentColor" stroke-width="2"/><circle cx="19" cy="14" r="4.2" fill="none" stroke="currentColor" stroke-width="1.8"/><path d="M13 23h12M13 27.5h8" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"/><circle cx="29" cy="28" r="6.5" fill="none" stroke="#B3382C" stroke-width="1.8"/><path d="M26 28l2 2 3.4-4" fill="none" stroke="#B3382C" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg>"""

ARROW_SVG = """<svg viewBox="0 0 20 20" aria-hidden="true"><path d="M4 10h11M11 5l5 5-5 5" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg>"""

CHECK_SVG = """<svg viewBox="0 0 20 20" aria-hidden="true"><circle cx="10" cy="10" r="8.2" fill="none" stroke="currentColor" stroke-width="1.5"/><path d="M6.2 10.2l2.5 2.5 5.2-5.4" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg>"""


def esc(s) -> str:
    return html.escape(str(s), quote=True)


def page_public_url(page_path: str) -> str:
    """배포 도메인의 페이지 공개 주소 (PRETTY_URLS면 index.html → '/', foo.html → '/foo')."""
    if not SITE_URL:
        return ""
    p = page_path.lstrip("/")
    if PRETTY_URLS:
        if p == "index.html":
            return f"{SITE_URL}/"
        if p.endswith(".html"):
            p = p[:-5]
    return f"{SITE_URL}/{p}"


def read_time_meta(title: str, desc: str, page_path: str, og_image_path: str, og_alt: str = "") -> str:
    """페이지별 title/description/OG 메타 (v4: 페이지마다 고유한 1200×630 OG 이미지 — 사이트 루트 기준 경로)."""
    url = page_public_url(page_path)
    rel = og_image_path.lstrip("/")
    og_img = f"{SITE_URL}/{rel}" if SITE_URL else rel
    canonical = f'<link rel="canonical" href="{esc(url)}">' if url else ""
    og_url = f'<meta property="og:url" content="{esc(url)}">' if url else ""
    alt = og_alt or title
    return f"""  <title>{esc(title)}</title>
  <meta name="description" content="{esc(desc)}">
  {canonical}
  <meta property="og:type" content="website">
  <meta property="og:site_name" content="여권검산">
  <meta property="og:locale" content="ko_KR">
  <meta property="og:title" content="{esc(title)}">
  <meta property="og:description" content="{esc(desc)}">
  <meta property="og:image" content="{esc(og_img)}">
  <meta property="og:image:type" content="image/png">
  <meta property="og:image:width" content="1200">
  <meta property="og:image:height" content="630">
  <meta property="og:image:alt" content="{esc(alt)}">
  {og_url}
  <meta name="twitter:card" content="summary_large_image">
  <meta name="twitter:title" content="{esc(title)}">
  <meta name="twitter:description" content="{esc(desc)}">
  <meta name="twitter:image" content="{esc(og_img)}">
  <meta name="twitter:image:alt" content="{esc(alt)}">"""


def header_html(prefix: str, mode_text: str = "API 연결 중…", home_href: str | None = None) -> str:
    """상단 바 — v5: 첫 HTML의 배지 기본 상태는 'API 연결 중…'(실시간 GenRank API 불러오는 중). JS가 응답 상태에 따라 live/error/empty로 바꾼다."""
    home = home_href if home_href is not None else f"{prefix}index.html"
    return f"""<header class="topbar">
  <div class="wrap topbar-in">
    <a class="brand" href="{home}" aria-label="여권검산 홈">
      {BRAND_SVG}
      <span class="brand-name">여권검산</span>
      <span class="brand-sub">PASSPORT CHECK</span>
    </a>
    <nav class="nav" aria-label="주요 메뉴">
      <a href="{home}#checker">검산기</a>
      <a href="{home}#paradox">역설 리포트</a>
      <a href="{home}#cross">교차 발견</a>
      <a href="{home}#recommend">질문별 추천</a>
      <a href="{home}#rules">나라별 규정</a>
      <a href="{home}#sources">출처</a>
    </nav>
    <span class="mode-badge" id="modeBadge" data-mode="loading" title="실시간 GenRank API 불러오는 중…">{esc(mode_text)}</span>
  </div>
</header>"""


def footer_html(prefix: str) -> str:
    return f"""<footer class="site-footer">
  <div class="wrap footer-grid">
    <div>
      <p class="footer-brand">여권검산 <span>PASSPORT CHECK</span></p>
      <p class="footer-line">AI가 1위로 꼽은 나라, 내 여권으로 갈 수 있나.</p>
      <p class="footer-src">출처: GenRank.com · <a href="{CATEGORY_URL}" target="_blank" rel="noopener">국가 카테고리 원문 보기</a> · {EDITION_WEEK}주 ({EDITION_DATE_KO} 에디션) · 외교부 해외안전여행·각국 공관 안내 {FETCHED_AT} 확인</p>
    </div>
    <div class="footer-links">
      <a href="{prefix}index.html#checker">30초 검산기</a>
      <a href="{prefix}index.html#paradox">AI 추천 역설 리포트</a>
      <a href="{prefix}index.html#cross">GenRank × 여권 교차 발견</a>
      <a href="{prefix}index.html#recommend">질문별 AI 추천</a>
      <a href="{prefix}index.html#rules">나라별 여권 규정</a>
      <a href="{prefix}index.html#sources">데이터 출처</a>
    </div>
  </div>
  <div class="wrap footer-fine">
    <p>이 서비스는 참고용 검산 도구입니다. 입국 허가 여부는 항공사와 현지 출입국 심사관이 결정합니다. 출발 전 외교부 해외안전여행(0404.go.kr)과 항공사 안내를 다시 확인하세요.</p>
    <p>입력한 날짜는 브라우저 안에서만 계산되며 서버로 전송하거나 저장하지 않습니다. · GenRank.com 공모전 2027 개발 트랙 출품작</p>
  </div>
</footer>"""


def rule_board_html() -> str:
    """히어로 오른쪽 규칙 비교판 (장식용 데이터 시각화, 0/1/3/6개월)."""
    rows = [
        ("일본", "제한 없음", 0, "체류기간 내 유효"),
        ("몰디브", "1개월", 1, "입국일 기준"),
        ("이탈리아·스페인", "3개월", 3, "셰겐 출국일 기준"),
        ("베트남·태국·대만·싱가포르·필리핀·라오스·이집트·인도네시아", "6개월", 6, "입국일 기준"),
    ]
    out = []
    for name, val, months, basis in rows:
        pct = max(4, round(months / 6 * 100))
        out.append(
            f'<div class="rb-row"><div class="rb-top"><span class="rb-name">{esc(name)}</span>'
            f'<span class="rb-val">{esc(val)}</span></div>'
            f'<div class="rb-track"><div class="rb-fill" style="width:{pct}%"></div></div>'
            f'<div class="rb-basis">{esc(basis)}</div></div>'
        )
    return "\n".join(out)


def my_passport_html() -> str:
    """검산기 상단: 내 여권 저장(브라우저 localStorage) · D-day 상태판 · 최근 검산 기록 틀."""
    return """<div class="my-passport" id="myPassport" aria-labelledby="myPassportTitle">
      <div class="mp-save" id="passportSaveCard">
        <div class="mp-head">
          <h3 id="myPassportTitle">내 여권 저장 <small>다시 오면 바로 — 출국 6개월 전 재발급 D-day · .ics 리마인더 · 최근 검산 3건 (이 브라우저에만 저장)</small></h3>
          <p class="mp-sub">만료일과 별명만 저장합니다. 여권번호·이름은 받지 않고 서버로 보내지 않아요(localStorage). 다음에 열면 <strong>내 여권 D-day 상태판</strong>과 <strong>.ics 리마인더</strong>, <strong>최근 검산 3건</strong>이 바로 보입니다.</p>
        </div>
        <div class="mp-fields">
          <div class="field mp-nick"><label for="passNick">별명 <span class="opt">선택</span></label><input type="text" id="passNick" name="passNick" maxlength="20" placeholder="예: 내 여권" autocomplete="off"></div>
          <div class="field mp-exp"><label for="passExp">여권 만료일</label><input type="date" id="passExp" name="passExp" min="2026-01-01" max="2040-12-31" autocomplete="off"></div>
          <div class="mp-btns">
            <button type="button" class="btn btn-outline btn-sm" id="savePassportBtn">내 여권 저장</button>
            <button type="button" class="btn btn-ghost btn-sm" id="clearPassportBtn" hidden>저장 해제</button>
          </div>
        </div>
        <p class="mp-status" id="passportSaveStatus" role="status" aria-live="polite"></p>
      </div>
      <div class="dday-panel" id="ddayPanel" hidden></div>
      <div class="history-panel" id="historyPanel" hidden></div>
    </div>"""


def _gr_name_link(data: dict, name: str) -> str:
    """나라 이름 → GenRank.com 해당 나라 페이지 링크 (data.js의 entityUrl만 사용)."""
    c = data["countries"].get(name)
    if not c:
        return esc(name)
    return f'<a href="{esc(c["entityUrl"])}" target="_blank" rel="noopener">{esc(name)}</a>'


def _fmt1(n) -> str:
    return f"{float(n):,.1f}"


def api_status_html() -> str:
    """결과 바로 위의 실시간 API 상태 막대(첫 HTML은 '실시간 API 불러오는 중…' 상태, JS가 응답에 따라 다시 그린다)."""
    return ("<div class=\"api-status\" id=\"apiStatus\" data-api-state=\"loading\" data-slow-ms=\"1200\" data-timeout-ms=\"8000\" role=\"status\" aria-live=\"polite\">"
            "<span class=\"api-dot is-loading\" aria-hidden=\"true\"></span>"
            "<span class=\"api-text\"><strong>실시간 API 불러오는 중…</strong> · GenRank.com API v2 · 응답이 도착하면 측정 주와 수신 국가 수를 표시합니다</span>"
            f"<a class=\"api-src\" href=\"{CATEGORY_URL}\" target=\"_blank\" rel=\"noopener\">GenRank.com 카테고리 원문 ↗</a></div>")


def api_state_guide_html() -> str:
    """#apiStatus 바로 아래 — 초기 HTML에서도 읽히는 상태 대응 안내(지연·빈 결과·오류 → 폴백/재시도)."""
    return ("<p class=\"api-guide\" id=\"apiStateGuide\" aria-label=\"실시간 API 상태 대응 안내\">"
            "<span class=\"ag-k\">상태 대응</span>"
            "<span data-guide=\"slow\"><b>지연</b> 응답 1.2초 초과 → ‘응답이 느립니다’ 안내 · 최대 8초 대기(AbortController)</span>"
            "<span data-guide=\"empty\"><b>빈 결과</b> 응답이 비면 빈 결과 배너 + [다시 시도]</span>"
            "<span data-guide=\"error\"><b>오류·시간 초과</b> 임시 스냅샷 표시 중 + [다시 시도]</span>"
            "</p>")


HURDLE_GROUPS = [
    {"id": "jp", "months": 0, "title": "일본", "sub": "잔여기간 제한 없음 · 체류기간 내 유효", "names": ["일본"]},
    {"id": "mv", "months": 1, "title": "몰디브", "sub": "입국일 + 1개월", "names": ["몰디브"]},
    {"id": "sc", "months": 3, "title": "셰겐 이탈리아·스페인", "sub": "셰겐 출국일 + 3개월", "names": ["이탈리아", "스페인"]},
    {"id": "sea", "months": 6, "title": "6개월 기준 8개국", "sub": "베트남·태국·대만·라오스·이집트 등 · 입국일 + 6개월",
     "names": ["베트남", "태국", "대만", "싱가포르", "필리핀", "라오스", "이집트", "인도네시아"]},
]


def _hurdle_strip_static(data: dict) -> str:
    """6개월 오해 바로잡기 스트립 — 0/1/3/6개월 기준 + GenRank.com 순위(스냅샷). JS가 실시간 API 값으로 다시 그린다."""
    out = []
    for g in HURDLE_GROUPS:
        ranked = []
        for n in g["names"]:
            c = data["countries"].get(n)
            if not c:
                continue
            ranked.append({"name": n, "rank": c["categoryRank"], "score": float(c["categoryScore"]), "url": c["entityUrl"]})
        ranked.sort(key=lambda x: x["rank"])
        top = " · ".join(
            f'<a href="{esc(x["url"])}" target="_blank" rel="noopener">{esc(x["name"])}</a> <b>#{x["rank"]}</b> {x["score"]:.1f}점'
            for x in ranked[:2])
        more = f' <span class="hs-more">+{len(ranked) - 2}곳</span>' if len(ranked) > 2 else ""
        cells = "".join('<i class="on"></i>' if i < g["months"] else "<i></i>" for i in range(6))
        out.append(
            f'<div class="hs-item hs-{g["id"]}" data-hs="{g["id"]}" data-months="{g["months"]}">'
            f'<div class="hs-top"><span class="hs-title">{esc(g["title"])}</span><span class="hs-months"><b>{g["months"]}</b>개월</span></div>'
            f'<span class="hs-meter" aria-hidden="true">{cells}</span>'
            f'<span class="hs-sub">{esc(g["sub"])}</span>'
            f'<span class="hs-rank">GenRank {top}{more}&nbsp;<span aria-hidden="true">↗</span></span>'
            f'</div>')
    return ('<aside class="rule-board hurdle-strip" id="hurdleStrip" aria-label="6개월 오해 바로잡기 — 나라별 여권 잔여 유효기간 기준과 GenRank.com 순위">'
            '<div class="hs-head"><span class="rb-kicker">6개월 오해 바로잡기</span>'
            '<span class="hs-note">“여권 6개월”은 만능이 아닙니다 — 나라마다 0·1·3·6개월, 옆에 GenRank.com 순위를 나란히</span></div>'
            f'<div class="hs-grid">{"".join(out)}</div></aside>')


def _loss_result_static(data: dict, exp: str, dep: str) -> str:
    """‘내 여권 탈락 점수’ 결과 HTML(스냅샷 기준). JS가 같은 구조로 실시간 재계산한다."""
    rows = []
    total = fail_sum = ok_sum = 0.0
    for it in data["categoryTop"][:10]:
        c = data["countries"].get(it["name"])
        if not c:
            continue
        score = float(it["score"])
        total += score
        ev = evaluate_rule(it["name"], dep, 3, exp, False)
        months = 0 if c["ruleType"] == "no_fixed" else c["months"]
        row = {"name": it["name"], "score": score, "months": months, "verdict": ev["verdict"], "margin": ev["margin"], "url": c["entityUrl"]}
        rows.append(row)
        if ev["verdict"] == "fail":
            fail_sum += score
        else:
            ok_sum += score
    fails = sorted([r for r in rows if r["verdict"] == "fail"], key=lambda r: -r["score"])
    oks = sorted([r for r in rows if r["verdict"] != "fail"], key=lambda r: -r["score"])
    share = (fail_sum / total * 100) if total else 0.0
    best = oks[0] if oks else None

    def li(items, kind):
        if not items:
            return f'<li class="lr-empty">{"없음 — 지금 여권으로는 전부 입국 불가" if kind == "ok" else "없음 — 모든 곳에 갈 수 있어요"}</li>'
        return "".join(
            f'<li class="lr-item"><a href="{esc(r["url"])}" target="_blank" rel="noopener">{esc(r["name"])} <span class="lr-go" aria-hidden="true">↗</span></a>'
            f'<b>{_fmt1(r["score"])}점</b><em>{r["months"]}개월'
            f'{" · 주의 " + str(r["margin"]) + "일" if kind == "ok" and r["verdict"] == "caution" else ""}</em></li>'
            for r in items)

    if best:
        sub = (f'갈 수 있는 최고 점수는 <a href="{esc(best["url"])}" target="_blank" rel="noopener">{esc(best["name"])}</a>'
               f'({_fmt1(best["score"])}점 · {best["months"]}개월 기준'
               f'{" · 여유 " + str(best["margin"]) + "일" if best["verdict"] == "caution" else ""})'
               f' · 갈 수 있는 곳 {len(oks)}곳({_fmt1(ok_sum)}점).')
    else:
        sub = f'지금 여권으로는 상위 {len(rows)}곳 모두 불가예요. 재발급이 먼저입니다.'

    return (
        f'<p class="loss-big">AI 추천 점수 <mark id="lossShare">{share:.1f}%</mark> · <b id="lossPoints">{_fmt1(fail_sum)}점</b>이 내 여권으로 입국 불가</p>'
        f'<p class="loss-line" id="lossLine">AI 추천 상위 {len(rows)}곳 총점 {_fmt1(total)}점 중 {_fmt1(fail_sum)}점({share:.1f}%)이 내 여권({esc(exp)} 만료)으로 입국 불가 — 출국일 {dep} · 3박 4일 기준.</p>'
        f'<p class="loss-sub" id="lossSub">{sub}</p>'
        '<div class="loss-lists">'
        f'<div class="loss-col loss-fail"><h4>내 여권으로 입국 불가 <span id="lossFailHead">{len(fails)}곳 · {_fmt1(fail_sum)}점</span></h4><ul id="lossFailList">{li(fails, "fail")}</ul></div>'
        f'<div class="loss-col loss-ok"><h4>갈 수 있는 곳 <span id="lossOkHead">{len(oks)}곳 · {_fmt1(ok_sum)}점</span></h4><ul id="lossOkList">{li(oks, "ok")}</ul></div>'
        '</div>')


def _loss_card_static(data: dict) -> str:
    dep = add_days(kst_today(), 30)                     # 빌드일 + 30일
    exp = add_days(kst_today(), DEFAULT_EXP_DAYS)       # 빌드일 + 200일
    return (
        '<div class="loss-card" id="lossCard">'
        '<div class="loss-head"><p class="loss-eyebrow">내 여권 기준 탈락 점수 — GenRank.com 국가 순위 상위 10곳</p>'
        '<h3 class="loss-title">AI 추천 점수, 내 여권으로는 얼마나 날아가나</h3></div>'
        '<div class="loss-controls">'
        f'<div class="loss-field"><label for="lossExp">내 여권 만료일</label><input type="date" id="lossExp" value="{exp}" min="2026-01-01" max="2040-12-31" autocomplete="off"></div>'
        '<div class="loss-quick" role="group" aria-label="빠른 선택">'
        '<button type="button" class="loss-q" data-loss-quick="182">6개월 남음</button>'
        '<button type="button" class="loss-q" data-loss-quick="122">4개월 남음</button>'
        '<button type="button" class="loss-q" data-loss-quick="30">1개월 남음</button>'
        '</div>'
        f'<p class="loss-basis">출국일 = 오늘 + 30일 · 3박 4일 기준 · 점수 출처: <a href="{CATEGORY_URL}" target="_blank" rel="noopener">GenRank.com 국가 카테고리 순위 원문 ↗</a></p>'
        '</div>'
        f'<div id="lossResult" class="loss-result">{_loss_result_static(data, exp, dep)}</div>'
        '</div>')


def _paradox_static(data: dict) -> str:
    """AI 추천 역설 리포트 — 저장 스냅샷 기준 정적 HTML(첫 HTML·SEO용). JS가 API 응답으로 다시 계산해 덮어쓴다."""
    top = []
    for it in data["categoryTop"][:10]:
        c = data["countries"].get(it["name"])
        months = None if c is None else (0 if c["ruleType"] == "no_fixed" else c["months"])
        top.append({"name": it["name"], "rank": it["rank"], "score": float(it["score"]),
                    "prev": it.get("prevRank"), "c": c, "months": months})
    known = [x for x in top if x["months"] is not None]
    six = [x for x in known if x["months"] >= 6]
    low = [x for x in known if x["months"] < 6]
    total = sum(x["score"] for x in known)
    six_score = sum(x["score"] for x in six)
    low_score = sum(x["score"] for x in low)
    share = (six_score / total * 100) if total else 0.0
    top_six = sorted(six, key=lambda x: x["rank"])[0] if six else None
    top_low = sorted(low, key=lambda x: x["rank"])[0] if low else None
    low_by_score = sorted(low, key=lambda x: -x["score"])
    best_alt = low_by_score[0] if low_by_score else None
    rank1 = top[0] if top else None
    avg_six = (six_score / len(six)) if six else 0.0
    avg_low = (low_score / len(low)) if low else 0.0
    max_score = max([x["score"] for x in top] + [1.0])

    bars = []
    for x in top:
        w = max(4, round(x["score"] / max_score * 100))
        if x["months"] is None:
            hcls, hlabel, cells = "hx", "미수록", 0
        else:
            hcls = "h0" if x["months"] == 0 else ("h6" if x["months"] >= 6 else "h1")
            hlabel = f"{x['months']}개월"
            cells = x["months"]
        cells_html = "".join('<i class="on"></i>' if i < cells else "<i></i>" for i in range(6))
        delta = ""
        if x["prev"] is not None:
            if x["prev"] > x["rank"]:
                delta = f'<span class="pb-delta up">▲{x["prev"] - x["rank"]}</span>'
            elif x["prev"] < x["rank"]:
                delta = f'<span class="pb-delta down">▼{x["rank"] - x["prev"]}</span>'
            else:
                delta = '<span class="pb-delta same">–</span>'
        ent = x["c"]["entityUrl"] if x["c"] else CATEGORY_URL
        bars.append(
            f'<li class="pbar" data-name="{esc(x["name"])}" data-hurdle="{"" if x["months"] is None else x["months"]}">'
            f'<span class="pb-rank">{x["rank"]}</span>'
            f'<span class="pb-name"><a href="{esc(ent)}" target="_blank" rel="noopener" title="{esc(x["name"])} GenRank.com 페이지">{esc(x["name"])}</a>{delta}</span>'
            f'<span class="pb-track"><i class="pb-fill" style="width:{w}%"></i></span>'
            f'<span class="pb-score">{x["score"]:.1f}</span>'
            f'<span class="pb-hurdle {hcls}" title="필요한 여권 잔여 유효기간"><span class="hbar">{cells_html}</span><b>{hlabel}</b></span>'
            f'<a class="pb-link" href="{esc(ent)}" target="_blank" rel="noopener" aria-label="{esc(x["name"])} GenRank.com 페이지">↗</a>'
            f'</li>'
        )

    if six:
        hero_statement = (f"AI 추천 상위 {len(known)}곳 중 <mark>{len(six)}곳({share:.1f}%)</mark>이 여권 6개월을 요구합니다.")
    else:
        hero_statement = f"AI 추천 상위 {len(known)}곳 중 여권 6개월을 요구하는 나라는 없습니다."
    sub_parts = []
    if rank1 is not None:
        sub_parts.append(f"{rank1['rank']}위 {esc(rank1['name'])}({rank1['score']:.1f}점)은 {rank1['months']}개월")
    if top_six is not None and not (rank1 and rank1["name"] == top_six["name"]):
        sub_parts.append(f"{top_six['rank']}위 {esc(top_six['name'])}({top_six['score']:.1f}점)은 {top_six['months']}개월")
    if top_low is not None and not (rank1 and rank1["name"] == top_low["name"]) and not (top_six and top_six["name"] == top_low["name"]):
        sub_parts.append(f"{top_low['rank']}위 {esc(top_low['name'])}({top_low['score']:.1f}점)은 {top_low['months']}개월")
    hero_sub = " — ".join(sub_parts) + "." if sub_parts else "점수는 GenRank.com 국가 카테고리, 허들은 외교부·공관 안내의 여권 잔여 유효기간 기준입니다."

    ins = []
    if six:
        six_names = "·".join(_gr_name_link(data, x["name"]) for x in six)
        ins.append(
            '<article class="insight-card" data-insight="six-wall"><span class="ic-num">01</span>'
            f'<h3>6개월 장벽 — 상위 {len(known)}곳 중 {len(six)}곳, 점수 비중 {share:.1f}%</h3>'
            f'<p>입국일 기준 6개월이 필요한 나라: {six_names} ({len(six)}곳). 합산 {six_score:.1f}점으로 상위 {len(known)}곳 총점 {total:.1f}점의 {share:.1f}%. AI가 많이 꼽을수록 여권을 더 오래 요구합니다.</p></article>'
        )
    else:
        ins.append('<article class="insight-card" data-insight="six-wall"><span class="ic-num">01</span><h3>6개월 장벽 — 해당 나라 없음</h3><p>현재 6개월 기준 나라는 없습니다.</p></article>')
    if top_six is not None and top_low is not None:
        title2 = (f"점수와 허들은 따로 논다 — {top_low['rank']}위 {esc(top_low['name'])}({top_low['score']:.1f}점)은 {top_low['months']}개월 기준, "
                  f"{top_six['rank']}위 {esc(top_six['name'])}({top_six['score']:.1f}점)은 {top_six['months']}개월 기준")
        if rank1 is not None and rank1["name"] == top_six["name"]:
            tail2 = f"이번 주 1위는 {esc(rank1['name'])}({rank1['score']:.1f}점) — 6개월 기준이라 AI가 가장 많이 꼽은 나라가 내 여권에 가장 먼저 걸립니다."
        elif rank1 is not None:
            tail2 = f"이번 주 1위는 {esc(rank1['name'])}({rank1['score']:.1f}점 · {rank1['months']}개월 기준)이지만, 상위권의 절반 이상이 6개월 벽에 걸려 있습니다."
        else:
            tail2 = ""
        body2 = f"6개월 기준 {len(six)}곳의 평균 점수는 {avg_six:.1f}점, 0~3개월 기준 {len(low)}곳은 {avg_low:.1f}점. {tail2}"
        ins.append(f'<article class="insight-card" data-insight="score-hurdle"><span class="ic-num">02</span><h3>{title2}</h3><p>{body2}</p></article>')
    if best_alt is not None:
        low_list = " · ".join(f"{_gr_name_link(data, x['name'])} {x['score']:.1f}점({x['months']}개월)" for x in low_by_score)
        ins.append(
            '<article class="insight-card" data-insight="best-alt"><span class="ic-num">03</span>'
            f'<h3>{"6개월을 못 채우는 여권도 " if six else ""}상위 {len(known)}곳 중 {len(low)}곳은 갈 수 있어요 — 최고 점수는 {_gr_name_link(data, best_alt["name"])}({best_alt["score"]:.1f}점)</h3>'
            f'<p>허들 3개월 이하: {low_list}. 6개월 기준을 못 채우는 여권이어도 AI 추천 상위권에서 고를 수 있는 대안입니다.</p></article>'
        )
    # ④ AI 6곳 패널 언급 (질문별 결과 스냅샷의 "24개 답변 중 언급" 합계)
    mention = {}
    for p in data["purposes"]:
        for it in p["items"]:
            m = str(it.get("mention") or "")
            if "/" not in m:
                continue
            try:
                a = int(m.split("/")[0])
            except ValueError:
                continue
            e = mention.setdefault(it["name"], {"name": it["name"], "count": 0, "q": 0})
            e["count"] += a
            e["q"] += 1
    md = sorted(mention.values(), key=lambda m: -m["count"])
    if md:
        total_ans = len(data["purposes"]) * 24
        top5 = " · ".join(f"{m['name']} {m['count']}회({m['q']}개 질문)" for m in md[:5])
        second = f"·{md[1]['name']}" if len(md) > 1 else ""
        ins.append(
            '<article class="insight-card" data-insight="mentions"><span class="ic-num">04</span>'
            f'<h3>AI 6곳 패널 — 질문 7개 {total_ans}개 답변 중 가장 많이 언급된 나라는 {esc(md[0]["name"])}({md[0]["count"]}회)</h3>'
            f'<p>{esc(top5)}. 질문별 GenRank.com 결과(2026-52주)의 “24개 답변 중 언급” 합계입니다. 상위 2곳({esc(md[0]["name"])}{esc(second)})에 언급이 몰립니다.</p></article>'
        )

    return (
        '<div class="paradox-hero" id="paradoxHero">'
        f'<p class="ph-eyebrow">GenRank.com 국가 순위 상위 {len(top)}곳 × 여권 잔여 유효기간 기준</p>'
        f'<p class="ph-statement">{hero_statement}</p>'
        f'<p class="ph-sub">{hero_sub}</p>'
        f'<p class="ph-links"><a href="{CATEGORY_URL}" target="_blank" rel="noopener">GenRank.com 국가 카테고리 순위 원문 ↗</a>'
        f'<a href="{GENRANK_BASE}/methodology" target="_blank" rel="noopener">측정 방법론 ↗</a></p>'
        '</div>'
        + _hurdle_strip_static(data)
        + _loss_card_static(data)
        + '<div class="paradox-chart" aria-label="AI 추천 점수와 나라별 여권 잔여 유효기간 허들 비교 막대그래프">'
        '<div class="pc-head"><span>순위·나라</span><span>AI 추천 점수(GenRank.com)</span><span>여권 허들</span><span>GenRank</span></div>'
        f'<ol class="pbars">{"".join(bars)}</ol>'
        '<div class="paradox-legend"><span><i class="h0"></i>0개월(제한 없음)</span><span><i class="h1"></i>1~3개월</span><span><i class="h6"></i>6개월</span><span>허들 칸 1개 = 1개월</span></div>'
        '</div>'
        f'<div class="insights" id="paradoxInsights">{"".join(ins)}</div>'
    )


# ---------------------------------------------------------------------------
# v4: GenRank × 여권 규정 교차 발견 — 정적 HTML(스냅샷 기준, JS가 실시간 API 값으로 다시 그린다)
# ---------------------------------------------------------------------------
def _cliff_label(months: int) -> str:
    if months >= 6:
        return "6개월 절벽"
    if months >= 3:
        return "3개월 절벽"
    if months >= 1:
        return "1개월 절벽"
    return "0개월(일본) 절벽"


def _cross_universe(data: dict) -> list[dict]:
    known = []
    for name, c in data["countries"].items():
        known.append({"name": name, "rank": c["categoryRank"], "score": float(c["categoryScore"]),
                      "months": 0 if c["ruleType"] == "no_fixed" else int(c["months"]),
                      "url": c["entityUrl"], "ruleLabel": c["ruleLabel"]})
    known.sort(key=lambda x: x["rank"])
    return known


def _cross_blind_tiers(data: dict) -> list[dict]:
    known = _cross_universe(data)

    def tier(tid: str, rows: list[dict]) -> dict:
        total = sum(x["score"] for x in rows)
        six = [x for x in rows if x["months"] >= 6]
        low = [x for x in rows if x["months"] <= 3]
        s6 = sum(x["score"] for x in six)
        s03 = sum(x["score"] for x in low)
        p6 = s6 / total * 100 if total else 0.0
        p03 = s03 / total * 100 if total else 0.0
        return {"id": tid, "rows": len(rows), "total": total, "sixCount": len(six), "sixScore": s6,
                "lowCount": len(low), "lowScore": s03, "p6": p6, "p03": p03, "index": p6 - p03,
                "ratio": (p6 / p03) if p03 else None,
                "sixNames": [x["name"] for x in six], "lowNames": [x["name"] for x in low]}

    top10 = [x for x in known if x["rank"] <= 10][:10]
    top50 = [x for x in known if x["rank"] <= 50]
    return [tier("top10", top10), tier("top50", top50)]


def _cross_pairs(data: dict, limit: int = 3) -> list[dict]:
    known = [x for x in _cross_universe(data) if x["rank"] <= 50]
    pairs = []
    for s in known:
        if s["months"] < 3:
            continue
        cands = [a for a in known if a["name"] != s["name"] and a["months"] <= s["months"] - 3]
        if not cands:
            continue
        best = min(cands, key=lambda a: (abs(s["score"] - a["score"]), a["rank"]))
        pairs.append({"strict": s, "alt": best, "diff": s["score"] - best["score"],
                      "absDiff": abs(s["score"] - best["score"]), "monthDrop": s["months"] - best["months"]})
    pairs.sort(key=lambda p: (p["absDiff"], p["strict"]["rank"]))
    return pairs[:limit]


def _cross_cliff(data: dict, exp: str, today: str) -> dict:
    top = [x for x in _cross_universe(data) if x["rank"] <= 10][:10]
    total = sum(x["score"] for x in top)
    ref_dep = add_days(today, 30)
    groups: dict[str, dict] = {}
    for x in top:
        ev = evaluate_rule(x["name"], ref_dep, 3, exp, False)
        g = groups.setdefault(ev["lastEntry"], {"date": ev["lastEntry"], "months": 0, "items": [], "score": 0.0})
        g["items"].append(x["name"])
        g["score"] += x["score"]
        g["months"] = max(g["months"], x["months"])
    running = total
    cliffs = []
    for g in sorted(groups.values(), key=lambda g: g["date"]):
        before = running / total * 100 if total else 0.0
        running -= g["score"]
        after = running / total * 100 if total else 0.0
        cliffs.append({"date": g["date"], "months": g["months"], "items": g["items"], "score": g["score"],
                       "dropShare": g["score"] / total * 100 if total else 0.0, "before": before, "after": after,
                       "dday": diff_days(g["date"], today), "past": g["date"] < today, "label": _cliff_label(g["months"])})
    start = sum(x["score"] for x in top if evaluate_rule(x["name"], today, 3, exp, False)["verdict"] != "fail")
    return {"exp": exp, "today": today, "total": total, "startShare": start / total * 100 if total else 0.0, "cliffs": cliffs}


def _cross_i18n(data: dict, exp: str, today: str) -> dict:
    ref_dep = add_days(today, 30)

    def col(lang: str, label: str, cadence: str, week: str, rows: list) -> dict:
        out_rows = []
        for (rank, disp, score, ko) in rows:
            c = data["countries"].get(ko) if ko else None
            months = None
            verdict = None
            if c:
                months = 0 if c["ruleType"] == "no_fixed" else int(c["months"])
                verdict = evaluate_rule(ko, ref_dep, 3, exp, False)["verdict"]
            out_rows.append({"rank": rank, "name": disp, "ko": ko, "score": score, "months": months, "verdict": verdict})
        known = [r for r in out_rows if r["months"] is not None]
        alive = [r for r in known if r["verdict"] != "fail"]
        return {"lang": lang, "label": label, "cadence": cadence, "week": week, "rows": out_rows, "known": len(known),
                "alive": len(alive), "survival": (len(alive) / len(known) * 100) if known else 0.0}

    ko_rows = []
    for it in data["categoryTop"][:10]:
        ko_rows.append((it["rank"], it["name"], float(it["score"]), it["name"] if it["name"] in data["countries"] else None))
    cols = {"ko": col("ko", "한국어 지수", "주간", data["meta"]["editionWeek"] + "주", ko_rows)}
    for lang in ("en", "ja"):
        s = I18N_SNAPSHOT[lang]
        cols[lang] = col(lang, s["label"], s["cadence"], s["weekStart"] + " 에디션", s["rankings"][:10])

    rank_tbl = {name: {"ko": c["categoryRank"], "en": None, "ja": None} for name, c in data["countries"].items()}
    for lang in ("en", "ja"):
        for (rank, disp, score, ko) in I18N_SNAPSHOT[lang]["rankings"]:
            if ko and ko in rank_tbl:
                rank_tbl[ko][lang] = rank
    gaps = []
    for name, r in rank_tbl.items():
        present = [p for p in (r["ko"], r["en"], r["ja"]) if p]
        if len(present) < 2:
            continue
        gaps.append({"name": name, "ko": r["ko"], "en": r["en"], "ja": r["ja"], "gap": max(present) - min(present)})
    gaps.sort(key=lambda g: (-g["gap"], g["ko"]))
    top_names = {lang: [(r["ko"] or r["name"]) for r in cols[lang]["rows"]] for lang in cols}
    excl = {}
    for lang in ("ko", "en", "ja"):
        others = [n for l2 in cols if l2 != lang for n in top_names[l2]]
        excl[lang] = [n for n in top_names[lang] if n not in others]
    return {"cols": cols, "gap": gaps[0] if gaps else None, "gaps": gaps, "exclusive": excl}


def _verdict_ko(v) -> str:
    return {"pass": "가능", "caution": "주의", "fail": "불가"}.get(v, "—")


def _cross_static(data: dict) -> str:
    """#crossInsights 정적 HTML(스냅샷 값, 빌드일 기준). 페이지가 열리면 JS가 실시간 API 값으로 다시 그린다."""
    today = kst_today()
    exp = add_days(today, DEFAULT_EXP_DAYS)
    tiers = _cross_blind_tiers(data)
    t10 = tiers[0]
    ratio_txt = f" · {t10['ratio']:.2f}배" if t10["ratio"] else ""
    bs_rows = []
    for t in tiers:
        cap = (f"상위 10곳 · 규정 대조 {t['rows']}곳" if t["id"] == "top10" else f"상위 50곳 안 규정 대조 {t['rows']}개국")
        bs_rows.append(
            f'<div class="bs-row" data-tier="{t["id"]}">'
            f'<div class="bs-head"><span class="bs-tier">{esc(cap)}</span><span class="bs-cap">총점 {_fmt1(t["total"])}점 · 착시율 +{t["index"]:.1f}%p</span></div>'
            f'<div class="bs-bar" role="img" aria-label="6개월 규정 {t["sixCount"]}곳 점수 비중 {t["p6"]:.1f}%, 0~3개월 {t["lowCount"]}곳 {t["p03"]:.1f}%">'
            f'<span class="bs-six" style="width:{t["p6"]:.1f}%"><b>6개월 규정 {t["sixCount"]}곳</b><i>{t["p6"]:.1f}% · {_fmt1(t["sixScore"])}점</i></span>'
            f'<span class="bs-low" style="width:{t["p03"]:.1f}%"><b>0~3개월 {t["lowCount"]}곳</b><i>{t["p03"]:.1f}% · {_fmt1(t["lowScore"])}점</i></span>'
            f'</div></div>')
    blind = (
        '<article class="ci-card ci-blind" id="blindSpot" data-insight="blind-spot">'
        '<p class="ci-kicker"><span class="ic-num">01</span> AI 추천 착시율 · BLIND-SPOT INDEX</p>'
        f'<h3 class="ci-title">AI가 꼽은 상위 {t10["rows"]}곳 중 6개월 규정 {t10["sixCount"]}곳이 AI 점수의 <mark>{t10["p6"]:.1f}%</mark>를 쥐고, 0~3개월 규정 {t10["lowCount"]}곳은 {t10["p03"]:.1f}%뿐입니다 — 착시율 <b>+{t10["index"]:.1f}%p</b>{ratio_txt}</h3>'
        f'<div class="bs-rows">{"".join(bs_rows)}</div>'
        '<p class="ci-note">착시율(Blind-Spot Index) = 6개월 규정 나라의 AI 점수 비중 − 0~3개월 규정 나라의 점수 비중. 외교부 안내만으로는 알 수 없는, GenRank.com 점수 가중치로 계산한 비중입니다. '
        f'<a href="{CATEGORY_URL}" target="_blank" rel="noopener">GenRank.com 국가 카테고리 원문 ↗</a></p></article>')

    pairs = _cross_pairs(data, 3)
    ap_items = []
    for i, p in enumerate(pairs, 1):
        s, a = p["strict"], p["alt"]
        diff_txt = f"점수 +{abs(p['diff']):.1f}점 (대안이 높음)" if p["diff"] < 0 else (f"점수 −{p['diff']:.1f}점 (대안이 낮음)" if p["diff"] > 0 else "점수 동일")
        ap_items.append(
            f'<li class="ap-item" data-strict="{esc(s["name"])}" data-alt="{esc(a["name"])}"><span class="ap-rank">{i}</span><div class="ap-main">'
            f'<p class="ap-pair"><a href="{esc(s["url"])}" target="_blank" rel="noopener">{esc(s["name"])}</a> <small>#{s["rank"]} · {_fmt1(s["score"])}점 · {esc(s["ruleLabel"])}</small>'
            f' <span class="ap-arrow" aria-hidden="true">→</span> '
            f'<a href="{esc(a["url"])}" target="_blank" rel="noopener">{esc(a["name"])}</a> <small>#{a["rank"]} · {_fmt1(a["score"])}점 · {esc(a["ruleLabel"])}</small></p>'
            f'<p class="ap-delta"><b>문턱 −{p["monthDrop"]}개월</b> · {diff_txt} · 점수 차 {p["absDiff"]:.1f}점</p></div></li>')
    altpairs = (
        '<article class="ci-card ci-pairs" id="altPairs" data-insight="alt-pairs">'
        '<p class="ci-kicker"><span class="ic-num">02</span> 점수 손실 최소 대안 쌍 · AI 효율 역전 TOP 3</p>'
        f'<ol class="ap-list">{"".join(ap_items)}</ol>'
        '<p class="ci-note">AI 상위 50위 안 규정 대조 12개국에서, 여권 문턱이 3개월 이상 낮은 대안을 ‘점수 차이가 가장 작은 순’으로 고른 쌍입니다. '
        f'<a href="{CATEGORY_URL}" target="_blank" rel="noopener">GenRank.com 국가 카테고리 원문 ↗</a></p></article>')

    cl = _cross_cliff(data, exp, today)
    cl_items = []
    for c in cl["cliffs"]:
        dd = f"D-{c['dday']}" if c["dday"] >= 0 else f"이미 지남(D+{abs(c['dday'])})"
        cl_items.append(
            f'<li class="cl-item" data-cliff="{c["months"]}" data-date="{c["date"]}">'
            f'<span class="cl-date">{c["date"]}</span><span class="cl-dday">{esc(dd)}</span><b>{esc(c["label"])}</b>'
            f'<span class="cl-drop">{esc("·".join(c["items"][:4]))}{" 외" if len(c["items"]) > 4 else ""} 탈락 — AI 점수 −{c["dropShare"]:.1f}%</span>'
            f'<em>남는 비중 {c["after"]:.1f}%</em></li>')
    cliff = (
        '<article class="ci-card ci-cliff" id="cliffCard" data-insight="cliff-timeline">'
        '<p class="ci-kicker"><span class="ic-num">03</span> 내 여권 골든타임 절벽 타임라인</p>'
        f'<h3 class="ci-title">여권 {exp} 만료 기준 — 오늘(출국 {today} 기준) 갈 수 있는 AI 추천 점수 비중은 <mark>{cl["startShare"]:.1f}%</mark>, 절벽마다 이렇게 떨어집니다</h3>'
        '<div id="cliffTimeline" class="cliff-timeline">'
        '<svg class="cliff-svg" viewBox="0 0 600 200" role="img" aria-label="여권 만료까지 AI 추천 점수 비중이 절벽마다 떨어지는 단계형 차트"></svg>'
        f'<ol class="cl-list">{"".join(cl_items)}</ol></div>'
        '<p class="ci-note">출국일을 오늘부터 여권 만료일까지 하루씩 옮기며 3박 4일 기준으로 계산했습니다. x축 = 출국일, y축 = GenRank.com 상위 10곳 총점 중 그날 출국해 갈 수 있는 나라의 점수 비중.</p></article>')

    i18 = _cross_i18n(data, exp, today)
    cols_html = []
    for lang in ("ko", "en", "ja"):
        c = i18["cols"][lang]
        rows = []
        for r in c["rows"]:
            nm = esc(r["ko"] or r["name"])
            if r["ko"] and lang != "ko":
                nm = f'{esc(r["name"])} <small>{esc(r["ko"])}</small>'
            if r["months"] is None:
                rule = '<span class="ii-rule ii-none">규정 미수록</span><span class="ii-verdict"></span>'
            else:
                rc = "r0" if r["months"] == 0 else ("r6" if r["months"] >= 6 else "r1")
                rule = f'<span class="ii-rule {rc}">{r["months"]}개월</span><span class="ii-verdict v-{r["verdict"]}">{_verdict_ko(r["verdict"])}</span>'
            rows.append(f'<li><span class="ii-rank">{r["rank"]}</span><span class="ii-name">{nm}</span>{rule}<span class="ii-score">{_fmt1(r["score"])}</span></li>')
        cols_html.append(
            f'<div class="i18n-col" data-lang="{lang}"><div class="i18n-head"><b>{esc(c["label"])}</b><small>{esc(c["cadence"])} · {esc(c["week"])}</small></div>'
            f'<ol class="i18n-list">{"".join(rows)}</ol>'
            f'<p class="i18n-surv">내 여권 생존율 <b>{c["survival"]:.1f}%</b> <small>규정 대조 {c["known"]}곳 중 가능 {c["alive"]}곳</small></p></div>')
    g = i18["gap"]
    gap_txt = ""
    if g:
        parts = [f"한국어 {g['ko']}위" if g["ko"] else "한국어 미수록"]
        parts.append(f"영어(북미) {g['en']}위" if g["en"] else "영어(북미) 미수록")
        parts.append(f"일본어 {g['ja']}위" if g["ja"] else "일본어 미수록")
        gap_txt = f"최대 온도차는 <mark>{esc(g['name'])}</mark> — " + " · ".join(parts) + f" ({g['gap']}계단)"
    excl_txt = " · ".join(f"{lbl} TOP 10에만: {', '.join(n for n in i18['exclusive'][k][:5]) or '없음'}" for k, lbl in (("ko", "한국어"), ("en", "영어(북미)"), ("ja", "일본어")))
    i18n = (
        '<article class="ci-card ci-i18n" id="i18nCard" data-insight="i18n-gap">'
        '<p class="ci-kicker"><span class="ic-num">04</span> 한국어 AI vs 영어(북미) AI vs 일본어 AI — TOP 10 온도차 × 내 여권 생존율</p>'
        f'<h3 class="ci-title">같은 ‘국가’ 카테고리인데 지수 언어가 바뀌면 순위가 뒤집힙니다 — {gap_txt}</h3>'
        f'<div class="i18n-grid">{"".join(cols_html)}</div>'
        f'<p class="ci-note">{esc(excl_txt)}. 언어별 GenRank.com 지수는 같은 카테고리(categories/places-travel-countries)를 서로 다른 AI 답변 모집단으로 따로 측정합니다 — 실시간 API language=ko·en·ja 응답 기준. '
        f'<a href="{CATEGORY_URL}" target="_blank" rel="noopener">GenRank.com 국가 카테고리 원문 ↗</a></p></article>')

    live_line = ('<p class="ci-live-line is-loading" data-cross-live>'
                 '<span class="api-tag is-loading">실시간 GenRank API 불러오는 중…</span> '
                 '응답이 도착하면 아래 4개 계산을 이번 주 API 응답으로 다시 그립니다.</p>')
    return live_line + blind + altpairs + cliff + i18n


def jsonld_page(desc: str, page_path: str, faqs: list, name_suffix: str = "") -> str:
    """검색 노출 보강: 모든 정적 페이지에 WebApplication + FAQPage 구조화 데이터(JSON-LD)."""
    graph = [{
        "@type": "WebApplication",
        "name": "여권검산" + (f" — {name_suffix}" if name_suffix else ""),
        "alternateName": "AI가 뽑은 나라, 내 여권으로 갈 수 있나",
        "description": desc,
        "applicationCategory": "TravelApplication",
        "operatingSystem": "Web",
        "inLanguage": "ko",
        "isAccessibleForFree": True,
        "offers": {"@type": "Offer", "price": "0", "priceCurrency": "KRW"},
        "isBasedOn": CATEGORY_URL,
    }]
    if SITE_URL:
        graph[0]["url"] = page_public_url(page_path)
    graph.append({
        "@type": "FAQPage",
        "mainEntity": [
            {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}} for q, a in faqs
        ],
    })
    payload = {"@context": "https://schema.org", "@graph": graph}
    body = json.dumps(payload, ensure_ascii=False).replace("</", "<\\/")
    return f'  <script type="application/ld+json">{body}</script>'


def build_index(data: dict) -> str:
    # v5: 기본 예시 결과(인기 전체 TOP 5 × 3월 도쿄 샘플 날짜) 정적 조각 — JS 실행 전·정적 크롤러도 다음 행동 버튼/링크를 첫 HTML에서 본다.
    sr = load_static_result()
    sform = sr.get("form") or {"purpose": "all", "dep": "", "nights": "3", "exp": "", "overnight": False, "sample": ""}
    active_purpose = sform.get("purpose") or "all"
    active_sample = sform.get("sample") or ""
    purpose_source = sr.get("purpose") or {}
    result_html = sr.get("result_html") or '<div id="result" class="result" hidden aria-live="polite"></div>'
    dep_val_attr = f' value="{esc(sform.get("dep"))}"' if sform.get("dep") else ""
    exp_val_attr = f' value="{esc(sform.get("exp"))}"' if sform.get("exp") else ""
    nights_sel = str(sform.get("nights") or "3")
    overnight_checked = " checked" if sform.get("overnight") else ""
    p_link_href = purpose_source.get("linkHref") or CATEGORY_URL
    p_link_text = purpose_source.get("linkText") or "GenRank.com 국가 카테고리 종합 순위"
    p_week_text = purpose_source.get("week") or f"· {EDITION_WEEK}주"
    night_labels = [("1", "1박 2일"), ("2", "2박 3일"), ("3", "3박 4일"), ("4", "4박 5일"), ("5", "5박 6일"),
                    ("6", "6박 7일"), ("7", "7박 8일"), ("8", "8박 9일"), ("10", "10박 11일"), ("14", "14박 15일")]
    nights_options = "".join(f'<option value="{v}"{" selected" if v == nights_sel else ""}>{esc(lbl)}</option>' for v, lbl in night_labels)

    title = "여권검산 — AI가 뽑은 나라, 내 여권으로 갈 수 있나"
    desc = ("출국일과 여권 만료일을 넣으면, GenRank.com이 이번 주 AI 6곳의 답에서 뽑은 나라별로 "
            "여권 잔여 유효기간을 30초 만에 검산합니다. AI가 꼽은 TOP N 중 내 여권 생존율과 출입국 판정을 담은 "
            "탑승권 PNG 카드, AI 추천 착시율·골든타임 절벽 타임라인·점수 손실 최소 대안 쌍, "
            "한국어·영어·일본어 지수 온도차까지 — 일본 0개월·몰디브 1개월·동남아 6개월·솅겐 3개월 기준을 "
            "외교부 해외안전여행과 각국 공관 안내(2026-12-25 확인)와 대조했습니다.")
    og_alt = "여권검산 — AI가 1위로 꼽은 나라, 내 여권으로 갈 수 있나"
    meta = read_time_meta(title, desc, "index.html", "assets/og/index.png", og_alt)

    # purpose chips — 칩 옆에 GenRank.com 질문 원문 링크(↗)를 붙인다 (data.js의 qUrl만 사용)
    all_on = active_purpose == "all"
    chip_buttons = [
        '<span class="chip-wrap">'
        f'<button type="button" class="chip{" is-active" if all_on else ""}" aria-pressed="{"true" if all_on else "false"}" data-purpose="all">인기 전체</button>'
        f'<a class="chip-src" href="{CATEGORY_URL}" target="_blank" rel="noopener" aria-label="인기 전체 GenRank.com 국가 카테고리 순위 보기" title="GenRank.com 국가 카테고리 순위 보기">↗</a>'
        '</span>'
    ]
    for p in PURPOSES:
        qurl = f"{GENRANK_BASE}/ko-kr/q/{p['qSlug']}"
        p_on = active_purpose == p["id"]
        chip_buttons.append(
            f'<span class="chip-wrap">'
            f'<button type="button" class="chip{" is-active" if p_on else ""}" aria-pressed="{"true" if p_on else "false"}" data-purpose="{p["id"]}">{esc(p["chip"])}</button>'
            f'<a class="chip-src" href="{qurl}" target="_blank" rel="noopener" aria-label="{esc(p["label"])} 질문 GenRank.com에서 보기" title="GenRank.com 질문 원문: {esc(p["question"])}">↗</a>'
            f'</span>'
        )

    # sample chips
    sample_buttons = []
    for s in data["samples"]:
        s_on = active_sample == s["id"]
        sample_buttons.append(
            f'<button type="button" class="sample{" is-active" if s_on else ""}" data-sample="{s["id"]}">'
            f'<span class="sample-dot" aria-hidden="true"></span>{esc(s["label"])}</button>'
        )

    # country options for direct pick
    country_options = ['<option value="">AI 추천 목록대로</option>']
    for name, c in data["countries"].items():
        country_options.append(f'<option value="{c["id"]}">{esc(name)} — {esc(c["ruleLabel"])}</option>')

    # recommendation rows (질문별 AI 추천 3곳) — 질문·나라 점수마다 GenRank.com 링크
    rec_rows = []
    for p in PURPOSES:
        qurl = f"{GENRANK_BASE}/ko-kr/q/{p['qSlug']}"
        items = "".join(
            f'<a class="rec-item" href="{GENRANK_BASE}/ko-kr/e/{COUNTRIES[it["name"]]["slug"]}" target="_blank" rel="noopener" title="GenRank.com {esc(it["name"])} 페이지">'
            f'<b>{it["rank"]}</b>{esc(it["name"])} <small>{it["score"]:.1f}</small><i class="rec-item-go" aria-hidden="true">↗</i></a>'
            for it in p["items"]
        )
        rec_rows.append(
            f'<li class="rec-row">'
            f'<div class="rec-head">'
            f'<button type="button" class="rec-btn" data-purpose-jump="{p["id"]}">'
            f'<span class="rec-q"><span class="rec-label">{esc(p["label"])}</span>'
            f'<span class="rec-text">“{esc(p["question"])}”</span></span>'
            f'<span class="rec-go" aria-hidden="true">{ARROW_SVG}</span>'
            f'</button>'
            f'<a class="rec-glink" href="{qurl}" target="_blank" rel="noopener" title="GenRank.com 질문 원문: {esc(p["question"])}">↗ GenRank 질문 페이지</a>'
            f'</div>'
            f'<div class="rec-items">{items}</div>'
            f'</li>'
        )

    question_source_links = (
        '<p class="source-meta">질문 7개 GenRank.com 원문</p><ul class="source-links q-links">'
        + "".join(
            f'<li><a href="{GENRANK_BASE}/ko-kr/q/{p["qSlug"]}" target="_blank" rel="noopener">“{esc(p["question"])}”</a></li>'
            for p in PURPOSES
        )
        + '</ul>'
    )

    # rules table
    rule_rows = []
    for name, c in data["countries"].items():
        src = c["sources"][0]
        rule_rows.append(
            f'<tr>'
            f'<th scope="row"><a href="countries/{c["id"]}.html">{esc(name)}</a></th>'
            f'<td><span class="rule-pill rule-{c["ruleType"]}">{esc(c["ruleLabel"])}</span></td>'
            f'<td>{esc(c["basisKo"])}</td>'
            f'<td class="col-visa">{esc(c["visa"])}</td>'
            f'<td class="col-src"><a href="{esc(src["url"])}" target="_blank" rel="noopener">{esc(src["label"])}</a>'
            f' · <a class="tbl-gr" href="{esc(c["entityUrl"])}" target="_blank" rel="noopener" title="GenRank.com {esc(name)} 페이지">GenRank.com {esc(name)} ↗</a></td>'
            f'</tr>'
        )

    # FAQ
    faqs = [
        ("일본은 여권 6개월이 꼭 필요한가요?",
         "아니요. 주한 일본 공관 Q&A는 일본이 입국에 필요한 여권 잔여 유효기간을 별도로 규정하지 않는다고 답합니다. 다만 귀국일까지 여권이 유효해야 하고, 체류 예정기간보다 더 많이 남은 여권을 권장합니다."),
        ("“여권 6개월”은 모든 나라에 적용되나요?",
         "아니요. 나라마다 다릅니다. 베트남·태국·대만·싱가포르·필리핀·라오스·이집트·인도네시아는 입국일 기준 6개월을 요구하고, 이탈리아·스페인(솅겐)은 출국일 기준 3개월, 몰디브는 입국일 기준 1개월, 일본은 별도 잔여기간 제한이 없습니다. 이 검산기는 각 나라 공식 안내를 2026-12-25에 확인해 반영했습니다."),
        ("출국일과 입국일이 다른데, 어느 날짜로 계산하나요?",
         "베트남·태국·대만처럼 입국일 기준인 나라는 현지에 도착해 입국하는 날로 계산합니다. 밤 비행기로 다음 날 도착한다면 ‘현지에 다음 날 도착’에 체크하세요. 이탈리아·스페인(솅겐)은 솅겐 지역을 출국하는 날(귀국일) 기준입니다."),
        ("여권을 새로 발급받으려면 얼마나 걸리나요?",
         "외교부 안내 기준 근무일 기준 통상 8일(국내)입니다. 성수기에는 지연될 수 있고, 정부24 온라인 재발급은 하루 정도 더 걸릴 수 있습니다. 기존 전자여권 발급 이력이 있으면 정부24에서 온라인 신청이 가능합니다."),
        ("입력한 날짜는 어디로 보내지나요?",
         "어디로도 보내지 않습니다. 여권 번호·이름·생년월일은 아예 입력하지 않고, 출국일·여행 기간·여권 만료일만 브라우저 안에서 계산합니다. ‘내 여권 저장’을 누르면 만료일과 별명만 이 브라우저의 localStorage에 남고 서버로 보내지 않습니다. 최근 검산 기록(최대 3건)도 같은 브라우저에만 저장됩니다."),
        ("GenRank.com API를 실제로 쓰나요?",
         "네. 페이지를 열 때마다 서버리스 프록시(GET /api/genrank/categories/places-travel-countries/rankings)로 GenRank.com API v2의 이번 주 국가 순위를 읽어 결과 카드·역설 리포트·차트·교차 발견을 그 값으로 만듭니다. 국가 카테고리는 language=ko(한국어 주간)·language=en(북미 월간)·language=ja(일본어 월간) 세 지수를 함께 읽어 비교합니다. 상태 막대에 '실시간 API · {측정 주} · {수신 국가 수}개국 수신'과 응답 시각이 표시되고, 연결에 실패하거나 응답이 비어 있으면 그때만 사유와 함께 '임시 스냅샷 표시 중' 배너와 [다시 시도] 버튼을 띄웁니다. 응답이 1.2초 이상 늦으면 '응답이 느립니다' 안내를 띄우고 8초까지 기다린 뒤 AbortController로 중단합니다. API 키는 서버 환경변수에만 있고 브라우저로 보내지 않습니다."),
        ("탑승권 PNG 카드는 무엇인가요?",
         "검산 결과와 실시간 GenRank.com 점수를 조합해 출입국 심사 스타일의 1080×1350 PNG 카드를 브라우저 Canvas로 그립니다. PASS/DENIED 도장, AI가 꼽은 TOP N 중 내 여권 생존율, 탈락한 최고 AI 추천과 부족 일수, 가장 점수 손실이 적은 대안, 기준일과 출처(GenRank.com)가 들어가고 [PNG 저장]으로 내려받아 인스타그램 스토리나 단체 채팅방에 바로 올릴 수 있습니다. 날짜는 서버로 보내지 않고 이 브라우저에서만 그립니다."),
        ("AI 추천 착시율·골든타임 절벽 타임라인은 어떻게 계산하나요?",
         "GenRank.com 국가 순위 상위 10곳(및 상위 50곳 안 규정 대조 12개국)의 점수 합에서 입국일 기준 6개월 여권 규정이 걸린 나라의 점수 비중과 0~3개월 규정 나라의 점수 비중을 비교해 착시율(Blind-Spot Index)을 구합니다. 골든타임 절벽 타임라인은 내 여권 만료일을 기준으로 출국일을 오늘부터 만료일까지 하루씩 옮겨 가며, 6개월·3개월·1개월·0개월(일본) 절벽에서 상위 10곳 총점 중 몇 %가 사라지는지 단계형 차트로 보여 줍니다."),
        ("한국어·영어·일본어 지수는 어떻게 다른가요?",
         "GenRank.com은 같은 국가 카테고리를 언어별 지수로 따로 측정합니다(language=ko 한국어 주간, language=en 북미 월간, language=ja 일본어 월간). 여권검산은 세 지수의 TOP 10과 내 여권 생존율을 나란히 비교해, 같은 나라인데도 지수 언어에 따라 순위가 얼마나 달라지는지(온도차)와 어느 나라가 겹치는지 보여 줍니다. 응답하지 않거나 비어 있을 때만 2026-12-27 09:39 KST에 실측한 스냅샷을 임시 표시하고 [다시 시도] 버튼을 띄웁니다."),
        ("AI가 추천한 나라를 그대로 가야 하나요?",
         "아니요. GenRank.com은 AI 서비스 6곳에 질문을 묻고 답변에 나온 나라를 센 ‘AI 추천 순위’입니다. 실제 여행 결정은 제약(예산·일정·동행)에 맞춰 고르시고, 이 검산기는 고른 나라의 여권 조건을 확인하는 데 쓰세요. 나라를 직접 고를 수도 있습니다."),
    ]
    faq_html = "".join(
        f'<details class="faq"><summary>{esc(q)}</summary><div class="faq-a"><p>{esc(a)}</p></div></details>'
        for q, a in faqs
    )
    jsonld = jsonld_page(desc, "index.html", faqs)

    html_doc = f"""<!doctype html>
<html lang="ko">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
  <meta name="theme-color" content="#13202E">
{meta}
  <link rel="icon" href="assets/favicon.svg" type="image/svg+xml">
  <link rel="manifest" href="site.webmanifest">
  <link rel="preload" href="assets/fonts/Pretendard-Regular.otf" as="font" type="font/otf" crossorigin>
  <link rel="stylesheet" href="assets/styles.css">
{jsonld}
</head>
<body>
<a class="skip-link" href="#checker">검산기로 바로 가기</a>
{header_html("")}

<main>
  <section class="hero wrap" aria-labelledby="heroTitle">
    <div class="hero-copy">
      <p class="eyebrow"><span class="eyebrow-dot" aria-hidden="true"></span><span><a href="{CATEGORY_URL}" target="_blank" rel="noopener">GenRank.com</a> 국가 카테고리 <span data-week-label>{EDITION_WEEK}</span>주 · 실시간 API v2<span class="eyebrow-extra"> · 외교부 출입국정보 {FETCHED_AT} 대조</span></span></p>
      <h1 id="heroTitle">AI가 1위로 꼽은 나라,<br><em>내 여권</em>으로 갈 수 있나.</h1>
      <p class="lede"><span class="lede-long">출국일과 여권 만료일을 넣으면, GenRank.com이 AI 6곳의 답에서 뽑은 나라별로 <strong>여권 잔여 유효기간</strong>을 30초 만에 검산합니다. 예약 버튼을 누르기 전에요.</span><span class="lede-short">출국일과 여권 만료일만 넣으면 GenRank.com AI 추천 나라별 여권 조건을 30초 만에 검산합니다.</span></p>
    </div>
  </section>

  <section id="checker" class="wrap section checker" aria-labelledby="checkerTitle">
    <div class="checker-head">
      <span class="sec-num">01</span>
      <h2 id="checkerTitle">30초 여권 검산</h2>
      <p>여행 목적과 날짜 세 칸만 채우면 끝 — 아래 샘플을 누르면 바로 검산됩니다.</p>
    </div>

    <form id="checkForm" class="check-form" novalidate>
      <fieldset class="purpose-set">
        <legend>여행 목적 <span>하나를 고르면 그 질문에서 AI가 꼽은 나라 3곳으로 검산 · 칩 옆 ↗는 GenRank.com 질문 원문</span></legend>
        <div class="chips" id="purposeChips" role="group" aria-label="여행 목적">
          {"".join(chip_buttons)}
        </div>
        <p class="q-source" id="purposeSource">선택한 질문: <a id="purposeLink" href="{p_link_href}" target="_blank" rel="noopener">{esc(p_link_text)}</a> <span id="purposeWeek">{esc(p_week_text)}</span></p>
      </fieldset>

      <div class="field-grid">
        <div class="field field-dep">
          <label for="dep">출국일 <span class="req">필수</span></label>
          <input type="date" id="dep" name="dep" required min="2026-12-25" max="2035-12-31" autocomplete="off"{dep_val_attr}>
        </div>
        <div class="field field-nights">
          <label for="nights">여행 기간</label>
          <select id="nights" name="nights">
            {nights_options}
          </select>
        </div>
        <div class="field field-exp">
          <label for="exp">여권 만료일 <span class="req">필수</span></label>
          <input type="date" id="exp" name="exp" required min="2026-01-01" max="2040-12-31" autocomplete="off"{exp_val_attr}>
        </div>
        <div class="field field-submit">
          <label class="submit-label" for="runBtn">검산하기</label>
          <div class="submit-row">
            <button type="submit" class="btn btn-primary" id="runBtn"><span class="run-long">여권 검산하기</span><span class="run-short">검산하기</span>{ARROW_SVG}</button>
            <button type="button" class="btn btn-ghost btn-sm" id="resetBtn">초기화</button>
          </div>
        </div>
        <div class="field field-check">
          <label class="check-line" for="overnight">
            <input type="checkbox" id="overnight" name="overnight"{overnight_checked}>
            <span class="cl-long">현지에 다음 날 도착 (밤 비행기)</span><span class="cl-short">다음 날 도착 (밤 비행기)</span>
          </label>
        </div>
        <div class="field field-country">
          <label for="countryPick">나라 직접 고르기 <span class="opt">선택</span></label>
          <select id="countryPick" name="countryPick">
            {"".join(country_options)}
          </select>
        </div>
        <p class="hint field-privacy">여권 번호·이름은 쓰지 않습니다. 날짜는 이 브라우저에서만 계산.</p>
      </div>

      <div id="formError" class="form-error" role="alert" hidden></div>
    </form>

    <div class="samples" role="group" aria-label="샘플 케이스 5종">
      <span class="samples-label">샘플 5종 <small>누르면 바로 검산</small></span>
      {"".join(sample_buttons)}
    </div>

    {api_status_html()}
    {api_state_guide_html()}

    {result_html}

    {my_passport_html()}

    <details class="hero-more">
      <summary>여권검산이 다른 점 5가지 — GenRank API v2 실시간 · 질문별 3곳 · 6개월 오해 · 내 여권 저장 · 탑승권 PNG</summary>
      <ul class="hero-points">
        <li>{CHECK_SVG}<span>GenRank.com API v2 <strong>실시간 응답</strong>으로 국가 순위를 그립니다 — 느린 응답(1.2초)·빈 결과·오류 때 화면 상태 안내와 [다시 시도]까지 그대로 표시</span></li>
        <li>{CHECK_SVG}<span>질문별 AI 추천 3곳으로 바로 검산 — “겨울에 따뜻한 나라”, “첫 해외여행” 등 7개 질문</span></li>
        <li>{CHECK_SVG}<span>“여권 6개월”은 만능이 아님 — 일본 0개월, 몰디브 1개월, 솅겐 3개월, 동남아 6개월</span></li>
        <li>{CHECK_SVG}<span>내 여권을 저장하면 D-day 상태판과 .ics 리마인더 · 입력한 날짜는 브라우저 밖으로 나가지 않음</span></li>
        <li>{CHECK_SVG}<span>검산 결과를 출입국 심사 스타일 <strong>여권 생존 탑승권 PNG</strong>(1080×1350)로 저장·공유 — AI 착시율·골든타임 절벽 타임라인·언어별 지수 온도차까지</span></li>
      </ul>
    </details>
  </section>

  <section id="paradox" class="wrap section paradox" aria-labelledby="paradoxTitle">
    <div class="section-head">
      <span class="sec-num">02</span>
      <h2 id="paradoxTitle">AI 추천 역설 리포트</h2>
      <p>GenRank.com 국가 순위 상위 10곳과 나라별 여권 규정을 나란히 놓으면 보이는 것 — AI가 많이 꼽을수록 여권을 더 오래 요구합니다.</p>
    </div>
    <div id="paradoxBody" class="paradox-body">{_paradox_static(data)}</div>
    <p class="paradox-status" id="paradoxStatus"><span class="api-tag is-loading">실시간 GenRank API 불러오는 중…</span> 응답이 도착하면 이번 주 API 응답으로 아래 계산을 다시 그립니다.</p>
    <p class="paradox-foot">계산 방식: 점수 = GenRank.com 국가 카테고리 점수(질문 7개 합산) · 허들 = 외교부·각국 공관 안내의 여권 잔여 유효기간 기준(입국일·출국일 기준, {FETCHED_AT} 확인). 국가 순위는 페이지를 열 때마다 <strong>GenRank.com API v2</strong>(GET /api/genrank/categories/places-travel-countries/rankings)로 다시 읽습니다.</p>
  </section>

  <section id="cross" class="wrap section cross" aria-labelledby="crossTitle">
    <div class="section-head">
      <span class="sec-num">03</span>
      <h2 id="crossTitle">GenRank × 여권 규정 교차 발견</h2>
      <p>GenRank.com 추천 점수와 나라별 여권 규정을 곱해야만 보이는 숫자 — 외교부 안내만으로도, GenRank.com 순위만으로도 알 수 없는 것들입니다.</p>
    </div>
    <div id="crossInsights" class="cross-insights">{_cross_static(data)}</div>
    <p class="cross-status" id="crossStatus"><span class="api-tag is-loading">실시간 GenRank API 불러오는 중…</span> 응답이 도착하면 교차 발견 4개 카드를 이번 주 API 응답으로 다시 계산합니다.</p>
  </section>

  <section id="recommend" class="wrap section recommend" aria-labelledby="recommendTitle">
    <div class="section-head">
      <span class="sec-num">04</span>
      <h2 id="recommendTitle">이번 주 AI가 꼽은 나라</h2>
      <p>GenRank.com이 AI 서비스 6곳에 같은 질문을 묻고 답변에 나온 나라를 센 결과입니다. 질문마다 1위가 다릅니다.</p>
    </div>
    <ul class="rec-list">
      {"".join(rec_rows)}
    </ul>
    <p class="rec-more">전체 국가 순위 상위 10개는 <a href="#rules">나라별 규정</a>에서 보고, 원본은 <a href="{CATEGORY_URL}" target="_blank" rel="noopener">GenRank.com 국가 카테고리</a>에서 확인하세요. · 측정 주: {EDITION_WEEK} ({EDITION_DATE_KO} 에디션)</p>
  </section>

  <section id="rules" class="wrap section rules" aria-labelledby="rulesTitle">
    <div class="section-head">
      <span class="sec-num">05</span>
      <h2 id="rulesTitle">나라별 여권 규정</h2>
      <p>GenRank.com 국가 순위 상위 10개 나라와 질문별 추천에 오른 12개 나라의 규정을 {FETCHED_AT}에 확인했습니다.</p>
    </div>
    <div class="table-wrap">
      <table class="rules-table">
        <caption class="sr-only">GenRank.com AI 추천 국가별 여권 잔여 유효기간 규정</caption>
        <thead>
          <tr><th scope="col">나라</th><th scope="col">여권 기준</th><th scope="col">기준일</th><th scope="col">비자·입국 메모</th><th scope="col">공식 안내</th></tr>
        </thead>
        <tbody>
          {"".join(rule_rows)}
        </tbody>
      </table>
    </div>
    <p class="table-foot">각 나라 이름을 누르면 규정 해설과 GenRank 순위를 함께 볼 수 있습니다. 규정은 바뀔 수 있으니 출발 전 공식 안내를 다시 확인하세요.</p>
  </section>

  <section id="sources" class="wrap section sources" aria-labelledby="sourcesTitle">
    <div class="section-head">
      <span class="sec-num">06</span>
      <h2 id="sourcesTitle">데이터와 계산 규칙</h2>
      <p>“이런 것도 되는구나” 싶은 대조를 위해, AI 추천 데이터와 출입국 규정을 한 자리에 놓았습니다.</p>
    </div>
    <div class="source-grid">
      <article class="source-block">
        <h3>① GenRank.com <small>AI 추천 데이터</small></h3>
        <p>GenRank.com은 ChatGPT·네이버 AI 브리핑·Claude·Gemini·구글 AI 개요·네이버 AI탭 6곳에 질문 6,549개를 매주 묻고, 답변에 나온 브랜드를 카테고리 561개로 집계합니다. 이 서비스는 그중 <strong>국가</strong> 카테고리(브랜드 86개)와 7개 질문의 이번 주 순위를 씁니다. 같은 국가 카테고리를 언어별 지수로 따로 측정하므로(ko 한국어 주간 · en 북미 월간 · ja 일본어 월간), <strong>language=ko·en·ja</strong> 세 지수를 함께 읽어 TOP 10 온도차를 비교합니다.</p>
        <p class="source-meta">측정 주: <strong><span data-week-label>{EDITION_WEEK}</span>주</strong> · 에디션 <span data-week-date-ko>{EDITION_DATE_KO}</span> · 방법론 {METHODOLOGY} · 패널 6곳 · 실시간 API v2 응답 기준 · 연결 실패 시에만 {FETCHED_AT} 스냅샷으로 임시 대체 · 출처: GenRank.com</p>
        <ul class="source-links">
          <li><a href="{CATEGORY_URL}" target="_blank" rel="noopener">GenRank.com 국가 카테고리</a></li>
          <li><a href="{GENRANK_BASE}/ko-kr/q/travel-countries-best-general-2" target="_blank" rel="noopener">질문 예: 첫 해외여행으로 가기 좋은 나라</a></li>
          <li><a href="{GENRANK_BASE}/methodology" target="_blank" rel="noopener">GenRank.com 방법론</a></li>
        </ul>
        {question_source_links}
      </article>
      <article class="source-block">
        <h3>② 외교부·각국 공관 <small>여권 규정</small></h3>
        <p>여권 잔여 유효기간 요건은 나라가 정하는 입국 조건이라 제각각입니다. 외교부 해외안전여행, 주한·주재 대한민국 공관, 상대국 출입국 당국 안내를 나라별로 대조해 <strong>{FETCHED_AT}</strong> 기준으로 정리했습니다. 1차 출처 링크는 각 나라 페이지와 위 표에 있습니다.</p>
        <p class="source-meta">확인일: <strong>{FETCHED_AT}</strong> · 12개 나라 · 규정은 예고 없이 바뀔 수 있음</p>
        <ul class="source-links">
          <li><a href="https://0404.go.kr" target="_blank" rel="noopener">외교부 해외안전여행 (0404.go.kr)</a></li>
          <li><a href="{PASSPORT_RENEWAL['onlineUrl']}" target="_blank" rel="noopener">정부24 여권 재발급 온라인 신청</a></li>
          <li><a href="{PASSPORT_RENEWAL['infoUrl']}" target="_blank" rel="noopener">외교부 여권안내</a></li>
        </ul>
      </article>
      <article class="source-block">
        <h3>③ 계산 규칙 <small>이렇게 판정합니다</small></h3>
        <ul class="calc-list">
          <li><strong>입국일 기준</strong> 나라: 달력 기준 개월 수를 더한 날까지 여권이 유효해야 ‘가능’.</li>
          <li><strong>셰겐(이탈리아·스페인)</strong>: 솅겐 지역 출국일 + 3개월까지 유효해야 ‘가능’.</li>
          <li><strong>일본</strong>: 별도 잔여기간 제한 없음. 귀국일까지 유효하면 ‘가능’.</li>
          <li><strong>주의</strong>: 기준을 충족하지만 여유가 7일 이하일 때. 항공사·심사관이 더 엄격하게 볼 수 있어요.</li>
          <li><strong>불가</strong>: 기준일에 여권이 이미 만료되거나 여행 중 만료될 때.</li>
        </ul>
      </article>
    </div>

    <h3 class="faq-title">자주 묻는 질문</h3>
    <div class="faq-list">
      {faq_html}
    </div>
    <p class="disclaimer"><strong>참고용 안내입니다.</strong> 입국 허가는 항공사와 현지 출입국 심사관의 권한입니다. 기준일에 딱 붙은 경우 여유 있게 재발급하고, 출발 전 외교부 해외안전여행과 항공사에서 다시 확인하세요. 이 서비스는 GenRank.com과 제휴·후원 관계가 없으며, GenRank.com 순위를 품질이나 판매 순위처럼 말하지 않습니다.</p>
  </section>
</main>

{footer_html("")}

<script src="assets/config.js"></script>
<script src="assets/data.js"></script>
<script src="assets/app.js"></script>
</body>
</html>
"""
    return html_doc


# ---------------------------------------------------------------------------
# 나라별 페이지
# ---------------------------------------------------------------------------
def country_question_ranks(name: str) -> list[dict]:
    rows = []
    for p in PURPOSES:
        for it in p["items"]:
            if it["name"] == name:
                rows.append({"label": p["label"], "question": p["question"], "rank": it["rank"],
                             "score": it["score"], "mention": it["mention"],
                             "qUrl": f"{GENRANK_BASE}/ko-kr/q/{p['qSlug']}"})
    return rows


def build_country_page(name: str, data: dict) -> str:
    c = data["countries"][name]
    ranks = country_question_ranks(name)
    cat_item = {"rank": c["categoryRank"], "score": c["categoryScore"]}
    title = f"{name} 여행 여권 유효기간 기준 — AI 추천 {cat_item['rank']}위 | 여권검산"
    desc = (f"{name} 입국 시 여권 잔여 유효기간 기준은 ‘{c['ruleLabel']}’입니다. "
            f"{c['ruleDetail'][:80]} GenRank.com {EDITION_WEEK}주 국가 순위 {cat_item['rank']}위"
            f"(점수 {cat_item['score']}), {FETCHED_AT} 공식 안내 확인.")
    meta = read_time_meta(title, desc, f"countries/{c['id']}.html", f"assets/og/countries-{c['id']}.png",
                         f"{name} 여권 유효기간 기준 — {c['ruleLabel']} · GenRank.com #{cat_item['rank']} {cat_item['score']}점")

    # 질문별 순위 목록
    if ranks:
        q_rows = "".join(
            f'<li><a href="{r["qUrl"]}" target="_blank" rel="noopener">'
            f'<span class="qr-q">{esc(r["question"])}</span>'
            f'<span class="qr-rank">#{r["rank"]}</span><span class="qr-score">{r["score"]:.1f}</span>'
            f'<span class="qr-mention">{esc(r["mention"])}</span>'
            f'<span class="qr-go">GenRank ↗</span></a></li>'
            for r in ranks
        )
        q_block = f'<ul class="country-qlist">{q_rows}</ul>'
    else:
        q_block = '<p class="muted">이번 주 질문별 상위 3개에는 오르지 않았고, 국가 카테고리 종합 순위에만 올랐습니다.</p>'

    src_links = "".join(
        f'<li><a href="{esc(s["url"])}" target="_blank" rel="noopener">{esc(s["label"])}</a></li>' for s in c["sources"]
    )
    others = "".join(
        f'<a class="other-link" href="{data["countries"][n]["id"]}.html">{esc(n)}</a>'
        for n in data["countries"] if n != name
    )

    # 예시 계산
    ex = evaluate_rule(name, "2027-03-12", 3, "2099-01-01", False)  # 필요일만 뽑기
    country_faqs = [
        (f"{name} 입국 시 여권 유효기간은 얼마나 남아야 하나요?",
         f"{name}은(는) ‘{c['ruleLabel']}’ 기준입니다. {c['ruleDetail']} 공식 안내는 {FETCHED_AT}에 확인했습니다."),
        (f"GenRank.com에서 {name}은(는) 몇 위인가요?",
         f"GenRank.com {EDITION_WEEK}주 국가 카테고리에서 {name}은(는) {c['categoryRank']}위, 점수 {c['categoryScore']}입니다. 이 페이지의 순위와 점수는 페이지를 열 때마다 GenRank.com API v2 실시간 응답으로 다시 읽습니다."),
        (f"{name} 여행 전에 여권을 재발급해야 하나요?",
         f"내 여권 만료일이 ‘{c['ruleLabel']}’ 기준에 못 미치면 재발급이 필요합니다. 여권검산 검산기에 출국일과 여권 만료일을 넣으면 30초 만에 판정합니다."),
    ]
    jsonld = jsonld_page(desc, f"countries/{c['id']}.html", country_faqs, name_suffix=f"{name} 여권 유효기간 기준")

    html_doc = f"""<!doctype html>
<html lang="ko">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
  <meta name="theme-color" content="#13202E">
{meta}
  <link rel="icon" href="../assets/favicon.svg" type="image/svg+xml">
  <link rel="stylesheet" href="../assets/styles.css">
{jsonld}
</head>
<body class="subpage">
<a class="skip-link" href="#main">본문으로 바로 가기</a>
{header_html("../")}

<main id="main" class="wrap sub-wrap">
  <nav class="crumbs" aria-label="위치">
    <a href="../index.html">홈</a><span aria-hidden="true">/</span>
    <a href="../index.html#rules">나라별 규정</a><span aria-hidden="true">/</span>
    <span aria-current="page">{esc(name)}</span>
  </nav>

  <article class="sub-article">
    <p class="eyebrow"><span class="eyebrow-dot" aria-hidden="true"></span><span><span data-cat-eyebrow="{esc(name)}">GenRank.com {EDITION_WEEK}주 국가 순위 {cat_item['rank']}위 · 점수 {cat_item['score']}</span><a class="eyebrow-link" href="{CATEGORY_URL}" target="_blank" rel="noopener">GenRank.com 국가 카테고리 순위 ↗</a></span></p>
    <h1>{esc(name)} 여행, 여권 <em>{esc(c['ruleLabel'])}</em></h1>
    <p class="sub-lede">{esc(c['ruleDetail'])}</p>

    <div class="fact-strip">
      <div><span class="fs-k">여권 기준</span><strong>{esc(c['ruleLabel'])}</strong></div>
      <div><span class="fs-k">세는 날</span><strong>{esc(c['basisKo'])}</strong></div>
      <div><span class="fs-k">GenRank.com 국가 순위</span><strong><a data-cat-rank-score="{esc(name)}" href="{CATEGORY_URL}" target="_blank" rel="noopener" title="GenRank.com 국가 카테고리에서 {esc(name)} 순위 보기">#{cat_item['rank']} · {cat_item['score']}</a><span class="gr-arrow" aria-hidden="true">↗</span></strong></div>
      <div><span class="fs-k">비자</span><strong>{esc(c['visa'])}</strong></div>
    </div>

    <p class="gr-links" id="grLinks">
      <a class="btn btn-outline btn-sm" href="{esc(c['entityUrl'])}" target="_blank" rel="noopener"><span>GenRank에서 {esc(name)} 보기</span> <span aria-hidden="true">↗</span></a>
      <a class="btn btn-outline btn-sm" href="{CATEGORY_URL}" target="_blank" rel="noopener"><span>GenRank.com 국가 카테고리 순위</span> <span aria-hidden="true">↗</span></a>
    </p>

    <div class="sub-body">
      <p>{esc(c['note'])}</p>
      <p>예를 들어 <strong>{esc(c['ruleExample'])}</strong> 이 나라는 같은 권역의 다른 나라와 기준이 다를 수 있으므로, 아래 GenRank 순위에서 함께 오른 나라들의 규정도 함께 비교해 보세요.</p>
    </div>

    <div class="sub-cta">
      <div>
        <h2>내 여권으로 {esc(name)} 갈 수 있나?</h2>
        <p>출국일과 여권 만료일만 넣으면 30초면 끝납니다.</p>
      </div>
      <a class="btn btn-primary" href="../index.html?country={c['id']}#checker"><span>여권 검산하기</span>{ARROW_SVG}</a>
    </div>

    <h2>GenRank.com 질문별 순위에서 {esc(name)}</h2>
    <p class="sub-meta">측정 주: {EDITION_WEEK}주 ({EDITION_DATE_KO} 에디션). 점수는 질문별 GenRank.com 점수이고, 괄호 안은 AI 응답 24개 중 {esc(name)}을(를) 언급한 답변 수입니다. 각 행을 누르면 GenRank.com 질문 원문으로 이동합니다.</p>
    {q_block}

    <h2>공식 안내 ({FETCHED_AT} 확인)</h2>
    <ul class="source-links">
      {src_links}
      <li><a href="{esc(c['entityUrl'])}" target="_blank" rel="noopener">GenRank.com {esc(name)} 브랜드 프로필</a></li>
      <li><a href="{CATEGORY_URL}" target="_blank" rel="noopener">GenRank.com 국가 카테고리 전체 순위</a></li>
    </ul>

    <h2>다른 나라 규정</h2>
    <div class="other-links">{others}</div>

    <p class="disclaimer"><strong>참고용 안내입니다.</strong> 입국 허가는 항공사와 현지 출입국 심사관의 권한입니다. 출발 전 외교부 해외안전여행(0404.go.kr)과 항공사에서 최신 규정을 다시 확인하세요.</p>
  </article>
</main>

{footer_html("../")}

<script src="../assets/config.js"></script>
<script src="../assets/data.js"></script>
<script src="../assets/app.js"></script>
</body>
</html>
"""
    return html_doc


# ---------------------------------------------------------------------------
# 질문(목적) 페이지
# ---------------------------------------------------------------------------
def build_purpose_page(p: dict, data: dict) -> str:
    title = f"{p['question']} — AI 추천 3곳과 여권 조건 | 여권검산"
    names = ", ".join(it["name"] for it in p["items"])
    desc = (f"GenRank.com {EDITION_WEEK}주 질문 ‘{p['question']}’에서 AI 6곳이 뽑은 나라 1~3위는 {names}입니다. "
            f"각 나라의 여권 잔여 유효기간 요건을 외교부·공관 안내({FETCHED_AT} 확인)로 대조했습니다.")
    slug_map = {"first": "first-trip", "winter": "winter-warm", "budget": "budget", "best": "best-travel",
                "honeymoon": "honeymoon", "parents": "parents", "history": "history-culture"}
    page_slug = slug_map[p["id"]]
    meta = read_time_meta(title, desc, f"purposes/{page_slug}.html", f"assets/og/purposes-{p['id']}.png",
                         f"{p['question']} — AI 추천 3곳: {names}")

    cards = []
    for it in p["items"]:
        c = data["countries"][it["name"]]
        cards.append(
            f'<article class="p-country">'
            f'<div class="p-country-head"><span class="p-rank">#{it["rank"]}</span>'
            f'<h3><a href="../countries/{c["id"]}.html">{esc(it["name"])}</a></h3>'
            f'<a class="p-score" href="{esc(c["entityUrl"])}" target="_blank" rel="noopener" title="{esc(it["name"])} GenRank.com 페이지">GenRank {it["score"]:.1f} ↗</a></div>'
            f'<p class="p-rule">{esc(c["ruleLabel"])} <small>· {esc(c["basisKo"])} · {it["mention"]} 답변에서 언급</small></p>'
            f'<p class="p-detail">{esc(c["ruleDetail"])}</p>'
            f'<p class="p-visa">비자: {esc(c["visa"])}</p>'
            f'<p class="p-links"><a href="../countries/{c["id"]}.html">규정 자세히</a>'
            f'<a href="{esc(c["entityUrl"])}" target="_blank" rel="noopener">GenRank.com {esc(it["name"])} 페이지 ↗</a>'
            f'<a href="{esc(p["qUrl"])}" target="_blank" rel="noopener">이 질문 GenRank 페이지 ↗</a></p>'
            f'</article>'
        )

    # 예시 계산: 2027-03-12 출국, 3박, 만료일 2027-08-20
    ex_rows = []
    for it in p["items"]:
        r = evaluate_rule(it["name"], "2027-03-12", 3, "2027-08-20", False)
        v = {"pass": "가능", "caution": "주의", "fail": "불가"}[r["verdict"]]
        if r["margin"] >= 0:
            extra = f"+{r['margin']}일 여유"
        else:
            extra = f"{abs(r['margin'])}일 부족"
        ex_rows.append(
            f'<tr><th scope="row"><a href="{esc(c["entityUrl"])}" target="_blank" rel="noopener">{esc(it["name"])} ↗</a></th><td>{v}</td><td>{r["requiredUntil"]}</td><td>{extra}</td></tr>'
        )

    item_details = ", ".join(f"{it['rank']}위 {it['name']} {it['score']:.1f}점({it['mention']} 언급)" for it in p["items"])
    rules_txt = " / ".join(f"{it['name']} {data['countries'][it['name']]['ruleLabel']}" for it in p["items"])
    purpose_faqs = [
        (f"“{p['question']}” GenRank.com에서 AI가 꼽은 나라는?",
         f"GenRank.com {EDITION_WEEK}주 질문 결과 1~3위는 {item_details}입니다. AI 서비스 6곳의 답 24개 중 언급 수를 합산한 결과입니다."),
        (f"{names}의 여권 유효기간 기준은 어떻게 되나요?",
         f"{rules_txt}. GenRank.com 순위와 무관하게 외교부 해외안전여행·각국 공관 안내를 {FETCHED_AT}에 확인했습니다."),
        ("이 질문 순위의 GenRank.com 원문은 어디서 보나요?",
         f"GenRank.com 질문 페이지({p['qUrl']})에서 이번 주 순위와 점수를 볼 수 있고, 국가 전체 순위는 {CATEGORY_URL}에서 볼 수 있습니다."),
    ]
    jsonld = jsonld_page(desc, f"purposes/{page_slug}.html", purpose_faqs, name_suffix=f"{p['label']} AI 추천 3곳")

    html_doc = f"""<!doctype html>
<html lang="ko">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
  <meta name="theme-color" content="#13202E">
{meta}
  <link rel="icon" href="../assets/favicon.svg" type="image/svg+xml">
  <link rel="stylesheet" href="../assets/styles.css">
{jsonld}
</head>
<body class="subpage">
<a class="skip-link" href="#main">본문으로 바로 가기</a>
{header_html("../")}

<main id="main" class="wrap sub-wrap">
  <nav class="crumbs" aria-label="위치">
    <a href="../index.html">홈</a><span aria-hidden="true">/</span>
    <a href="../index.html#recommend">질문별 추천</a><span aria-hidden="true">/</span>
    <span aria-current="page">{esc(p['label'])}</span>
  </nav>

  <article class="sub-article">
    <p class="eyebrow"><span class="eyebrow-dot" aria-hidden="true"></span><span>GenRank.com <span data-week-label>{EDITION_WEEK}</span>주 질문 순위 · AI 6곳의 답</span></p>
    <h1>“{esc(p['question'])}”</h1>
    <p class="p-glinks">
      <a class="btn btn-outline btn-sm" href="{esc(p['qUrl'])}" target="_blank" rel="noopener"><span>GenRank 질문 페이지에서 보기</span> <span aria-hidden="true">↗</span></a>
      <a class="btn btn-outline btn-sm" href="{CATEGORY_URL}" target="_blank" rel="noopener"><span>국가 카테고리 순위</span> <span aria-hidden="true">↗</span></a>
    </p>
    <p class="sub-lede">GenRank.com이 이 질문을 AI 서비스 6곳에 묻고 답변에 나온 나라를 센 결과, 이번 주 1~3위는 <strong>{esc(names)}</strong>입니다. 세 곳의 여권 조건은 서로 다릅니다.</p>

    <div class="p-cards">
      {"".join(cards)}
    </div>

    <div class="sub-cta">
      <div>
        <h2>이 3곳, 내 여권으로 갈 수 있나?</h2>
        <p>출국일과 여권 만료일만 넣으면 바로 검산합니다.</p>
      </div>
      <a class="btn btn-primary" href="../index.html?purpose={p['id']}&amp;run=1#checker"><span>{esc(p['short'])} 검산하기</span>{ARROW_SVG}</a>
    </div>

    <h2>예시로 계산해 보면</h2>
    <p class="sub-meta">2027-03-12 출국 · 3박 4일 · 여권 2027-08-20 만료 기준입니다. (실제 결과는 날짜에 따라 달라집니다.)</p>
    <div class="table-wrap">
      <table class="rules-table compact">
        <thead><tr><th scope="col">나라</th><th scope="col">판정</th><th scope="col">필요한 유효기한</th><th scope="col">내 여권(2027-08-20)</th></tr></thead>
        <tbody>{"".join(ex_rows)}</tbody>
      </table>
    </div>

    <h2>출처와 측정 주</h2>
    <ul class="source-links">
      <li><a href="{esc(p['qUrl'])}" target="_blank" rel="noopener">GenRank.com 질문 페이지 · {esc(p['question'])}</a> ({EDITION_WEEK}주 · {EDITION_DATE_KO} 에디션)</li>
      <li><a href="{CATEGORY_URL}" target="_blank" rel="noopener">GenRank.com 국가 카테고리 전체 순위</a></li>
      <li><a href="../index.html#sources">나라별 공식 안내 원문 목록</a></li>
    </ul>

    <p class="disclaimer"><strong>참고용 안내입니다.</strong> GenRank.com 순위는 AI가 답변에서 나라 이름을 언급한 빈도·순서를 집계한 것으로 품질이나 판매 순위가 아닙니다. 입국 허가는 항공사와 현지 출입국 심사관이 결정합니다.</p>
  </article>
</main>

{footer_html("../")}

<script src="../assets/config.js"></script>
<script src="../assets/data.js"></script>
<script src="../assets/app.js"></script>
</body>
</html>
"""
    return html_doc


# ---------------------------------------------------------------------------
# 기타 파일
# ---------------------------------------------------------------------------
def build_sitemap(data: dict) -> str:
    if not SITE_URL:
        return ""
    urls = [page_public_url("index.html")]
    for name, c in data["countries"].items():
        urls.append(page_public_url(f"countries/{c['id']}.html"))
    slug_map = {"first": "first-trip", "winter": "winter-warm", "budget": "budget", "best": "best-travel",
                "honeymoon": "honeymoon", "parents": "parents", "history": "history-culture"}
    for p in data["purposes"]:
        urls.append(page_public_url(f"purposes/{slug_map[p['id']]}.html"))
    body = "\n".join(f"  <url><loc>{esc(u)}</loc></url>" for u in urls)
    return f'<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n{body}\n</urlset>\n'


def build_robots() -> str:
    lines = ["User-agent: *", "Allow: /", ""]
    if SITE_URL:
        lines.append(f"Sitemap: {SITE_URL}/sitemap.xml")
        lines.append("")
    return "\n".join(lines)


def write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def main() -> None:
    global SITE_URL, PRETTY_URLS
    ap = argparse.ArgumentParser()
    ap.add_argument("--site-url", default=SITE_URL, help="배포 도메인 (canonical/og:url/sitemap용)")
    ap.add_argument("--pretty-urls", action="store_true", help="Cloudflare Pages용: .html 확장자 없는 주소를 canonical/og:url/sitemap에 사용")
    args = ap.parse_args()
    SITE_URL = (args.site_url or "").strip().rstrip("/")
    PRETTY_URLS = bool(args.pretty_urls)

    data = build_data_js()
    write_text(ROOT / "assets" / "data.js", "/* GenRank.com 2026-52주 · 2026-12-25 스냅샷. 원본: https://www.genrank.com/ko-kr/c/places-travel-countries */\nwindow.GENRANK_DATA = " + json.dumps(data, ensure_ascii=False, indent=2) + ";\n")
    write_text(ROOT / "index.html", build_index(data))

    for name in data["countries"]:
        write_text(ROOT / "countries" / f"{data['countries'][name]['id']}.html", build_country_page(name, data))

    slug_map = {"first": "first-trip", "winter": "winter-warm", "budget": "budget", "best": "best-travel",
                "honeymoon": "honeymoon", "parents": "parents", "history": "history-culture"}
    for p in data["purposes"]:
        write_text(ROOT / "purposes" / f"{slug_map[p['id']]}.html", build_purpose_page(p, data))

    write_text(ROOT / "robots.txt", build_robots())
    if SITE_URL:
        write_text(ROOT / "sitemap.xml", build_sitemap(data))
    # 파비콘
    write_text(ROOT / "assets" / "favicon.svg", FAVICON_SVG)
    # v4: 20페이지 고유 OG 이미지(1200×630 PNG) — assets/og/
    import build_og  # noqa: E402  (scripts/ 와 같은 폴더)
    og_made = build_og.generate_og_images(data, site_host=(SITE_URL or "passport-check-genrank.pages.dev").replace("https://", "").replace("http://", "").rstrip("/"))
    print("og_images:", len(og_made), "→", ROOT / "assets" / "og")
    # 웹 매니페스트
    manifest = {
        "name": "여권검산 — AI가 뽑은 나라, 내 여권으로 갈 수 있나",
        "short_name": "여권검산",
        "start_url": "./index.html",
        "display": "standalone",
        "background_color": "#F4EFE4",
        "theme_color": "#13202E",
        "lang": "ko",
        "icons": [{"src": "favicon.svg", "sizes": "any", "type": "image/svg+xml"}],
    }
    write_text(ROOT / "site.webmanifest", json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")

    print("built:", ROOT)
    print("index:", (ROOT / "index.html").stat().st_size, "bytes")
    print("countries:", len(list((ROOT / "countries").glob("*.html"))))
    print("purposes:", len(list((ROOT / "purposes").glob("*.html"))))
    print("site_url:", SITE_URL or "(none — canonical/sitemap 생략)", "· pretty_urls:", PRETTY_URLS)


if __name__ == "__main__":
    main()
