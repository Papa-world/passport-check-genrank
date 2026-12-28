#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
여권검산 v5 Playwright 헤드리스 E2E (v3 627·v4 1,038검사 전체 유지 + v5 오인감점 보완 검사).

v5 추가 검사:
- 초기 HTML(JS 실행 전): '저장 스냅샷/저장 자료' 기본 표시 제거, 상단 배지 'API 연결 중…', #apiStatus '실시간 API 불러오는 중…' + data-slow-ms=1200·data-timeout-ms=8000,
  #apiStateGuide 상태 대응 안내, #paradoxStatus·#crossStatus 불러오는 중, 기본 예시 결과(#result) 표시
- 첫 화면 기본 예시 결과(인기 전체 TOP 5 × 3월 도쿄 날짜): 실시간 API 문구 일관(결과 상단·#resultOrigin·#apiStatus·#crossInsights·#crossStatus·#paradoxStatus),
  정적 HTML의 다음 행동 4종(최소 손실 대안 1클릭 전환·정부24 온라인 재발급·재발급 마지노선 .ics 저장·출국 전 체크리스트)과 실제 작동(체크리스트 토글·.ics 다운로드·1클릭 전환·정부24 href)
- 탑승권 PNG 하단 녹색 대안 박스와 '기준일' 글자 간격 8~12px(픽셀 측정)
- 오류/빈 결과 배너 '임시 스냅샷 표시 중 · 다시 시도'·data-api-code 확인

v4 추가 검사:
- 탑승권/탈락 영수증(#receiptCard): Canvas 1080×1350 실제 드로잉(픽셀 확인), PNG 다운로드 이벤트·파일 검증, 공유 링크 복사, PASS/DENIED 두 경우
- 교차 발견(#crossInsights): ① 착시율(점수 비중·차이·배율) ② 대안 쌍 TOP 3 ③ 절벽 타임라인 SVG 스텝 차트·정확한 날짜/D-day ④ 언어별 지수 온도차×생존율
  — 기대값은 build_site의 규정 엔진으로 테스트가 독립 계산
- 상태 3종: HTTP 200 빈 결과(rankings [])·빈 필드 → 빈 결과 배너 + [다시 시도] + 스냅샷 임시 표시 / 1.2초 지연 → '응답이 느립니다' / 500 오류(기존)
- 20페이지 고유 OG 이미지(1200×630 PNG, assets/og/) · og:image·twitter:image 절대 URL · width/height
- 모바일 390·360 가로 넘침 0(교차 발견·탑승권 포함)

사용법:
    python3 apps/genrank-mvp/tests/e2e.py --evidence evidence
    python3 apps/genrank-mvp/tests/e2e.py --evidence evidence --json-out .tmp/e2e_genrank_v2.json

검사 내용:
- (A) 실시간 GenRank.com API HTTP 200 (모의 응답: 순위 순서·점수·측정 주·생성 시각을 스냅샷과 다르게)
  · 상단 배지 `실시간 API · 2026-53주`, 결과 위 상태 막대(수신 국가 수·생성 시각·다시 불러오기)
  · 인기 전체 결과 카드 순서·점수가 API 응답을 따름(스냅샷 순서와 다름을 확인)
  · AI 추천 역설 리포트: 막대 10개·인사이트 4개가 API 값으로 재계산됨(스냅샷 57.8% → 실시간 58.3%)
  · 샘플 5종 판정·차트·사실·링크 / 복사·.txt·.ics
  · 결과 카드 다음 행동: 불가→최고 점수 대안 1클릭 이동, 정부24, 재발급 .ics / 가능→체크리스트(저장 유지)
  · 내 여권 저장(localStorage) → D-day 상태판·6개월 마지노선·.ics 리마인더 2종 → 새로고침 후 유지
  · 최근 검산 기록 3건·지난 검산 대비 비교·다시 보기
- (B) 실시간 API HTTP 500 실패
  · 빨간 오류 배너(사유·저장 스냅샷 대체 표시)·[다시 시도] 버튼·배지 `스냅샷 · API 실패`
  · 스냅샷 결과로 정상 동작 → [다시 시도] 클릭 후 200이면 실시간으로 복구
- (C) 모바일 390×844 / 360×780: 가로 넘침 0, 결과 스크롤 중 sticky 판정 요약 바, 탭 영역 44px, 스크린샷
- (D) 20개 페이지(title·description·og:image·H1) · 내부 링크 200 · JSON-LD · sitemap/robots · 하위 페이지 실시간 배지
"""
from __future__ import annotations

import argparse
import functools
import http.server
import json
import os
import re
import shutil
import socketserver
import sys
import threading
import urllib.request
from datetime import date, timedelta
from pathlib import Path
from urllib.parse import parse_qs, urlparse

ROOT = Path(__file__).resolve().parent.parent          # apps/genrank-mvp
DEFAULT_EVIDENCE = ROOT.parent.parent / "evidence"      # /workspace/evidence
sys.path.insert(0, str(ROOT / "scripts"))
import build_site as BS  # noqa: E402  (규정·날짜 계산의 기준 구현 — 기대값 계산에 사용)
from PIL import Image  # noqa: E402  (다운로드된 PNG·OG 이미지 검증)

# 이 환경의 Chromium이 쓰는 로컬 라이브러리 경로 (없으면 무시)
_libdir = ROOT.parent.parent / ".local" / "chromium-libs" / "usr" / "lib" / "x86_64-linux-gnu"
if _libdir.exists():
    os.environ["LD_LIBRARY_PATH"] = str(_libdir) + (":" + os.environ.get("LD_LIBRARY_PATH", ""))
os.environ.setdefault("TMPDIR", "/tmp")

from playwright.sync_api import sync_playwright  # noqa: E402

SITE_URL = "https://passport-check-genrank.pages.dev"  # Cloudflare Pages (2026-12-26 이전). .html은 확장자 없는 주소로 308 → pretty URL


def public_url(rel: str) -> str:
    """페이지 파일 경로 → 공개 주소 (index.html → /, countries/japan.html → /countries/japan)."""
    if rel == "index.html":
        return f"{SITE_URL}/"
    return f"{SITE_URL}/{rel[:-5] if rel.endswith('.html') else rel}"

# ---------------------------------------------------------------------------
# 실시간 API 모의 응답 (실제 v2 응답 형식: meta.generated_at, week_start, total, rankings[])
#   - 스냅샷(2026-52주)과 일부러 다르게: 1위 베트남 555.1(▲1), 2위 일본 512.3(▼1), 주차 2026-53주
# ---------------------------------------------------------------------------
MOCK_TOP = [
    ("베트남", 555.1, 2), ("일본", 512.3, 1), ("태국", 243.1058, 3), ("대만", 192.8465, 4),
    ("이탈리아", 177.9186, 5), ("몰디브", 104.1, 7), ("싱가포르", 101.4, 6), ("스페인", 95.2, 8),
    ("필리핀", 79.8, 9), ("인도네시아", 70.4, 10),
]
MOCK_EXTRA = {"이집트": (14, 41.5), "라오스": (18, 38.6)}
MOCK_WEEK_START = "2026-12-27"          # 2026-53주
MOCK_GENERATED_AT = "2026-12-27T00:47:33.604Z"  # KST 09:47
MOCK_TOTAL = 86

# 모의 응답에서 기대되는 역설 리포트 값 (테스트가 직접 계산)
SIX_NAMES = ["베트남", "태국", "대만", "싱가포르", "필리핀", "인도네시아"]
LOW_NAMES = ["일본", "이탈리아", "몰디브", "스페인"]
SIX_SUM = sum(s for n, s, _ in MOCK_TOP if n in SIX_NAMES)
TOTAL_SUM = sum(s for _, s, _ in MOCK_TOP)
SIX_SHARE = round(SIX_SUM / TOTAL_SUM * 100, 1)
LOW_SUM = sum(s for n, s, _ in MOCK_TOP if n in LOW_NAMES)
AVG_SIX = round(SIX_SUM / len(SIX_NAMES), 1)
AVG_LOW = round(LOW_SUM / len(LOW_NAMES), 1)


def live_payload():
    out = []
    for i, (n, s, p) in enumerate(MOCK_TOP, start=1):
        out.append({"rank": i, "name": n, "score": s, "previous_rank": p})
    for n, (r, s) in MOCK_EXTRA.items():
        out.append({"rank": r, "name": n, "score": s, "previous_rank": r})
    used = {x["rank"] for x in out}
    fill = 0
    for r in range(11, 51):
        if r in used:
            continue
        fill += 1
        out.append({"rank": r, "name": f"테스트국가{fill:02d}", "score": round(30.0 - fill * 0.3, 3), "previous_rank": r})
    out.sort(key=lambda x: x["rank"])
    return {
        "meta": {"generated_at": MOCK_GENERATED_AT, "api_version": "v2", "week_start": MOCK_WEEK_START},
        "week_start": MOCK_WEEK_START,
        "total": MOCK_TOTAL,
        "rankings": out[:50],
    }


LIVE_PAYLOAD = live_payload()

# v4: 다국어 GenRank 지수 모의 응답 (en=북미, ja=일본어 — 스냅샷·실제와 다른 테스트 값)
MOCK_I18N = {
    "en": {
        "meta": {"generated_at": "2026-12-27T01:00:00.000Z", "api_version": "v2", "week_start": "2026-11-29"},
        "week_start": "2026-11-29", "total": 83,
        "rankings": [
            {"rank": 1, "name": "Japan", "score": 400.0}, {"rank": 2, "name": "Portugal", "score": 300.0},
            {"rank": 3, "name": "Italy", "score": 250.0}, {"rank": 4, "name": "Spain", "score": 240.0},
            {"rank": 5, "name": "Mexico", "score": 200.0}, {"rank": 6, "name": "Vietnam", "score": 180.0},
            {"rank": 7, "name": "Thailand", "score": 150.0}, {"rank": 8, "name": "Iceland", "score": 120.0},
            {"rank": 9, "name": "New Zealand", "score": 100.0}, {"rank": 10, "name": "Costa Rica", "score": 90.0},
            {"rank": 11, "name": "Singapore", "score": 80.0}, {"rank": 12, "name": "Taiwan", "score": 50.0},
            {"rank": 13, "name": "Indonesia", "score": 40.0}, {"rank": 14, "name": "Laos", "score": 30.0},
            {"rank": 15, "name": "Egypt", "score": 20.0},
        ],
    },
    "ja": {
        "meta": {"generated_at": "2026-12-27T01:00:01.000Z", "api_version": "v2", "week_start": "2026-11-29"},
        "week_start": "2026-11-29", "total": 29,
        "rankings": [
            {"rank": 1, "name": "台湾", "score": 200.0}, {"rank": 2, "name": "韓国", "score": 180.0},
            {"rank": 3, "name": "タイ", "score": 140.0}, {"rank": 4, "name": "ベトナム", "score": 120.0},
            {"rank": 5, "name": "シンガポール", "score": 70.0}, {"rank": 6, "name": "マレーシア", "score": 40.0},
            {"rank": 7, "name": "イタリア", "score": 35.0}, {"rank": 8, "name": "フランス", "score": 25.0},
            {"rank": 9, "name": "オーストラリア", "score": 20.0}, {"rank": 10, "name": "スペイン", "score": 15.0},
            {"rank": 11, "name": "フィリピン", "score": 12.0}, {"rank": 12, "name": "インドネシア", "score": 10.0},
        ],
    },
}

# v4: 정적 OG 이미지 파일 이름(20페이지 각각 고유)
OG_PAGE_MAP = {"index.html": "index.png"}
for _f in (ROOT / "countries").glob("*.html"):
    OG_PAGE_MAP[f"countries/{_f.name}"] = f"countries-{_f.stem}.png"
_PURPOSE_SLUG2ID = {"first-trip": "first", "winter-warm": "winter", "budget": "budget", "best-travel": "best",
                     "honeymoon": "honeymoon", "parents": "parents", "history-culture": "history"}
for _slug, _pid in _PURPOSE_SLUG2ID.items():
    OG_PAGE_MAP[f"purposes/{_slug}.html"] = f"purposes-{_pid}.png"


# v4: 기대값 계산 (모의 배열 + build_site 규정 엔진으로 독립 계산)
EN_KO = {"Japan": "일본", "Italy": "이탈리아", "Thailand": "태국", "Spain": "스페인", "Vietnam": "베트남",
         "Singapore": "싱가포르", "Laos": "라오스", "Indonesia": "인도네시아", "Egypt": "이집트", "Taiwan": "대만"}
JA_KO = {"台湾": "대만", "タイ": "태국", "ベトナム": "베트남", "シンガポール": "싱가포르", "イタリア": "이탈리아",
         "スペイン": "스페인", "フィリピン": "필리핀", "インドネシア": "인도네시아"}


def rule_months(name):
    c = BS.COUNTRIES[name]
    return 0 if c["ruleType"] == "no_fixed" else c["months"]


def mock_known():
    rows = [{"name": n, "rank": i + 1, "score": float(s), "months": rule_months(n)} for i, (n, s, _p) in enumerate(MOCK_TOP)]
    rows += [{"name": n, "rank": r, "score": float(s), "months": rule_months(n)} for n, (r, s) in MOCK_EXTRA.items()]
    rows.sort(key=lambda x: x["rank"])
    return rows


def expected_blind():
    known = mock_known()
    out = {}
    for tid, rows in (("top10", [x for x in known if x["rank"] <= 10][:10]), ("top50", [x for x in known if x["rank"] <= 50])):
        total = sum(x["score"] for x in rows)
        six = [x for x in rows if x["months"] >= 6]
        low = [x for x in rows if x["months"] <= 3]
        s6 = sum(x["score"] for x in six)
        s03 = sum(x["score"] for x in low)
        out[tid] = {"rows": len(rows), "total": total, "sixCount": len(six), "sixScore": s6, "lowCount": len(low), "lowScore": s03,
                    "p6": s6 / total * 100, "p03": s03 / total * 100, "index": s6 / total * 100 - s03 / total * 100,
                    "ratio": (s6 / s03) if s03 else None}
    return out


def expected_pairs(limit=3):
    known = [x for x in mock_known() if x["rank"] <= 50]
    pairs = []
    for s in known:
        if s["months"] < 3:
            continue
        cands = [a for a in known if a["name"] != s["name"] and a["months"] <= s["months"] - 3]
        if not cands:
            continue
        best = min(cands, key=lambda a: (abs(s["score"] - a["score"]), a["rank"]))
        pairs.append({"strict": s["name"], "alt": best["name"], "abs": abs(s["score"] - best["score"]),
                      "drop": s["months"] - best["months"], "diff": s["score"] - best["score"], "strict_rank": s["rank"]})
    pairs.sort(key=lambda p: (round(p["abs"], 9), p["strict_rank"]))
    return pairs[:limit]


def expected_cliff(exp, today_iso):
    top = [x for x in mock_known() if x["rank"] <= 10][:10]
    total = sum(x["score"] for x in top)
    ref = BS.add_days(today_iso, 30)
    groups = {}
    for x in top:
        ev = BS.evaluate_rule(x["name"], ref, 3, exp, False)
        g = groups.setdefault(ev["lastEntry"], {"months": 0, "items": [], "score": 0.0})
        g["items"].append(x["name"])
        g["score"] += x["score"]
        g["months"] = max(g["months"], x["months"])
    running = total
    cliffs = []
    for d in sorted(groups):
        g = groups[d]
        running -= g["score"]
        cliffs.append({"date": d, "months": g["months"], "dday": BS.diff_days(d, today_iso), "drop": g["score"] / total * 100,
                       "after": running / total * 100, "items": g["items"]})
    start = sum(x["score"] for x in top if BS.evaluate_rule(x["name"], today_iso, 3, exp, False)["verdict"] != "fail") / total * 100
    return {"cliffs": cliffs, "start": start, "total": total}


def expected_i18n(exp, today_iso):
    ref = BS.add_days(today_iso, 30)

    def col(rows):
        out, known, alive = [], 0, 0
        for r in rows:
            ko = r["ko"]
            months = rule_months(ko) if ko else None
            verdict = None
            if months is not None:
                verdict = BS.evaluate_rule(ko, ref, 3, exp, False)["verdict"]
                known += 1
                if verdict != "fail":
                    alive += 1
            out.append({"rank": r["rank"], "name": r["name"], "ko": ko, "score": r["score"], "months": months, "verdict": verdict})
        return {"rows": out, "known": known, "alive": alive, "survival": alive / known * 100 if known else 0}

    ko_rows = [{"rank": i + 1, "name": n, "ko": n, "score": float(s)} for i, (n, s, _p) in enumerate(MOCK_TOP)]
    cols = {"ko": col(ko_rows)}
    cols["en"] = col([{"rank": r["rank"], "name": r["name"], "ko": EN_KO.get(r["name"]), "score": float(r["score"])} for r in MOCK_I18N["en"]["rankings"][:10]])
    cols["ja"] = col([{"rank": r["rank"], "name": r["name"], "ko": JA_KO.get(r["name"]), "score": float(r["score"])} for r in MOCK_I18N["ja"]["rankings"][:10]])
    ko_rank = {n: i + 1 for i, (n, _s, _p) in enumerate(MOCK_TOP)}
    ko_rank.update({n: r for n, (r, _s) in MOCK_EXTRA.items()})
    en_rank = {EN_KO[r["name"]]: r["rank"] for r in MOCK_I18N["en"]["rankings"] if r["name"] in EN_KO}
    ja_rank = {JA_KO[r["name"]]: r["rank"] for r in MOCK_I18N["ja"]["rankings"] if r["name"] in JA_KO}
    gaps = []
    for n in BS.COUNTRIES:
        vals = [v for v in (ko_rank.get(n), en_rank.get(n), ja_rank.get(n)) if v is not None]
        if len(vals) < 2:
            continue
        gaps.append({"name": n, "ko": ko_rank.get(n), "en": en_rank.get(n), "ja": ja_rank.get(n), "gap": max(vals) - min(vals)})
    gaps.sort(key=lambda g: (-g["gap"], g["ko"] or 999))
    return {"cols": cols, "gap": gaps[0], "gaps": gaps}


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, fmt, *args):  # noqa: D401
        pass


class ReuseServer(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True


def start_server(directory: Path):
    handler = functools.partial(QuietHandler, directory=str(directory))
    srv = ReuseServer(("127.0.0.1", 0), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, srv.server_address[1]


class Checker:
    def __init__(self):
        self.passed = 0
        self.failed = []
        self.checks = 0
        self.notes = []

    def ok(self, cond, msg):
        self.checks += 1
        if cond:
            self.passed += 1
        else:
            self.failed.append(msg)
        return bool(cond)

    def eq(self, actual, expected, msg):
        return self.ok(actual == expected, f"{msg} (actual={actual!r}, expected={expected!r})")

    def contains(self, hay, needle, msg):
        return self.ok(needle in (hay or ""), f"{msg} (missing={needle!r})")

    def not_contains(self, hay, needle, msg):
        return self.ok(needle not in (hay or ""), f"{msg} (unexpected={needle!r})")


def monitor(page, base, bucket):
    def on_console(msg):
        if msg.type == "error":
            bucket["console"].append(msg.text)

    def on_pageerror(err):
        bucket["pageerror"].append(str(err))

    def on_requestfailed(req):
        bucket["requestfailed"].append(req.url + " :: " + str(req.failure))

    def on_response(resp):
        if resp.status >= 400:
            bucket["bad_response"].append(f"{resp.status} {resp.url}")

    def on_request(req):
        url = req.url
        if not (url.startswith(base) or url.startswith("data:") or url.startswith("blob:")):
            bucket["external"].append(url)

    page.on("console", on_console)
    page.on("pageerror", on_pageerror)
    page.on("requestfailed", on_requestfailed)
    page.on("response", on_response)
    page.on("request", on_request)


def wait_result(page, timeout=6000):
    page.wait_for_function(
        "() => { const r = document.querySelector('#result'); return r && !r.hidden && document.querySelectorAll('.country-card').length > 0; }",
        timeout=timeout,
    )
    page.wait_for_timeout(480)


def wait_api(page, state, timeout=8000):
    page.wait_for_function(
        "(s) => document.documentElement.getAttribute('data-api-state') === s",
        arg=state, timeout=timeout,
    )
    page.wait_for_timeout(150)


def result_snapshot(page):
    return page.evaluate(
        """() => ({
          headline: (document.querySelector('#resultHeadline') || {}).textContent || '',
          meta: (document.querySelector('#resultMeta') || {}).textContent || '',
          eyebrow: (document.querySelector('.result-eyebrow') || {}).textContent || '',
          origin: (document.querySelector('#resultOrigin') || {}).textContent || '',
          tally: (document.querySelector('.result-tally') || {}).innerText || '',
          cards: [...document.querySelectorAll('.country-card')].map(c => ({
            name: c.dataset.country, verdict: c.dataset.verdict, text: c.innerText || '',
            na: [...c.querySelectorAll('.next-actions .na-btn')].map(b => b.innerText || ''),
            naVerdict: (c.querySelector('.next-actions') || {dataset:{}}).dataset.verdict || '',
            jump: (c.querySelector('[data-jump-country]') || {dataset:{}}).dataset.jumpCountry || '',
            checklistToggle: !!c.querySelector('[data-checklist-toggle]'),
            nearLinks: [...c.querySelectorAll('.cc-src a')].map(a => a.getAttribute('href') || ''),
            rankBadgeHref: (c.querySelector('a.cc-rank') || {getAttribute: () => ''}).getAttribute('href') || '',
          })),
          chartSvg: !!document.querySelector('#chart svg'),
          chartRows: document.querySelectorAll('#chart svg title').length,
          chartText: (document.querySelector('#chart') || {}).textContent || '',
          facts: [...document.querySelectorAll('#facts li')].map(li => li.innerText || ''),
          links: [...document.querySelectorAll('.cc-links a')].map(a => a.getAttribute('href') || ''),
          genrankLinks: [...document.querySelectorAll('#result a[href*="genrank.com"]')].length,
          note: (document.querySelector('#result .result-note') || {}).textContent || '',
          sticky: (document.querySelector('#stickyVerdict') || {}).innerText || '',
          activeChip: (document.querySelector('.chip.is-active') || {}).dataset ? document.querySelector('.chip.is-active').dataset.purpose : '',
          countryPick: (document.querySelector('#countryPick') || {}).value || '',
          visible: !!(document.querySelector('#result') && !document.querySelector('#result').hidden)
        })"""
    )


def fill_form(page, purpose=None, country=None, dep="", nights="3", exp="", overnight=False):
    if purpose is not None:
        page.locator(f'.chip[data-purpose="{purpose}"]').click()
        page.wait_for_timeout(60)
    if country is not None:
        page.locator("#countryPick").select_option(country)
        page.wait_for_timeout(60)
    page.locator("#dep").fill(dep or "")
    page.locator("#nights").select_option(str(nights))
    page.locator("#exp").fill(exp or "")
    if overnight:
        page.locator("#overnight").check()
    else:
        page.locator("#overnight").uncheck()


def click_run(page):
    page.locator("#runBtn").click()
    page.wait_for_timeout(120)


def api_route_handler(payload=None, state=None):
    """state = {"mode": "ok"|"error"|"empty"|"empty_fields", "hits": int} — 테스트 중 모드를 바꿔 [다시 시도] 복구를 검증.
    v4: language=en|ja 요청에는 MOCK_I18N 응답을 따로 돌려준다."""
    def handler(route):
        mode = state["mode"] if state else "ok"
        lang = (parse_qs(urlparse(route.request.url).query).get("language") or ["ko"])[0]
        if state is not None:
            if lang == "ko":
                state["hits"] = state.get("hits", 0) + 1
            else:
                state["i18n_hits"] = state.get("i18n_hits", 0) + 1
        if mode == "ok":
            if lang == "en":
                body = MOCK_I18N["en"]
            elif lang == "ja":
                body = MOCK_I18N["ja"]
            else:
                body = payload or LIVE_PAYLOAD
            route.fulfill(status=200, content_type="application/json; charset=utf-8", body=json.dumps(body, ensure_ascii=False))
        elif mode == "empty":
            empty = {"meta": {"generated_at": MOCK_GENERATED_AT, "api_version": "v2", "week_start": MOCK_WEEK_START},
                     "week_start": MOCK_WEEK_START, "total": 0, "rankings": []}
            route.fulfill(status=200, content_type="application/json; charset=utf-8", body=json.dumps(empty, ensure_ascii=False))
        elif mode == "empty_fields":
            ef = {"meta": {"generated_at": MOCK_GENERATED_AT, "api_version": "v2", "week_start": MOCK_WEEK_START},
                  "week_start": MOCK_WEEK_START, "total": 3,
                  "rankings": [{"name": "일본"}, {"name": "베트남", "rank": None, "score": None}, {"score": 12.0}]}
            route.fulfill(status=200, content_type="application/json; charset=utf-8", body=json.dumps(ef, ensure_ascii=False))
        else:
            route.fulfill(status=500, content_type="application/json; charset=utf-8",
                          body=json.dumps({"error": "Upstream request failed", "code": "UPSTREAM_ERROR"}))
    return handler


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--evidence", default=str(DEFAULT_EVIDENCE))
    ap.add_argument("--json-out", default="")
    args = ap.parse_args()

    ev = Path(args.evidence).resolve()
    ev.mkdir(parents=True, exist_ok=True)
    ck = Checker()
    buckets = {k: {"console": [], "pageerror": [], "requestfailed": [], "bad_response": [], "external": []}
               for k in ("desktop", "mobile", "subpages")}
    summary = {"samples": {}, "edges": {}, "pages": {}, "screenshots": [], "notes": {},
               "live_mock": {"week": "2026-53", "expected_share": SIX_SHARE, "avg_six": AVG_SIX, "avg_low": AVG_LOW}, "v4": {}, "v5": {}}

    srv, port = start_server(ROOT)
    base = f"http://127.0.0.1:{port}"
    url = f"{base}/index.html"
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch()

            # =====================================================================
            # (A) DESKTOP + 실시간 API HTTP 200 (모의 응답)
            # =====================================================================
            ctx = browser.new_context(viewport={"width": 1280, "height": 900}, locale="ko-KR",
                                      permissions=["clipboard-read", "clipboard-write"])
            live_state = {"mode": "ok", "hits": 0}
            ctx.route("**/api/genrank/**", api_route_handler(state=live_state))
            page = ctx.new_page()
            live_reqs = []
            page.on("request", lambda r: live_reqs.append(r.url))
            monitor(page, base, buckets["desktop"])
            page.goto(url, wait_until="load")
            wait_api(page, "live")
            page.wait_for_function("() => document.querySelectorAll('#result [data-live-phrase]').length > 0", timeout=6000)

            # ---- 첫 화면 기본 ----
            ck.contains(page.title(), "여권검산", "index title")
            ck.contains(page.locator("h1").first.inner_text(), "AI가 1위로 꼽은 나라", "index h1")
            ck.eq(page.locator(".sample[data-sample]").count(), 5, "샘플 5종 개수")
            ck.eq(page.locator(".chip[data-purpose]").count(), 8, "여행 목적 칩 개수(전체+7질문)")
            ck.eq(page.locator("#countryPick option").count(), 13, "나라 직접 선택 옵션(빈값+12개국)")
            # ---- v5: 첫 화면 기본 예시 결과 (인기 전체 TOP 5 × 3월 도쿄 샘플 날짜) — 실시간 API 응답 수신 후 재렌더 ----
            ck.ok(page.locator("#result").is_visible(), "v5: 첫 화면 기본 예시 결과 표시(숨김 아님)")
            ck.eq(page.locator("#result .country-card").count(), 5, "v5: 첫 화면 기본 결과 카드 5장(인기 전체 TOP 5)")
            ck.eq([c.get_attribute("data-country") for c in page.locator("#result .country-card").all()],
                  ["베트남", "일본", "태국", "대만", "이탈리아"], "v5: 기본 예시 카드 순서 = 실시간 API 상위 5개국")
            ck.eq(page.locator("#dep").input_value(), "2027-03-12", "v5: 기본 예시 출국일 입력값")
            ck.eq(page.locator("#nights").input_value(), "3", "v5: 기본 예시 기간")
            ck.eq(page.locator("#exp").input_value(), "2027-08-20", "v5: 기본 예시 만료일")
            ck.eq(page.locator("#purposeChips .chip.is-active").get_attribute("data-purpose"), "all", "v5: 기본 예시 목적 = 인기 전체")
            ck.contains(page.locator("#result .result-eyebrow").inner_text(), "실시간 API · 2026-53주 · 50개국 수신", "v5: 기본 결과 카드 상단 실시간 API 문구")
            ck.contains(page.locator("#resultOrigin").inner_text(), "실시간 API · 2026-53주 · 50개국 수신", "v5: 기본 결과 출처 줄 실시간 API 문구")
            ck.eq(page.evaluate("() => window.__PASSPORT_CHECK__.apiConfig()"), {"slowMs": 1200, "timeoutMs": 8000}, "v5: API 지연 1200ms·타임아웃 8000ms 상수")
            ck.eq(live_state["hits"], 1, "페이지 열 때 실시간 API 1회 호출")
            ck.ok(any("/api/genrank/categories/places-travel-countries/rankings?language=ko&limit=50" in u for u in live_reqs),
                  "브라우저가 요청한 URL = /api/genrank/categories/places-travel-countries/rankings?language=ko&limit=50")
            # v4: 다국어 지수(en·ja) 요청·응답 (ko 응답 직후 각각 1회)
            page.wait_for_function("() => { const x = window.__PASSPORT_CHECK__.i18n(); return x.en && x.en.state === 'live' && x.ja && x.ja.state === 'live'; }", timeout=6000)
            ck.eq(live_state.get("i18n_hits"), 2, "v4: 페이지 열 때 en·ja 지수 각 1회 호출(i18n_hits=2)")
            ck.ok(any("rankings?language=en&limit=50" in u for u in live_reqs), "v4: 영어(북미) 지수 실시간 요청 URL")
            ck.ok(any("rankings?language=ja&limit=50" in u for u in live_reqs), "v4: 일본어 지수 실시간 요청 URL")

            # ---- v3: data.js 검증 URL 집합 (모든 GenRank 링크 감사의 기준) ----
            DATA = page.evaluate("() => window.__PASSPORT_CHECK__.DATA")
            cat_url = DATA["meta"]["categoryUrl"]
            ent_url = {n: c["entityUrl"] for n, c in DATA["countries"].items()}
            q_urls = {p["id"]: p["qUrl"] for p in DATA["purposes"]}
            purp_items = {p["id"]: [it["name"] for it in p["items"]] for p in DATA["purposes"]}
            allowed_gr = {cat_url, "https://www.genrank.com/methodology"} | set(ent_url.values()) | set(q_urls.values())
            ck.eq(cat_url, "https://www.genrank.com/ko-kr/c/places-travel-countries", "data.js categoryUrl = 검증된 GenRank 국가 카테고리 URL")
            ck.eq(len(ent_url), 12, "data.js 나라별 GenRank entityUrl 12개")
            ck.eq(len(q_urls), 7, "data.js 질문별 GenRank qUrl 7개")
            today_iso = page.evaluate("() => window.__PASSPORT_CHECK__.today()")
            summary["v3"] = {"today": today_iso}

            # ---- v3: 1280×720 첫 화면에서 바로 쓰기 ----
            page.set_viewport_size({"width": 1280, "height": 720})
            page.wait_for_timeout(300)
            fb = page.evaluate("""() => { const q = s => { const el = document.querySelector(s); if (!el) return null; const r = el.getBoundingClientRect(); return {top: r.top, bottom: r.bottom, left: r.left, right: r.right}; };
                 return {dep: q('#dep'), nights: q('#nights'), exp: q('#exp'), run: q('#runBtn'), sample: q('.sample[data-sample]'), form: q('#checkForm'), api: q('#apiStatus'), vw: window.innerWidth, vh: window.innerHeight}; }""")
            for key in ("dep", "nights", "exp", "run", "sample"):
                b = fb[key]
                ck.ok(b and b["top"] >= 0 and b["bottom"] <= 720 and b["left"] >= 0 and b["right"] <= 1280,
                      f"1280×720 첫 화면 안에 검산기 '{key}'가 통째로 보임 (box={b})")
            ck.ok(fb["form"]["top"] < 400, f"1280×720 검산기 폼이 히어로 바로 아래 (form.top={round(fb['form']['top']) if fb['form'] else None})")
            ck.eq(page.evaluate("() => { const d = document.querySelector('.hero-more'); return d ? d.open : null; }"), False, "설명 불릿은 접힌 details로 결과 아래로 이동")
            ck.eq(page.locator(".hero .rule-board, .hero .hero-points").count(), 0, "히어로에 규칙 비교판/설명 불릿 없음(간결)")
            ck.ok(page.evaluate("() => !!document.querySelector('#checker .hero-more .hero-points li')"), "4가지 특징 불릿은 접힌 details 안에 유지")
            ck.eq(page.evaluate("() => document.documentElement.scrollWidth - window.innerWidth"), 0, "1280 첫 화면 가로 넘침 0")
            page.screenshot(path=str(ev / "genrank-v3-desktop-fold.png"))
            ck.ok((ev / "genrank-v3-desktop-fold.png").stat().st_size > 10000, "증거 캡처: genrank-v3-desktop-fold.png")
            # v4 증거: 1280×720 첫 화면
            shot = ev / "genrank-v4-desktop-fold.png"
            page.screenshot(path=str(shot))
            ck.ok(shot.stat().st_size > 10000, "증거 캡처: genrank-v4-desktop-fold.png")
            summary["screenshots"].append({"path": str(shot), "size": shot.stat().st_size})
            summary["v3"]["desktop_fold"] = {k: (round(v["top"], 1), round(v["bottom"], 1)) if v else None for k, v in fb.items() if isinstance(v, dict)}
            page.set_viewport_size({"width": 1280, "height": 900})
            page.wait_for_timeout(250)

            # ---- v3: 질문 칩 8개 + GenRank 상태 막대 링크 ----
            chip_links = page.evaluate("() => [...document.querySelectorAll('#purposeChips .chip-wrap')].map(w => ({btn: w.querySelector('.chip').getAttribute('data-purpose'), href: (w.querySelector('a.chip-src') || {}).href || '', label: (w.querySelector('a.chip-src') || {}).textContent || ''}))")
            ck.eq(len(chip_links), 8, "질문 칩 8개 모두 옆에 GenRank 링크(↗)를 가짐")
            ck.ok(all(l["href"] == (cat_url if l["btn"] == "all" else q_urls[l["btn"]]) for l in chip_links), "질문 칩 링크 href = data.js의 카테고리/질문 qUrl")
            ck.ok(all("↗" in l["label"] for l in chip_links), "질문 칩 링크 라벨에 ↗ 표시")
            api_link = page.locator("#apiStatus a.api-src")
            ck.eq(api_link.count(), 1, "#apiStatus에 GenRank 카테고리 원문 링크")
            ck.eq(api_link.get_attribute("href"), cat_url, "#apiStatus 링크 href = 카테고리 원문")
            ck.contains(api_link.inner_text(), "GenRank.com 카테고리 원문", "#apiStatus 링크 문구")

            # ---- 실시간 API 상태 막대·배지 ----
            bar = page.locator("#apiStatus")
            ck.eq(bar.get_attribute("data-api-state"), "live", "API 상태 막대 data-api-state=live")
            bar_txt = bar.inner_text()
            # ---- v5: '실시간 API · {측정 주} · {count}개국 수신' 문구 일관성 ----
            v5_live_phrase = "실시간 API · 2026-53주 · 50개국 수신"
            page.wait_for_function("(p) => { const el = document.querySelector('#crossInsights [data-cross-live]'); return el && el.innerText.includes(p); }", arg=v5_live_phrase, timeout=6000)
            ck.contains(bar_txt, v5_live_phrase, "v5: #apiStatus 실시간 API 문구 일관")
            ck.contains(page.locator("#result .result-eyebrow").inner_text(), v5_live_phrase, "v5: 결과 카드 상단 실시간 API 문구 일관")
            ck.contains(page.locator("#resultOrigin").inner_text(), v5_live_phrase, "v5: #resultOrigin 실시간 API 문구 일관")
            ck.contains(page.locator("#crossInsights [data-cross-live]").inner_text(), v5_live_phrase, "v5: #crossInsights 실시간 API 문구 일관")
            ck.contains(page.locator("#crossStatus").inner_text(), v5_live_phrase, "v5: #crossStatus 실시간 API 문구 일관")
            ck.contains(page.locator("#paradoxStatus").inner_text(), v5_live_phrase, "v5: #paradoxStatus 실시간 API 문구 일관")
            ck.eq(bar.get_attribute("data-slow-ms"), "1200", "v5: #apiStatus data-slow-ms=1200")
            ck.eq(bar.get_attribute("data-timeout-ms"), "8000", "v5: #apiStatus data-timeout-ms=8000")
            ck.contains(bar_txt, "실시간 API 응답", "API 상태 막대: 실시간 API 응답")
            ck.contains(bar_txt, "GenRank.com API v2", "API 상태 막대: API v2")
            ck.contains(bar_txt, "2026-53주", "API 상태 막대: 측정 주(API week_start)")
            ck.contains(bar_txt, "86개국 중 50개국 수신", "API 상태 막대: 수신 국가 수(total/rankings)")
            ck.contains(bar_txt, "생성 2026-12-27 09:47 KST", "API 상태 막대: meta.generated_at → KST")
            ck.eq(page.locator("#apiReloadBtn").inner_text().strip(), "다시 불러오기", "다시 불러오기 버튼")
            ck.eq(page.locator("#modeBadge").get_attribute("data-mode"), "live", "상단 배지 data-mode=live")
            ck.contains(page.locator("#modeBadge").inner_text(), "실시간 API · 2026-53주", "상단 배지 실시간 API 주차")
            ck.eq(page.locator(".hero .eyebrow [data-week-label]").inner_text(), "2026-53", "히어로 측정 주 라벨 실시간 갱신")
            ck.eq(page.locator("#purposeWeek").inner_text(), "· 2026-53주", "선택 질문 측정 주 실시간 갱신")

            # ---- 첫 HTML(정적) ----
            html = urllib.request.urlopen(url, timeout=10).read().decode("utf-8")
            ck.contains(html, "AI가 1위로 꼽은 나라", "첫 HTML 정적 본문")
            ck.contains(html, "출처: GenRank.com", "첫 HTML 출처 표기")
            ck.contains(html, "AI 추천 역설 리포트", "첫 HTML 역설 리포트 섹션")
            ck.contains(html, "내 여권 저장", "첫 HTML 내 여권 저장 카드")
            ck.contains(html, "6곳(57.8%)", "첫 HTML 역설 리포트(스냅샷 기준) 정적 문구")
            ck.contains(html, "application/ld+json", "첫 HTML JSON-LD")
            ck.contains(html, "FAQPage", "JSON-LD FAQPage")
            ck.contains(html, f'rel="canonical" href="{SITE_URL}/"', "canonical 유지 (Cloudflare Pages pretty URL)")
            ck.contains(html, f'property="og:url" content="{SITE_URL}/"', "og:url 유지 (Cloudflare Pages pretty URL)")
            ck.ok("noindex" not in html.lower(), "noindex 없음")
            robots = urllib.request.urlopen(f"{base}/robots.txt", timeout=10).read().decode("utf-8")
            ck.contains(robots, f"Sitemap: {SITE_URL}/sitemap.xml", "robots.txt Sitemap 유지")
            sm = urllib.request.urlopen(f"{base}/sitemap.xml", timeout=10).read().decode("utf-8")
            ck.eq(sm.count("<loc>"), 20, "sitemap URL 20개 유지")
            # ---- v3 정적 첫 HTML: 스트립·탈락 점수 카드·질문 원문 링크 ----
            ck.contains(html, 'id="hurdleStrip"', "첫 HTML에 6개월 오해 바로잡기 스트립")
            ck.contains(html, 'id="lossCard"', "첫 HTML에 내 여권 탈락 점수 카드")
            ck.contains(html, "lossShare", "첫 HTML에 탈락 점수 %(정적)")
            ck.eq(html.count("chip-src"), 8, "첫 HTML 질문 칩 GenRank 링크 8개")
            ck.eq(html.count("tbl-gr"), 12, "첫 HTML 규칙 표 나라별 GenRank 링크 12개")
            ck.eq(html.count("rec-glink"), 7, "첫 HTML 질문별 추천 행 GenRank 질문 링크 7개")
            ck.eq(html.count('class="rec-item"'), 21, "첫 HTML 질문별 추천 21개 나라 = GenRank 나라 링크")
            ck.eq(html.count('class="db-link '), 0, "불필요 클래스 없음")
            idx_links = re.findall(r'href="(https://www\.genrank\.com[^"]*)"', html)
            ck.ok(len(idx_links) >= 80, f"첫 HTML GenRank.com 링크 {len(idx_links)}개(전 데이터 포인트)")
            ck.ok(set(idx_links) <= allowed_gr, f"첫 HTML GenRank 링크 전부 검증 URL 집합 안 (밖={sorted(set(idx_links) - allowed_gr)[:3]})")
            ck.ok('href=""' not in html, "빈 href 없음(index)")

            # ---- v5: 초기 HTML(JS 실행 전) — '스냅샷/저장 자료' 오인 문구 제거 · 상태 대응 안내 · 기본 결과 다음 행동 ----
            ck.ok("저장 자료" not in html, "v5: 초기 HTML에 '저장 자료' 문구 없음")
            ck.ok("저장 스냅샷" not in html, "v5: 초기 HTML에 '저장 스냅샷' 문구 없음(오류 안내만 임시 스냅샷)")
            ck.ok('data-mode="snapshot"' not in html, "v5: 초기 HTML 상단 배지 data-mode=snapshot 없음")
            ck.ok('id="modeBadge" data-mode="loading"' in html, "v5: 초기 HTML 상단 배지 data-mode=loading")
            ck.contains(html, 'id="modeBadge" data-mode="loading" title="실시간 GenRank API 불러오는 중…">API 연결 중…</span>', "v5: 초기 배지 문구 'API 연결 중…'")
            init_m = re.search(r'<div class="api-status" id="apiStatus"([^>]*)>(.*?)</div>', html, re.S)
            ck.ok(init_m is not None, "v5: 초기 #apiStatus 존재")
            if init_m:
                ck.contains(init_m.group(1), 'data-api-state="loading"', "v5: 초기 #apiStatus data-api-state=loading")
                ck.contains(init_m.group(1), 'data-slow-ms="1200"', "v5: 초기 #apiStatus data-slow-ms=1200")
                ck.contains(init_m.group(1), 'data-timeout-ms="8000"', "v5: 초기 #apiStatus data-timeout-ms=8000")
                ck.contains(init_m.group(2), "실시간 API 불러오는 중…", "v5: 초기 #apiStatus '실시간 API 불러오는 중…'")
                ck.not_contains(init_m.group(2), "스냅샷", "v5: 초기 #apiStatus에 스냅샷 문구 없음")
            guide_m = re.search(r'<p class="api-guide" id="apiStateGuide".*?</p>', html, re.S)
            ck.ok(guide_m is not None, "v5: 초기 #apiStateGuide 상태 대응 안내 존재")
            gtxt = guide_m.group(0) if guide_m else ""
            ck.contains(gtxt, 'data-guide="slow"', "v5: 상태 안내 — 지연 항목")
            ck.contains(gtxt, "1.2초", "v5: 상태 안내 — 1.2초 지연 경고")
            ck.contains(gtxt, "8초", "v5: 상태 안내 — 8초 타임아웃")
            ck.contains(gtxt, "AbortController", "v5: 상태 안내 — AbortController")
            ck.contains(gtxt, 'data-guide="empty"', "v5: 상태 안내 — 빈 결과 항목")
            ck.contains(gtxt, 'data-guide="error"', "v5: 상태 안내 — 오류 항목")
            ck.contains(gtxt, "임시 스냅샷 표시 중", "v5: 상태 안내 — 오류 시 임시 스냅샷 표시 중")
            ck.contains(gtxt, "다시 시도", "v5: 상태 안내 — 다시 시도")
            for pid in ("paradoxStatus", "crossStatus"):
                pm = re.search(rf'<p class="[^"]*" id="{pid}">(.*?)</p>', html, re.S)
                pt = pm.group(1) if pm else ""
                ck.contains(pt, "실시간 GenRank API 불러오는 중…", f"v5: 초기 #{pid} = 실시간 GenRank API 불러오는 중…")
                ck.not_contains(pt, "저장 스냅샷", f"v5: 초기 #{pid}에 저장 스냅샷 문구 없음")
            res_open = re.search(r'<div id="result" class="result"([^>]*)>', html)
            ck.ok(res_open is not None and "hidden" not in res_open.group(1), "v5: 초기 #result 숨김 아님(정적 기본 결과 표시)")
            ck.eq(html.count('class="country-card"'), 5, "v5: 초기 HTML 기본 결과 카드 5장")
            ck.contains(html[:html.find('<section id="paradox"')], "실시간 GenRank API 불러오는 중…", "v5: 초기 검산기 영역 결과 상단 '실시간 GenRank API 불러오는 중…'")
            ck.not_contains(html, "질문 결과 스냅샷", "v5: 초기 HTML에 '질문 결과 스냅샷' 기본 표시 없음")
            rm = re.search(r'<div id="result".*?(?=<div class="my-passport")', html, re.S)
            rhtml = rm.group(0) if rm else ""
            ck.contains(rhtml, "최소 손실 대안 1클릭 전환", "v5: 정적 기본 결과 — 최소 손실 대안 1클릭 전환")
            ck.ok(len(re.findall(r'data-jump-country="[^"]+"', rhtml)) >= 1, "v5: 정적 기본 결과 — data-jump-country 버튼")
            ck.contains(rhtml, 'href="https://www.gov.kr/portal/service/serviceInfo/126200000030"', "v5: 정적 기본 결과 — 정부24 온라인 재발급 외부 링크")
            ck.contains(rhtml, "정부24 여권 재발급 신청", "v5: 정적 기본 결과 — 정부24 링크 문구")
            ck.contains(rhtml, "온라인 재발급", "v5: 정적 기본 결과 — 온라인 재발급 문구")
            ck.contains(rhtml, "재발급 마지노선 .ics 저장", "v5: 정적 기본 결과 — 재발급 마지노선 .ics 저장 버튼")
            ck.ok(len(re.findall(r'data-card-ics="[^"]+"', rhtml)) >= 1, "v5: 정적 기본 결과 — data-card-ics 버튼")
            ck.contains(rhtml, "출국 전 체크리스트", "v5: 정적 기본 결과 — 출국 전 체크리스트")
            ck.ok(len(re.findall(r'data-checklist-toggle="[^"]+"', rhtml)) >= 1, "v5: 정적 기본 결과 — data-checklist-toggle 버튼")
            ck.ok(len(re.findall(r'class="checklist" data-checklist=', rhtml)) >= 1, "v5: 정적 기본 결과 — 체크리스트 패널")
            ck.ok("스냅샷" not in rhtml, "v5: 정적 기본 결과에 스냅샷 문구 없음")
            ck.ok('id="receiptCard"' in rhtml and 'id="receiptCanvas"' in rhtml, "v5: 정적 기본 결과에 탑승권(#receiptCard) 포함")
            summary["v5"]["initial_html"] = {"result_visible": bool(res_open and "hidden" not in res_open.group(1)), "country_cards": html.count('class="country-card"'),
                                          "has_guide": guide_m is not None, "snapshot_word_count": html.count("스냅샷")}

            # ---- AI 추천 역설 리포트 (실시간 API 응답으로 재계산) ----
            hero_txt = page.locator("#paradoxHero").inner_text()
            ck.contains(hero_txt, f"상위 10곳 중 6곳({SIX_SHARE}%)이 여권 6개월을 요구합니다", "역설 히어로: 6개월 비중 재계산")
            ck.contains(hero_txt, "1위 베트남(555.1점)은 6개월", "역설 히어로: 1위 베트남(API)은 6개월")
            ck.contains(hero_txt, "2위 일본(512.3점)은 0개월", "역설 히어로: 2위 일본(API)은 0개월")
            ck.not_contains(hero_txt, "57.8%", "역설 히어로: 스냅샷 값(57.8%)이 아님")
            pbars = page.locator("#paradoxBody .pbar")
            ck.eq(pbars.count(), 10, "역설 차트 막대 10개")
            ck.eq(pbars.nth(0).get_attribute("data-name"), "베트남", "막대 1위 = API 1위 베트남")
            ck.eq(pbars.nth(0).get_attribute("data-hurdle"), "6", "막대 1위 허들 6개월")
            ck.contains(pbars.nth(0).inner_text(), "555.1", "막대 1위 점수 555.1(API)")
            ck.eq(pbars.nth(1).get_attribute("data-name"), "일본", "막대 2위 = API 2위 일본")
            ck.eq(pbars.nth(1).get_attribute("data-hurdle"), "0", "막대 2위 허들 0개월")
            ck.contains(pbars.nth(1).inner_text(), "512.3", "막대 2위 점수 512.3(API)")
            ck.eq(pbars.nth(0).locator(".hbar i.on").count(), 6, "허들 칸 6개 on")
            ck.eq(pbars.nth(1).locator(".hbar i.on").count(), 0, "허들 칸 0개 on")
            ins = page.locator("#paradoxInsights .insight-card")
            ck.eq(ins.count(), 4, "역설 인사이트 카드 4개")
            ins6 = page.locator('[data-insight="six-wall"]').inner_text()
            ck.contains(ins6, f"점수 비중 {SIX_SHARE}%", "인사이트①: 6개월 점수 비중(API 재계산)")
            ck.contains(ins6, f"합산 {SIX_SUM:.1f}점", "인사이트①: 6개월 합산 점수(API)")
            ck.contains(ins6, f"총점 {TOTAL_SUM:.1f}점", "인사이트①: 상위 10 총점(API)")
            ins2 = page.locator('[data-insight="score-hurdle"]').inner_text()
            ck.contains(ins2, "2위 일본(512.3점)은 0개월 기준, 1위 베트남(555.1점)은 6개월 기준", "인사이트②: 점수↔허들 역설(API)")
            ck.contains(ins2, f"평균 점수는 {AVG_SIX}점", "인사이트②: 6개월 평균(API)")
            ck.contains(ins2, f"4곳은 {AVG_LOW}점", "인사이트②: 0~3개월 평균(API)")
            ins3 = page.locator('[data-insight="best-alt"]').inner_text()
            ck.contains(ins3, "최고 점수는 일본(512.3점)", "인사이트③: 고점수·저허들 대안(API)")
            ck.contains(ins3, "이탈리아 177.9점(3개월)", "인사이트③: 저허들 목록")
            ins4 = page.locator('[data-insight="mentions"]').inner_text()
            ck.contains(ins4, "가장 많이 언급된 나라는 일본(90회)", "인사이트④: 패널 언급 1위")
            ck.contains(ins4, "베트남 87회(4개 질문)", "인사이트④: 패널 언급 2위")
            ck.contains(page.locator("#paradoxStatus").inner_text(), "실시간 API 응답", "역설 리포트 상태: 실시간 API 응답")
            ck.contains(page.locator("#paradoxStatus").inner_text(), "2026-53주", "역설 리포트 상태: 2026-53주")
            summary["notes"]["paradox_live_hero"] = hero_txt.replace("\n", " ")[:160]

            # ---- v3: 역설 리포트 GenRank 링크 감사 (히어로·막대 10행·6개월 오해 스트립) ----
            ph_links = page.evaluate("() => [...document.querySelectorAll('#paradoxHero .ph-links a')].map(a => a.getAttribute('href'))")
            ck.ok(cat_url in ph_links, "역설 히어로 옆 GenRank 카테고리 순위 원문 링크")
            pbl = page.evaluate("""() => [...document.querySelectorAll('#paradoxBody .pbar')].map(li => ({name: li.dataset.name, nameHref: (li.querySelector('.pb-name a') || {}).getAttribute ? li.querySelector('.pb-name a').getAttribute('href') : '', linkHref: (li.querySelector('a.pb-link') || {}).getAttribute ? li.querySelector('a.pb-link').getAttribute('href') : '', linkText: (li.querySelector('a.pb-link') || {}).textContent || ''}))""")
            ck.eq(len(pbl), 10, "역설 막대 10행 모두 링크 요소 존재")
            ck.ok(all(r["nameHref"] == ent_url[r["name"]] and r["linkHref"] == ent_url[r["name"]] for r in pbl), "역설 막대 10행 각각 그 나라 GenRank 페이지 링크(이름+↗)")
            ck.ok(all("↗" in r["linkText"] for r in pbl), "역설 막대 각 행 링크 라벨 ↗")
            ck.eq(page.locator("#paradoxBody .pbar a[href*='genrank.com']").count(), 20, "역설 막대 GenRank 링크 20개(10행×2)")
            hs = page.evaluate("""() => [...document.querySelectorAll('#hurdleStrip .hs-item')].map(it => ({id: it.dataset.hs, months: it.dataset.months, text: it.innerText || '', hrefs: [...it.querySelectorAll('a')].map(a => a.getAttribute('href'))}))""")
            ck.eq([h["id"] for h in hs], ["jp", "mv", "sc", "sea"], "6개월 오해 스트립 4칸: 일본·몰디브·셰겐·6개월 8개국")
            ck.eq([h["months"] for h in hs], ["0", "1", "3", "6"], "스트립 개월 수 0·1·3·6")
            ck.ok(all(h["hrefs"] and all(u in ent_url.values() for u in h["hrefs"]) for h in hs), "스트립 칸마다 나라 GenRank 페이지 링크(검증 URL)")
            ck.contains(hs[0]["text"], "일본", "스트립 일본")
            ck.contains(hs[0]["text"], "#2", "스트립 일본 순위가 실시간 API 값(#2)")
            ck.contains(hs[0]["text"], "512.3", "스트립 일본 점수가 실시간 API 값(512.3)")
            ck.contains(hs[3]["text"], "555.1", "스트립 6개월 8개국 최고점 베트남 555.1(실시간 API)")
            ck.contains(hs[3]["text"], "+6곳", "스트립 6개월 8개국 +6곳 표시")

            # ---- v3: 내 여권 탈락 점수 계산기 (동적) ----
            four_exp = (date.fromisoformat(today_iso) + timedelta(days=122)).isoformat()
            page.locator("#lossExp").fill(four_exp)
            page.wait_for_timeout(200)
            exp4 = page.evaluate("(e) => window.__PASSPORT_CHECK__.loss(e)", four_exp)
            ck.ok(exp4["failSum"] > 0 and 0 < exp4["share"] < 100, f"탈락 점수 계산: 4개월 남음 → 일부 탈락 (share={exp4['share']:.1f})")
            ck.eq(page.locator("#lossShare").inner_text(), f"{exp4['share']:.1f}%", "탈락 점수 % 동적 표시")
            ck.contains(page.locator("#lossPoints").inner_text(), f"{exp4['failSum']:,.1f}점", "탈락 점수 합계(콤마) 동적 표시")
            ck.contains(page.locator("#lossLine").inner_text(), four_exp, "탈락 점수 문장에 내 여권 만료일")
            ck.contains(page.locator("#lossLine").inner_text(), f"{exp4['share']:.1f}%", "탈락 점수 문장에 %")
            ck.eq(page.locator("#lossFailList .lr-item").count(), len(exp4["fails"]), "입국 불가 목록 개수 = 계산값")
            ck.eq(page.locator("#lossOkList .lr-item").count(), len(exp4["oks"]), "갈 수 있는 곳 목록 개수 = 계산값")
            ck.contains(page.locator("#lossSub").inner_text(), f"최고 점수는 {exp4['best']['name']}", "갈 수 있는 최고 점수 1위 표시")
            ck.eq(page.locator("#lossFailList a").count(), len(exp4["fails"]), "탈락 목록 나라마다 GenRank 링크")
            loss_hrefs = page.evaluate("() => [...document.querySelectorAll('#lossCard a')].map(a => a.getAttribute('href'))")
            ck.ok(loss_hrefs and set(loss_hrefs) <= allowed_gr and all(loss_hrefs), "탈락 점수 카드 링크 전부 검증 GenRank URL")
            # 1개월 남음 → 전부 탈락
            page.locator('[data-loss-quick="30"]').click()
            page.wait_for_timeout(200)
            one_exp = page.evaluate("() => window.__PASSPORT_CHECK__.lossExpValue()")
            exp1 = page.evaluate("(e) => window.__PASSPORT_CHECK__.loss(e)", one_exp)
            ck.eq(one_exp, (date.fromisoformat(today_iso) + timedelta(days=30)).isoformat(), "빠른 버튼 '1개월 남음' = 오늘+30일")
            ck.eq(page.locator("#lossExp").input_value(), one_exp, "빠른 버튼이 만료일 입력칸도 채움")
            ck.eq(page.locator("#lossShare").inner_text(), f"{exp1['share']:.1f}%", "1개월 남음 → 탈락 % 재계산")
            ck.contains(page.locator("#lossSub").inner_text(), "모두 불가", "전부 탈락 시 재발급 안내")
            # 6개월 남음 → 6개월 기준만 탈락
            page.locator('[data-loss-quick="182"]').click()
            page.wait_for_timeout(200)
            six_exp = page.evaluate("() => window.__PASSPORT_CHECK__.lossExpValue()")
            exp6 = page.evaluate("(e) => window.__PASSPORT_CHECK__.loss(e)", six_exp)
            ck.eq(page.locator("#lossShare").inner_text(), f"{exp6['share']:.1f}%", "6개월 남음 → 탈락 % 재계산")
            ck.ok(exp6["share"] < exp1["share"], "6개월 남음이 1개월 남음보다 탈락 % 낮음")
            ck.ok(all(r["months"] >= 6 for r in exp6["fails"]), "6개월 남음이면 탈락은 6개월 기준 나라뿐")
            summary["v3"]["loss"] = {"exp4": {"exp": four_exp, "share": round(exp4["share"], 1), "failSum": round(exp4["failSum"], 1), "best": exp4["best"]["name"] if exp4["best"] else None},
                                      "exp1": {"share": round(exp1["share"], 1)}, "exp6": {"share": round(exp6["share"], 1)}}

            # ---- v3: 탈락 점수 동적 캡처용 상태 복원(오늘+122일) ----
            page.locator("#lossExp").fill(four_exp)
            page.wait_for_timeout(200)

            # =====================================================================
            # v4: GenRank × 여권 규정 교차 발견 (#crossInsights · #cliffTimeline)
            # =====================================================================
            cliff_exp = (date.fromisoformat(today_iso) + timedelta(days=200)).isoformat()
            page.locator("#lossExp").fill(cliff_exp)
            page.wait_for_timeout(350)
            ck.eq(page.locator("#crossInsights .ci-card").count(), 4, "v4: 교차 발견 카드 4장(착시율·대안 쌍·절벽 타임라인·다국어 온도차)")
            for cid in ("blindSpot", "altPairs", "cliffCard", "cliffTimeline", "i18nCard"):
                ck.eq(page.locator("#" + cid).count(), 1, f"v4: #{cid} 존재")
            eb = expected_blind()
            btxt = page.locator("#blindSpot .ci-title").inner_text()
            ck.contains(btxt, f"상위 {eb['top10']['rows']}곳 중 6개월 규정 {eb['top10']['sixCount']}곳이 AI 점수의 {eb['top10']['p6']:.1f}%", "v4 ①: 착시율 제목 — 상위 10 6개월 규정 점수 비중")
            ck.contains(btxt, f"0~3개월 규정 {eb['top10']['lowCount']}곳은 {eb['top10']['p03']:.1f}%뿐입니다 — 착시율 +{eb['top10']['index']:.1f}%p · {eb['top10']['ratio']:.2f}배", "v4 ①: 착시율 제목 — 0~3개월 비중·차이·배율")
            t10 = page.locator('#blindSpot .bs-row[data-tier="top10"]').inner_text()
            ck.contains(t10, f"상위 10곳 · 규정 대조 {eb['top10']['rows']}곳", "v4 ①: 상위 10곳 기준 캡션")
            ck.contains(t10, f"총점 {eb['top10']['total']:,.1f}점 · 착시율 +{eb['top10']['index']:.1f}%p", "v4 ①: 상위 10곳 총점·착시율")
            ck.contains(t10, f"6개월 규정 {eb['top10']['sixCount']}곳", "v4 ①: 상위 10곳 6개월 규정 나라 수")
            ck.contains(t10, f"{eb['top10']['p6']:.1f}% · {eb['top10']['sixScore']:,.1f}점", "v4 ①: 상위 10곳 6개월 점수 비중·합계")
            ck.contains(t10, f"{eb['top10']['p03']:.1f}% · {eb['top10']['lowScore']:,.1f}점", "v4 ①: 상위 10곳 0~3개월 점수 비중·합계")
            t50 = page.locator('#blindSpot .bs-row[data-tier="top50"]').inner_text()
            ck.contains(t50, f"상위 50곳 안 규정 대조 {eb['top50']['rows']}개국", "v4 ①: 상위 50곳(규정 대조 12개국) 캡션")
            ck.contains(t50, f"{eb['top50']['p6']:.1f}% · {eb['top50']['sixScore']:,.1f}점", "v4 ①: 상위 50곳 6개월 점수 비중(API 재계산)")
            ck.contains(t50, f"착시율 +{eb['top50']['index']:.1f}%p", "v4 ①: 상위 50곳 착시율")
            bs_w = page.evaluate("() => [...document.querySelectorAll('#blindSpot .bs-bar span')].map(s => Math.round(parseFloat(s.style.width)))")
            ck.eq(bs_w, [round(eb["top10"]["p6"]), round(eb["top10"]["p03"]), round(eb["top50"]["p6"]), round(eb["top50"]["p03"])], "v4 ①: 막대 폭 = 점수 비중(%)")

            ep = expected_pairs()
            pitems = page.evaluate("() => [...document.querySelectorAll('#altPairs .ap-item')].map(li => ({strict: li.dataset.strict, alt: li.dataset.alt, text: li.innerText}))")
            ck.eq([(p["strict"], p["alt"]) for p in pitems], [(p["strict"], p["alt"]) for p in ep], "v4 ②: 대안 쌍 TOP 3 = 점수 차이가 가장 작은 문턱 낮은 쌍")
            for p, dom in zip(ep, pitems):
                ck.contains(dom["text"], f"문턱 −{p['drop']}개월", f"v4 ②: {p['strict']}→{p['alt']} 문턱 하락 표기")
                ck.contains(dom["text"], f"점수 차 {p['abs']:.1f}점", f"v4 ②: {p['strict']}→{p['alt']} 점수 차 표기")
                sign = "+" if p["diff"] < 0 else ("−" if p["diff"] > 0 else "")
                if p["diff"] != 0:
                    ck.contains(dom["text"], f"{sign}{abs(p['diff']):.1f}점", f"v4 ②: {p['strict']}→{p['alt']} 점수 방향")

            ec = expected_cliff(cliff_exp, today_iso)
            ck.contains(page.locator("#cliffCard .ci-title").inner_text(), f"여권 {cliff_exp} 만료 기준", "v4 ③: 절벽 타임라인 — 내 여권 만료일 기준")
            ck.contains(page.locator("#cliffCard .ci-title").inner_text(), f"{ec['start']:.1f}%", "v4 ③: 오늘 출국 기준 갈 수 있는 점수 비중")
            clitems = page.evaluate("() => [...document.querySelectorAll('#cliffTimeline .cl-item')].map(li => ({cliff: li.dataset.cliff, date: li.dataset.date, text: li.innerText}))")
            ck.eq([(c["date"], c["cliff"]) for c in clitems], [(c["date"], str(c["months"])) for c in ec["cliffs"]], "v4 ③: 절벽 날짜·개월(6→3→1→0) = 만료일 기준 마지막 입국일")
            for c, dom in zip(ec["cliffs"], clitems):
                ck.contains(dom["text"], f"D-{c['dday']}", f"v4 ③: {c['date']} 절벽 D-day")
                ck.contains(dom["text"], f"AI 점수 −{c['drop']:.1f}%", f"v4 ③: {c['date']} 사라지는 AI 점수 비중")
                ck.contains(dom["text"], f"남는 비중 {c['after']:.1f}%", f"v4 ③: {c['date']} 절벽 이후 남는 비중")
            ck.contains(page.locator('#cliffTimeline .cl-item[data-cliff="6"]').inner_text(), "6개월 절벽", "v4 ③: 6개월 절벽 라벨")
            ck.contains(page.locator('#cliffTimeline .cl-item[data-cliff="0"]').inner_text(), "0개월(일본) 절벽", "v4 ③: 0개월(일본) 절벽 라벨 — 일본 외 전면 불가")
            cpath = page.locator("#cliffTimeline svg path.cliff-step").get_attribute("d") or ""
            ck.eq(cpath.count("L"), 2 * len(ec["cliffs"]) + 1, "v4 ③: SVG 단계형(스텝) 경로 — 절벽마다 수평→수직 하강")
            csvg_txt = page.locator("#cliffTimeline svg").text_content() or ""
            for c in ec["cliffs"]:
                ck.contains(csvg_txt, f"−{c['drop']:.1f}%", f"v4 ③: SVG 절벽 라벨 −{c['drop']:.1f}%")
            ei = expected_i18n(cliff_exp, today_iso)
            ck.eq(page.locator("#i18nCard .i18n-col").count(), 3, "v4 ④: 한국어·영어·일본어 지수 3열")
            ck.eq(page.locator("#i18nCard .i18n-col").evaluate_all("els => els.map(e => e.dataset.lang)"), ["ko", "en", "ja"], "v4 ④: 열 순서 ko·en·ja")
            ck.eq(page.locator("#i18nCard .i18n-col").evaluate_all("els => els.map(e => e.dataset.state)"), ["live", "live", "live"], "v4 ④: 세 지수 모두 실시간 API 응답으로 계산")
            i18_title = page.locator("#i18nCard .ci-title").text_content() or ""
            g = ei["gap"]
            ck.contains(i18_title, f"최대 온도차는 {g['name']}", "v4 ④: 최대 온도차 나라(모의 응답 기준 재계산)")
            ck.contains(i18_title, f"한국어 {g['ko']}위", "v4 ④: 최대 온도차 — 한국어 순위")
            ck.contains(i18_title, f"영어(북미) {g['en']}위", "v4 ④: 최대 온도차 — 영어(북미) 순위")
            ck.contains(i18_title, f"일본어 {g['ja']}위" if g["ja"] else "일본어 미수록", "v4 ④: 최대 온도차 — 일본어 순위")
            ck.contains(i18_title, f"({g['gap']}계단)", "v4 ④: 최대 온도차 계단 수")
            icols = page.locator("#i18nCard .i18n-col").evaluate_all("els => els.map(e => e.innerText)")
            ck.eq(page.locator('#i18nCard .i18n-col[data-lang="ko"] .i18n-list li').count(), 10, "v4 ④: 한국어 TOP 10 행")
            ck.contains(icols[0], "베트남", "v4 ④: 한국어 1위 베트남(API 모의)")
            ck.contains(icols[1], "Japan", "v4 ④: 영어(북미) 1위 Japan")
            ck.contains(icols[1], "일본", "v4 ④: 영어 원어 이름 옆 한국어 이름 매핑")
            ck.contains(icols[1], "Portugal", "v4 ④: 영어 규정 미수록 나라")
            ck.contains(icols[1], "규정 미수록", "v4 ④: 규정 미수록 표시")
            ck.contains(icols[2], "台湾", "v4 ④: 일본어 1위 台湾")
            ck.contains(icols[2], "대만", "v4 ④: 일본어 원어 이름 한국어 매핑")
            for lang in ("ko", "en", "ja"):
                ex = ei["cols"][lang]
                ck.contains(icols[["ko", "en", "ja"].index(lang)], f"내 여권 생존율 {ex['survival']:.1f}%", f"v4 ④: {lang} 지수 TOP 10 내 여권 생존율")
                ck.contains(icols[["ko", "en", "ja"].index(lang)], f"규정 대조 {ex['known']}곳 중 가능 {ex['alive']}곳", f"v4 ④: {lang} 지수 생존율 근거(대조·가능 수)")
            cr = page.evaluate("(e) => { const c = window.__PASSPORT_CHECK__.cross(e); return {p6: c.blind[0].p6, pairs: c.pairs.map(p => [p.strict.name, p.alt.name]), cliffDates: c.cliff.cliffs.map(x => x.date), surv: [c.i18n.cols.ko.survival, c.i18n.cols.en.survival, c.i18n.cols.ja.survival], gap: c.i18n.gap.name}; }", cliff_exp)
            ck.ok(abs(cr["p6"] - eb["top10"]["p6"]) < 0.01, "v4: __PASSPORT_CHECK__.cross() 착시율 = 독립 계산값")
            ck.eq(cr["pairs"], [[p["strict"], p["alt"]] for p in ep], "v4: cross() 대안 쌍 = 독립 계산값")
            ck.eq(cr["cliffDates"], [c["date"] for c in ec["cliffs"]], "v4: cross() 절벽 날짜 = 독립 계산값")
            ck.ok(all(abs(a - b) < 0.01 for a, b in zip(cr["surv"], [ei["cols"]["ko"]["survival"], ei["cols"]["en"]["survival"], ei["cols"]["ja"]["survival"]])), "v4: cross() 언어별 생존율 = 독립 계산값")
            ck.eq(cr["gap"], g["name"], "v4: cross() 최대 온도차 나라 = 독립 계산값")
            cross_links = page.evaluate("() => [...document.querySelectorAll('#crossInsights a')].map(a => a.getAttribute('href'))")
            ck.ok(cross_links and set(cross_links) <= allowed_gr and all(cross_links), f"v4: 교차 발견 카드 링크 전부 검증 GenRank URL ({len(cross_links)}개)")
            cst = page.locator("#crossStatus").inner_text()
            ck.contains(cst, "실시간 API 응답", "v4: 교차 발견 상태 — 실시간 API 응답")
            ck.contains(cst, "2026-53주", "v4: 교차 발견 상태 — 실시간 측정 주")
            ck.contains(cst, "실시간 응답 기준", "v4: 교차 발견 상태 — en·ja 실시간 응답 기준")
            summary["v4"]["cross"] = {"blind_top10_p6": round(eb["top10"]["p6"], 1), "blind_top10_p03": round(eb["top10"]["p03"], 1), "blind_index": round(eb["top10"]["index"], 1),
                                      "pairs": [[p["strict"], p["alt"], round(p["abs"], 1), p["drop"]] for p in ep],
                                      "cliff_exp": cliff_exp, "cliffs": [{"date": c["date"], "months": c["months"], "dday": c["dday"], "drop": round(c["drop"], 1), "after": round(c["after"], 1)} for c in ec["cliffs"]],
                                      "i18n": {"gap": g, "survival": {k: round(v["survival"], 1) for k, v in ei["cols"].items()}}}
            page.evaluate("() => { const t = document.querySelector('.topbar'); if (t) t.style.position = 'static'; }")
            page.locator("#cross").scroll_into_view_if_needed()
            page.wait_for_timeout(250)
            shot = ev / "genrank-v4-desktop-insights.png"
            page.locator("#cross").screenshot(path=str(shot))
            page.evaluate("() => { const t = document.querySelector('.topbar'); if (t) t.style.position = ''; }")
            ck.ok(shot.stat().st_size > 30000, "증거 캡처: genrank-v4-desktop-insights.png")
            summary["screenshots"].append({"path": str(shot), "size": shot.stat().st_size})
            page.locator("#lossExp").fill(four_exp)
            page.wait_for_timeout(200)

            # ---- 스크린샷: 홈 / 역설 리포트 ----
            page.evaluate("window.scrollTo(0, 0)")
            page.wait_for_timeout(250)
            shot = ev / "genrank-v3-desktop-home.png"
            page.screenshot(path=str(shot))
            summary["screenshots"].append({"path": str(shot), "size": shot.stat().st_size})
            page.locator("#paradox").scroll_into_view_if_needed()
            page.wait_for_timeout(350)
            shot = ev / "genrank-v3-desktop-insights.png"
            page.screenshot(path=str(shot))
            summary["screenshots"].append({"path": str(shot), "size": shot.stat().st_size})
            shot = ev / "genrank-v3-desktop-paradox.png"
            page.evaluate("() => { const t = document.querySelector('.topbar'); if (t) t.style.position = 'static'; window.scrollTo(0, 0); }")
            page.wait_for_timeout(200)
            page.locator("#paradox").screenshot(path=str(shot))
            page.evaluate("() => { const t = document.querySelector('.topbar'); if (t) t.style.position = ''; }")
            summary["screenshots"].append({"path": str(shot), "size": shot.stat().st_size})

            # ---- 인기 전체 결과: API 응답이 순위·점수를 만든다 ----
            fill_form(page, purpose="all", dep="2027-01-10", nights=3, exp="2028-01-01")
            click_run(page)
            wait_result(page)
            s = result_snapshot(page)
            ck.eq([c["name"] for c in s["cards"]], ["베트남", "일본", "태국", "대만", "이탈리아"],
                  "인기 전체 카드 순서 = API 응답 순서(스냅샷은 일본이 1위)")
            ck.contains(s["cards"][0]["text"], "GenRank 555.1", "카드 1위 점수 = API 555.1")
            ck.contains(s["cards"][0]["text"], "실시간 API", "카드에 실시간 API 태그")
            ck.contains(s["cards"][1]["text"], "512.3", "카드 2위 점수 = API 512.3")
            ck.contains(s["eyebrow"], "2026-53주", "결과 eyebrow 측정 주 = API")
            ck.contains(s["eyebrow"], "실시간 API 응답", "결과 eyebrow 실시간 API 태그")
            ck.contains(s["origin"], "GenRank.com API v2 실시간 응답", "결과 출처 줄: API v2 실시간 응답")
            ck.contains(s["origin"], "GET /api/genrank/categories/places-travel-countries/rankings", "결과 출처 줄: API 경로")
            ck.contains(s["origin"], "86개국 중 50개국 수신", "결과 출처 줄: 수신 국가 수")
            ck.contains(s["origin"], "2026-12-27 09:47 KST", "결과 출처 줄: 생성 시각")
            ck.contains(s["note"], "GenRank.com", "결과 주석 출처 표기")
            ck.eq([c["verdict"] for c in s["cards"]], ["pass"] * 5, "인기 전체 판정(모두 가능)")
            ck.contains(s["headline"], "5곳 모두", "인기 전체 헤드라인")
            ck.contains(s["sticky"], "5/5 가능", "sticky 판정 요약 바 내용")
            ck.contains(s["sticky"], "베트남 가능", "sticky 판정 요약 바 나라별 판정")
            summary["notes"]["live_popular_order"] = [c["name"] for c in s["cards"]]
            # ---- v3: 결과 카드 점수·순위 옆 GenRank 링크 ----
            ck.eq([c["nearLinks"] for c in s["cards"]], [[cat_url, ent_url[c["name"]]] for c in s["cards"]], "인기 전체 카드마다 점수 옆 [GenRank 카테고리]+[이 나라 GenRank 페이지]")
            ck.ok(all(c["rankBadgeHref"] == cat_url for c in s["cards"]), "인기 전체 카드 순위 배지 → GenRank 카테고리 링크")
            origin_links = page.evaluate("() => [...document.querySelectorAll('#resultOrigin a')].map(a => a.getAttribute('href'))")
            ck.ok(cat_url in origin_links, "#resultOrigin에 GenRank 카테고리 원문 링크")

            page.locator("#apiStatus").scroll_into_view_if_needed()
            page.wait_for_timeout(300)
            shot = ev / "genrank-v3-desktop-result.png"
            page.screenshot(path=str(shot))
            summary["screenshots"].append({"path": str(shot), "size": shot.stat().st_size})

            # ---- 요약 복사 / .txt / .ics ----
            page.locator("#copyBtn").click()
            page.wait_for_function("() => document.querySelector('#copyStatus').textContent.includes('복사')", timeout=4000)
            clip = None
            try:
                clip = page.evaluate("navigator.clipboard.readText()")
            except Exception as e:  # noqa: BLE001
                ck.notes.append("clipboard readText 실패: " + str(e)[:120])
            if clip is not None:
                ck.contains(clip, "여권검산 결과", "클립보드: 결과 요약")
                ck.contains(clip, "실시간 응답", "클립보드: API 응답 기준")
                ck.contains(clip, "베트남 — 가능", "클립보드: 베트남 판정")
                ck.contains(clip, "출처: GenRank.com", "클립보드: 출처")
            with page.expect_download(timeout=6000) as dl_info:
                page.locator("#txtBtn").click()
            dl = dl_info.value
            txt_name = dl.suggested_filename
            ck.ok(txt_name.startswith("여권검산_") and txt_name.endswith(".txt"), f".txt 파일명 ({txt_name})")
            txt = Path(dl.path()).read_text(encoding="utf-8")
            ck.contains(txt, "여권검산 결과", ".txt 결과 헤더")
            ck.contains(txt, "GenRank.com API v2 실시간 응답", ".txt API 응답 기준")
            ck.contains(txt, "출처: GenRank.com", ".txt 출처")
            with page.expect_download(timeout=6000) as dl_info:
                page.locator("#icsBtn").click()
            dl2 = dl_info.value
            ics_name = dl2.suggested_filename
            ck.ok(ics_name.startswith("여권검산_일정_") and ics_name.endswith(".ics"), f".ics 파일명 ({ics_name})")
            ics = Path(dl2.path()).read_text(encoding="utf-8")
            ck.contains(ics, "BEGIN:VCALENDAR", ".ics VCALENDAR")
            ck.contains(ics, "DTSTART;VALUE=DATE:20280101", ".ics 여권 만료일")
            ck.contains(ics, "출국일 — 여권검산", ".ics 출국일")
            # ---- v3: 공유 링크 복사 (URL 쿼리 상태 유지) ----
            ck.contains(page.url, "purpose=all", "URL 상태: purpose=all")
            ck.contains(page.url, "dep=2027-01-10", "URL 상태: dep=2027-01-10")
            ck.contains(page.url, "nights=3", "URL 상태: nights=3")
            ck.contains(page.url, "exp=2028-01-01", "URL 상태: exp=2028-01-01")
            ck.eq(page.locator("#shareBtn").inner_text().strip(), "공유 링크 복사", "공유 링크 복사 버튼")
            page.locator("#shareBtn").click()
            page.wait_for_function("() => document.querySelector('#copyStatus').textContent.includes('공유 링크')", timeout=4000)
            clip2 = None
            try:
                clip2 = page.evaluate("navigator.clipboard.readText()")
            except Exception as e:  # noqa: BLE001
                ck.notes.append("clipboard readText 실패(share): " + str(e)[:120])
            if clip2 is not None:
                ck.contains(clip2, "dep=2027-01-10", "공유 링크 클립보드: dep")
                ck.contains(clip2, "exp=2028-01-01", "공유 링크 클립보드: exp")
                ck.contains(clip2, "purpose=all", "공유 링크 클립보드: purpose")
                ck.contains(clip2, "#checker", "공유 링크 클립보드: #checker")

            # ---- 샘플 5종 (질문별 스냅샷 + 실시간 국가 순위) ----
            samples = [
                ("tokyo", ["pass", "fail", "fail"], ["일본", "대만", "싱가포르"], "1곳 갈 수 있어요"),
                ("winter", ["fail", "fail", "fail"], ["태국", "베트남", "필리핀"], "아직 갈 수 있는 곳이 없어요"),
                ("parents", ["pass", "caution", "caution"], ["일본", "대만", "베트남"], "1곳 갈 수 있어요"),
                ("honeymoon", ["pass", "fail", "fail"], ["몰디브", "이탈리아", "스페인"], "1곳 갈 수 있어요"),
                ("history", ["fail", "pass", "fail"], ["이탈리아", "일본", "이집트"], "1곳 갈 수 있어요"),
            ]
            for sid, exp_verdicts, exp_names, exp_head in samples:
                page.locator(f'.sample[data-sample="{sid}"]').click()
                wait_result(page)
                s = result_snapshot(page)
                ck.eq([c["name"] for c in s["cards"]], exp_names, f"샘플 {sid} 나라 순서")
                ck.eq([c["verdict"] for c in s["cards"]], exp_verdicts, f"샘플 {sid} 판정")
                ck.contains(s["headline"], exp_head, f"샘플 {sid} 헤드라인")
                ck.ok(s["chartSvg"], f"샘플 {sid} 차트 SVG")
                ck.eq(s["chartRows"], 3, f"샘플 {sid} 차트 행 수")
                ck.ok(len(s["facts"]) >= 3, f"샘플 {sid} 사실 카드 3개 이상")
                ck.ok(s["genrankLinks"] >= 3, f"샘플 {sid} GenRank 링크")
                ck.ok(all(l.startswith("https://") for l in s["links"]), f"샘플 {sid} 외부 링크 https")
                ck.contains(s["note"], "GenRank.com", f"샘플 {sid} 출처 표기")
                ck.contains(s["origin"], "실시간 응답", f"샘플 {sid} 결과 출처 줄 실시간 API")
                summary["samples"][sid] = {"headline": s["headline"], "verdicts": [c["verdict"] for c in s["cards"]]}

            # ---- tokyo: 카드 안 다음 행동 (가능=체크리스트 / 불가=최고 점수 대안) ----
            page.locator('.sample[data-sample="tokyo"]').click()
            wait_result(page)
            s = result_snapshot(page)
            ck.contains(s["cards"][0]["text"], "+158일 여유", "일본 카드 여유 158일")
            ck.contains(s["cards"][1]["text"], "23일 부족", "대만 카드 23일 부족")
            ck.contains(s["cards"][0]["text"], "국가 #2 512.3", "질문 카드에도 실시간 국가 순위 표시(일본 #2 512.3)")
            ck.contains(s["cards"][0]["text"], "실시간 API", "질문 카드 실시간 API 태그")
            ck.contains(s["facts"][0], "일본은 6개월 규정이 없어요", "사실 카드: 일본 6개월 아님")
            ck.contains(s["chartText"], "161", "차트 잔여일 161일 표시")
            ck.eq(s["cards"][0]["naVerdict"], "pass", "가능 카드 next-actions=pass")
            ck.ok(all(x in s["cards"][0]["text"] for x in ["이 조건으로 일본 상세 규정 보기", "요약 복사", "검산표 .txt", "출국 전 체크리스트"]),
                  "가능 카드 다음 행동 3종(상세 규정·복사/.txt·체크리스트)")
            ck.eq(s["cards"][1]["naVerdict"], "fail", "불가 카드 next-actions=fail")
            ck.eq(s["cards"][1]["jump"], "japan", "불가 카드: 최고 점수 대안 = 일본")
            ck.contains(s["cards"][1]["text"], "내 여권으로 지금 갈 수 있는 최고 점수 AI 추천지", "불가 카드 대안 버튼 문구")
            ck.contains(s["cards"][1]["text"], "일본 — 512.3점", "불가 카드 대안 점수(API)")
            ck.contains(s["cards"][1]["text"], "정부24 여권 재발급 신청", "불가 카드: 정부24 링크")
            ck.contains(s["cards"][1]["text"], "재발급 알림 .ics 저장", "불가 카드: 재발급 알림 .ics")
            detail_href = page.locator('.country-card[data-country="일본"] .next-actions a[href*="countries/japan.html"]').get_attribute("href")
            ck.contains(detail_href, "countries/japan.html?dep=2027-03-12", "가능 카드 상세 규정 링크에 현재 조건")
            gov_href = page.locator('.country-card[data-country="대만"] .next-actions a[href*="gov.kr"]').get_attribute("href")
            ck.contains(gov_href, "gov.kr", "불가 카드 정부24 href")

            # ---- v4: 여권 생존 탑승권 / 탈락 영수증 (#receiptCard + Canvas PNG) ----
            ck.ok(page.locator("#receiptCard").is_visible(), "v4: 결과 아래 #receiptCard 노출")
            rt = page.locator("#receiptTitle").inner_text()
            ck.contains(rt, "출입국 판정 PASS", "v4: 탑승권 제목 PASS 도장(AI 1순위 일본 가능)")
            ck.contains(rt, "AI가 꼽은 TOP 3 중 내 여권 생존율 33.3%", "v4: 탑승권 제목 생존율 33.3%")
            rsum = page.locator("#receiptSummary").inner_text()
            ck.contains(rsum, "PASS · AI 1순위 일본 가능", "v4: 탑승권 요약 판정 도장")
            ck.contains(rsum, "33.3% — AI가 꼽은 TOP 3 중 1곳 가능 (1곳 가능 · 0곳 주의 · 2곳 불가)", "v4: 탑승권 요약 생존율 계산")
            ck.contains(rsum, "대만 · 192.8점 · 23일 부족 (입국일 기준 6개월)", "v4: 탑승권 요약 탈락한 최고 AI 추천 나라·부족 일수")
            alt_jp = BS.evaluate_rule("일본", "2027-03-12", 3, "2027-08-20", False)
            ck.contains(rsum, f"일본 · 512.3점 · 체류 기간 내 유효 · +{alt_jp['margin']}일 여유", "v4: 탑승권 요약 최소 손실 대안 1곳")
            ck.contains(rsum, "대만(192.8점) 대비 +319.5점", "v4: 대안 점수 차 표기(512.3−192.8)")
            ck.contains(rsum, "기준일 " + today_iso, "v4: 탑승권 기준일")
            ck.contains(rsum, "출처: GenRank.com", "v4: 탑승권 출처")
            ck.contains(rsum, "질문 결과 2026-52주", "v4: 탑승권 질문 스냅샷 주차")
            ck.contains(rsum, "국가 순위 2026-53주", "v4: 탑승권 국가 순위 실시간 주차")
            cv = page.evaluate("""() => { const c = document.querySelector('#receiptCanvas'); if (!c) return null; const g = c.getContext('2d'); const px = (x,y)=>Array.from(g.getImageData(x,y,1,1).data).slice(0,3); return {w:c.width,h:c.height,bg:px(12,12),band:px(200,80),url:c.toDataURL('image/png').length}; }""")
            ck.eq(cv["w"], 1080, "v4: Canvas 폭 1080")
            ck.eq(cv["h"], 1350, "v4: Canvas 높이 1350")
            ck.eq(cv["band"], [20, 33, 45], f"v4: Canvas 상단 잉크 밴드가 실제로 그려짐 (band={cv['band']})")
            ck.eq(cv["bg"], [244, 239, 228], f"v4: Canvas 종이 배경 (bg={cv['bg']})")
            ck.ok(cv["url"] > 60000, f"v4: Canvas PNG 데이터 크기({cv['url']})")
            # ---- v5: 탑승권 PNG 하단 녹색 대안 박스 아랫줄과 '기준일' 글자 간격 8~12px ----
            gap_info = page.evaluate("""() => {
              const c = document.querySelector('#receiptCanvas'); const g = c.getContext('2d');
              const img = g.getImageData(0, 1100, 1080, 120).data;
              const nonpaper = (y) => { let n = 0; for (let x = 64; x < 1016; x++) { const i = ((y - 1100) * 1080 + x) * 4; if (Math.abs(img[i]-244)+Math.abs(img[i+1]-239)+Math.abs(img[i+2]-228) > 30) n++; } return n; };
              let boxBottom = -1;
              for (let y = 1140; y < 1160; y++) { if (nonpaper(y) >= 500) boxBottom = y; }
              let textTop = -1;
              for (let y = boxBottom + 1; y < 1200; y++) { if (nonpaper(y) > 0) { textTop = y; break; } }
              return { boxBottom, textTop, gap: textTop - boxBottom - 1 };
            }""")
            ck.ok(gap_info["boxBottom"] > 0 and gap_info["textTop"] > 0, f"v5: 탑승권 녹색 박스 하단·기준일 글자 행 감지 ({gap_info})")
            ck.ok(8 <= gap_info["gap"] <= 12, f"v5: 탑승권 녹색 대안 박스 아랫줄과 '기준일' 글자 간격 8~12px (gap={gap_info['gap']}px·boxBottom={gap_info['boxBottom']}·textTop={gap_info['textTop']})")
            summary["v5"]["receipt_gap"] = gap_info
            with page.expect_download(timeout=8000) as dl_info:
                page.locator("#receiptPngBtn").click()
            rdl = dl_info.value
            ck.eq(rdl.suggested_filename, "여권검산_탑승권_2027-03-12.png", "v4: 탑승권 PNG 파일명")
            exported = ev / "genrank-v4-receipt-exported.png"
            shutil.copy(Path(rdl.path()), exported)
            ck.ok(exported.stat().st_size > 30000, f"v4: 내려받은 PNG 크기({exported.stat().st_size})")
            with Image.open(exported) as im:
                ck.eq(im.size, (1080, 1350), "v4: 내려받은 PNG 크기 1080×1350")
                ck.eq(im.format, "PNG", "v4: 내려받은 파일이 PNG")
                ck.ok(len(im.convert("RGB").getcolors(maxcolors=4_000_000) or []) > 30, "v4: 내려받은 PNG에 여러 색의 실제 그림")
            page.wait_for_function("() => document.querySelector('#receiptStatus').textContent.includes('내려받았')", timeout=4000)
            ck.contains(page.locator("#receiptStatus").inner_text(), "여권 생존 탑승권 PNG(1080×1350)를 내려받았어요", "v4: PNG 저장 상태 문구")
            page.locator("#receiptShareBtn").click()
            page.wait_for_function("() => document.querySelector('#receiptStatus').textContent.includes('공유 링크')", timeout=4000)
            ck.contains(page.locator("#receiptStatus").inner_text(), "공유 링크를 복사했어요", "v4: 탑승권 공유 링크 복사 상태 문구")
            rclip = page.evaluate("navigator.clipboard.readText()")
            ck.contains(rclip, "dep=2027-03-12", "v4: 탑승권 공유 링크 클립보드 = 현재 검산 URL")
            ck.contains(rclip, "#checker", "v4: 탑승권 공유 링크에 #checker 앵커")
            summary["v4"]["receipt"] = {"stamp": "PASS", "survival": 33.3, "topFail": "대만", "alt": "일본"}
            page.evaluate("() => { const el = document.querySelector('#receiptCard'); el.scrollIntoView({block:'center'}); }")
            page.wait_for_timeout(300)
            shot = ev / "genrank-v4-desktop-receipt.png"
            page.screenshot(path=str(shot))
            summary["screenshots"].append({"path": str(shot), "size": shot.stat().st_size})

            # ---- v3: 질문 모드 결과 카드 인라인 GenRank 링크(카테고리·이 나라·이 질문) ----
            ck.eq(s["cards"][0]["nearLinks"], [cat_url, ent_url["일본"], q_urls["first"]], "질문 카드(일본): 점수 옆 GenRank 카테고리·이 나라·이 질문 페이지 3링크")
            ck.ok(all(c["nearLinks"] == [cat_url, ent_url[c["name"]], q_urls["first"]] for c in s["cards"]), "질문 카드 3장 모두 3종 GenRank 링크")
            ck.ok(all(len(c["nearLinks"]) == 3 and all(c["nearLinks"]) for c in s["cards"]), "질문 카드 GenRank 링크 빈 href 없음")
            ck.ok(all(c["rankBadgeHref"] == q_urls["first"] for c in s["cards"]), "질문 카드 순위 배지 → 이 질문 GenRank 페이지")
            ck.eq(page.locator(".country-card .cc-src a").count(), 9, "질문 모드 결과 카드 인라인 GenRank 링크 9개(3장×3)")
            tokyo_origin_links = page.evaluate("() => [...document.querySelectorAll('#resultOrigin a')].map(a => a.getAttribute('href'))")
            ck.ok(q_urls["first"] in tokyo_origin_links and cat_url in tokyo_origin_links, "#resultOrigin에 질문·카테고리 GenRank 링크")
            page.evaluate("() => { const el = document.querySelector('.country-card'); el.scrollIntoView({block: 'center'}); }")
            page.wait_for_timeout(350)
            shot = ev / "genrank-v3-desktop-result-card.png"
            page.screenshot(path=str(shot))
            summary["screenshots"].append({"path": str(shot), "size": shot.stat().st_size})

            # 체크리스트 토글 + 저장
            page.locator('.country-card[data-country="일본"] [data-checklist-toggle]').click()
            page.wait_for_timeout(120)
            ck.ok(page.locator('.checklist[data-checklist="일본"]').is_visible(), "체크리스트 펼침")
            ck.eq(page.locator('.checklist[data-checklist="일본"] li').count(), 5, "체크리스트 항목 5개")
            page.locator("#cl-japan-0").check()
            page.locator("#cl-japan-1").check()
            page.wait_for_timeout(100)
            ck.eq(page.locator('[data-cl-count="일본"]').inner_text(), "2/5", "체크리스트 진행 2/5")
            cl_saved = page.evaluate("localStorage.getItem('passport-check:checklist:v1')")
            ck.ok(cl_saved and "일본" in cl_saved, "체크리스트 localStorage 저장")

            # 불가 카드: 재발급 알림 .ics 다운로드
            with page.expect_download(timeout=6000) as dl_info:
                page.locator('.country-card[data-country="대만"] [data-card-ics]').click()
            dl3 = dl_info.value
            ck.eq(dl3.suggested_filename, "여권검산_재발급알림_대만_2027-03-12.ics", "카드 재발급 .ics 파일명")
            ics3 = Path(dl3.path()).read_text(encoding="utf-8")
            ck.contains(ics3, "BEGIN:VCALENDAR", "카드 재발급 .ics VCALENDAR")
            ck.contains(ics3, "여권 재발급 권장일", "카드 재발급 .ics: 재발급 권장일")
            ck.contains(ics3, "마지노선 30일 전", "카드 재발급 .ics: 마지노선 30일 전")
            ck.contains(ics3, "여권 마지노선 30일 전 알림 — 대만", "카드 재발급 .ics: 대만 마지노선 30일 전 알림")
            ck.contains(ics3, "DTSTART;VALUE=DATE:20270121", "카드 재발급 .ics: 대만 마지노선 30일 전 날짜(2027-01-21)")

            # ---- winter 샘플: 전부 불가 → 1클릭으로 최고 점수 대안(일본)으로 이동 ----
            page.locator('.sample[data-sample="winter"]').click()
            wait_result(page)
            s = result_snapshot(page)
            ck.eq([c["verdict"] for c in s["cards"]], ["fail", "fail", "fail"], "겨울 샘플 전부 불가")
            ck.ok(all(c["jump"] == "japan" for c in s["cards"]), "모든 불가 카드의 대안 = 일본")
            ck.ok(all("내 여권으로 지금 갈 수 있는 최고 점수 AI 추천지" in c["text"] for c in s["cards"]), "모든 불가 카드에 대안 버튼")
            # v4: 겨울 샘플 — AI 1순위 태국 불가 → DENIED 도장 / 생존율 0%
            wt = page.locator("#receiptTitle").inner_text()
            ck.contains(wt, "출입국 판정 DENIED", "v4: 겨울 샘플 — AI 1순위 불가 → DENIED 도장")
            ck.contains(wt, "TOP 3 중 내 여권 생존율 0.0%", "v4: 겨울 샘플 생존율 0.0%")
            wsum = page.locator("#receiptSummary").inner_text()
            ck.contains(wsum, "DENIED · AI 1순위 태국 불가", "v4: 겨울 샘플 요약 DENIED")
            wvn = BS.evaluate_rule("베트남", "2027-01-15", 4, "2027-07-10", False)
            wjp = BS.evaluate_rule("일본", "2027-01-15", 4, "2027-07-10", False)
            ck.contains(wsum, f"베트남 · 555.1점 · {abs(wvn['margin'])}일 부족", "v4: 겨울 샘플 탈락 최고 AI 추천 = 점수 최고 베트남(555.1)")
            ck.contains(wsum, f"일본 · 512.3점 · 체류 기간 내 유효 · +{wjp['margin']}일 여유", "v4: 겨울 샘플 대안 = 일본(512.3)")
            ck.contains(wsum, f"베트남(555.1점) 대비 −42.8점", "v4: 겨울 샘플 대안 점수 차(512.3−555.1)")
            page.locator('.country-card[data-country="태국"] .na-primary').click()
            wait_result(page)
            s = result_snapshot(page)
            ck.eq(len(s["cards"]), 1, "1클릭 이동 후 카드 1개(직접 선택)")
            ck.eq(s["cards"][0]["name"], "일본", "1클릭 이동 결과 = 일본")
            ck.eq(s["cards"][0]["verdict"], "pass", "1클릭 이동 결과 일본 가능")
            ck.eq(s["countryPick"], "japan", "1클릭 이동 후 나라 선택 = japan")
            ck.eq(s["activeChip"], "all", "1클릭 이동 후 목적 칩 = 인기 전체")
            ck.contains(s["headline"], "일본 — 가능", "1클릭 이동 후 헤드라인")
            ck.contains(s["origin"], "실시간 응답", "1클릭 이동 결과도 실시간 API 기준")
            ck.eq(s["cards"][0]["naVerdict"], "pass", "이동한 결과 카드 next-actions=pass")
            ck.ok(s["cards"][0]["checklistToggle"], "이동한 결과 카드에 출국 전 체크리스트")

            # ---- 주의 카드 next-actions ----
            page.locator("#resetBtn").click()
            page.wait_for_timeout(120)
            fill_form(page, purpose="winter", dep="2027-03-12", nights=3, exp="2027-09-12")
            click_run(page)
            wait_result(page)
            s = result_snapshot(page)
            ck.eq([c["verdict"] for c in s["cards"]], ["caution", "caution", "caution"], "6개월 경계: 모두 주의")
            ck.ok(all(c["naVerdict"] == "caution" for c in s["cards"]), "주의 카드 next-actions=caution")
            ck.ok(all("정부24 여권 재발급 신청" in c["text"] and "재발급 알림 .ics 저장" in c["text"] for c in s["cards"]), "주의 카드: 재발급 행동 2종")
            ck.ok(all(c["jump"] for c in s["cards"]), "주의 카드: 최고 점수 대안 버튼")
            ck.contains(s["cards"][0]["text"], "+0일 여유", "경계 여유 0일")
            summary["edges"]["caution_actions"] = [c["jump"] for c in s["cards"]]

            # ---- 내 여권 저장 → D-day 상태판 ----
            today_iso = page.evaluate("window.__PASSPORT_CHECK__.today()")
            d_left = (date(2027, 8, 20) - date.fromisoformat(today_iso)).days
            page.locator("#passNick").fill("내 여권")
            page.locator("#passExp").fill("2027-08-20")
            page.locator("#savePassportBtn").click()
            page.wait_for_timeout(200)
            saved_raw = page.evaluate("localStorage.getItem('passport-check:passport:v1')")
            saved = json.loads(saved_raw) if saved_raw else {}
            ck.eq(saved.get("exp"), "2027-08-20", "여권 저장: localStorage exp")
            ck.eq(saved.get("label"), "내 여권", "여권 저장: localStorage label")
            ck.ok(not any(k in (saved_raw or "") for k in ["passportNumber", "여권번호", "number"]), "여권 저장: 여권번호 필드 없음")
            ck.ok(page.locator("#ddayPanel").is_visible(), "저장 직후 D-day 상태판 표시")
            dd_txt = page.locator("#ddayPanel").inner_text()
            ck.contains(dd_txt, "내 여권 D-day 상태판", "D-day 상태판 제목")
            ck.eq(page.locator("#ddaySummary").inner_text(),
                  f"내 여권 만료까지 D-{d_left} · 동남아 6개월 기준 입국 마지노선 2027-02-20", "D-day 요약 문구")
            ck.contains(dd_txt, "6개월 주의", "D-day 등급: 6개월 주의(마지노선 60일 이내)")
            ck.contains(dd_txt, "2027-05-20", "D-day: 셰겐 3개월 마지노선")
            ck.contains(dd_txt, "2027-07-20", "D-day: 몰디브 1개월 마지노선")
            ck.eq(page.locator("#exp").input_value(), "2027-08-20", "저장한 만료일이 검산기 만료일에도 채워짐")
            ck.eq(page.locator("#clearPassportBtn").is_visible(), True, "저장 해제 버튼 표시")
            ck.contains(page.locator("#passportSaveStatus").inner_text(), "이 브라우저에만 저장", "저장 상태 안내")
            ck.contains(page.locator("#paradoxSavedNote").inner_text(), "저장한 여권(2027-08-20 만료)", "역설 리포트: 저장 여권 동적 문구")
            ck.contains(page.locator("#paradoxSavedNote").inner_text(), "상위 10곳 중", "역설 리포트: 저장 여권 기준 가능 수")
            summary["notes"]["dday_summary"] = page.locator("#ddaySummary").inner_text()
            # ---- v3: 저장한 여권이 탈락 점수 계산기 기본값으로 ----
            ck.eq(page.locator("#lossExp").input_value(), "2027-08-20", "저장한 여권(2027-08-20)이 탈락 점수 계산기 만료일 기본값")
            sav_loss = page.evaluate("() => window.__PASSPORT_CHECK__.loss('2027-08-20')")
            ck.eq(page.locator("#lossShare").inner_text(), f"{sav_loss['share']:.1f}%", "저장 여권 기준 탈락 % 재계산")
            ck.eq(sav_loss["share"], 0.0, "2027-08-20 만료는 상위 10곳 전부 가능(탈락 0%)")
            # v4: 저장한 여권이 골든타임 절벽 타임라인 기준이 된다
            ck.contains(page.locator("#cliffCard .ci-title").inner_text(), "여권 2027-08-20 만료 기준", "v4: 저장한 여권(2027-08-20)이 절벽 타임라인 기준이 됨")
            sav_cliff = expected_cliff("2027-08-20", today_iso)
            ck.eq(page.locator("#cliffTimeline .cl-item").evaluate_all("els => els.map(e => e.dataset.date)"), [c["date"] for c in sav_cliff["cliffs"]], "v4: 절벽 날짜가 저장한 여권 만료일 기준으로 재계산")
            ck.eq(len(sav_cliff["cliffs"]), 4, "v4: 저장 여권(2027-08-20)도 6→3→1→0개월 절벽 4개")
            ck.eq(page.locator("#cliffTimeline .cl-item").nth(0).get_attribute("data-date"), sav_cliff["cliffs"][0]["date"], "v4: 첫 절벽(6개월) 날짜 = 만료일−6개월")
            ck.eq(page.locator("#i18nCard .i18n-col").evaluate_all("els => els.map(e => e.innerText).join('|')").count("내 여권 생존율"), 3, "v4: 저장 여권 기준으로도 언어별 생존율 3개 갱신")

            # D-day .ics 2종
            with page.expect_download(timeout=6000) as dl_info:
                page.locator("#ddayIcs1").click()
            dl4 = dl_info.value
            ck.eq(dl4.suggested_filename, "여권검산_내여권_6개월마지노선_2027-08-20.ics", "D-day 마지노선 .ics 파일명")
            ics4 = Path(dl4.path()).read_text(encoding="utf-8")
            ck.contains(ics4, "6개월 마지노선 30일 전 알림", "D-day .ics: 마지노선 30일 전 알림")
            ck.contains(ics4, "DTSTART;VALUE=DATE:20270121", "D-day .ics: 마지노선 30일 전 날짜(2027-01-21)")
            ck.contains(ics4, "출처: GenRank.com", "D-day .ics: 출처")
            with page.expect_download(timeout=6000) as dl_info:
                page.locator("#ddayIcs2").click()
            dl5 = dl_info.value
            ck.eq(dl5.suggested_filename, "여권검산_내여권_재발급권장일_2027-08-20.ics", "D-day 재발급 권장일 .ics 파일명")
            ics5 = Path(dl5.path()).read_text(encoding="utf-8")
            ck.contains(ics5, "재발급 권장일", "D-day .ics: 재발급 권장일")
            ck.contains(ics5, "DTSTART;VALUE=DATE:", "D-day .ics: 날짜 포함")
            ck.contains(ics5, "여권 만료일", "D-day .ics: 만료일 이벤트")

            # ---- 다시 방문(새로 열기, URL 파라미터 없음): D-day 유지 + 만료일 미리 채움 + 체크리스트 유지 ----
            page.goto(url, wait_until="load")
            wait_api(page, "live")
            ck.ok(page.locator("#ddayPanel").is_visible(), "다시 방문 후 D-day 상태판 유지(localStorage)")
            ck.eq(page.locator("#passNick").input_value(), "내 여권", "다시 방문 후 저장 별명 복원")
            ck.eq(page.locator("#passExp").input_value(), "2027-08-20", "다시 방문 후 저장 만료일 복원")
            ck.eq(page.locator("#exp").input_value(), "2027-08-20", "다시 방문 시 검산기 만료일을 저장한 여권으로 미리 채움")
            ck.contains(page.locator("#ddaySummary").inner_text(), "동남아 6개월 기준 입국 마지노선 2027-02-20", "다시 방문 후 D-day 요약 유지")
            page.locator('.sample[data-sample="tokyo"]').click()
            wait_result(page)
            ck.eq(page.locator('[data-cl-count="일본"]').inner_text(), "2/5", "다시 방문 후 체크리스트 2/5 유지")
            page.locator('.country-card[data-country="일본"] [data-checklist-toggle]').click()
            page.wait_for_timeout(100)
            ck.ok(page.locator("#cl-japan-0").is_checked() and page.locator("#cl-japan-1").is_checked(), "체크 상태 복원")

            # ---- 최근 검산 기록 3건 + 비교 + 다시 보기 ----
            page.locator('.sample[data-sample="winter"]').click()
            wait_result(page)
            page.locator('.sample[data-sample="honeymoon"]').click()
            wait_result(page)
            ck.ok(page.locator("#historyPanel").is_visible(), "최근 검산 기록 패널 표시")
            ck.eq(page.locator("#histList .hist-item").count(), 3, "최근 검산 기록 최대 3건")
            first_hist = page.locator("#histList .hist-item").nth(0).inner_text()
            ck.contains(first_hist, "신혼여행", "기록 1번 = 방금 검산(신혼여행)")
            ck.contains(first_hist, "2027-05-20", "기록 1번 출국일")
            ck.contains(first_hist, "가능 1/3", "기록 1번 판정 요약")
            ck.contains(page.locator("#histList .hist-item").nth(1).inner_text(), "겨울에 따뜻한 곳", "기록 2번 = 직전 검산(겨울)")
            cmp_txt = page.locator("#histCompare").inner_text()
            ck.contains(cmp_txt, "지난 검산 대비: 가능 0곳 → 1곳 (▲1곳)", "지난 검산 대비 비교")
            page.locator("#histList .hist-load").nth(1).click()
            wait_result(page)
            s = result_snapshot(page)
            ck.contains(s["meta"], "2027-01-15", "기록 '다시 보기' → 겨울 샘플 복원")
            ck.eq([c["verdict"] for c in s["cards"]], ["fail", "fail", "fail"], "기록 '다시 보기' 판정")
            summary["notes"]["history"] = [page.locator("#histList .hist-item").nth(i).inner_text().replace("\n", " ") for i in range(3)]

            # ---- 데스크톱 레이아웃 ----
            page.goto(url, wait_until="load")
            wait_api(page, "live")
            ov = page.evaluate("document.documentElement.scrollWidth - window.innerWidth")
            ck.ok(ov <= 0, f"데스크톱 1280 가로 넘침 0 (실제 {ov}px)")
            page.locator('.sample[data-sample="tokyo"]').click()
            wait_result(page)
            ck.eq(page.locator(".hero .rule-board").count(), 0, "히어로에서 규칙 비교판 제거(검산기 즉시 노출)")
            ck.eq(page.locator("#paradox #hurdleStrip").count(), 1, "6개월 오해 바로잡기 스트립은 역설 리포트 안")
            box_cards = page.locator(".result-cards").bounding_box()
            box_side = page.locator(".result-side").bounding_box()
            ck.ok(box_cards and box_side and box_side["x"] > box_cards["x"] + 300, "데스크톱 결과 2단 배치 유지")

            # ---- v3: 직접 고른 나라 모드 GenRank 링크 ----
            page.locator("#resetBtn").click()
            page.wait_for_timeout(120)
            fill_form(page, country="japan", dep="2027-03-12", nights=3, exp="2027-08-20")
            click_run(page)
            wait_result(page)
            sd = result_snapshot(page)
            ck.eq([c["name"] for c in sd["cards"]], ["일본"], "직접 선택 모드 결과 = 일본 1장")
            ck.eq(sd["cards"][0]["nearLinks"], [cat_url, ent_url["일본"]], "직접 선택 카드: 점수 옆 GenRank 카테고리·이 나라 페이지 2링크")
            ck.eq(sd["cards"][0]["rankBadgeHref"], cat_url, "직접 선택 카드 순위 배지 → GenRank 카테고리")
            ck.contains(page.url, "country=japan", "URL 상태: country=japan")
            ctx.close()

            # =====================================================================
            # (A2) v5: 첫 화면 기본 예시 결과의 다음 행동 컨트롤이 실제로 작동
            # =====================================================================
            v5ctx = browser.new_context(viewport={"width": 1280, "height": 900}, locale="ko-KR",
                                        permissions=["clipboard-read", "clipboard-write"])
            v5_state = {"mode": "ok", "hits": 0}
            v5ctx.route("**/api/genrank/**", api_route_handler(state=v5_state))
            vp = v5ctx.new_page()
            monitor(vp, base, buckets["desktop"])
            vp.goto(url, wait_until="load")
            wait_api(vp, "live")
            vp.wait_for_function("() => document.querySelectorAll('#result [data-live-phrase]').length > 0 && document.querySelectorAll('#crossInsights [data-cross-live]').length > 0", timeout=6000)
            vs = result_snapshot(vp)
            ck.eq([c["name"] for c in vs["cards"]], ["베트남", "일본", "태국", "대만", "이탈리아"], "v5: 첫 화면 기본 결과 카드(실시간 API 순서)")
            ck.eq([c["verdict"] for c in vs["cards"]], ["fail", "pass", "fail", "fail", "pass"], "v5: 첫 화면 기본 결과 판정")
            ck.ok(vs["cards"][0]["jump"] == "japan", f"v5: 불가 카드(베트남) 최소 손실 대안 = 일본(actual={vs['cards'][0]['jump']!r})")
            ck.contains(vs["origin"], "실시간 API · 2026-53주 · 50개국 수신", "v5: 첫 화면 결과 출처 줄 실시간 API 문구")
            ck.contains(vs["eyebrow"], "실시간 API · 2026-53주 · 50개국 수신", "v5: 첫 화면 결과 eyebrow 실시간 API 문구")
            ck.contains(vs["cards"][0]["text"], "최소 손실 대안 1클릭 전환", "v5: 불가 카드 최소 손실 대안 1클릭 전환")
            ck.contains(vs["cards"][0]["text"], "정부24 여권 재발급 신청", "v5: 불가 카드 정부24 온라인 재발급")
            ck.contains(vs["cards"][0]["text"], "재발급 알림 .ics 저장", "v5: 불가 카드 재발급 마지노선 .ics 저장")
            ck.contains(vs["cards"][1]["text"], "출국 전 체크리스트", "v5: 가능 카드 출국 전 체크리스트")
            # 출국 전 체크리스트 토글
            vp.locator('.country-card[data-country="일본"] [data-checklist-toggle]').click()
            vp.wait_for_timeout(100)
            ck.ok(vp.locator('.checklist[data-checklist="일본"]').is_visible(), "v5: 첫 화면 기본 결과 — 체크리스트 토글 작동")
            vp.locator('.country-card[data-country="일본"] [data-checklist-toggle]').click()
            # 재발급 마지노선 .ics 저장 버튼 → 실제 다운로드
            with vp.expect_download(timeout=6000) as dl_info:
                vp.locator('.country-card[data-country="베트남"] [data-card-ics]').click()
            dlv = dl_info.value
            ck.ok(dlv.suggested_filename.startswith("여권검산_재발급알림_베트남_") and dlv.suggested_filename.endswith(".ics"), f"v5: 첫 화면 기본 결과 — 재발급 .ics 다운로드({dlv.suggested_filename})")
            icsv = Path(dlv.path()).read_text(encoding="utf-8")
            ck.contains(icsv, "BEGIN:VCALENDAR", "v5: 첫 화면 기본 결과 .ics VCALENDAR")
            ck.contains(icsv, "여권 마지노선 30일 전 알림 — 베트남", "v5: 첫 화면 기본 결과 .ics 마지노선 30일 전 알림")
            # 정부24 외부 링크 (새 창·noopener)
            gov = vp.locator('#result .country-card[data-country="베트남"] a[data-action="renewal-gov24"]')
            ck.eq(gov.count(), 1, "v5: 첫 화면 기본 결과 — 정부24 온라인 재발급 링크 1개")
            ck.eq(gov.get_attribute("href"), "https://www.gov.kr/portal/service/serviceInfo/126200000030", "v5: 정부24 링크 href")
            ck.eq(gov.get_attribute("target"), "_blank", "v5: 정부24 링크 새 창")
            ck.ok("noopener" in (gov.get_attribute("rel") or ""), "v5: 정부24 링크 rel noopener")
            ck.ok(gov.is_visible(), "v5: 정부24 링크 표시")
            summary["v5"]["default_result"] = {"cards": [c["name"] for c in vs["cards"]], "verdicts": [c["verdict"] for c in vs["cards"]],
                                                "ics_file": dlv.suggested_filename, "gov_href": gov.get_attribute("href")}
            # 최소 손실 대안 1클릭 전환 → 일본 직접 선택 결과
            vp.locator('.country-card[data-country="베트남"] [data-jump-country]').click()
            wait_result(vp)
            vj = result_snapshot(vp)
            ck.eq(len(vj["cards"]), 1, "v5: 1클릭 전환 후 카드 1장")
            ck.eq(vj["cards"][0]["name"], "일본", "v5: 1클릭 전환 결과 = 최고 점수 대안 일본")
            ck.eq(vj["cards"][0]["verdict"], "pass", "v5: 1클릭 전환 결과 일본 가능")
            ck.eq(vj["countryPick"], "japan", "v5: 1클릭 전환 후 나라 선택 = japan")
            ck.contains(vj["origin"], "실시간 API · 2026-53주 · 50개국 수신", "v5: 1클릭 전환 결과도 실시간 API 문구")
            v5ctx.close()

            # =====================================================================
            # (B) 실시간 API HTTP 500 → 오류 배너·[다시 시도] 복구
            # =====================================================================
            ectx = browser.new_context(viewport={"width": 1280, "height": 900}, locale="ko-KR")
            err_state = {"mode": "error", "hits": 0}
            ectx.route("**/api/genrank/**", api_route_handler(state=err_state))
            ep = ectx.new_page()
            err_page_errors = []
            ep.on("pageerror", lambda e: err_page_errors.append(str(e)))
            ep.goto(url, wait_until="load")
            wait_api(ep, "error")

            ebar = ep.locator("#apiStatus")
            ck.eq(ebar.get_attribute("data-api-state"), "error", "[500] API 상태 막대 data-api-state=error")
            ebar_txt = ebar.inner_text()
            ck.contains(ebar_txt, "실시간 API 연결 실패", "[500] 오류 배너: 실시간 API 연결 실패")
            ck.contains(ebar_txt, "서버 오류 HTTP 500", "[500] 오류 배너: 실패 사유(HTTP 500)")
            ck.contains(ebar_txt, "UPSTREAM_ERROR", "[500] 오류 배너: 업스트림 코드")
            ck.contains(ebar_txt, "마지막 저장 스냅샷", "[500] 오류 배너: 저장 스냅샷 대체 표시")
            ck.contains(ebar_txt, "임시 스냅샷 표시 중", "[500] 오류 배너: 임시 스냅샷 표시 중")
            ck.eq(ebar.get_attribute("data-api-code"), "UPSTREAM_ERROR", "v5: [500] 오류 배너 data-api-code=UPSTREAM_ERROR")
            ck.contains(ebar_txt, "2026-52주", "[500] 오류 배너: 스냅샷 측정 주")
            ck.eq(ep.locator("#apiRetryBtn").inner_text().strip(), "다시 시도", "[500] 다시 시도 버튼")
            ck.eq(ep.locator("#modeBadge").get_attribute("data-mode"), "error", "[500] 상단 배지 error")
            ck.contains(ep.locator("#modeBadge").inner_text(), "스냅샷 · API 실패", "[500] 상단 배지 스냅샷 · API 실패")
            ck.contains(ep.locator("#paradoxStatus").inner_text(), "실시간 API 연결 실패", "[500] 역설 리포트 상태: 연결 실패 안내")
            ck.contains(ep.locator("#paradoxStatus").inner_text(), "스냅샷", "[500] 역설 리포트 상태: 스냅샷 기준")
            ehero = ep.locator("#paradoxHero").inner_text()
            ck.contains(ehero, "6곳(57.8%)", "[500] 역설 리포트는 스냅샷으로 계속 표시")
            ck.eq(ep.locator("#paradoxBody .pbar").nth(0).get_attribute("data-name"), "일본", "[500] 역설 차트 1위 = 스냅샷 일본")
            ck.contains(ep.locator("#paradoxBody .pbar").nth(0).inner_text(), "359.7", "[500] 역설 차트 점수 = 스냅샷 359.7")

            # 스냅샷 대체 결과 (인기 전체) → 오류 배너와 함께 정상 동작
            fill_form(ep, purpose="all", dep="2027-01-10", nights=3, exp="2028-01-01")
            click_run(ep)
            wait_result(ep)
            es = result_snapshot(ep)
            ck.eq([c["name"] for c in es["cards"]], ["일본", "베트남", "태국", "대만", "이탈리아"], "[500] 스냅샷 순서로 결과 표시")
            ck.contains(es["cards"][0]["text"], "359.7", "[500] 스냅샷 점수 359.7")
            ck.contains(es["cards"][0]["text"], "스냅샷 대체", "[500] 카드에 스냅샷 대체 태그")
            ck.contains(es["origin"], "실시간 API 연결 실패", "[500] 결과 출처 줄: 연결 실패")
            ck.contains(es["origin"], "마지막 저장 스냅샷", "[500] 결과 출처 줄: 저장 스냅샷")
            ck.contains(es["origin"], "임시 스냅샷 표시 중", "v5: [500] 결과 출처 줄: 임시 스냅샷 표시 중")
            ck.contains(ep.locator("#crossInsights [data-cross-live]").inner_text(), "임시 스냅샷 표시 중 · 다시 시도", "v5: [500] #crossInsights 임시 스냅샷 표시 중 · 다시 시도")
            ck.contains(ep.locator("#paradoxStatus").inner_text(), "임시 스냅샷 표시 중", "v5: [500] #paradoxStatus 임시 스냅샷 표시 중")
            ck.contains(es["eyebrow"], "스냅샷 대체 · API 실패", "[500] 결과 eyebrow 스냅샷 대체")
            ck.contains(es["note"], "GenRank.com", "[500] 결과 주석 출처")
            ck.eq([c["verdict"] for c in es["cards"]], ["pass"] * 5, "[500] 스냅샷 대체 결과 판정 정상")
            ck.eq(ep.locator("#apiStatus a.api-src").get_attribute("href"), cat_url, "[500] 오류 배너에도 GenRank 카테고리 원문 링크 유지")
            ck.ok(es["cards"] and all(len(c["nearLinks"]) == 2 and all(c["nearLinks"]) for c in es["cards"]), "[500] 스냅샷 대체 카드에도 인라인 GenRank 링크 2개씩")

            ep.locator("#apiStatus").scroll_into_view_if_needed()
            ep.wait_for_timeout(300)
            shot = ev / "genrank-v3-api-error.png"
            ep.screenshot(path=str(shot))
            summary["screenshots"].append({"path": str(shot), "size": shot.stat().st_size})
            summary["notes"]["api_error_banner"] = ebar_txt.replace("\n", " ")

            # [다시 시도] → 200 복구
            err_state["mode"] = "ok"
            hits_before = err_state["hits"]
            ep.locator("#apiRetryBtn").click()
            wait_api(ep, "live")
            ck.eq(err_state["hits"], hits_before + 1, "[복구] [다시 시도]가 API를 다시 호출")
            ck.eq(ep.locator("#apiStatus").get_attribute("data-api-state"), "live", "[복구] 상태 막대 live")
            ck.contains(ep.locator("#apiStatus").inner_text(), "실시간 API 응답", "[복구] 상태 막대 실시간 API 응답")
            ck.contains(ep.locator("#modeBadge").inner_text(), "실시간 API · 2026-53주", "[복구] 상단 배지 live")
            es2 = result_snapshot(ep)
            ck.eq([c["name"] for c in es2["cards"]], ["베트남", "일본", "태국", "대만", "이탈리아"], "[복구] 표시 중이던 결과가 실시간 순서로 재렌더")
            ck.contains(es2["cards"][0]["text"], "555.1", "[복구] 결과 카드 실시간 점수 555.1")
            ck.contains(es2["cards"][0]["text"], "실시간 API", "[복구] 결과 카드 실시간 API 태그")
            ck.contains(es2["origin"], "실시간 응답", "[복구] 결과 출처 줄 실시간 응답")
            ck.contains(ep.locator("#paradoxHero").inner_text(), f"6곳({SIX_SHARE}%)", "[복구] 역설 리포트 실시간 재계산")

            # 다시 불러오기 버튼 (live 상태)
            hits_before = err_state["hits"]
            ep.locator("#apiReloadBtn").click()
            wait_api(ep, "live")
            ck.eq(err_state["hits"], hits_before + 1, "[다시 불러오기] API 재호출")
            ck.eq(ep.locator("#apiStatus").get_attribute("data-api-state"), "live", "[다시 불러오기] live 유지")
            ck.eq(err_page_errors, [], "[500] 페이지 에러 0")
            ectx.close()

            # =====================================================================
            # (B2) v4: HTTP 200 이지만 빈 결과 → 빈 결과 전용 배너·[다시 시도]·스냅샷 임시 표시
            # =====================================================================
            zctx = browser.new_context(viewport={"width": 1280, "height": 900}, locale="ko-KR")
            z_state = {"mode": "empty", "hits": 0}
            zctx.route("**/api/genrank/**", api_route_handler(state=z_state))
            zp = zctx.new_page()
            z_errs = []
            zp.on("pageerror", lambda e: z_errs.append(str(e)))
            zp.goto(url, wait_until="load")
            wait_api(zp, "empty")
            zbar = zp.locator("#apiStatus")
            ck.eq(zbar.get_attribute("data-api-state"), "empty", "[빈 결과] API 상태 막대 data-api-state=empty")
            ztxt = zbar.inner_text()
            ck.contains(ztxt, "빈 결과 — API가 HTTP 200으로 응답했지만 순위 데이터가 비어 있습니다", "[빈 결과] 빈 결과 전용 안내 문구")
            ck.contains(ztxt, "EMPTY_RANKINGS", "[빈 결과] 사유 코드 EMPTY_RANKINGS")
            ck.contains(ztxt, "rankings가 빈 배열", "[빈 결과] 사유 설명")
            ck.contains(ztxt, "마지막 저장 스냅샷", "[빈 결과] 저장 스냅샷 대체 표시")
            ck.contains(ztxt, "임시 스냅샷 표시 중", "[빈 결과] 임시 스냅샷 표시 중 안내")
            ck.eq(zbar.get_attribute("data-api-code"), "EMPTY_RANKINGS", "v5: [빈 결과] data-api-code=EMPTY_RANKINGS")
            ck.eq(zp.locator("#apiRetryBtn").inner_text().strip(), "다시 시도", "[빈 결과] [다시 시도] 버튼")
            ck.eq(zp.locator("#modeBadge").get_attribute("data-mode"), "empty", "[빈 결과] 상단 배지 data-mode=empty")
            ck.contains(zp.locator("#modeBadge").inner_text(), "빈 결과 · 스냅샷", "[빈 결과] 상단 배지 문구")
            ck.contains(zp.locator("#paradoxStatus").inner_text(), "빈 결과", "[빈 결과] 역설 리포트 상태에 빈 결과 안내")
            ck.contains(zp.locator("#paradoxHero").inner_text(), "6곳(57.8%)", "[빈 결과] 역설 리포트는 스냅샷으로 계속 표시")
            ck.contains(zp.locator("#crossStatus").inner_text(), "빈 결과 · 스냅샷 대체", "[빈 결과] 교차 발견 상태 — 빈 결과·스냅샷 대체")
            fill_form(zp, purpose="all", dep="2027-01-10", nights=3, exp="2028-01-01")
            click_run(zp)
            wait_result(zp)
            zs = result_snapshot(zp)
            ck.eq([c["name"] for c in zs["cards"]], ["일본", "베트남", "태국", "대만", "이탈리아"], "[빈 결과] 스냅샷 순서로 결과 표시")
            ck.contains(zs["cards"][0]["text"], "359.7", "[빈 결과] 스냅샷 점수 359.7")
            ck.contains(zs["origin"], "실시간 API 빈 결과", "[빈 결과] 결과 출처 줄: 빈 결과")
            ck.contains(zs["origin"], "마지막 저장 스냅샷", "[빈 결과] 결과 출처 줄: 저장 스냅샷")
            ck.contains(zs["origin"], "임시 스냅샷 표시 중", "v5: [빈 결과] 결과 출처 줄: 임시 스냅샷 표시 중")
            ck.contains(zp.locator("#crossInsights [data-cross-live]").inner_text(), "임시 스냅샷 표시 중 · 다시 시도", "v5: [빈 결과] #crossInsights 임시 스냅샷 표시 중 · 다시 시도")
            ck.contains(zp.locator("#paradoxStatus").inner_text(), "임시 스냅샷 표시 중", "v5: [빈 결과] #paradoxStatus 임시 스냅샷 표시 중")
            ck.contains(zp.locator("#receiptSummary").inner_text(), "출처: GenRank.com", "[빈 결과] 탑승권 카드도 스냅샷 기준으로 표시")
            zp.evaluate("() => { const el = document.querySelector('#apiStatus'); const y = el.getBoundingClientRect().top + window.scrollY - 92; window.scrollTo(0, y); }")
            zp.wait_for_timeout(300)
            shot = ev / "genrank-v4-api-empty.png"
            zp.screenshot(path=str(shot))
            summary["screenshots"].append({"path": str(shot), "size": shot.stat().st_size})
            summary["v4"]["api_empty"] = ztxt.replace("\n", " ")
            # [다시 시도] → 200 복구
            z_state["mode"] = "ok"
            zhits = z_state["hits"]
            zp.locator("#apiRetryBtn").click()
            wait_api(zp, "live")
            ck.eq(z_state["hits"], zhits + 1, "[빈 결과] [다시 시도]가 API를 다시 호출")
            ck.eq(zp.locator("#apiStatus").get_attribute("data-api-state"), "live", "[빈 결과 복구] 상태 막대 live")
            zs2 = result_snapshot(zp)
            ck.eq([c["name"] for c in zs2["cards"]], ["베트남", "일본", "태국", "대만", "이탈리아"], "[빈 결과 복구] 표시 중이던 결과가 실시간 순서로 재렌더")
            ck.contains(zs2["cards"][0]["text"], "555.1", "[빈 결과 복구] 결과 카드 실시간 점수 555.1")
            # 필수 필드가 비어 있는 HTTP 200 (name/rank/score 누락) → 같은 빈 결과 상태
            z_state["mode"] = "empty_fields"
            zp.locator("#apiReloadBtn").click()
            wait_api(zp, "empty")
            zt2 = zp.locator("#apiStatus").inner_text()
            ck.contains(zt2, "EMPTY_FIELDS", "[빈 필드] 필수 필드(name·rank·score) 누락 → EMPTY_FIELDS")
            ck.contains(zt2, "필수 필드(name·rank·score)가 비어 있음", "[빈 필드] 빈 필드 사유 안내")
            ck.contains(zt2, "다시 시도", "[빈 필드] [다시 시도] 버튼")
            ck.eq(z_errs, [], "[빈 결과] 페이지 에러 0")
            zctx.close()

            # =====================================================================
            # (B3) v4: 느린 응답(1.2초↑) → 로딩 중 '응답이 느립니다' 안내 → 응답 오면 live
            # =====================================================================
            lctx = browser.new_context(viewport={"width": 1280, "height": 900}, locale="ko-KR")
            held = []
            lctx.route("**/api/genrank/**", lambda route: held.append(route))
            lp = lctx.new_page()
            l_errs = []
            lp.on("pageerror", lambda e: l_errs.append(str(e)))
            lp.goto(url, wait_until="load")
            lp.wait_for_timeout(1450)
            ck.eq(lp.evaluate("document.documentElement.getAttribute('data-api-state')"), "loading", "[느린 응답] 1.45초 시점에도 로딩 상태(요청 미완료)")
            ck.eq(lp.locator("#apiStatus").get_attribute("data-slow"), "1", "[느린 응답] 상태 막대 data-slow=1")
            slow_txt = lp.locator("#apiStatus").inner_text()
            ck.contains(slow_txt, "응답이 느립니다", "[느린 응답] 느린 응답 안내 문구")
            ck.contains(slow_txt, "실시간 API 불러오는 중…", "[느린 응답] 로딩 스피너 텍스트 유지")
            ck.contains(slow_txt, "1.2초 넘게 기다리는 중", "[느린 응답] 지연 경과 안내")
            ck.contains(slow_txt, "최대 8초 후 중단", "[느린 응답] 8초 타임아웃 안내")
            ck.contains(slow_txt, "임시 스냅샷 표시", "v5: [느린 응답] 8초 후 임시 스냅샷 대체 안내")
            ck.eq(lp.locator("#apiStatus .api-dot.is-loading").count(), 1, "[느린 응답] 로딩 점 표시")
            lp.locator("#apiStatus").scroll_into_view_if_needed()
            lp.wait_for_timeout(150)
            shot = ev / "genrank-v4-api-slow.png"
            lp.screenshot(path=str(shot))
            summary["screenshots"].append({"path": str(shot), "size": shot.stat().st_size})
            summary["v4"]["api_slow"] = slow_txt.replace("\n", " ")
            # 이제 ko 응답 도착 → live (느린 응답 표시도 함께)
            ck.eq(len(held), 1, "[느린 응답] 보류 중인 ko 요청 1건")
            held[0].fulfill(status=200, content_type="application/json; charset=utf-8", body=json.dumps(LIVE_PAYLOAD, ensure_ascii=False))
            wait_api(lp, "live")
            live_txt = lp.locator("#apiStatus").inner_text()
            ck.contains(live_txt, "실시간 API 응답", "[느린 응답] 응답 도착 후 실시간 API 응답")
            ck.contains(live_txt, "실시간 API · 2026-53주 · 50개국 수신", "v5: [느린 응답] 응답 도착 후 실시간 API 문구 일관")
            ck.contains(live_txt, "늦은 응답", "[느린 응답] 늦게 온 응답의 소요 시간 표기")
            ck.contains(live_txt, "초 소요", "[느린 응답] 소요 시간(초)")
            ck.eq(lp.locator("#apiStatus").get_attribute("data-slow"), "0", "[느린 응답] 응답 후 data-slow=0")
            lp.wait_for_timeout(300)
            for r in held[1:]:
                lg = (parse_qs(urlparse(r.request.url).query).get("language") or ["ko"])[0]
                body = MOCK_I18N["en"] if lg == "en" else (MOCK_I18N["ja"] if lg == "ja" else LIVE_PAYLOAD)
                r.fulfill(status=200, content_type="application/json; charset=utf-8", body=json.dumps(body, ensure_ascii=False))
            lp.wait_for_timeout(300)
            ck.eq(l_errs, [], "[느린 응답] 페이지 에러 0")
            lctx.close()

            # =====================================================================
            # (C) MOBILE 390×844 (실시간 API 200)
            # =====================================================================
            mctx = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2,
                                       is_mobile=True, has_touch=True, locale="ko-KR")
            mctx.route("**/api/genrank/**", api_route_handler())
            mp = mctx.new_page()
            monitor(mp, base, buckets["mobile"])
            mp.goto(url, wait_until="load")
            wait_api(mp, "live")
            ck.eq(mp.evaluate("document.documentElement.scrollWidth - window.innerWidth") <= 0, True, "모바일 390 홈 가로 넘침 0")
            ck.contains(mp.locator("#modeBadge").inner_text(), "실시간 API · 2026-53주", "모바일 상단 배지")
            y_chk = mp.locator("#checker").bounding_box()["y"]
            summary["mobile_checker_y"] = round(y_chk, 1)

            shot = ev / "genrank-v3-mobile.png"
            mp.screenshot(path=str(shot))
            summary["screenshots"].append({"path": str(shot), "size": shot.stat().st_size})

            # ---- v3: 390×844 첫 화면에서 바로 쓰기 ----
            mf = mp.evaluate("""() => { const q = s => { const el = document.querySelector(s); if (!el) return null; const r = el.getBoundingClientRect(); return {top: r.top, bottom: r.bottom, left: r.left, right: r.right}; };
                 return {dep: q('#dep'), nights: q('#nights'), exp: q('#exp'), run: q('#runBtn'), sample: q('.sample[data-sample]'), api: q('#apiStatus'), checker: q('#checker'), hero: q('.hero'), vh: window.innerHeight, vw: window.innerWidth}; }""")
            for key in ("dep", "nights", "exp", "run", "sample", "api"):
                b = mf[key]
                ck.ok(b and b["top"] >= 0 and b["bottom"] <= 844 and b["left"] >= 0 and b["right"] <= 390,
                      f"390×844 첫 화면 안에 '{key}'가 통째로 보임 (box={b})")
            ck.ok(mf["checker"]["top"] < 260, f"390×844 검산기 섹션 상단 < 260px (top={round(mf['checker']['top'])}px)")
            ck.ok(mf["hero"]["bottom"] < 200, f"390×844 히어로가 짧음 (bottom={round(mf['hero']['bottom'])}px)")
            ck.eq(mp.evaluate("document.documentElement.scrollWidth - window.innerWidth"), 0, "390 첫 화면 가로 넘침 0")
            shot = ev / "genrank-v3-mobile-fold.png"
            mp.screenshot(path=str(shot))
            summary["screenshots"].append({"path": str(shot), "size": shot.stat().st_size})
            # v4 증거: 390×844 모바일 첫 화면
            shot = ev / "genrank-v4-mobile-fold.png"
            mp.screenshot(path=str(shot))
            ck.ok(shot.stat().st_size > 10000, "증거 캡처: genrank-v4-mobile-fold.png")
            summary["screenshots"].append({"path": str(shot), "size": shot.stat().st_size})
            summary["v3"]["mobile_fold"] = {k: (round(v["top"], 1), round(v["bottom"], 1)) if v else None for k, v in mf.items() if isinstance(v, dict)}

            # 모바일: 내 여권 저장 → D-day 상태판
            mp.locator("#passExp").scroll_into_view_if_needed()
            mp.locator("#passNick").fill("내 여권")
            mp.locator("#passExp").fill("2027-08-20")
            mp.locator("#savePassportBtn").click()
            mp.wait_for_timeout(250)
            ck.ok(mp.locator("#ddayPanel").is_visible(), "모바일: 저장 후 D-day 상태판")
            ck.eq(mp.evaluate("document.documentElement.scrollWidth - window.innerWidth") <= 0, True, "모바일 390 D-day 상태판 가로 넘침 0")
            mp.locator("#ddayPanel").scroll_into_view_if_needed()
            mp.wait_for_timeout(300)
            shot = ev / "genrank-v3-mobile-dday.png"
            mp.screenshot(path=str(shot))
            summary["screenshots"].append({"path": str(shot), "size": shot.stat().st_size})

            # 탭 영역 44px 이상
            small = mp.evaluate(
                """() => [...document.querySelectorAll('.sample, .chip, .chip-src, .btn, .na-btn, .api-btn, .loss-q, .loss-field input, .hist-load, .mp-fields input, #dep, #exp, #nights, #countryPick, .check-line, .checklist label')]
                     .filter(el => el.offsetParent !== null)
                     .map(el => ({tag: el.id || el.className, h: Math.round(el.getBoundingClientRect().height)}))
                     .filter(x => x.h < 44)"""
            )
            ck.eq(small, [], "모바일 탭 영역 44px 이상(v2 버튼 포함)")

            # 모바일: 결과 + sticky 판정 요약 바
            mp.locator('.sample[data-sample="winter"]').click()
            wait_result(mp)
            ms = result_snapshot(mp)
            ck.eq([c["verdict"] for c in ms["cards"]], ["fail", "fail", "fail"], "모바일 겨울 샘플 판정")
            ck.ok(ms["chartSvg"], "모바일 차트 렌더")
            ck.eq(mp.evaluate("document.documentElement.scrollWidth - window.innerWidth") <= 0, True, "모바일 390 결과 가로 넘침 0")
            ck.contains(ms["sticky"], "0/3 가능", "모바일 sticky 판정 요약 바 내용")
            ck.eq(mp.locator("#stickyVerdict").evaluate("el => getComputedStyle(el).display"), "flex", "모바일 sticky 바 표시(flex)")
            # 결과 중간으로 스크롤 → sticky 바가 뷰포트 하단에 고정
            mp.evaluate("document.querySelectorAll('.country-card')[1].scrollIntoView({block: 'start'})")
            mp.wait_for_timeout(350)
            box = mp.locator("#stickyVerdict").bounding_box()
            vh = 844
            ck.ok(box and 0 <= box["y"] < vh and vh - 24 <= box["y"] + box["height"] <= vh, f"모바일 결과 스크롤 중 sticky 바가 뷰포트 하단에 고정 (box={box})")
            shot = ev / "genrank-v3-mobile-result.png"
            mp.screenshot(path=str(shot))
            summary["screenshots"].append({"path": str(shot), "size": shot.stat().st_size})

            # 360px 폭 결과·홈 넘침 0
            mp.set_viewport_size({"width": 360, "height": 780})
            mp.wait_for_timeout(300)
            ov360 = mp.evaluate("document.documentElement.scrollWidth - window.innerWidth")
            ck.ok(ov360 <= 0, f"모바일 360 결과 가로 넘침 0 (실제 {ov360}px)")
            mp.goto(url, wait_until="load")
            wait_api(mp, "live")
            ov360b = mp.evaluate("document.documentElement.scrollWidth - window.innerWidth")
            ck.ok(ov360b <= 0, f"모바일 360 홈 가로 넘침 0 (실제 {ov360b}px)")
            mp.set_viewport_size({"width": 390, "height": 844})
            mp.locator("#paradox").scroll_into_view_if_needed()
            mp.wait_for_timeout(300)
            ck.eq(mp.evaluate("document.documentElement.scrollWidth - window.innerWidth") <= 0, True, "모바일 390 역설 리포트 가로 넘침 0")
            shot = ev / "genrank-v3-mobile-insights.png"
            mp.screenshot(path=str(shot))
            summary["screenshots"].append({"path": str(shot), "size": shot.stat().st_size})
            # v4: 모바일에서 교차 발견 4카드(착시율·대안 쌍·절벽 타임라인·다국어) 넘침 0
            mp.locator("#cross").scroll_into_view_if_needed()
            mp.wait_for_timeout(300)
            ck.ok(mp.evaluate("document.documentElement.scrollWidth - window.innerWidth") <= 0, "v4 모바일 390: 교차 발견 섹션 가로 넘침 0")
            ck.eq(mp.locator("#crossInsights .ci-card").count(), 4, "v4 모바일 390: 교차 발견 카드 4장 렌더")
            ck.eq(mp.locator("#cliffTimeline svg").count(), 1, "v4 모바일 390: 절벽 타임라인 SVG 렌더")
            ck.ok(mp.locator("#cliffTimeline svg").bounding_box()["width"] <= 390, "v4 모바일 390: 절벽 차트 폭 ≤ 390")
            ck.eq(mp.locator("#i18nCard .i18n-col").count(), 3, "v4 모바일 390: 다국어 3열(1열로 쌓임)")
            ck.ok(mp.locator("#i18nCard .i18n-col").first.bounding_box()["width"] <= 390, "v4 모바일 390: 다국어 열 폭 ≤ 390")
            mp.locator("#blindSpot").scroll_into_view_if_needed()
            mp.wait_for_timeout(200)
            shot = ev / "genrank-v4-mobile-cross.png"
            mp.screenshot(path=str(shot))
            summary["screenshots"].append({"path": str(shot), "size": shot.stat().st_size})

            # ---- v3: sticky 바 하단 간섭 없음 (padding-bottom·스크롤 여유) ----
            mp.goto(url, wait_until="load")
            wait_api(mp, "live")
            mp.locator('.sample[data-sample="winter"]').click()
            wait_result(mp)
            ck.ok(mp.evaluate("() => parseFloat(getComputedStyle(document.querySelector('#result')).paddingBottom) >= 8"), "모바일 결과에 sticky 바용 padding-bottom ≥ 8px")
            ck.ok(mp.evaluate("() => parseFloat(getComputedStyle(document.documentElement).scrollPaddingBottom || getComputedStyle(document.documentElement).scrollPaddingBottom) >= 0"), "scroll-padding 설정")
            mp.evaluate("() => { const de = document.documentElement; const prev = de.style.scrollBehavior; de.style.scrollBehavior = 'auto'; window.scrollTo(0, de.scrollHeight); de.style.scrollBehavior = prev; }")
            mp.wait_for_function("() => Math.abs(window.scrollY + window.innerHeight - document.documentElement.scrollHeight) < 8", timeout=4000)
            mp.wait_for_timeout(200)
            gap = mp.evaluate("""() => { const s = document.querySelector('#stickyVerdict').getBoundingClientRect(); const f = document.querySelector('.site-footer').getBoundingClientRect(); return {sb: s.bottom, ft: f.top, vh: window.innerHeight}; }""")
            ck.ok(gap["ft"] < gap["vh"] and gap["sb"] <= gap["ft"] + 1, f"모바일 페이지 끝에서 sticky 바가 푸터를 가리지 않음 (sticky.bottom={round(gap['sb'])}, footer.top={round(gap['ft'])})")

            # ---- v3: 390·360 전 20페이지 가로 넘침 0 ----
            all_pages = ["index.html"] + [f"countries/{f.name}" for f in sorted((ROOT / "countries").glob("*.html"))] + [f"purposes/{f.name}" for f in sorted((ROOT / "purposes").glob("*.html"))]
            over_bad = []
            for w in (390, 360):
                mp.set_viewport_size({"width": w, "height": 800})
                for rel in all_pages:
                    mp.goto(f"{base}/{rel}", wait_until="load")
                    mp.wait_for_timeout(260)
                    ov = mp.evaluate("document.documentElement.scrollWidth - window.innerWidth")
                    if ov > 0:
                        over_bad.append((w, rel, ov))
            ck.eq(over_bad, [], f"모든 20페이지 390·360 가로 넘침 0 (위반={over_bad[:5]})")
            summary["v3"]["mobile_overflow_pages"] = {"checked": len(all_pages) * 2, "bad": over_bad}
            mctx.close()

            # =====================================================================
            # (D) 20개 페이지 메타 · 내부 링크 · 하위 페이지 실시간 배지
            # =====================================================================
            country_pages = sorted((ROOT / "countries").glob("*.html"))
            purpose_pages = sorted((ROOT / "purposes").glob("*.html"))
            ck.eq(len(country_pages), 12, "나라 페이지 12개")
            ck.eq(len(purpose_pages), 7, "질문 페이지 7개")
            all_pages = [ROOT / "index.html"] + country_pages + purpose_pages
            pmeta = {"checked": 0, "titles": {}, "descs": {}, "bad": [], "jsonld": {}, "genrank_links": {}, "og": {}}
            og_urls = {}
            for f in all_pages:
                rel = f.relative_to(ROOT).as_posix()
                with urllib.request.urlopen(f"{base}/{rel}", timeout=10) as r:
                    code = r.status
                    body = r.read().decode("utf-8")
                t = re.search(r"<title>(.*?)</title>", body, re.S)
                d = re.search(r'<meta name="description" content="([^"]+)"', body)
                og = re.search(r'<meta property="og:image" content="([^"]+)"', body)
                ogt = re.search(r'<meta property="og:title" content="([^"]+)"', body)
                ogu = re.search(r'<meta property="og:url" content="([^"]+)"', body)
                can = re.search(r'<link rel="canonical" href="([^"]+)"', body)
                h1 = re.search(r"<h1[^>]*>(.*?)</h1>", body, re.S)
                good = code == 200 and bool(t and t.group(1).strip()) and bool(d and d.group(1).strip()) and bool(og) and bool(h1)
                pmeta["checked"] += 1
                pmeta["titles"][rel] = (t.group(1).strip() if t else "")
                pmeta["descs"][rel] = (d.group(1).strip() if d else "")
                if not good:
                    pmeta["bad"].append(rel)
                    ck.ok(False, f"페이지 메타 누락/오류: {rel}")
                else:
                    ck.ok(True, f"페이지 메타 {rel}")
                ck.ok("noindex" not in body.lower(), f"noindex 없음: {rel}")
                ck.contains(body, f'rel="canonical" href="{SITE_URL}/', f"canonical 절대 URL: {rel}")
                # v3: og:url == canonical, og:title == title, 페이지별 고유 절대 주소
                ck.ok(can and ogu and can.group(1) == ogu.group(1) == public_url(rel), f"canonical == og:url == {rel} (v3)")
                ck.ok(ogt and t and ogt.group(1).strip() == t.group(1).strip(), f"og:title == title: {rel}")
                # v4: 페이지별 고유 1200×630 OG 이미지 + twitter:image + 크기 메타 + 절대 URL(.. 없음)
                twi = re.search(r'<meta name="twitter:image" content="([^"]+)"', body)
                ow = re.search(r'<meta property="og:image:width" content="([^"]+)"', body)
                oh = re.search(r'<meta property="og:image:height" content="([^"]+)"', body)
                otp = re.search(r'<meta property="og:image:type" content="([^"]+)"', body)
                og_file = OG_PAGE_MAP.get(rel, "")
                exp_og = f"{SITE_URL}/assets/og/{og_file}"
                pmeta["og"][rel] = og.group(1) if og else ""
                ck.eq(og.group(1) if og else "", exp_og, f"v4 OG: {rel} og:image = 페이지 고유 절대 URL")
                ck.eq(twi.group(1) if twi else "", exp_og, f"v4 OG: {rel} twitter:image == og:image")
                ck.eq(ow.group(1) if ow else "", "1200", f"v4 OG: {rel} og:image:width 1200")
                ck.eq(oh.group(1) if oh else "", "630", f"v4 OG: {rel} og:image:height 630")
                ck.eq(otp.group(1) if otp else "", "image/png", f"v4 OG: {rel} og:image:type png")
                ck.ok(".." not in pmeta["og"][rel], f"v4 OG: {rel} og:image에 상대경로 .. 없음 (v3 깨진 주소 수정)")
                og_urls.setdefault(pmeta["og"][rel], []).append(rel)
                og_path = ROOT / "assets" / "og" / og_file
                ck.ok(og_file != "" and og_path.exists(), f"v4 OG 파일 존재: assets/og/{og_file}")
                if og_path.exists():
                    with Image.open(og_path) as oim:
                        ck.eq(oim.size, (1200, 630), f"v4 OG 이미지 크기 1200×630: {og_file}")
                        ck.eq(oim.format, "PNG", f"v4 OG 이미지 PNG: {og_file}")
                try:
                    with urllib.request.urlopen(f"{base}/assets/og/{og_file}", timeout=10) as r2:
                        ck.eq(r2.status, 200, f"v4 OG HTTP 200: assets/og/{og_file}")
                        ck.contains(r2.headers.get("Content-Type", "") or "", "image/png", f"v4 OG Content-Type image/png: {og_file}")
                        ck.ok(len(r2.read()) > 20000, f"v4 OG 바이트 > 20000: {og_file}")
                except Exception as e:  # noqa: BLE001
                    ck.ok(False, f"v4 OG HTTP 실패: {og_file} ({e})")
                # v3: WebApplication + FAQPage JSON-LD 모든 페이지
                ld = re.search(r'<script type="application/ld\+json">(.*?)</script>', body, re.S)
                parsed, types, app_url = None, [], ""
                if ld:
                    try:
                        parsed = json.loads(ld.group(1))
                        graph = parsed.get("@graph", [])
                        types = [g.get("@type") for g in graph]
                        for g in graph:
                            if g.get("@type") == "WebApplication":
                                app_url = g.get("url", "")
                    except Exception as e:  # noqa: BLE001
                        parsed = None
                ck.ok(parsed is not None and "WebApplication" in types and "FAQPage" in types, f"WebApplication+FAQPage JSON-LD: {rel} (types={types})")
                ck.eq(app_url, public_url(rel), f"JSON-LD WebApplication.url == 페이지 주소: {rel}")
                faq_n = 0
                if parsed is not None:
                    for g in parsed.get("@graph", []):
                        if g.get("@type") == "FAQPage":
                            faq_n = len(g.get("mainEntity", []))
                ck.ok(faq_n >= 3, f"FAQPage 질문 {faq_n}개(≥3): {rel}")
                pmeta["jsonld"][rel] = {"types": types, "faq": faq_n}
                # v3: 페이지의 모든 GenRank 링크가 data.js 검증 URL 집합 안 + 빈 href 없음
                g_hrefs = re.findall(r'href="(https://www\.genrank\.com[^"]*)"', body)
                pmeta["genrank_links"][rel] = len(g_hrefs)
                ck.ok(len(g_hrefs) > 0, f"GenRank.com 링크 존재: {rel} ({len(g_hrefs)}개)")
                ck.ok(set(g_hrefs) <= allowed_gr, f"GenRank 링크 전부 검증 URL 집합 안: {rel} (밖={sorted(set(g_hrefs) - allowed_gr)[:2]})")
                ck.ok('href=""' not in body, f"빈 href 없음: {rel}")
            ck.eq(len(set(pmeta["titles"].values())), 20, "20페이지 title 모두 고유")
            ck.eq(len(set(pmeta["descs"].values())), 20, "20페이지 description 모두 고유")
            ck.eq(len(og_urls), 20, "v4: 20페이지 og:image 모두 고유(페이지별 1장씩)")
            ck.ok(all(len(v) == 1 for v in og_urls.values()), "v4: og:image 1개당 페이지 1개(중복 없음)")
            og_disk = sorted((ROOT / "assets" / "og").glob("*.png"))
            ck.eq(len(og_disk), 20, "v4: assets/og/*.png 정확히 20장")
            og_sizes = set()
            for pth in og_disk:
                with Image.open(pth) as oim:
                    og_sizes.add(oim.size)
            ck.eq(og_sizes, {(1200, 630)}, "v4: assets/og 20장 모두 1200×630")
            summary["v4"]["og"] = {"count": len(og_urls), "files": len(og_disk), "unique": True,
                                    "sample": {"index": OG_PAGE_MAP["index.html"], "country": OG_PAGE_MAP["countries/japan.html"], "purpose": OG_PAGE_MAP["purposes/first-trip.html"]}}
            ck.ok(all(n > 0 for n in pmeta["genrank_links"].values()), "20페이지 모두 GenRank.com 링크 보유")
            summary["pages"] = {"checked": pmeta["checked"], "bad": pmeta["bad"], "min_genrank_links": min(pmeta["genrank_links"].values()),
                                "total_genrank_links": sum(pmeta["genrank_links"].values())}
            summary["v3"]["jsonld_pages"] = len(pmeta["jsonld"])
            summary["v3"]["genrank_links_per_page"] = pmeta["genrank_links"]

            index_html = (ROOT / "index.html").read_text(encoding="utf-8")
            hrefs = sorted(set(re.findall(r'href="([^"]+)"', index_html)))
            internal = [h for h in hrefs if not h.startswith(("http://", "https://", "#", "mailto:", "data:"))]
            internal = sorted(set(h.split("#")[0].split("?")[0] for h in internal if h.split("#")[0].split("?")[0]))
            bad_links = []
            for h in internal:
                try:
                    with urllib.request.urlopen(f"{base}/{h}", timeout=10) as r:
                        if r.status != 200:
                            bad_links.append((h, r.status))
                except Exception as e:  # noqa: BLE001
                    bad_links.append((h, str(e)))
            ck.eq(bad_links, [], f"index 내부 링크 {len(internal)}개 모두 200")
            summary["internal_links"] = {"count": len(internal), "bad": bad_links}

            sctx = browser.new_context(viewport={"width": 1280, "height": 900}, locale="ko-KR")
            sctx.route("**/api/genrank/**", api_route_handler())
            sp = sctx.new_page()
            monitor(sp, base, buckets["subpages"])
            for rel in ["countries/japan.html", "countries/taiwan.html", "purposes/winter-warm.html"]:
                sp.goto(f"{base}/{rel}", wait_until="load")
                sp.wait_for_function("() => document.querySelector('#modeBadge').getAttribute('data-mode') === 'live'", timeout=8000)
                sp.wait_for_timeout(150)
                ck.ok(sp.locator("h1").count() == 1, f"하위 페이지 h1 하나: {rel}")
                ck.ok(sp.evaluate("document.documentElement.scrollWidth - window.innerWidth") <= 0, f"하위 페이지 가로 넘침 0: {rel}")
                ck.ok(sp.locator('a[href*="genrank.com"]').count() >= 1, f"하위 페이지 GenRank 링크: {rel}")
                ck.contains(sp.content(), "출처: GenRank.com", f"하위 페이지 출처 표기: {rel}")
                ck.contains(sp.locator("#modeBadge").inner_text(), "실시간 API · 2026-53주", f"하위 페이지 실시간 배지: {rel}")
            sp.goto(f"{base}/countries/japan.html", wait_until="load")
            sp.wait_for_function("() => document.querySelector('#modeBadge').getAttribute('data-mode') === 'live'", timeout=8000)
            ck.eq(sp.locator('[data-cat-rank-score="일본"]').inner_text(), "#2 · 512.3", "나라 페이지 국가 순위·점수 실시간 API 반영")
            ck.contains(sp.locator('[data-cat-eyebrow="일본"]').inner_text(), "점수 512.3 (실시간 API)", "나라 페이지 eyebrow 실시간 API 반영")
            # ---- v3: 나라 페이지 순위·점수 통계 옆 GenRank 링크 ----
            ck.eq(sp.locator("#grLinks a").count(), 2, "나라 페이지: 'GenRank에서 보기' + '국가 카테고리 순위' 버튼 2개")
            ck.eq(sp.locator("#grLinks a").nth(0).get_attribute("href"), ent_url["일본"], "나라 페이지 GenRank에서 보기 href = 일본 entityUrl")
            ck.eq(sp.locator("#grLinks a").nth(1).get_attribute("href"), cat_url, "나라 페이지 카테고리 순위 href = categoryUrl")
            ck.eq(sp.locator('a[data-cat-rank-score="일본"]').get_attribute("href"), cat_url, "나라 페이지 국가 순위 통계 자체가 GenRank 카테고리 링크")
            ck.ok(sp.locator(".country-qlist a[href*='genrank.com']").count() >= 2, "나라 페이지 질문별 순위 행마다 GenRank 질문 링크")
            ck.ok(sp.locator(".country-qlist .qr-go").count() >= 2, "나라 페이지 질문 행 'GenRank ↗' 표시")
            ck.eq(sp.locator(".eyebrow-link").get_attribute("href"), cat_url, "나라 페이지 eyebrow 옆 GenRank 카테고리 링크")
            sp.wait_for_timeout(200)
            shot = ev / "genrank-v3-country-japan.png"
            sp.screenshot(path=str(shot))
            summary["screenshots"].append({"path": str(shot), "size": shot.stat().st_size})

            # ---- v3: 질문(목적) 페이지 질문 제목·점수 옆 GenRank 링크 ----
            sp.goto(f"{base}/purposes/winter-warm.html", wait_until="load")
            sp.wait_for_function("() => document.querySelector('#modeBadge').getAttribute('data-mode') === 'live'", timeout=8000)
            sp.wait_for_timeout(200)
            ck.eq(sp.locator(".p-glinks a").count(), 2, "질문 페이지: 질문 제목 옆 GenRank 질문·카테고리 버튼 2개")
            ck.eq(sp.locator(".p-glinks a").nth(0).get_attribute("href"), q_urls["winter"], "질문 페이지 GenRank 질문 페이지 href = qUrl")
            ck.eq(sp.locator(".p-glinks a").nth(1).get_attribute("href"), cat_url, "질문 페이지 카테고리 순위 href = categoryUrl")
            ck.eq([sp.locator(".p-score").nth(i).get_attribute("href") for i in range(3)], [ent_url[n] for n in purp_items["winter"]], "질문 페이지 추천 3곳 점수 = 각 나라 GenRank 링크")
            ck.ok(all(sp.locator(".p-country").nth(i).locator(f"a[href='{q_urls['winter']}']").count() >= 1 for i in range(3)), "질문 페이지 카드마다 이 질문 GenRank 링크")
            ck.ok(sp.locator(".p-country").nth(0).locator(f"a[href='{ent_url['태국']}']").count() >= 1, "질문 페이지 카드에 나라 GenRank 링크")
            ck.eq(sp.locator(".rules-table.compact tbody th a[href*='genrank.com']").count(), 3, "질문 페이지 예시 표 나라 이름 = GenRank 링크")
            sctx.close()
            browser.close()
    finally:
        srv.shutdown()

    # ---------- 에러 집계 (정상 시나리오 버킷만) ----------
    err_total = 0
    for name, b in buckets.items():
        n = sum(len(v) for v in b.values())
        err_total += n
        summary["errors_" + name] = {k: len(v) for k, v in b.items()}
        for k, v in b.items():
            for item in v[:10]:
                ck.ok(False, f"[{name}] {k}: {item}")
    ck.eq(err_total, 0, f"콘솔/페이지/네트워크/외부 요청 에러 0건 (총 {err_total}건)")

    summary["checks_total"] = ck.checks
    summary["checks_passed"] = ck.passed
    summary["checks_failed"] = len(ck.failed)
    summary["failures"] = ck.failed[:60]
    summary["notes"]["checker"] = ck.notes
    summary["evidence_dir"] = str(ev)
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    if args.json_out:
        Path(args.json_out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.json_out).write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    sys.exit(0 if not ck.failed else 1)


if __name__ == "__main__":
    main()
