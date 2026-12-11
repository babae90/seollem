"""화면 조각: 공통 스타일, 와인 카드, 맛 막대. 색과 글꼴은 디자인 시안과 같다."""
from __future__ import annotations

import base64
import html
from pathlib import Path

import pandas as pd
import streamlit as st

from lingering.data import AROMA_KO, label_path
from lingering.logo import LOGO_CSS, LOGO_STYLES, fonts_import_url, logo_html
from lingering.settings import LOGO_FONT

WINE = "#7B1E3A"
INK = "#221A1E"
MUTED = "#6B5F65"
LINE = "#E8E0E3"
TINT = "#F5E9ED"
STAR = "#B45309"

CSS = f"""
<style>
@import url('https://fonts.googleapis.com/css2?family=DM+Serif+Display&family=Noto+Sans+KR:wght@400;500;700&family=Noto+Serif+KR:wght@600;700&display=swap');
html, body, [class*="css"], .stMarkdown, .stButton button, .stTextInput input {{ font-family: 'Noto Sans KR', system-ui, sans-serif; }}
h1, h2, h3 {{ font-family: 'Noto Serif KR', serif !important; color: {INK}; }}
.lg-card {{ display: flex; flex-direction: column; position: relative; }}
.lg-ai {{ font-size:12px; font-weight:600; letter-spacing:.02em; color:#7a1f2b; border:1px solid #7a1f2b55;
  border-radius:999px; padding:2px 9px; vertical-align:middle; margin-left:6px; }}
.lg-abars {{ margin-top: 6px; }}
.lg-abar {{ display:flex; align-items:center; gap:10px; margin:7px 0; font-size:14px; }}
.lg-abar-l {{ width:92px; color:#3b2a2f; }}
.lg-abar-t {{ flex:1; height:9px; background:#efe7e3; border-radius:99px; overflow:hidden; max-width:260px; }}
.lg-abar-t span {{ display:block; height:100%; background:#7B1E3A; opacity:.75; border-radius:99px; }}
.lg-taste-legend {{ font-size:12px; color:#7a6d70; margin-top:2px; }}
/* 숨은 와인 표시: 추천 목록마다 한 자리 (인기 상위 10% 밖 와인) */
.lg-hidden {{ position: absolute; top: 8px; left: 8px; z-index: 2; background: #5E1630; color: #FAF7F5;
              font-size: 11.5px; font-weight: 600; padding: 2px 9px; border-radius: 999px; letter-spacing: .02em; }}
.lg-imgbox {{ height: 150px; border-radius: 12px; background: #F6F0F2; display: flex; align-items: center; justify-content: center; overflow: hidden; }}
.lg-imgbox img {{ max-width: 100%; max-height: 100%; object-fit: contain; }}
.lg-clamp1 {{ display: -webkit-box; -webkit-box-orient: vertical; -webkit-line-clamp: 1; overflow: hidden; }}
.lg-clamp2 {{ display: -webkit-box; -webkit-box-orient: vertical; -webkit-line-clamp: 2; overflow: hidden; }}
.lg-badge {{ display: inline-block; max-width: 100%; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; margin-top: 10px; font-size: 12px; font-weight: 500; padding: 2px 10px; border-radius: 999px; background: {TINT}; color: {WINE}; }}
.lg-name {{ font-weight: 700; font-size: 15px; line-height: 1.35; height: 2.7em; margin: 6px 0 4px; color: {INK}; }}
.lg-sub {{ font-size: 13px; color: {MUTED}; line-height: 1.4; }}
.lg-reason {{ font-size: 13px; line-height: 1.4; height: 2.8em; background: #FAF7F5; border-radius: 8px; padding: 8px 10px; margin: 8px 0 4px; color: {INK}; box-sizing: content-box; }}
.lg-star {{ color: {STAR}; }}
.lg-bar {{ height: 8px; border-radius: 999px; background: #EFE6EA; position: relative; }}
.lg-bar > span {{ position: absolute; left: 0; top: 0; bottom: 0; border-radius: 999px; }}
.lg-chip {{ display: inline-block; padding: 4px 12px; margin: 0 6px 6px 0; border-radius: 999px; background: {TINT}; color: {WINE}; font-size: 13px; }}
.lg-bottle {{ height: 140px; border-radius: 12px; background: #F6F0F2; display: flex; align-items: center; justify-content: center; }}
.lg-big {{ font-family: 'DM Serif Display', serif; font-size: 56px; line-height: 1; color: {INK}; }}
.lg-critic {{ font-family: 'DM Serif Display', serif; font-size: 40px; line-height: 1; color: {WINE}; }}
/* 머리글: 위 여백 줄이고, 스크롤해도 맨 위에 고정 */
header[data-testid="stHeader"] {{ display: none; }}
.block-container, [data-testid="stMainBlockContainer"] {{ padding-top: 0 !important; }}
/* 고정은 머리글을 감싼 바깥 칸에 건다 (머리글 자체에 걸면 바깥 칸 높이 안에서만 움직여 효과가 없음) */
[data-testid="stLayoutWrapper"]:has(> .st-key-lg_header), .element-container:has(> .st-key-lg_header) {{
    position: sticky; top: 0; z-index: 990; }}
.st-key-lg_header {{ background: #FAF7F5; padding: 6px 0 16px; margin-bottom: 18px; border-bottom: 1px solid #E5DCE0; overflow: hidden;
                     box-shadow: 0 6px 10px -8px rgba(34, 26, 30, 0.15); }}
.st-key-lg_header .lg-brand {{ zoom: 1.3; padding-top: 22px; padding-bottom: 40px; }}
.st-key-lg_header .lg-glass {{ top: 14px; }}
/* 로고는 머리글 가운데에 */
.st-key-lg_header .lg-brand-wrap {{ text-align: center; margin-bottom: -6px; }}
.lg-user {{ font-size: 16px; color: {INK}; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }}
.st-key-logout_btn button, .st-key-journal_btn button, .st-key-login_btn button {{ min-height: 38px; }}
.st-key-acct {{ margin-top: -54px; }}
/* 구분선 바로 위 한 줄: 왼쪽 About · 경험 수준 · 이용 방식, 오른쪽 로그인 (로그인 후 이름 · 내 와인 기록 · 로그아웃) */
.st-key-lg_nav {{ gap: 10px; }}
.st-key-about_menu button, .st-key-level_menu button, .st-key-page_menu button {{ min-height: 38px; }}
.st-key-about_menu > div > div > button p, .st-key-level_menu > div > div > button p, .st-key-page_menu > div > div > button p {{ font-size: 14.5px; font-weight: 700; }}
.st-key-about_menu button p, .st-key-level_menu button p, .st-key-page_menu button p {{ font-weight: 600; }}
/* 도우미 버튼: 모든 화면 오른쪽 아래에 떠 있음 */
.st-key-lg_chatfab {{ position: fixed; right: 26px; bottom: 26px; z-index: 995; width: auto !important; }}
.st-key-lg_chatfab button {{ background: #7B1E3A; color: #FAF7F5; border: none; border-radius: 999px;
                             padding: 10px 20px; box-shadow: 0 6px 18px rgba(60, 20, 35, 0.28); }}
.st-key-lg_chatfab button:hover {{ background: #5E1630; color: #fff; }}
.st-key-lg_chatfab button p {{ font-size: 15px; font-weight: 700; }}
/* 바닥글 */
.lg-footer {{ margin-top: 56px; padding: 22px 0 70px; border-top: 1px solid #E5DCE0; color: #7A6F74; font-size: 12.5px; line-height: 1.75; }}
.lg-footer a {{ color: #5E1630; text-decoration: none; font-weight: 600; }}
.lg-footer a:hover {{ text-decoration: underline; }}
.lg-footer .lg-f-links {{ margin-bottom: 8px; font-size: 13.5px; }}
.lg-footer .lg-f-credit b {{ color: #4E4448; font-weight: 600; }}
.lg-footer .lg-f-warn {{ margin-top: 8px; }}
.st-key-level button, .st-key-page button {{ min-height: 40px; padding-top: 4px; padding-bottom: 4px; }}
.st-key-level button p, .st-key-page button p {{ font-size: 15px; font-weight: 700; }}
.lg-note {{ font-size: 14px; background: #FAF7F5; border-radius: 10px; padding: 12px 14px; }}
</style>
"""


def brand(font: str | None = None) -> None:
    """로고: 기본은 '설렘과 기다림' 워드마크. 글꼴은 settings.LOGO_FONT (또는 ?fonts=1 선택기)."""
    st.markdown(f'<div class="lg-brand-wrap"><a href="?" target="_self" style="text-decoration:none" '
                f'aria-label="설렘과 기다림 처음으로">{logo_html(font or LOGO_FONT, WINE)}</a></div>', unsafe_allow_html=True)


def inject_css(all_fonts: bool = False) -> None:
    """all_fonts=True 이면 로고 글꼴 후보를 모두 불러온다 (?fonts=1 선택기용)."""
    fonts = fonts_import_url() if all_fonts else fonts_import_url(LOGO_FONT if LOGO_FONT in LOGO_STYLES else None)
    st.markdown(f'<link href="{fonts}" rel="stylesheet">' + CSS.replace("</style>", LOGO_CSS + "</style>"),
                unsafe_allow_html=True)


def esc(x) -> str:
    return html.escape("" if x is None or (isinstance(x, float) and pd.isna(x)) else str(x))


def bottle_html(color: str, height: int = 140) -> str:
    h = int(height * 0.85)
    return (f'<div class="lg-bottle" style="height:{height}px"><svg width="{int(h * 0.34)}" height="{h}" '
            f'viewBox="0 0 44 128" aria-hidden="true"><path d="M17 4h10v30c0 6 13 12 13 26v60c0 3-2 5-5 5H9'
            f'c-3 0-5-2-5-5V60c0-14 13-20 13-26z" fill="{color}"/><rect x="8" y="72" width="28" height="30" '
            f'rx="2" fill="#FFFFFF" opacity="0.85"/></svg></div>')


@st.cache_data(show_spinner=False)
def _img_data_uri(path: str) -> str:
    mime = {".png": "image/png", ".webp": "image/webp"}.get(Path(path).suffix.lower(), "image/jpeg")
    return f"data:{mime};base64," + base64.b64encode(Path(path).read_bytes()).decode()


def image_box_html(w, height: int = 150) -> str:
    """라벨 이미지(없으면 병 그림)를 고정 높이 상자에 넣는다. 이미지 비율이 달라도 카드 높이가 같다."""
    p = label_path(w["wine_id"])
    if p:
        return (f'<div class="lg-imgbox" style="height:{height}px"><img src="{_img_data_uri(p)}" '
                f'alt="{esc(w["wine_name"])} 라벨"></div>')
    return bottle_html(w["bottle"], height)


def wine_image(w, height: int = 140) -> None:
    st.markdown(image_box_html(w, height), unsafe_allow_html=True)


def wine_card(w, key: str, reason: str | None = None, on_open=None, show_reason: bool = True) -> None:
    """추천 카드 1장. '자세히 보기'를 누르면 on_open(item_id). show_reason=False 이면 이유 칸을 뺀다(검색 결과)."""
    with st.container(border=True):
        grape = w["grapes_list"][0] if w["grapes_list"] else ""
        badge = esc(w["type_ko"]) + (f" · {esc(grape)}" if grape else "")
        rating = f'<span class="lg-star">★</span> <b>{w["avg_rating"]:.1f}</b> <span class="lg-sub">(평점 {int(w["n_ratings"])})</span>'
        has_price = "price_krw" in w and pd.notna(w["price_krw"])
        price = f'₩{int(w["price_krw"]):,}' if has_price else "&nbsp;"
        # 줄마다 높이를 고정: 이름 2줄, 와이너리 1줄, 산지 1줄, 평점 1줄, 가격 1줄, 이유 2줄
        # (짧은 이름·이유도 같은 높이를 차지해서 카드 아랫선과 버튼이 한 줄로 맞는다)
        st.markdown(
            f'<div class="lg-card">'
            + ('<span class="lg-hidden" title="많이 알려지지 않았지만 취향에 맞는 와인">숨은 와인</span>'
               if bool(w.get("hidden_pick", False)) else "")
            + f'{image_box_html(w)}'
            f'<span class="lg-badge" title="{badge}">{badge}</span>'
            f'<div class="lg-name lg-clamp2" title="{esc(w["wine_name"])}">{esc(w["wine_name"])}</div>'
            f'<div class="lg-sub lg-clamp1">{esc(w["winery"])}</div>'
            f'<div class="lg-sub lg-clamp1">{esc(w["region"])} · {esc(w["country_ko"])}</div>'
            f'<div style="margin-top:6px;font-size:14px;height:21px" class="lg-clamp1">{rating}</div>'
            f'<div class="lg-sub" style="height:18px">{price}</div>'
            + (f'<div class="lg-reason"><div class="lg-clamp2" title="{esc(reason) if reason else ""}">'
               f'{esc(reason) if reason else "&nbsp;"}</div></div>' if show_reason else '<div style="height:8px"></div>')
            + '</div>',
            unsafe_allow_html=True)
        st.button("자세히 보기", key=key, on_click=on_open, args=(w["item_id"],), width="stretch")


def bar(label: str, value, words: str, color: str = WINE) -> str:
    pct = 0 if pd.isna(value) else max(0, min(100, float(value) / 5 * 100))
    return (f'<div style="display:grid;grid-template-columns:56px 1fr 110px;align-items:center;gap:12px;'
            f'font-size:14px;margin:6px 0"><span>{esc(label)}</span>'
            f'<span class="lg-bar" role="img" aria-label="{esc(label)} 5점 중 {0 if pd.isna(value) else round(float(value), 1)}점">'
            f'<span style="width:{pct:.0f}%;background:{color}"></span></span>'
            f'<span class="lg-sub">{esc(words)}</span></div>')


def level_words(dim: str, v) -> str:
    if pd.isna(v):
        return "정보 없음"
    words = {"body": ("가벼움", "중간", "묵직함"), "acidity": ("부드러움", "균형", "상큼함"),
             "tannin": ("부드러움", "적당함", "떫음"), "sweetness": ("드라이", "약간 단맛", "달콤함")}[dim]
    return words[2] if v >= 3.5 else words[0] if v <= 2.5 else words[1]


def chips(codes, ko: bool = True) -> str:
    return "".join(f'<span class="lg-chip">{esc(AROMA_KO.get(c, c) if ko else c)}</span>' for c in codes)


def footer() -> None:
    """모든 화면 맨 아래: 개인정보처리방침·이용약관, 문의, 데이터 출처, 음주 경고."""
    from lingering.content import CREDITS
    from lingering.settings import BRAND, BRAND_EN, OPERATOR_EMAIL, PRIVACY_URL
    policy = PRIVACY_URL or "?view=policy"
    target = "_blank" if PRIVACY_URL else "_self"
    credits = "<br>".join(f"<b>{esc(k)}</b> · {v}" for k, v in CREDITS)
    st.markdown(
        f'<div class="lg-footer"><div class="lg-f-links">'
        f'<a href="{policy}" target="{target}">개인정보처리방침</a> · <a href="{policy}" target="{target}">이용약관</a> · '
        f'<a href="?view=howto" target="_self">사용법</a> · <a href="mailto:{OPERATOR_EMAIL}">문의 {OPERATOR_EMAIL}</a></div>'
        f'<div class="lg-f-credit"><b>데이터 출처</b><br>{credits}</div>'
        f'<div class="lg-f-warn">지나친 음주는 건강에 해로우며, 19세 미만 청소년의 음주는 법으로 금지되어 있습니다.</div>'
        f'<div>© 2026 {BRAND} ({BRAND_EN}) · 비상업적 서비스</div></div>',
        unsafe_allow_html=True)


def abv_score(abv) -> float | None:
    """도수(%) → 1~5 (9.5% 이하 1 · 11% 2 · 12.5% 3 · 14% 4 · 15.5% 이상 5)."""
    if abv is None or pd.isna(abv):
        return None
    return float(min(5.0, max(1.0, 1 + (float(abv) - 9.5) / 1.5)))


RADAR_AXES = [("body", "바디"), ("acidity", "산도"), ("tannin", "타닌"), ("sweetness", "당도"), ("abv", "알코올")]
RADAR_WORDS = {"body": ("가벼움", "중간", "묵직함"), "acidity": ("부드러움", "균형", "상큼함"),
               "tannin": ("부드러움", "적당함", "떫음"), "sweetness": ("드라이", "약간 단맛", "달콤함"),
               "abv": ("낮음", "보통", "높음")}


def taste_radar(mine: dict, ref: dict | None = None, size: int = 360) -> str:
    """5각형 맛 그래프 (SVG). mine/ref: 축 → 1~5. 값이 없는 축은 보통(3)으로 그리고 점선 표시."""
    import math
    cx = cy = size / 2
    r = size * 0.33
    n = len(RADAR_AXES)

    def pt(i, v):
        a = -math.pi / 2 + 2 * math.pi * i / n
        rr = r * (v - 0) / 5
        return cx + rr * math.cos(a), cy + rr * math.sin(a)

    def poly(vals):
        return " ".join(f"{x:.1f},{y:.1f}" for x, y in (pt(i, v) for i, v in enumerate(vals)))

    parts = [f'<svg viewBox="0 0 {size} {size}" width="100%" style="max-width:{size}px" role="img" '
             f'aria-label="내 맛 취향 그래프">']
    for lv in (1, 2, 3, 4, 5):   # 눈금 오각형
        parts.append(f'<polygon points="{poly([lv] * n)}" fill="none" stroke="#d9cfc9" '
                     f'stroke-width="{1.2 if lv == 5 else 0.7}"/>')
    for i in range(n):
        x, y = pt(i, 5)
        parts.append(f'<line x1="{cx}" y1="{cy}" x2="{x:.1f}" y2="{y:.1f}" stroke="#e4dbd6" stroke-width="0.7"/>')
    if ref:
        rv = [ref.get(k) or 3.0 for k, _ in RADAR_AXES]
        parts.append(f'<polygon points="{poly(rv)}" fill="none" stroke="#9a8f8a" stroke-width="1.2" '
                     f'stroke-dasharray="4 3"/>')
    mv = [mine.get(k) if mine.get(k) is not None else 3.0 for k, _ in RADAR_AXES]
    parts.append(f'<polygon points="{poly(mv)}" fill="#7B1E3A" fill-opacity="0.22" stroke="#7B1E3A" '
                 f'stroke-width="2" stroke-linejoin="round"/>')
    for i, (k, lbl) in enumerate(RADAR_AXES):
        x, y = pt(i, mv[i])
        known = mine.get(k) is not None
        parts.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="3.6" fill="{"#7B1E3A" if known else "#fff"}" '
                     f'stroke="#7B1E3A" stroke-width="1.5"/>')
        lx, ly = pt(i, 6.35)
        anchor = "middle" if abs(lx - cx) < 8 else ("start" if lx > cx else "end")
        v = mine.get(k)
        w = RADAR_WORDS[k]
        word = "정보 없음" if v is None else (w[2] if v >= 3.5 else w[0] if v <= 2.5 else w[1])
        parts.append(f'<text x="{lx:.1f}" y="{ly - 3:.1f}" text-anchor="{anchor}" font-size="13" font-weight="700" '
                     f'fill="#3b2a2f">{lbl}</text>'
                     f'<text x="{lx:.1f}" y="{ly + 12:.1f}" text-anchor="{anchor}" font-size="11.5" '
                     f'fill="#7B1E3A">{word}</text>')
    parts.append("</svg>")
    return "".join(parts)


def aroma_bars(weights: dict[str, float], k: int = 5) -> str:
    top = [(a, w) for a, w in weights.items() if w > 0][:k]
    if not top:
        return ""
    mx = max(w for _, w in top)
    rows = "".join(
        f'<div class="lg-abar"><span class="lg-abar-l">{esc(AROMA_KO.get(a, a))}</span>'
        f'<span class="lg-abar-t"><span style="width:{max(8, 100 * w / mx):.0f}%"></span></span></div>' for a, w in top)
    return f'<div class="lg-abars">{rows}</div>'
