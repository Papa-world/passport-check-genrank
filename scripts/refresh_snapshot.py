#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
GenRank.com API v2로 국가 카테고리 순위 스냅샷을 새 주에 맞춰 갱신한다.

    GENRANK_API_KEY=grk_... python3 scripts/refresh_snapshot.py

- API 키는 환경변수에서만 읽고 파일에 쓰지 않는다.
- 호출 경로: GET /runs?language=ko&weeks=2
            GET /categories/places-travel-countries/rankings?language=ko&limit=50
- assets/data.js 의 categoryTop, popular, countries[*].categoryRank/Score/prevRank,
  meta.editionWeek/editionDate 를 갱신한다.
- 질문별 상위 3곳(purposes[*].items)은 공개 질문 페이지의 주간 표를 보고
  scripts/build_site.py 의 PURPOSES/EDITION_WEEK 를 갱신한 뒤 build_site.py를 다시 실행한다.
  (질문 결과 응답은 원문 답변 6개 × 24개라 집계 재현이 필요해 자동 반영하지 않는다.)
"""
from __future__ import annotations

import json
import os
import re
import sys
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_JS = ROOT / "assets" / "data.js"
BASE = "https://www.genrank.com/api/v2"
KST = timezone(timedelta(hours=9))


def api_get(path: str, params: dict, key: str) -> dict:
    q = urllib.parse.urlencode({**params, "language": "ko"})
    req = urllib.request.Request(f"{BASE}/{path}?{q}", headers={
        "Authorization": f"Bearer {key}",
        "Accept": "application/json",
        "User-Agent": "passport-check-genrank-contest-2027",
    })
    with urllib.request.urlopen(req, timeout=20) as res:
        return json.loads(res.read().decode("utf-8"))


def load_data_js() -> dict:
    text = DATA_JS.read_text(encoding="utf-8")
    m = re.search(r"window\.GENRANK_DATA\s*=\s*(\{.*\})\s*;\s*$", text, re.S)
    if not m:
        raise SystemExit("assets/data.js 형식을 읽지 못했습니다.")
    return json.loads(m.group(1))


def save_data_js(data: dict) -> None:
    header = "/* GenRank.com API v2로 갱신한 스냅샷. 원본: https://www.genrank.com/ko-kr/c/places-travel-countries */\n"
    DATA_JS.write_text(header + "window.GENRANK_DATA = " + json.dumps(data, ensure_ascii=False, indent=2) + ";\n", encoding="utf-8")


def ko_date(iso: str) -> str:
    d = date.fromisoformat(iso)
    return f"{d.year}년 {d.month}월 {d.day}일"


def week_label(sunday_iso: str) -> str:
    """GenRank.com 주차 라벨: 일요일 시작 주의 월요일이 속한 ISO 주차 (2026-12-20 → 2026-52)."""
    d = date.fromisoformat(sunday_iso) + timedelta(days=4)  # 그 주 목요일
    iso_year = d.isocalendar().year
    iso_week = d.isocalendar().week
    return f"{iso_year}-{iso_week:02d}"


def main() -> None:
    key = os.environ.get("GENRANK_API_KEY", "").strip()
    if not key:
        raise SystemExit("GENRANK_API_KEY 환경변수가 없습니다. (브라우저에 넣지 말고 이 스크립트를 실행할 때만 지정하세요)")

    data = load_data_js()
    runs = api_get("runs", {"weeks": 2}, key)
    completed = [r for r in runs.get("runs", []) if r.get("status") == "completed" and r.get("scope", "national") == "national"]
    if completed:
        completed.sort(key=lambda r: r.get("week_start", ""), reverse=True)
        latest_week = completed[0]["week_start"]
    else:
        latest_week = data["meta"]["editionWeek"]

    rank_resp = api_get("categories/places-travel-countries/rankings", {"limit": 50}, key)
    rankings = rank_resp.get("rankings") or []
    if not rankings:
        raise SystemExit("API 응답에 rankings가 없습니다.")
    week = rank_resp.get("week_start") or latest_week

    known = set(data["countries"].keys())
    by_name = {}
    for r in rankings:
        name = r.get("name")
        if name in known:
            by_name[name] = {
                "rank": r.get("rank"), "score": r.get("score"), "prev": r.get("previous_rank"),
                "slug": data["countries"][name]["slug"],
                "entityUrl": data["countries"][name]["entityUrl"],
            }
    if not by_name:
        raise SystemExit("API 응답에서 이 서비스가 쓰는 나라를 찾지 못했습니다.")

    for name, r in by_name.items():
        c = data["countries"][name]
        if r["rank"] is not None: c["categoryRank"] = r["rank"]
        if r["score"] is not None: c["categoryScore"] = r["score"]
        if r["prev"] is not None: c["prevRank"] = r["prev"]
    # 국가 카테고리 상위 10 (아는 나라만)
    data["categoryTop"] = sorted([
        {"rank": r["rank"], "name": name, "score": r["score"], "prevRank": r["prev"] if r["prev"] is not None else r["rank"],
         "slug": r["slug"], "entityUrl": r["entityUrl"]}
        for name, r in by_name.items() if r["rank"] <= 10
    ], key=lambda x: x["rank"])
    data["popular"]["items"] = [
        {"name": x["name"], "rank": x["rank"], "score": x["score"], "mention": "질문 7개 합산",
         "prevRank": x["prevRank"], "entityUrl": x["entityUrl"]}
        for x in data["categoryTop"][:5]
    ]
    data["meta"]["editionWeek"] = week_label(week)
    data["meta"]["editionDate"] = week
    data["meta"]["editionDateKo"] = ko_date(week)
    data["meta"]["liveWeekStart"] = week
    data["meta"]["fetchedAt"] = datetime.now(KST).strftime("%Y-%m-%d")
    data["meta"]["questionSnapshotNote"] = "질문별 상위 3곳은 scripts/build_site.py의 스냅샷(2026-52주)을 유지합니다. 새 주 질문 순위는 build_site.py를 갱신해 다시 빌드하세요."

    save_data_js(data)
    print(f"updated assets/data.js → {week}주 ({data['meta']['editionDateKo']} 에디션), 나라 {len(by_name)}곳")
    print("정적 페이지의 측정 주 문구까지 바꾸려면 scripts/build_site.py의 EDITION_WEEK/DATE와 질문별 순위를 갱신한 뒤 다시 빌드하세요.")
    print("출처: GenRank.com — 이 데이터를 보여 줄 때는 언제나 GenRank.com을 출처로 적으세요.")


if __name__ == "__main__":
    main()
