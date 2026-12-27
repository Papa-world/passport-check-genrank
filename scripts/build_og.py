#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
여권검산 v4 — 페이지별 고유 OG 이미지(1200×630 PNG) 생성기.

20페이지 각각 다른 OG 카드를 만든다:
  assets/og/index.png
  assets/og/countries-{id}.png      × 12
  assets/og/purposes-{purpose id}.png × 7

디자인: 여권검산의 종이(#F4EFE4)·잉크(#14212D)·버건디 도장(#B3382C) 미학, Pretendard 폰트.
build_site.py 의 build_data_js() 가 만든 data dict 를 그대로 받아 쓴다(스냅샷 값과 항상 일치).
"""
from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
FONT_DIR = ROOT / "assets" / "fonts"
OUT_DIR = ROOT / "assets" / "og"

W, H = 1200, 630

# styles.css 의 :root 팔레트와 같은 값
PAPER = (244, 239, 228)
PAPER_2 = (251, 248, 241)
PAPER_3 = (233, 225, 208)
INK = (20, 33, 45)
INK_2 = (54, 67, 79)
MUTED = (102, 113, 124)
LINE = (215, 205, 186)
LINE_2 = (189, 176, 154)
RED = (179, 56, 44)
RED_INK = (139, 40, 31)
RED_SOFT = (245, 226, 221)
GREEN = (28, 91, 71)
GREEN_SOFT = (221, 234, 226)
AMBER = (147, 96, 15)
AMBER_SOFT = (243, 231, 204)

_FONTS: dict[tuple[str, int], ImageFont.FreeTypeFont] = {}


def font(weight: str, size: int) -> ImageFont.FreeTypeFont:
    key = (weight, size)
    if key not in _FONTS:
        name = {"regular": "Pretendard-Regular.otf", "semibold": "Pretendard-SemiBold.otf",
                "extrabold": "Pretendard-ExtraBold.otf"}[weight]
        _FONTS[key] = ImageFont.truetype(str(FONT_DIR / name), size)
    return _FONTS[key]


def text_w(txt: str, f: ImageFont.FreeTypeFont) -> float:
    return f.getlength(txt)


def fit_font(txt: str, weight: str, size: int, max_w: float, min_size: int = 20) -> ImageFont.FreeTypeFont:
    s = size
    while s > min_size and text_w(txt, font(weight, s)) > max_w:
        s -= 2
    return font(weight, s)


def wrap(txt: str, f: ImageFont.FreeTypeFont, max_w: float, max_lines: int = 2) -> list[str]:
    """공백 기준 줄바꿈(한국어 word-break: keep-all 과 비슷하게 단어 단위)."""
    words = txt.split(" ")
    lines: list[str] = []
    cur = ""
    for w in words:
        cand = (cur + " " + w).strip()
        if text_w(cand, f) <= max_w or not cur:
            cur = cand
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    if len(lines) > max_lines:
        lines = lines[:max_lines]
        last = lines[-1]
        while text_w(last + "…", f) > max_w and len(last) > 1:
            last = last[:-1]
        lines[-1] = last + "…"
    return lines


def draw_brand(d: ImageDraw.ImageDraw) -> None:
    """상단 왼쪽 여권검산 마크 + 이름."""
    x, y = 56, 42
    # 여권 아이콘(테두리 사각형 + 원형 도장)
    d.rounded_rectangle([x, y, x + 30, y + 40], radius=4, outline=INK, width=3)
    d.ellipse([x + 8, y + 8, x + 22, y + 22], outline=INK, width=2)
    d.line([x + 8, y + 28, x + 22, y + 28], fill=INK, width=2)
    d.line([x + 8, y + 33, x + 18, y + 33], fill=INK, width=2)
    d.ellipse([x + 20, y + 26, x + 38, y + 44], outline=RED, width=3)
    d.line([x + 25, y + 35, x + 29, y + 39], fill=RED, width=2)
    d.line([x + 29, y + 39, x + 34, y + 31], fill=RED, width=2)
    d.text((x + 50, y - 3), "여권검산", font=font("extrabold", 34), fill=INK)
    d.text((x + 182, y + 12), "PASSPORT CHECK", font=font("regular", 15), fill=MUTED)


def draw_footer(d: ImageDraw.ImageDraw, left: str, right: str) -> None:
    d.rectangle([0, H - 62, W, H], fill=INK)
    f = font("semibold", 19)
    d.text((56, H - 44), left, font=f, fill=PAPER)
    fr = font("regular", 18)
    rw = text_w(right, fr)
    d.text((W - 56 - rw, H - 43), right, font=fr, fill=(201, 211, 220))


def draw_stamp(d: ImageDraw.ImageDraw, cx: int, cy: int, radius: int, big: str, small: str, color) -> None:
    """이중 원 출입국 도장(약간 기울임)."""
    layer = Image.new("RGBA", (radius * 2 + 40, radius * 2 + 40), (0, 0, 0, 0))
    ld = ImageDraw.Draw(layer)
    c = radius + 20
    ld.ellipse([c - radius, c - radius, c + radius, c + radius], outline=color + (235,), width=7)
    ld.ellipse([c - radius + 11, c - radius + 11, c + radius - 11, c + radius - 11], outline=color + (200,), width=2)
    bf = fit_font(big, "extrabold", max(30, int(radius * 0.62)), radius * 1.55)
    bw = text_w(big, bf)
    ld.text((c - bw / 2, c - radius * 0.56), big, font=bf, fill=color + (235,))
    sf = font("semibold", max(14, int(radius * 0.17)))
    sw = text_w(small, sf)
    ld.text((c - sw / 2, c + radius * 0.24), small, font=sf, fill=color + (215,))
    layer = layer.rotate(9, resample=Image.BICUBIC, expand=False)
    base_x = cx - layer.width // 2
    base_y = cy - layer.height // 2
    return layer, base_x, base_y


def rule_color(months: int):
    if months == 0:
        return GREEN, GREEN_SOFT, "제한 없음"
    if months >= 6:
        return RED_INK, RED_SOFT, "6개월"
    return AMBER, AMBER_SOFT, f"{months}개월"


def new_card() -> tuple[Image.Image, ImageDraw.ImageDraw]:
    img = Image.new("RGB", (W, H), PAPER)
    d = ImageDraw.Draw(img)
    # 종이 질감 가장자리: 이중 테두리
    d.rectangle([18, 18, W - 19, H - 19], outline=INK, width=2)
    d.rectangle([24, 24, W - 25, H - 25], outline=LINE_2, width=1)
    # 오른쪽 위 은은한 도장 잉크 자국(장식)
    d.ellipse([W - 240, 70, W - 60, 250], outline=PAPER_3, width=26)
    return img, d


def draw_kicker(d: ImageDraw.ImageDraw, text: str) -> None:
    d.text((56, 118), text, font=font("semibold", 21), fill=RED)


# ---------------------------------------------------------------------------
# 1) 홈(index)
# ---------------------------------------------------------------------------
def og_index(data: dict, site_host: str) -> Image.Image:
    img, d = new_card()
    draw_brand(d)
    draw_kicker(d, f"GenRank.com 국가 카테고리 · {data['meta']['editionWeek']}주 ({data['meta']['editionDate']} 에디션) · 실시간 API v2")

    d.text((56, 168), "AI가 1위로 꼽은 나라,", font=font("extrabold", 74), fill=INK)
    f2 = font("extrabold", 74)
    w_inv = text_w("내 여권", f2)
    d.rectangle([52, 262, 52 + w_inv + 20, 356], fill=INK)
    d.text((62, 262), "내 여권", font=f2, fill=PAPER)
    d.text((62 + w_inv + 26, 262), "으로 갈 수 있나.", font=f2, fill=INK)

    d.text((56, 392), "출국일과 만료일을 넣으면 30초 — AI 추천 나라별 '여권 잔여 유효기간'을 검산합니다.",
           font=font("semibold", 26), fill=INK_2)

    # 규정 스트립 0·1·3·6개월 + 실시간 순위
    groups = [("일본", "0개월", 0), ("몰디브", "1개월", 1), ("이탈리아·스페인", "3개월", 3), ("동남아 8개국", "6개월", 6)]
    gx = 56
    for name, label, m in groups:
        c, soft, _ = rule_color(m)
        gw = 262
        d.rectangle([gx, 452, gx + gw, 528], fill=PAPER_2, outline=LINE_2, width=1)
        d.text((gx + 14, 460), name, font=font("extrabold", 22), fill=INK)
        d.text((gx + 14, 489), label, font=font("semibold", 20), fill=c)
        for i in range(6):
            on = i < m
            d.rectangle([gx + 150 + i * 17, 492, gx + 161 + i * 17, 508],
                        fill=(c if on else PAPER_3), outline=(c if on else LINE_2), width=1)
        gx += gw + 10

    layer, lx, ly = draw_stamp(d, W - 150, 300, 92, "30초", "검산 · PASS", RED)
    img.paste(layer, (lx, ly), layer)
    draw_footer(d, "출처: GenRank.com · 외교부 해외안전여행·각국 공관 안내 2026-12-25 확인", site_host)
    return img


# ---------------------------------------------------------------------------
# 2) 나라 페이지 × 12
# ---------------------------------------------------------------------------
def og_country(name: str, data: dict, site_host: str) -> Image.Image:
    c = data["countries"][name]
    months = 0 if c["ruleType"] == "no_fixed" else int(c["months"])
    color, soft, _ = rule_color(months)
    img, d = new_card()
    draw_brand(d)
    draw_kicker(d, f"나라별 여권 규정 · GenRank.com {data['meta']['editionWeek']}주 국가 순위 #{c['categoryRank']} · {float(c['categoryScore']):.1f}점")
    # 제목
    d.text((56, 160), f"{name} 여행,", font=font("extrabold", 82), fill=INK)
    rule_txt = c["ruleLabel"]
    f2 = fit_font(f"여권 {rule_txt}", "extrabold", 62, 850, 30)
    d.text((56, 262), f"여권 {rule_txt}", font=f2, fill=color)

    # 설명 2줄
    fdesc = font("regular", 24)
    detail_lines = wrap(c["ruleDetail"], fdesc, 760, max_lines=2)
    detail_lines[-1] = detail_lines[-1].rstrip(".…") + "…"
    for i, line in enumerate(detail_lines):
        d.text((56, 354 + i * 36), line, font=fdesc, fill=INK_2)

    # 사실 스트립
    cells = [
        ("여권 기준", c["ruleLabel"], color),
        ("세는 날", c["basisKo"], INK),
        ("GenRank.com", f"#{c['categoryRank']} · {float(c['categoryScore']):.1f}점", INK),
        ("비자", c["visa"], INK_2),
    ]
    x = 56
    widths = [250, 150, 210, 330]
    for (k, v, col), cw in zip(cells, widths):
        d.rectangle([x, 446, x + cw, 534], fill=PAPER_2, outline=INK, width=1)
        d.text((x + 12, 454), k, font=font("regular", 16), fill=MUTED)
        fv = fit_font(v, "extrabold", 23, cw - 24, 15)
        d.text((x + 12, 480), v, font=fv, fill=col)
        x += cw + 8

    big = "제한 없음" if months == 0 else f"{months}개월"
    small = "잔여 유효기간" if months else "0개월 · 체류기간 내"
    layer, lx, ly = draw_stamp(d, W - 150, 300, 96, big, small, color)
    img.paste(layer, (lx, ly), layer)
    draw_footer(d, "출처: GenRank.com · 공식 안내 확인 2026-12-25 · 참고용 검산", site_host + f"/countries/{c['id']}")
    return img


# ---------------------------------------------------------------------------
# 3) 질문(목적) 페이지 × 7
# ---------------------------------------------------------------------------
def og_purpose(p: dict, data: dict, site_host: str) -> Image.Image:
    img, d = new_card()
    draw_brand(d)
    draw_kicker(d, f"GenRank.com 질문 순위 · {data['meta']['editionWeek']}주 · AI 6곳의 답")

    fq = font("extrabold", 50)
    lines = wrap(f"“{p['question']}”", fq, 800, max_lines=2)
    y = 156
    for line in lines:
        d.text((56, y), line, font=fq, fill=INK)
        y += 60
    d.text((56, y + 2), "AI가 뽑은 1~3위와 나라별 여권 잔여 유효기간 조건", font=font("semibold", 25), fill=INK_2)

    # 3개 나라 카드
    y0 = 388
    cw = 348
    for i, it in enumerate(p["items"]):
        c = data["countries"][it["name"]]
        months = 0 if c["ruleType"] == "no_fixed" else int(c["months"])
        color, soft, _ = rule_color(months)
        x = 56 + i * (cw + 12)
        d.rectangle([x, y0, x + cw, y0 + 142], fill=PAPER_2, outline=INK, width=2)
        d.rectangle([x, y0, x + cw, y0 + 44], fill=color)
        d.text((x + 14, y0 + 8), f"#{it['rank']}  {it['name']}", font=font("extrabold", 27), fill=PAPER)
        d.text((x + cw - 104, y0 + 12), f"{it['score']:.1f}점", font=font("semibold", 21), fill=PAPER)
        d.text((x + 14, y0 + 58), c["ruleLabel"], font=fit_font(c["ruleLabel"], "extrabold", 25, cw - 28, 17), fill=INK)
        d.text((x + 14, y0 + 96), f"{c['basisKo']} 기준 · {it['mention']} 답변 언급", font=font("regular", 18), fill=MUTED)
        for k in range(6):
            on = k < months
            d.rectangle([x + 14 + k * 16, y0 + 122, x + 14 + k * 16 + 11, y0 + 134],
                        fill=(color if on else PAPER_3), outline=(color if on else LINE_2), width=1)

    layer, lx, ly = draw_stamp(d, W - 140, 270, 88, "3곳", "여권 검산", RED)
    img.paste(layer, (lx, ly), layer)
    draw_footer(d, "출처: GenRank.com · 외교부 해외안전여행·각국 공관 안내 2026-12-25 확인", site_host)
    return img


# ---------------------------------------------------------------------------
def generate_og_images(data: dict, site_host: str = "passport-check-genrank.pages.dev") -> list[dict]:
    """20페이지 OG 이미지를 assets/og/ 에 만든다. 만든 파일 목록을 돌려준다."""
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    made: list[dict] = []

    def save(name: str, img: Image.Image):
        path = OUT_DIR / name
        img.save(path, "PNG", optimize=True)
        made.append({"file": f"assets/og/{name}", "width": img.width, "height": img.height, "bytes": path.stat().st_size})

    save("index.png", og_index(data, site_host))
    for name, c in data["countries"].items():
        save(f"countries-{c['id']}.png", og_country(name, data, site_host))
    for p in data["purposes"]:
        save(f"purposes-{p['id']}.png", og_purpose(p, data, site_host))
    return made


if __name__ == "__main__":
    import sys

    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import build_site  # noqa: E402

    made = generate_og_images(build_site.build_data_js())
    for m in made:
        print(m["file"], m["width"], m["height"], m["bytes"])
    print("total:", len(made))
