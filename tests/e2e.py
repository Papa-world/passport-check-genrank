#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
여권검산 Playwright 헤드리스 E2E.

사용법:
    python3 apps/genrank-mvp/tests/e2e.py --evidence evidence
    python3 apps/genrank-mvp/tests/e2e.py --evidence evidence --json-out .tmp/e2e_genrank.json

검사 내용:
- 샘플 5종: 판정·요약·차트·GenRank 링크·출처·복사·.txt/.ics 다운로드
- 직접 입력 엣지: 빈 값, 만료된 여권, 6개월 경계, 밤 비행기, 나라 직접 선택, 인기 전체,
  URL 파라미터, 지난 날짜, localStorage '지난 검산'
- 모바일 390px/360px 가로 넘침 0, 탭 영역 44px 이상
- 12개 나라 페이지 + 7개 질문 페이지 + 메인: title/description/og:image/H1, 200, 내부 링크
- 콘솔 에러·페이지 에러·실패 요청·4xx/5xx·외부 요청 0건
"""
from __future__ import annotations

import argparse
import functools
import http.server
import json
import os
import re
import socketserver
import sys
import threading
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent          # apps/genrank-mvp
DEFAULT_EVIDENCE = ROOT.parent.parent / "evidence"      # /workspace/evidence

# 이 환경의 Chromium이 쓰는 로컬 라이브러리 경로 (없으면 무시)
_libdir = ROOT.parent.parent / ".local" / "chromium-libs" / "usr" / "lib" / "x86_64-linux-gnu"
if _libdir.exists():
    os.environ["LD_LIBRARY_PATH"] = str(_libdir) + (":" + os.environ.get("LD_LIBRARY_PATH", ""))
os.environ.setdefault("TMPDIR", "/tmp")

from playwright.sync_api import sync_playwright  # noqa: E402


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


def wait_result(page, timeout=5000):
    page.wait_for_function(
        "() => { const r = document.querySelector('#result'); return r && !r.hidden && document.querySelectorAll('.country-card').length > 0; }",
        timeout=timeout,
    )
    page.wait_for_timeout(480)  # stamp animation + chart draw


def result_snapshot(page):
    return page.evaluate(
        """() => ({
          headline: (document.querySelector('#resultHeadline') || {}).textContent || '',
          meta: (document.querySelector('#resultMeta') || {}).textContent || '',
          tally: (document.querySelector('.result-tally') || {}).innerText || '',
          cards: [...document.querySelectorAll('.country-card')].map(c => ({
            name: c.dataset.country, verdict: c.dataset.verdict, text: c.innerText || ''
          })),
          chartSvg: !!document.querySelector('#chart svg'),
          chartRows: document.querySelectorAll('#chart svg title').length,
          chartText: (document.querySelector('#chart') || {}).textContent || '',
          facts: [...document.querySelectorAll('#facts li')].map(li => li.innerText || ''),
          links: [...document.querySelectorAll('.cc-links a')].map(a => a.getAttribute('href') || ''),
          genrankLinks: [...document.querySelectorAll('#result a[href*="genrank.com"]')].length,
          note: (document.querySelector('#result .result-note') || {}).textContent || '',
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


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--evidence", default=str(DEFAULT_EVIDENCE))
    ap.add_argument("--json-out", default="")
    args = ap.parse_args()

    ev = Path(args.evidence).resolve()
    ev.mkdir(parents=True, exist_ok=True)
    ck = Checker()
    buckets = {"desktop": {"console": [], "pageerror": [], "requestfailed": [], "bad_response": [], "external": []},
               "mobile": {"console": [], "pageerror": [], "requestfailed": [], "bad_response": [], "external": []},
               "subpages": {"console": [], "pageerror": [], "requestfailed": [], "bad_response": [], "external": []}}
    summary = {"samples": {}, "edges": {}, "pages": {}, "screenshots": [], "notes": []}

    srv, port = start_server(ROOT)
    base = f"http://127.0.0.1:{port}"
    url = f"{base}/index.html"
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch()

            # ============================ DESKTOP ============================
            ctx = browser.new_context(viewport={"width": 1280, "height": 900}, locale="ko-KR",
                                      permissions=["clipboard-read", "clipboard-write"])
            page = ctx.new_page()
            monitor(page, base, buckets["desktop"])
            page.goto(url, wait_until="load")
            page.wait_for_timeout(500)

            ck.contains(page.title(), "여권검산", "index title")
            ck.contains(page.locator("h1").first.inner_text(), "AI가 1위로 꼽은 나라", "index h1")
            ck.eq(page.locator(".sample[data-sample]").count(), 5, "샘플 5종 개수")
            ck.eq(page.locator(".chip[data-purpose]").count(), 8, "여행 목적 칩 개수(전체+7질문)")
            ck.eq(page.locator("#countryPick option").count(), 13, "나라 직접 선택 옵션(빈값+12개국)")
            ck.eq(page.locator("#result").get_attribute("hidden") is not None or not page.locator("#result").is_visible(), True, "초기 결과 숨김")
            ck.contains(page.locator("#modeBadge").inner_text(), "스냅샷 2026-52", "스냅샷 모드 배지")
            ck.ok(page.locator("meta[name=description]").get_attribute("content") not in (None, ""), "index meta description")
            ck.ok(page.locator('meta[property="og:image"]').get_attribute("content") not in (None, ""), "index og:image")

            # 첫 HTML(정적)에 본문이 들어 있는지 (JS 없이 크롤러가 읽는 내용)
            html = urllib.request.urlopen(url, timeout=10).read().decode("utf-8")
            ck.contains(html, "AI가 1위로 꼽은 나라", "첫 HTML 정적 본문")
            ck.contains(html, "출처: GenRank.com", "첫 HTML 출처 표기")
            ck.contains(html, "2026-52", "첫 HTML 측정 주")
            ck.contains(html, "겨울에 따뜻하게 여행할 수 있는 나라 어디야?", "첫 HTML 질문 원문")
            ck.ok('noindex' not in html.lower(), "noindex 없음")

            # 데스크톱 스크린샷 (히어로 + 검산기 시작)
            page.evaluate("window.scrollTo(0, 0)")
            page.wait_for_timeout(250)
            shot = ev / "genrank-mvp-desktop.png"
            page.screenshot(path=str(shot))
            summary["screenshots"].append({"path": str(shot), "size": shot.stat().st_size})

            # ---------- 샘플 5종 ----------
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
                ck.contains(s["note"], "2026-52", f"샘플 {sid} 측정 주 표기")
                ck.ok(page.locator(f'.sample[data-sample="{sid}"]').evaluate("el => el.classList.contains('is-active')"), f"샘플 {sid} 활성 표시")
                summary["samples"][sid] = {"headline": s["headline"], "verdicts": [c["verdict"] for c in s["cards"]],
                                           "facts": len(s["facts"]), "links": len(s["links"])}

            # ---------- 결과 스크린샷 (tokyo 다시) + 복사·다운로드 ----------
            page.locator('.sample[data-sample="tokyo"]').click()
            wait_result(page)
            page.locator("#result").scroll_into_view_if_needed()
            page.wait_for_timeout(350)
            shot = ev / "genrank-mvp-result.png"
            page.screenshot(path=str(shot))
            summary["screenshots"].append({"path": str(shot), "size": shot.stat().st_size})

            s = result_snapshot(page)
            ck.eq([c["verdict"] for c in s["cards"]], ["pass", "fail", "fail"], "결과 스크린샷 샘플 판정")
            ck.contains(s["cards"][0]["text"], "+158일 여유", "일본 카드 여유 158일")
            ck.contains(s["cards"][1]["text"], "23일 부족", "대만 카드 23일 부족")
            ck.contains(s["cards"][0]["text"], "가장 늦은 입국일", "카드 가장 늦은 입국일 행")
            ck.contains(s["facts"][0], "일본은 6개월 규정이 없어요", "사실 카드: 일본 6개월 아님")
            ck.contains(s["chartText"], "161", "차트 잔여일 161일 표시")

            # 복사
            page.locator("#copyBtn").click()
            page.wait_for_function("() => document.querySelector('#copyStatus').textContent.includes('복사')", timeout=4000)
            clip = None
            try:
                clip = page.evaluate("navigator.clipboard.readText()")
            except Exception as e:  # noqa: BLE001
                ck.notes.append("clipboard readText 실패: " + str(e)[:120])
            status_txt = page.locator("#copyStatus").inner_text()
            ck.contains(status_txt, "복사", "복사 상태 문구")
            if clip is not None:
                ck.contains(clip, "여권검산 결과", "클립보드에 결과 요약")
                ck.contains(clip, "일본 — 가능", "클립보드에 일본 판정")
                ck.contains(clip, "출처: GenRank.com", "클립보드에 출처")
            else:
                ck.notes.append("클립보드 읽기 생략(상태 문구로 성공 확인)")

            # .txt 다운로드
            with page.expect_download(timeout=6000) as dl_info:
                page.locator("#txtBtn").click()
            dl = dl_info.value
            txt_name = dl.suggested_filename
            ck.ok(txt_name.startswith("여권검산_") and txt_name.endswith(".txt"), f".txt 파일명 ({txt_name})")
            txt_path = dl.path()
            txt = Path(txt_path).read_text(encoding="utf-8")
            ck.contains(txt, "여권검산 결과", ".txt 결과 헤더")
            ck.contains(txt, "대만 — 불가", ".txt 대만 판정")
            ck.contains(txt, "출처: GenRank.com", ".txt 출처")
            ck.contains(txt, "가장 늦은 입국일", ".txt 가장 늦은 입국일")
            summary["download_txt"] = {"filename": txt_name, "bytes": len(txt.encode("utf-8"))}

            # .ics 다운로드
            with page.expect_download(timeout=6000) as dl_info:
                page.locator("#icsBtn").click()
            dl2 = dl_info.value
            ics_name = dl2.suggested_filename
            ck.ok(ics_name.startswith("여권검산_일정_") and ics_name.endswith(".ics"), f".ics 파일명 ({ics_name})")
            ics = Path(dl2.path()).read_text(encoding="utf-8")
            ck.contains(ics, "BEGIN:VCALENDAR", ".ics VCALENDAR")
            ck.contains(ics, "DTSTART;VALUE=DATE:20270820", ".ics 여권 만료일")
            ck.contains(ics, "DTSTART;VALUE=DATE:20270312", ".ics 출국일")
            ck.contains(ics, "여권 재발급 신청 늦은 날", ".ics 재발급 알림")
            summary["download_ics"] = {"filename": ics_name, "bytes": len(ics.encode("utf-8"))}

            # ---------- 직접 입력 엣지 ----------
            # 1) 빈 값
            page.locator("#resetBtn").click()
            page.wait_for_timeout(120)
            ck.ok(not page.locator("#result").is_visible(), "초기화 후 결과 숨김")
            click_run(page)
            err = page.locator("#formError").inner_text() if page.locator("#formError").is_visible() else ""
            ck.contains(err, "출국일", "엣지: 빈 출국일 오류")
            ck.ok(not page.locator("#result").is_visible(), "엣지: 오류 시 결과 미표시")
            summary["edges"]["empty_dep"] = err

            # 2) 만료일 누락
            page.locator("#dep").fill("2027-03-12")
            click_run(page)
            err = page.locator("#formError").inner_text() if page.locator("#formError").is_visible() else ""
            ck.contains(err, "여권 만료일", "엣지: 만료일 누락 오류")
            summary["edges"]["empty_exp"] = err

            # 3) 이미 만료된 여권
            fill_form(page, purpose="first", dep="2027-03-12", nights=3, exp="2027-01-01")
            click_run(page)
            wait_result(page)
            s = result_snapshot(page)
            ck.eq([c["verdict"] for c in s["cards"]], ["fail", "fail", "fail"], "엣지: 만료된 여권 모두 불가")
            ck.contains(s["headline"], "아직 갈 수 있는 곳이 없어요", "엣지: 만료 헤드라인")
            ck.ok(s["chartSvg"], "엣지: 만료 차트 렌더")
            summary["edges"]["expired_passport"] = s["headline"]

            # 4) 정확히 6개월 경계 (입국일 + 6개월 == 만료일) → 모두 주의
            fill_form(page, purpose="winter", dep="2027-03-12", nights=3, exp="2027-09-12")
            click_run(page)
            wait_result(page)
            s = result_snapshot(page)
            ck.eq([c["verdict"] for c in s["cards"]], ["caution", "caution", "caution"], "엣지: 6개월 딱 맞음은 주의")
            ck.contains(s["headline"], "기준은 넘기지만 여유가 없어요", "엣지: 경계 헤드라인")
            ck.contains(s["cards"][0]["text"], "+0일 여유", "엣지: 경계 여유 0일")
            summary["edges"]["boundary_6m"] = s["headline"]

            # 5) 밤 비행기 (입국일 +1일 → 필요 기한 +1일)
            fill_form(page, purpose="winter", dep="2027-03-12", nights=3, exp="2027-09-01")
            click_run(page)
            wait_result(page)
            s1 = result_snapshot(page)
            page.locator("#overnight").check()
            click_run(page)
            wait_result(page)
            s2 = result_snapshot(page)
            ck.contains(s1["meta"], "현지 입국 2027-03-12", "엣지: 밤 비행기 미체크 입국일")
            ck.contains(s2["meta"], "현지 입국 2027-03-13", "엣지: 밤 비행기 체크 입국일 +1")
            ck.contains(s1["cards"][0]["text"], "2027-09-12", "엣지: 미체크 필요 기한")
            ck.contains(s2["cards"][0]["text"], "2027-09-13", "엣지: 체크 필요 기한 +1")
            ck.eq([c["verdict"] for c in s2["cards"]], ["fail", "fail", "fail"], "엣지: 밤 비행기 판정")
            summary["edges"]["overnight"] = {"before": s1["meta"], "after": s2["meta"]}

            # 6) 나라 직접 선택 (몰디브 1개월 → 5일 여유)
            page.locator("#resetBtn").click()
            page.wait_for_timeout(120)
            fill_form(page, country="maldives", dep="2027-05-20", nights=7, exp="2027-06-25")
            click_run(page)
            wait_result(page)
            s = result_snapshot(page)
            ck.eq(len(s["cards"]), 1, "엣지: 나라 직접 선택 카드 1개")
            ck.eq(s["cards"][0]["name"], "몰디브", "엣지: 직접 선택 몰디브")
            ck.eq(s["cards"][0]["verdict"], "caution", "엣지: 몰디브 1개월 +5일 주의")
            ck.contains(s["headline"], "몰디브 — 주의", "엣지: 직접 선택 헤드라인")
            ck.contains(s["facts"][0], "몰디브는 1개월만 남아도 돼요", "엣지: 몰디브 1개월 사실")
            summary["edges"]["direct_maldives"] = s["headline"]

            # 7) 인기 전체 (카테고리 상위 5개국)
            page.locator("#resetBtn").click()
            page.wait_for_timeout(120)
            fill_form(page, purpose="all", dep="2027-01-10", nights=3, exp="2028-01-01")
            click_run(page)
            wait_result(page)
            s = result_snapshot(page)
            ck.eq([c["name"] for c in s["cards"]], ["일본", "베트남", "태국", "대만", "이탈리아"], "엣지: 인기 전체 5개국")
            ck.eq([c["verdict"] for c in s["cards"]], ["pass", "pass", "pass", "pass", "pass"], "엣지: 인기 전체 판정")
            ck.contains(s["headline"], "5곳 모두", "엣지: 인기 전체 헤드라인")
            summary["edges"]["popular_all"] = s["headline"]

            # 8) 지난 날짜 출국
            fill_form(page, purpose="first", dep="2025-01-01", nights=3, exp="2030-01-01")
            click_run(page)
            wait_result(page)
            s = result_snapshot(page)
            ck.contains(s["meta"], "지난 날짜로 계산", "엣지: 지난 날짜 안내")
            ck.eq(len(s["cards"]), 3, "엣지: 지난 날짜 결과 표시")
            summary["edges"]["past_departure"] = s["meta"][:80]

            # 9) localStorage '지난 검산' (다시 찾아올 이유)
            page.locator('.sample[data-sample="honeymoon"]').click()
            wait_result(page)
            page.reload(wait_until="load")
            page.wait_for_timeout(450)
            ck.ok(page.locator(".sample-last").count() == 1, "지난 검산 칩 표시")
            if page.locator(".sample-last").count():
                page.locator(".sample-last").click()
                wait_result(page)
                s = result_snapshot(page)
                ck.eq(len(s["cards"]), 3, "지난 검산 불러오기 결과")
                ck.contains(s["meta"], "2027-05-20", "지난 검산 날짜 복원")
            summary["edges"]["last_saved"] = page.locator(".sample-last").count()

            # 10) URL 파라미터로 결과 공유
            page.goto(url + "?purpose=winter&dep=2027-01-15&nights=4&exp=2027-07-10&run=1", wait_until="load")
            wait_result(page)
            s = result_snapshot(page)
            ck.eq(s["activeChip"], "winter", "URL: 목적 칩 활성")
            ck.eq([c["verdict"] for c in s["cards"]], ["fail", "fail", "fail"], "URL: 겨울 샘플 판정")
            ck.contains(s["meta"], "2027-01-15", "URL: 출국일 반영")
            summary["edges"]["url_share"] = s["headline"]

            # 11) 나라 페이지에서 넘어오는 ?country= 링크
            page.goto(url + "?country=maldives#checker", wait_until="load")
            page.wait_for_timeout(350)
            ck.eq(page.locator("#countryPick").input_value(), "maldives", "URL: ?country=maldives 선택")
            ck.ok(not page.locator("#result").is_visible(), "URL: 나라만 지정 시 자동 검산 안 함")

            # 데스크톱 배지·요약
            ck.contains(page.locator("#modeBadge").inner_text(), "스냅샷 2026-52", "데스크톱 최종 배지")

            # ---------- 데스크톱 레이아웃: 가로 넘침 0 ----------
            page.goto(url, wait_until="load")
            page.wait_for_timeout(300)
            ov = page.evaluate("document.documentElement.scrollWidth - window.innerWidth")
            ck.ok(ov <= 0, f"데스크톱 1280 가로 넘침 0 (실제 {ov}px)")
            ck.eq(page.locator("#checkForm").count(), 1, "데스크톱 폼 존재")
            # 1280에서 폼과 규칙 비교판이 한 화면 구성인지 (좌우 배치)
            box_hero = page.locator(".hero-copy").bounding_box()
            box_board = page.locator(".rule-board").bounding_box()
            ck.ok(box_board and box_hero and box_board["x"] > box_hero["x"] + 300, "데스크톱 히어로 2단 배치")
            ctx.close()

            # ============================ MOBILE ============================
            mctx = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2,
                                       is_mobile=True, has_touch=True, locale="ko-KR")
            mp = mctx.new_page()
            monitor(mp, base, buckets["mobile"])
            mp.goto(url, wait_until="load")
            mp.wait_for_timeout(500)
            ck.eq(mp.evaluate("document.documentElement.scrollWidth - window.innerWidth") <= 0, True, "모바일 390 가로 넘침 0")
            # 히어로 아래 검산기 섹션 제목이 첫 화면 근처에 있는지
            y_chk = mp.locator("#checker").bounding_box()["y"]
            summary["mobile_checker_y"] = round(y_chk, 1)
            ck.ok(y_chk < 900, f"모바일 첫 화면 근처에 검산기 (y={y_chk:.0f})")
            # 탭 영역 44px 이상
            small = mp.evaluate(
                """() => [...document.querySelectorAll('.sample, .chip, .btn, #dep, #exp, #nights, #countryPick, .check-line')]
                     .filter(el => el.offsetParent !== null)
                     .map(el => ({tag: el.id || el.className, h: Math.round(el.getBoundingClientRect().height)}))
                     .filter(x => x.h < 44)"""
            )
            ck.eq(small, [], "모바일 탭 영역 44px 이상")
            # 모바일 첫 화면 스크린샷
            shot = ev / "genrank-mvp-mobile.png"
            mp.screenshot(path=str(shot))
            summary["screenshots"].append({"path": str(shot), "size": shot.stat().st_size})

            # 모바일 샘플 실행 + 결과 스크린샷
            mp.locator('.sample[data-sample="tokyo"]').click()
            wait_result(mp)
            ms = result_snapshot(mp)
            ck.eq([c["verdict"] for c in ms["cards"]], ["pass", "fail", "fail"], "모바일 샘플 판정")
            ck.ok(ms["chartSvg"], "모바일 차트 렌더")
            ck.eq(mp.evaluate("document.documentElement.scrollWidth - window.innerWidth") <= 0, True, "모바일 390 결과 가로 넘침 0")
            mp.locator("#result").scroll_into_view_if_needed()
            mp.wait_for_timeout(350)
            shot = ev / "genrank-mvp-mobile-result.png"
            mp.screenshot(path=str(shot))
            summary["screenshots"].append({"path": str(shot), "size": shot.stat().st_size})
            # 360px 폭에서도 넘침 0
            mp.set_viewport_size({"width": 360, "height": 780})
            mp.wait_for_timeout(250)
            ov360 = mp.evaluate("document.documentElement.scrollWidth - window.innerWidth")
            ck.ok(ov360 <= 0, f"모바일 360 결과 가로 넘침 0 (실제 {ov360}px)")
            mp.goto(url, wait_until="load")
            mp.wait_for_timeout(250)
            ov360b = mp.evaluate("document.documentElement.scrollWidth - window.innerWidth")
            ck.ok(ov360b <= 0, f"모바일 360 첫 화면 가로 넘침 0 (실제 {ov360b}px)")
            # 모바일 전체 페이지 증거(보너스)
            mp.set_viewport_size({"width": 390, "height": 844})
            mp.locator('.sample[data-sample="honeymoon"]').click()
            wait_result(mp)
            mp.wait_for_timeout(250)
            shot = ev / "genrank-mvp-mobile-full.png"
            mp.screenshot(path=str(shot), full_page=True)
            summary["screenshots"].append({"path": str(shot), "size": shot.stat().st_size})
            mctx.close()

            # ============================ SUBPAGES & LINKS ============================
            country_pages = sorted((ROOT / "countries").glob("*.html"))
            purpose_pages = sorted((ROOT / "purposes").glob("*.html"))
            ck.eq(len(country_pages), 12, "나라 페이지 12개")
            ck.eq(len(purpose_pages), 7, "질문 페이지 7개")
            all_pages = [ROOT / "index.html"] + country_pages + purpose_pages
            pmeta = {"checked": 0, "titles": {}, "bad": []}
            for f in all_pages:
                rel = f.relative_to(ROOT).as_posix()
                with urllib.request.urlopen(f"{base}/{rel}", timeout=10) as r:
                    code = r.status
                    body = r.read().decode("utf-8")
                t = re.search(r"<title>(.*?)</title>", body, re.S)
                d = re.search(r'<meta name="description" content="([^"]+)"', body)
                og = re.search(r'<meta property="og:image" content="([^"]+)"', body)
                h1 = re.search(r"<h1[^>]*>(.*?)</h1>", body, re.S)
                good = code == 200 and bool(t and t.group(1).strip()) and bool(d and d.group(1).strip()) and bool(og) and bool(h1)
                pmeta["checked"] += 1
                pmeta["titles"][rel] = (t.group(1).strip() if t else "")
                if not good:
                    pmeta["bad"].append(rel)
                    ck.ok(False, f"페이지 메타 누락/오류: {rel}")
                else:
                    ck.ok(True, f"페이지 메타 {rel}")
                ck.ok('noindex' not in body.lower(), f"noindex 없음: {rel}")
            summary["pages"] = {"checked": pmeta["checked"], "bad": pmeta["bad"],
                                "sample_titles": {k: pmeta["titles"][k] for k in list(pmeta["titles"])[:3]}}

            # index 내부 링크 전부 200 확인
            index_html = (ROOT / "index.html").read_text(encoding="utf-8")
            hrefs = sorted(set(re.findall(r'href="([^"]+)"', index_html)))
            internal = [h for h in hrefs if not h.startswith(("http://", "https://", "#", "mailto:", "data:"))]
            internal = sorted(set(h.split("#")[0] for h in internal if h.split("#")[0]))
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

            # 실제 브라우저로 대표 하위 페이지 3개 로드 (콘솔/네트워크 에러 0)
            sctx = browser.new_context(viewport={"width": 1280, "height": 900}, locale="ko-KR")
            sp = sctx.new_page()
            monitor(sp, base, buckets["subpages"])
            for rel in ["countries/japan.html", "countries/taiwan.html", "purposes/winter-warm.html"]:
                sp.goto(f"{base}/{rel}", wait_until="load")
                sp.wait_for_timeout(250)
                ck.ok(sp.locator("h1").count() == 1, f"하위 페이지 h1 하나: {rel}")
                ck.ok(sp.evaluate("document.documentElement.scrollWidth - window.innerWidth") <= 0, f"하위 페이지 가로 넘침 0: {rel}")
                ck.ok(sp.locator('a[href*="genrank.com"]').count() >= 1, f"하위 페이지 GenRank 링크: {rel}")
                ck.contains(sp.content(), "출처: GenRank.com", f"하위 페이지 출처 표기: {rel}")
            # 대표 하위 페이지 스크린샷(보너스)
            sp.goto(f"{base}/countries/japan.html", wait_until="load")
            sp.wait_for_timeout(250)
            shot = ev / "genrank-mvp-country-japan.png"
            sp.screenshot(path=str(shot))
            summary["screenshots"].append({"path": str(shot), "size": shot.stat().st_size})
            sctx.close()
            browser.close()
    finally:
        srv.shutdown()

    # ---------- 에러 집계 ----------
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
    summary["failures"] = ck.failed[:50]
    summary["notes"] = ck.notes
    summary["evidence_dir"] = str(ev)
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    if args.json_out:
        Path(args.json_out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.json_out).write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    sys.exit(0 if not ck.failed else 1)


if __name__ == "__main__":
    main()
