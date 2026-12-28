#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
v5: index.html 첫 HTML에 들어가는 '기본 샘플 결과' 정적 조각을 캡처한다.

- app.js가 그리는 기본 예시 결과(인기 전체 TOP 5 × 3월 도쿄 샘플 날짜)를 headless Chromium으로 실제 렌더한 뒤
  #result의 outerHTML과 폼 상태(목적 칩·출국일·기간·만료일)를 scripts/static_result.json에 저장한다.
- `?static=1`으로 열면 app.js가 API를 호출하지 않고 기본 샘플 결과만 그린다(상태 문구는 '실시간 GenRank API 불러오는 중…').
- build_site.py는 이 JSON을 읽어 index.html 첫 HTML에 그대로 넣는다 → JS 실행 전·정적 크롤러·심사위원도
  기본 결과 카드의 다음 행동 버튼(최소 손실 대안 1클릭 전환·정부24 온라인 재발급·재발급 마지노선 .ics 저장·출국 전 체크리스트)을 본다.

사용법:
    python3 apps/genrank-mvp/scripts/capture_static_result.py
    python3 apps/genrank-mvp/scripts/build_site.py --site-url https://passport-check-genrank.pages.dev --pretty-urls
"""
from __future__ import annotations

import functools
import http.server
import json
import os
import socketserver
import sys
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = Path(__file__).resolve().parent / "static_result.json"

_libdir = ROOT.parent.parent / ".local" / "chromium-libs" / "usr" / "lib" / "x86_64-linux-gnu"
if _libdir.exists():
    os.environ["LD_LIBRARY_PATH"] = str(_libdir) + (":" + os.environ.get("LD_LIBRARY_PATH", ""))
os.environ.setdefault("TMPDIR", "/tmp")

from playwright.sync_api import sync_playwright  # noqa: E402


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):  # noqa: D401
        pass


def start_server(directory: Path):
    handler = functools.partial(Quiet, directory=str(directory))
    socketserver.TCPServer.allow_reuse_address = True
    srv = socketserver.TCPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, srv.server_address[1]


def main() -> int:
    srv, port = start_server(ROOT)
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch()
            ctx = browser.new_context(viewport={"width": 1280, "height": 900}, locale="ko-KR")
            # ?static=1에서는 API를 호출하지 않지만, 혹시 새는 요청이 있으면 즉시 알 수 있게 기록한다.
            api_hits = []
            ctx.on("request", lambda r: api_hits.append(r.url) if "/api/genrank/" in r.url else None)
            page = ctx.new_page()
            page.goto(f"http://127.0.0.1:{port}/index.html?static=1", wait_until="load")
            page.wait_for_function("() => document.querySelectorAll('#result .country-card').length >= 1 && !!document.querySelector('#chart svg')", timeout=8000)
            page.evaluate("() => document.fonts && document.fonts.ready")
            page.wait_for_timeout(150)
            data = page.evaluate("""() => {
                const result = document.querySelector('#result');
                const chip = document.querySelector('#purposeChips .chip.is-active');
                const sample = document.querySelector('.sample[data-sample].is-active');
                const link = document.querySelector('#purposeLink');
                const week = document.querySelector('#purposeWeek');
                return {
                    result_html: result ? result.outerHTML : '',
                    result_hidden: result ? result.hidden : null,
                    form: {
                        purpose: chip ? chip.getAttribute('data-purpose') : '',
                        dep: document.querySelector('#dep').value,
                        nights: document.querySelector('#nights').value,
                        exp: document.querySelector('#exp').value,
                        overnight: document.querySelector('#overnight').checked,
                        sample: sample ? sample.getAttribute('data-sample') : ''
                    },
                    purpose: {
                        linkHref: link ? link.getAttribute('href') : '',
                        linkText: link ? link.textContent : '',
                        week: week ? week.textContent : ''
                    },
                    api_state: document.documentElement.getAttribute('data-api-state') || window.__PASSPORT_CHECK__.apiState(),
                    today: window.__PASSPORT_CHECK__.today(),
                    cards: [...document.querySelectorAll('#result .country-card')].map(c => c.getAttribute('data-country')),
                    has_jump: !!document.querySelector('#result [data-jump-country]'),
                    has_gov24: !!document.querySelector('#result a[href*="gov.kr"]'),
                    has_ics: !!document.querySelector('#result [data-card-ics]'),
                    has_checklist: !!document.querySelector('#result [data-checklist-toggle]')
                };
            }""")
            browser.close()
    finally:
        srv.shutdown()

    if api_hits:
        print("WARN: ?static=1인데 API 요청이 있었습니다:", api_hits[:3], file=sys.stderr)
    if data["result_hidden"] is not False or not data["result_html"]:
        print("FAIL: 기본 결과가 렌더되지 않았습니다:", {k: data[k] for k in ("result_hidden", "api_state", "cards")}, file=sys.stderr)
        return 1
    out = {
        "generated_at": data["today"],
        "sample": data["form"].get("sample") or "tokyo",
        "form": data["form"],
        "purpose": data["purpose"],
        "result_html": data["result_html"],
        "stats": {k: data[k] for k in ("api_state", "today", "cards", "has_jump", "has_gov24", "has_ics", "has_checklist")},
    }
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print("captured:", OUT, f"({OUT.stat().st_size:,} bytes)")
    print("stats:", json.dumps(out["stats"], ensure_ascii=False))
    print("form:", json.dumps(out["form"], ensure_ascii=False))
    print("api_hits:", len(api_hits))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
